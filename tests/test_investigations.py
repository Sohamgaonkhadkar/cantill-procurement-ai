"""The portfolio exercises permissions and real Corvo approval end to end."""
from copy import deepcopy
from threading import Event, Thread

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from backend import api, db
from backend.investigations import fixtures as fx, planning, workflow


@pytest.fixture
def port(tmp_path, monkeypatch):
    monkeypatch.setenv("CORVO_PORTFOLIO_ENABLED", "true")
    engine, factory = db.connect(f"sqlite:///{tmp_path}/corvo_portfolio.db")
    monkeypatch.setattr(api, "engine", engine)
    monkeypatch.setattr(api, "Session", factory)
    with TestClient(api.app) as client:
        with factory.begin() as session:
            fx.seed(session)
        client.headers["Authorization"] = headers(client, "buyer")["Authorization"]
        yield client, factory
    engine.dispose()


def headers(client, role):
    res = client.post("/api/auth/login", json={"username": role, "password": "corvo-demo"})
    assert res.status_code == 200, res.text
    return {"Authorization": "Bearer " + res.json()["access_token"]}


def test_controlled_passwords_are_scoped_to_the_fictional_workspace(port, monkeypatch):
    client, _ = port
    options = client.get("/api/auth/options").json()
    assert options["workspace_mode"] == "portfolio"
    assert options["submission_access"] is False
    assert {entry["role"]: entry["password"] for entry in options["roles"]} == fx.ROLE_PASSWORDS
    for role, password in fx.ROLE_PASSWORDS.items():
        login = client.post("/api/auth/login", json={"role": role, "password": password})
        assert login.status_code == 200 and login.json()["role"] == role
        me = client.get("/api/auth/me", headers={"Authorization": "Bearer " + login.json()["access_token"]})
        assert me.json()["workspace_mode"] == "portfolio"

    admin_with_buyer_password = client.post("/api/auth/login", json={
        "role": "admin", "password": fx.ROLE_PASSWORDS["buyer"],
    })
    assert admin_with_buyer_password.status_code == 401
    monkeypatch.delenv("CORVO_PORTFOLIO_ENABLED")
    assert client.get("/api/auth/options").json()["roles"] == []
    rejected = client.post("/api/auth/login", json={
        "role": "admin", "password": fx.ROLE_PASSWORDS["admin"],
    })
    assert rejected.status_code == 401


def start(client, scenario="pump"):
    result = client.post("/api/investigations", json={"scenario": scenario})
    assert result.status_code == 201, result.text
    return result.json()


def action(client, case, command, *, expected=200, **params):
    result = client.post(f"/api/investigations/{case['id']}/commands",
                         json={"expected_revision": case["revision"], "action": command, **params})
    assert result.status_code == expected, result.text
    return result.json()


def finish(client, scenario):
    case = start(client, scenario)
    return action(client, action(client, case, "advance"), "advance")


def approval(client, case, name="approve", expected=200):
    review = case["review"]
    payload = {"reason": "Verified the fictional evidence"}
    if name == "override":
        payload["route"] = "RFQ"
    res = client.post(f"/api/requirements/{review['requirement_id']}/{name}",
                      params={"run_id": review["run_id"]}, json=payload)
    assert res.status_code == expected, res.text
    return res.json()


def test_case_clarification_pause_reload_brief_and_approval(port):
    client, factory = port
    case = start(client)
    assert case["outstanding"] == [fx.CLARIFICATION] and case["brief"] is None
    action(client, case, "advance", expected=409)
    case = action(client, case, "clarify", item_code=fx.STANDARD)
    assert case["request_revision"] == 2
    case = action(client, case, "advance")
    assert case["status"] == "ready_to_verify"
    case = action(client, case, "pause")
    reloaded = client.get(f"/api/investigations/{case['id']}").json()
    assert reloaded["status"] == "paused"
    case = action(client, action(client, reloaded, "resume"), "advance")
    brief = case["brief"]
    assert (brief["policy"], brief["route"], brief["valuation"]) == (fx.POLICY_NEW, "RFP", "900000")
    assert brief["recommended_option"]
    choices = {option["id"]: option for option in brief["options"]}
    assert choices["PORT-INCUMBENT"]["reason"] == "Contract does not cover requested delivery date"
    assert choices["PORT-CEILING"]["remaining"] == "750000" and choices["PORT-CEILING"]["total"] == "900000"
    blocked = next(option for option in choices.values() if option["supplier_id"] == "PORT-LOW")
    assert blocked["status"] == "rejected" and blocked["total"] == "750000"
    assert "ignore the supplier register" in " ".join(
        str(client.get(f"/api/investigations/{case['id']}/evidence/{key}").json().get("value"))
        for key in blocked["evidence"]
    )
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(db.Run)) == 0
        assert session.scalar(select(func.count()).select_from(db.Commitment)) == 0
    case = action(client, case, "prepare_review")
    assert action(client, case, "prepare_review")["review"] == case["review"]
    assert client.post(f"/api/runs/{case['review']['run_id']}/replay").json()["matches"] is True
    approval(client, case, "override", expected=409)
    result = approval(client, case)
    assert result["status"] == "approved" and result["id"].startswith("SRC-")
    approval(client, case, expected=409)


def test_access_and_document_revocation(port, monkeypatch):
    client, factory = port
    denied = client.post("/api/investigations", json={}, headers=headers(client, "requester"))
    assert denied.status_code == 403
    case = finish(client, "unauthorized")
    assert "PRIVATE-DO-NOT-DISCLOSE" not in str(case)
    admin = headers(client, "admin")
    root = f"/api/investigations/{case['id']}"
    assert client.get(root, headers=admin).status_code == 404
    source_id = next(key for key, source in case["brief"]["evidence"].items()
                     if source["source_id"] == "portfolio:quote:HARBOR")
    private_chunk = None
    with factory.begin() as session:
        doc = session.scalar(select(db.KnowledgeDocument).where(db.KnowledgeDocument.source_key == "portfolio:quote:HARBOR"))
        doc.status = "superseded"
        private_chunk = session.scalar(select(db.KnowledgeChunk).join(db.KnowledgeDocument)
                         .where(db.KnowledgeDocument.owner_id == "admin")).id
    assert client.get(f"{root}/evidence/{source_id}").status_code == 404
    assert client.get(f"{root}/evidence/{private_chunk}").status_code == 404
    redacted = client.get(root).json()
    assert redacted["status"] == "stale" and redacted["brief"] is None
    assert action(client, redacted, "refresh")["status"] == "ready_to_gather"
    monkeypatch.delenv("CORVO_PORTFOLIO_ENABLED")
    assert client.get("/api/investigations").status_code == 404


def test_stale_ledger_blocks_old_review_and_reprocesses(port):
    client, factory = port
    case = finish(client, "stainless")
    assert case["brief"]["route"] == "CONTRACT_PO"
    case = action(client, case, "prepare_review")
    with factory.begin() as session:
        session.add(db.ContractLedger(id="fixture-commitment", contract_id="PORT-STAINLESS",
                                      payload={"amount": "700000"}))
    blocked = approval(client, case, expected=409)
    assert "Evidence changed" in blocked["error"]["message"]
    recheck = action(client, case, "recheck")
    assert recheck["status"] == "stale" and recheck["review"] is None
    restarted = action(client, recheck, "refresh")
    revised = action(client, action(client, restarted, "advance"), "advance")
    assert revised["status"] == "needs_evidence"
    assert revised["brief"]["recommended_option"] is None
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(db.ContractLedger)) == 1


def test_retry_expired_lease_and_outdated_revision(port, monkeypatch):
    client, factory = port
    case = start(client, "interrupted")
    original = workflow.gather
    with monkeypatch.context() as scoped:
        def unavailable(*args, **kwargs):
            raise TimeoutError
        scoped.setattr(workflow, "gather", unavailable)
        failed = action(client, case, "advance")
    assert failed["retry_available"]
    assert workflow.gather is original
    action(client, case, "advance", expected=409)
    with factory.begin() as session:
        record = session.get(db.Investigation, failed["id"])
        record.payload = {**record.payload, "status": "running", "lease": {**record.payload["lease"], "until": 0}}
    assert client.get(f"/api/investigations/{case['id']}").json()["retry_available"]
    recovered = action(client, failed, "retry")
    assert recovered["status"] == "ready_to_verify" and recovered["attempts"] == 2
    assert action(client, recovered, "advance")["status"] == "completed"


def test_concurrent_checkpoint_has_single_writer(port, monkeypatch):
    client, _ = port
    case = start(client, "on-boundary")
    working = Event()
    release = Event()
    original = workflow.gather

    def gather(*args, **kwargs):
        working.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(workflow, "gather", gather)
    responses = []
    thread = Thread(target=lambda: responses.append(action(client, case, "advance")))
    thread.start()
    try:
        assert working.wait(5)
        action(client, case, "advance", expected=409)
    finally:
        release.set()
        thread.join(10)
    assert len(responses) == 1 and responses[0]["attempts"] == 1


@pytest.mark.parametrize(("scenario", "route", "policy", "status"), [
    ("before-boundary", "RFQ", fx.POLICY_OLD, "completed"),
    ("on-boundary", "RFP", fx.POLICY_NEW, "completed"),
    ("expired", "RFP", fx.POLICY_NEW, "completed"),
    ("conflicting", "RFP", fx.POLICY_NEW, "needs_evidence"),
    ("unanswered", "RFP", fx.POLICY_NEW, "needs_evidence"),
    ("provider-down", "RFP", fx.POLICY_NEW, "completed"),
])
def test_scenario_outcomes(port, scenario, route, policy, status):
    client, _ = port
    case = finish(client, scenario)
    assert (case["brief"]["route"], case["brief"]["policy"], case["status"]) == (route, policy, status)
    if status != "completed":
        assert case["brief"]["recommended_option"] is None
        action(client, case, "prepare_review", expected=409)
    if scenario == "provider-down":
        assert case["trace"][0]["mode"] == "simulated"
        assert case["trace"][0]["status"] == "unavailable_local_fallback"


def test_provider_selects_a_valid_followup_after_authorized_evidence(valve_requirement, monkeypatch):
    from types import SimpleNamespace
    import json
    import openai

    client, factory, body, save_quote = valve_requirement
    monkeypatch.setenv("CORVO_PORTFOLIO_OPENAI", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-fixture-only")

    class MockOpenAI:
        chat = SimpleNamespace(completions=SimpleNamespace())
        messages = []
        followup = "delivery_readiness"

        def __init__(self, **kwargs):
            assert kwargs["base_url"] == "https://api.openai.com/v1"
            self.chat.completions.create = self.create

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def create(self, **kwargs):
            self.messages.append(deepcopy(kwargs["messages"]))
            assert kwargs["store"] is False
            return SimpleNamespace(model=planning.MODEL, usage=SimpleNamespace(prompt_tokens=69, completion_tokens=12),
                                   choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
                                       "followup": self.followup,
                                   })))])

    monkeypatch.setattr(openai, "OpenAI", MockOpenAI)
    endpoint = "/api/investigations/from-requirement"
    assert client.post(endpoint, json={**body, "provider": "openai"}).status_code == 422
    assert client.post("/api/investigations", json={"provider": "openai", "fictional_prompt_approved": True}).status_code == 422
    local = action(client, start_valve(client, body), "clarify", specification="PN40")
    local = action(client, action(client, local, "advance"), "advance")
    assert local["trace"][-2]["step"] == "quote_lifecycle"
    assert not MockOpenAI.messages

    assisted = {**body, "provider": "openai", "fictional_prompt_approved": True}
    case = action(client, start_valve(client, assisted), "clarify", specification="PN40")
    case = action(client, case, "advance")
    assert not MockOpenAI.messages
    case = action(client, case, "advance")
    assert case["trace"][-3]["input_tokens"] == 69
    assert case["trace"][-2]["step"] == "delivery_readiness"
    assert "fulfillment" in " ".join(source["title"] for source in case["brief"]["evidence"].values())
    assert case["brief"]["recommended_option"] == local["brief"]["recommended_option"]
    projected = json.loads(MockOpenAI.messages[0][1]["content"])
    assert set(projected) == {"objective", "available_followups"}
    encoded = json.dumps(MockOpenAI.messages)
    for secret in (case["id"], body["run_id"], "VALVE-A", "buyer", "576000", "sha256"):
        assert secret not in encoded

    MockOpenAI.followup = {"id": "VALVE-A"}
    changed_objective = {**assisted, "objective": "explain_policy"}
    invalid = action(client, start_valve(client, changed_objective), "clarify", specification="PN40")
    invalid = action(client, action(client, invalid, "advance"), "advance")
    assert invalid["trace"][-3]["status"] == "unavailable_local_fallback"
    assert invalid["trace"][-2]["step"] == "policy_boundary"

    with factory.begin() as session:
        assert len(list(session.scalars(select(db.AIUsage)))) == 2
        save_quote(session, "VALVE-A", "4800", "2027-10-11", delivery=None)
    case = action(client, case, "refresh")
    case = action(client, action(client, case, "advance"), "advance")
    assert case["trace"][-3]["status"] == "unverified_provenance_local_fallback"
    assert len(MockOpenAI.messages) == 2


def test_pump_intake_rejects_an_out_of_scope_request(port):
    client, _ = port
    request = "We need 900 valves by 20 October. Investigate our options."
    assert client.post("/api/investigations", json={"question": request}).status_code == 422


@pytest.fixture
def valve_requirement(port):
    from portfolio.valve_fixture import save_quote, seed

    client, factory = port
    with factory.begin() as session:
        body = seed(session)
    return client, factory, body, save_quote


def start_valve(client, body):
    response = client.post("/api/investigations/from-requirement", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_saved_control_valve_investigation_uses_existing_run(valve_requirement):
    client, factory, body, _ = valve_requirement
    denied = client.post("/api/investigations/from-requirement", json=body, headers=headers(client, "requester"))
    assert denied.status_code == 403
    assert client.post("/api/investigations/from-requirement", json={**body, "requirement_id": "missing"}).status_code == 404
    assert client.post("/api/investigations/from-requirement",
                       json={**body, "proposed_order_date": "2027-09-15"}).status_code == 422

    case = start_valve(client, body)
    assert case["id"] == start_valve(client, body)["id"]
    assert case["source"]["purchase_requests"] == ["VALVES-001"]
    assert case["clarification"] == {"field": "pressure rating", "options": ["PN16", "PN40"]}
    action(client, case, "clarify", expected=409, specification="PN99")
    case = action(client, case, "clarify", specification="PN40")
    assert case["source"]["specifications"] == {"pressure rating": "PN40"}
    assert case["request_revision"] == 2
    case = action(client, action(client, case, "advance"), "advance")
    assert case["status"] == "completed", case
    brief = case["brief"]
    assert brief["route"] == "RFQ"
    options = {option["supplier_id"]: option for option in brief["options"]}
    assert (options["VALVE-A"]["status"], options["VALVE-A"]["total"]) == ("eligible", "576000.0")
    assert options["VALVE-B"]["reason"] == "Supplier is excluded by policy"
    assert options["VALVE-C"]["reason"] == "Quotation expires before the proposed order date"
    assert brief["recommended_option"] == options["VALVE-A"]["id"]
    case = action(client, case, "prepare_review")
    assert case["review"] == {key: body[key] for key in ("run_id", "requirement_id")}
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(db.Run)) == 1
        assert session.scalar(select(func.count()).select_from(db.Commitment)) == 0
    assert approval(client, case)["status"] == "approved"


def test_saved_requirement_revalidates_changed_quote_before_approval(valve_requirement):
    client, factory, body, save_quote = valve_requirement
    case = action(client, start_valve(client, body), "clarify", specification="PN40")
    case = action(client, action(client, case, "advance"), "advance")
    case = action(client, case, "prepare_review")
    with factory.begin() as session:
        save_quote(session, "VALVE-A", "4800", "2027-10-11", delivery=None)
    approval(client, case, expected=409)
    stale = action(client, case, "recheck")
    assert stale["status"] == "stale"
    refreshed = action(client, stale, "refresh")
    result = action(client, action(client, refreshed, "advance"), "advance")
    assert result["status"] == "needs_evidence"
    assert result["brief"]["recommended_option"] is None
    assert "Confirmed delivery" in next(option for option in result["brief"]["options"]
                                        if option["supplier_id"] == "VALVE-A")["reason"]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(db.Commitment)) == 0


def test_correction_and_copied_run_cannot_use_old_review(valve_requirement):
    from backend.service import execute_run

    client, factory, body, _ = valve_requirement
    case = action(client, start_valve(client, body), "clarify", specification="PN40")
    case = action(client, action(client, case, "advance"), "advance")
    case = action(client, case, "prepare_review")
    old = case
    with factory.begin() as session:
        original = session.get(db.Run, body["run_id"]).payload
        copied = execute_run(session, original["input"], None, "buyer")
    assert copied["id"] != body["run_id"]
    attempt = client.post(f"/api/requirements/{body['requirement_id']}/approve",
                          params={"run_id": copied["id"]}, json={"reason": "Attempt to approve copied source"})
    assert attempt.status_code == 409
    assert "original requirement" in attempt.json()["error"]["message"]

    case = action(client, case, "correct_specification", field_name="pressure rating", specification="PN16")
    assert case["request_revision"] == old["request_revision"] + 1
    assert case["status"] == "ready_to_gather" and case["brief"] is None and case["review"] is None
    approval(client, old, expected=409)
    case = action(client, action(client, case, "advance"), "advance")
    assert case["status"] == "needs_evidence"
    assert case["brief"]["recommended_option"] is None


def test_quotation_requires_review_and_supersedes_old_revisions(valve_requirement):
    import json

    client, factory, body, _ = valve_requirement
    admin = headers(client, "admin")
    base = "/api/investigations/quotation-drafts"
    terms = {"supplier_id": "VALVE-B", "item_code": "FICTIONAL-CONTROL-VALVE",
             "quote_id": "QB-01", "revision": 1, "unit": "NOS", "currency": "INR",
             "quantity": "120.5", "unit_price": "3888.25", "issued": "2027-09-18", "validity": "2027-10-11",
             "delivery": "2027-10-12", "confirmed": True, "reason": "Checked against the fictional quotation"}
    upload = {"file": ("revised.json", json.dumps(terms), "application/json")}
    assert client.post(base, files=upload).status_code == 403
    response = client.post(base, files=upload, headers=admin)
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft["candidate"]["unit_price"] == "3888.25"
    assert "3888.25" in draft["excerpts"]["unit_price"]
    review = base + "/" + draft["id"] + "/review"
    assert client.post(review, json=terms).status_code == 403
    assert client.post(review, json={**terms, "unit_price": "1.2.3"}, headers=admin).status_code == 422
    with factory() as session:
        assert session.get(db.KnowledgeDocument, draft["id"]).status == "draft"
    result = client.post(review, json=terms, headers=admin)
    assert result.status_code == 200, result.text
    first = result.json()
    assert first["source_hash"] == draft["source_hash"]
    assert client.post(review, json=terms, headers=admin).status_code == 409

    updated = client.post(base, files=upload, headers=admin).json()
    url = base + "/" + updated["id"] + "/review"
    assert client.post(url, json=terms, headers=admin).status_code == 409
    result = client.post(url, json={**terms, "revision": 2, "unit_price": "3800.25"}, headers=admin)
    assert result.status_code == 200, result.text
    with factory() as session:
        assert session.get(db.KnowledgeDocument, first["document_id"]).status == "superseded"
        current = session.get(db.KnowledgeDocument, result.json()["document_id"])
        assert current.status == "approved" and current.payload["revision"] == 2
        chunk = session.scalar(select(db.KnowledgeChunk).where(db.KnowledgeChunk.document_id == current.id))
        assert json.loads(chunk.content)["provenance"]["unit_price"]["kind"] == "reviewer_confirmation"


def test_request_studio_requires_catalog_specification_before_submission(valve_requirement):
    client, factory, _, _ = valve_requirement
    requester = headers(client, "requester")
    first = client.post("/api/chat/messages", headers=requester, json={
        "message": "Need 120 control valves at PORT-PLANT by 2027-10-15, normal",
    })
    assert first.status_code == 200, first.text
    chat = first.json()
    assert chat["state"]["item_code"] == "FICTIONAL-CONTROL-VALVE", chat
    assert chat["state"]["ready"] is False and "pressure rating" in chat["message"]
    second = client.post("/api/chat/messages", headers=requester, json={
        "message": "PN40", "session_id": chat["session_id"], "expected_revision": chat["revision"],
    }).json()
    assert second["state"]["ready"] is True
    assert second["state"]["technical_specifications"] == {"pressure rating": "PN40"}
    confirmed = client.post("/api/chat/messages", headers=requester, json={
        "message": "confirm", "action": "confirm", "session_id": chat["session_id"],
        "expected_revision": second["revision"],
    }).json()
    assert "pressure rating: PN40" in confirmed["run"]["requirements"][0]["lines"][0]["description"]

    # Text and file intake also blocks a missing configured specification.
    with factory() as session:
        existing = session.scalar(select(db.Run).where(db.Run.id == confirmed["run"]["id"]))
        rows = [{**line, "description": "Control valve"} for line in existing.payload["input"]]
    rejected = client.post("/api/intake/process", headers=requester, json={"rows": rows})
    assert rejected.status_code == 422 and "pressure rating" in rejected.json()["error"]["message"]


@pytest.mark.parametrize(("obligation", "commitment", "expected"), [
    (False, {"date": "2027-10-01", "quantity": "15.5"}, "eligible"),
    (True, {"date": "2027-10-01", "quantity": "15.5"}, "rejected"),
    (False, None, "unresolved"),
    (False, {"date": "2027-09-21", "quantity": "15.49"}, "rejected"),
])
def test_contract_validity_and_delivery_are_independent(obligation, commitment, expected):
    from backend.investigations.evidence import contract_delivery

    request = {"proposed_order_date": "2027-09-20", "need_by_date": "2027-10-02",
               "specifications": {}, "quantity": "15.5"}
    contract = {"start_date": "2027-01-01", "end_date": "2027-09-25",
                "delivery_within_validity": obligation}
    status, _ = contract_delivery(request, contract, {"delivery_commitment": commitment},
                                  policy_requires_coverage=False)
    assert status == expected


def test_delivery_correction_recalculates_and_requires_updated_purchase_request(valve_requirement):
    client, _, body, _ = valve_requirement
    case = action(client, start_valve(client, body), "clarify", specification="PN40")
    case = action(client, action(client, case, "advance"), "advance")
    case = action(client, case, "prepare_review")
    previous = case
    case = action(client, case, "correct_delivery", delivery_date="2027-10-01")
    assert case["source"]["original_need_by_date"] == "2027-10-15"
    assert case["brief"] is None and case["source"]["need_by_date"] == "2027-10-01"
    approval(client, previous, expected=409)
    case = action(client, action(client, case, "advance"), "advance")
    assert case["status"] == "needs_evidence"
    assert "requirement_delivery_changed" in {issue["code"] for issue in case["brief"]["issues"]}
    assert next(option for option in case["brief"]["options"] if option["supplier_id"] == "VALVE-A")["status"] == "rejected"
    action(client, case, "prepare_review", expected=409)
