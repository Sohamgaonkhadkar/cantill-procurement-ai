"""Mixed-format intake, authorization and the multi-run queue."""
from datetime import date
from io import BytesIO
from zipfile import ZipFile

from openpyxl import Workbook
from sqlalchemy import func, select

from backend import api, db, intake
from test_api import client  # Existing initialized, fictional API fixture.


def sample(request="PR-IMPORT-A", quantity="2"):
    return ("Purchasing department export\n"
            "Requisition;Requested On;Plant Code;SKU;Required Qty;Unit;Delivery Date;Priority\n"
            f"{request};2026/11/01;P-A;I-A;{quantity};Each;20 November 2026;routine\n")


def extract(client, filename, data):
    return client.post("/api/intake/extract", files={"file": (filename, data)})


def process(client, draft, headers=None):
    return client.post("/api/intake/process", headers=headers,
                       json={"rows": [entry["row"] for entry in draft["rows"]]})


def login(client, role):
    response = client.post("/api/auth/login", json={"role": role, "password": "corvo-demo"})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def document(*paragraphs):
    contents = "".join(f"<w:p><w:r><w:t>{paragraph}</w:t></w:r></w:p>" for paragraph in paragraphs)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{contents}</w:body></w:document>")
    return buffer.getvalue()


def test_repair_preview_then_reviewed_processing(client):
    response = extract(client, "irregular.csv", sample(quantity="bad").encode())
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["issues"][0]["line"] == 1 and "preamble" in draft["warnings"][0]
    row = draft["rows"][0]["row"]
    assert row["plant"] == "P-A" and row["uom"] == "NOS" and row["need_by_date"] == "2026-11-20"
    assert row["created_at"].startswith("2026-11-01")
    assert row["urgency"] == "Normal" and row["item_code"] == "I-A"
    assert client.get("/api/runs").json()["total"] == 0
    assert process(client, draft).status_code == 422
    row["quantity"] = "2"
    run = process(client, draft)
    assert run.status_code == 200, run.text
    assert run.json()["rows"][0]["resolved_item_code"] == "I-A"
    assert process(client, draft).json()["id"] == run.json()["id"]


def test_json_xlsx_and_docx_are_reviewable(client):
    source = b'{"rows":[{"SKU":"I-A","Required Qty":2.5,"Plant Code":"P-A","Request Date":"2026-11-01","Need By":"2026-11-20","Priority":"Normal"}]}'
    response = extract(client, "requests.json", source)
    assert response.status_code == 200, response.text
    assert response.json()["rows"][0]["row"]["quantity"] == "2.5"
    spreadsheet = Workbook()
    sheet = spreadsheet.active
    sheet.title = "Purchasing"
    sheet.append(["Export"])
    sheet.append(["SKU", "Qty", "Site", "Created", "Required by", "Priority"])
    sheet.append(["I-A", 3, "P-A", date(2026, 11, 1), date(2026, 11, 20), "Normal"])
    file = BytesIO()
    spreadsheet.save(file)
    response = extract(client, "requests.xlsx", file.getvalue())
    assert response.status_code == 200, response.text
    assert response.json()["rows"][0]["source"] == "Purchasing row 3"
    assert response.json()["rows"][0]["row"]["need_by_date"] == "2026-11-20"
    response = extract(client, "requests.docx", document("Need 2 units I-A at P-A by 2026-12-20"))
    assert response.status_code == 200, response.text
    assert response.json()["rows"][0]["row"]["item_code"] == "I-A"
    broken = extract(client, "broken.pdf", b"no PDF")
    assert broken.status_code == 422


def test_multi_item_text_and_requester_ownership(client, monkeypatch):
    def denied_provider(*args, **kwargs):
        raise AssertionError("Live intake must stay local even with opt-in checked")
    monkeypatch.setattr(intake.Provider, "structured", denied_provider)
    headers = login(client, "requester")
    draft = client.post("/api/intake/draft-text", headers=headers, json={
        "text": "Need 2 units I-A and 3 units I-B at P-A by 2027-05-01",
        "request_id": "requester-multiple-items",
        "fictional_acknowledged": True,
    })
    assert draft.status_code == 200, draft.text
    rows = [entry["row"] for entry in draft.json()["rows"]]
    assert [(row["item_code"], row["quantity"]) for row in rows] == [("I-A", "2"), ("I-B", "3")]
    assert all(row["plant"] == "P-A" and row["need_by_date"] == "2027-05-01" for row in rows)
    rows[0]["requester"] = "admin"
    run = process(client, {"rows": [{"row": row} for row in rows]}, headers)
    assert run.status_code == 200, run.text
    assert len(run.json()["requirements"]) == 2
    assert {row["requester"] for row in run.json()["input"]} == {"requester"}


def test_only_verbatim_model_segments_are_accepted(client, monkeypatch):
    text = "Need 2 units I-A; need 3 units I-B"
    monkeypatch.setattr(intake, "assert_external_allowed", lambda *_: None)
    from types import SimpleNamespace
    monkeypatch.setattr(intake.Provider, "structured", lambda *_: SimpleNamespace(
        value=intake.ExtractedItemSpans(items=["Need 2 units I-A", "need 3 units I-B"])
    ))
    assert intake.segments(text, api.Session, "admin", True)[1] == "model-assisted"
    monkeypatch.setattr(intake.Provider, "structured", lambda *_: SimpleNamespace(
        value=intake.ExtractedItemSpans(items=["Need 200 units I-A", "need 3 units I-B"])
    ))
    assert intake.segments(text, api.Session, "admin", True)[1] == "local"


def test_buyer_and_admin_queue_across_runs_and_skip_already_actioned_source(client):
    first = extract(client, "first.tsv", sample("PR-QUEUE-A").encode()).json()
    second = extract(client, "second.tsv", sample("PR-QUEUE-B").encode()).json()
    run_a = process(client, first).json()
    run_b = process(client, second, login(client, "requester")).json()
    copy_run = extract(client, "copy.tsv", sample("PR-QUEUE-A", "3").encode()).json()
    run_copy = process(client, copy_run).json()
    assert len({run_a["id"], run_b["id"], run_copy["id"]}) == 3
    buyer = login(client, "buyer")
    for headers in (None, buyer):
        got = client.get("/api/requirements", headers=headers,
                         params={"status": "pending", "order": "newest"}).json()
        assert {row["run_id"] for row in got["items"]} == {run_a["id"], run_b["id"], run_copy["id"]}
    mine = client.get("/api/requirements", headers=login(client, "requester"),
                      params={"order": "newest"}).json()
    assert {row["run_id"] for row in mine["items"]} == {run_b["id"]}
    req = run_a["requirements"][0]["id"]
    res = client.post(f"/api/requirements/{req}/approve", headers=buyer,
                      params={"run_id": run_a["id"]}, json={"reason": "Verified request evidence"})
    assert res.status_code == 200, res.text
    got = client.get("/api/requirements", headers=buyer,
                     params={"status": "pending", "order": "newest"}).json()
    assert {row["run_id"] for row in got["items"]} == {run_b["id"]}
    searched = client.get("/api/requirements", headers=buyer,
                          params={"search": "PR-QUEUE-A"}).json()
    assert searched["total"] == 2
    with api.Session() as session:
        assert session.scalar(select(func.count()).select_from(db.Commitment)) == 1


def test_policy_docx_creates_reviewable_draft(client):
    response = client.post("/api/policies/upload-amendment",
        files={"file": ("dated amendment.docx", document("Change the spot limit from INR 200000 to INR 150000."))},
        data={"version": "word-amendment", "effective_date": "2026-12-01", "base_version": "5.0"})
    assert response.status_code == 200, response.text
    policy = response.json()
    assert policy["status"] == "draft" and policy["interpretation"]["requires_manual_review"]
    gov = policy["governance"]
    assert gov["source_filename"] == "dated amendment.docx" and gov["source_format"] == "docx"
    assert len(gov["source_bytes_hash"]) == 64
