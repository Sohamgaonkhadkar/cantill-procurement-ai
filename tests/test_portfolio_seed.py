import json
from zipfile import ZipFile

from sqlalchemy import func, select

from backend import db
from portfolio.seed.__main__ import seed_database
from portfolio.seed.documents import build_kit
from portfolio.seed.generate import generate
from test_investigations import headers, port


def test_expanded_seed_uploads_and_policy_impact(port, tmp_path, monkeypatch):
    client, factory = port
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/corvo_portfolio.db")
    generated = generate("small", 202812)
    first = seed_database("small", 202812, generated)
    repeated = seed_database("small", 202812, generated)
    assert first["tables"] == repeated["tables"]
    assert first["catalog_guides"] == repeated["catalog_guides"] == 20
    with factory() as session:
        shelf = session.scalars(select(db.KnowledgeDocument).where(
            db.KnowledgeDocument.source_key.startswith("banyan:guide:"))).all()
        assert all(doc.status == "approved" and doc.payload["fictional"] and
                   not doc.payload["external_approved"] for doc in shelf)
    assert first["seed_state"]["seeded_cases"] == 8
    assert first["policy_inventory"]["BFS-07"] == "approved"
    assert first["policy_inventory"]["BFS-08"] == "draft"
    assert first["policy_impact"]["affected_lines"] > 0
    buyer = headers(client, "buyer")
    admin = headers(client, "admin")
    first_page = client.get("/api/investigations?limit=5", headers=buyer).json()
    second_page = client.get("/api/investigations?limit=5&offset=5", headers=buyer).json()
    assert first_page["next_offset"] == 5 and second_page["next_offset"] is None
    assert len(first_page["cases"]) == 5 and len(second_page["cases"]) == 3
    assert {case["id"] for case in first_page["cases"]}.isdisjoint(case["id"] for case in second_page["cases"])
    assert client.get("/api/investigations?limit=5", headers=admin).json()["cases"] == []
    run_id = first["seed_state"]["run_ids"][0]
    simulation = client.post("/api/policies/BFS-01/simulate", headers=buyer,
                             json={"run_id": run_id, "policy_mode": "pinned"})
    assert simulation.status_code == 200, simulation.text
    impact = simulation.json()["impact"]
    assert impact["route_transitions"] and impact["affected_plants"] and impact["valuation_after"]
    assert simulation.json()["comparison"]["affected_lines"] == sum(impact["affected_categories"].values())
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(db.Commitment)) == first["tables"]["approved_pr_lines"]

    package = tmp_path / "demo.zip"
    info = build_kit(package, generated, "small", 202812)
    assert info["upload_files"] >= 40
    with ZipFile(package) as kit:
        assert "Five-minute walkthrough" in kit.read("DEMO_GUIDE.md").decode()
        uploaded = client.post("/api/intake/extract", headers=buyer,
                               files={"file": ("request.pdf", kit.read("purchase_requests/06-pdf-order.pdf"))})
        assert uploaded.status_code == 200, uploaded.text
        assert len(uploaded.json()["rows"]) == 3 and uploaded.json()["issues"] == []
        for name, field in (("contracts/01-expired.pdf", False), ("contracts/08-incomplete.pdf", True)):
            contract = client.post("/api/contracts/upload", headers=buyer,
                                   files={"file": ("contract.pdf", kit.read(name))})
            assert contract.status_code == 200, contract.text
            assert contract.json()["manual_entry_required"] is field
        quote = client.post("/api/investigations/quotation-drafts", headers=admin,
                            files={"file": ("quote.json", kit.read("supplier_quotations/01-valid.json"))})
        assert quote.status_code == 201, quote.text
        assert quote.json()["candidate"]["quote_id"].startswith("DEMO-Q-BFS-")
        data = {"version": "KIT-TEST", "effective_date": "2028-04-01", "base_version": "5.0"}
        policy = client.post("/api/policies/upload-amendment", headers=admin, data=data,
                             files={"file": ("amendment.json", kit.read("policy_amendments/09-structured-grouping.json"))})
        assert policy.status_code == 200, policy.text
        assert policy.json()["status"] == "draft" and policy.json()["parameters"]["group_days"] == 11
        for name in ("01-proposal.txt", "02-proposal.docx", "10-scoped-approval.pdf", "11-conflicting-thresholds.txt"):
            policy = client.post("/api/policies/upload-amendment", headers=admin,
                                 data={**data, "version": f"KIT-{name[:2]}"},
                                 files={"file": (name, kit.read(f"policy_amendments/{name}"))})
            assert policy.status_code == 200, policy.text
            result = policy.json()
            assert result["governance"]["source_filename"] == name
            assert "FICTIONAL DEMONSTRATION ONLY" in result["governance"]["source_text"]
            assert result["interpretation"]["complete"] == (name[:2] != "11")
            assert bool(result["interpretation"]["conflicts"]) == (name[:2] == "11")
        manifest = json.loads(kit.read("MANIFEST.json"))
        assert len(manifest["upload_files"]) == info["upload_files"]
