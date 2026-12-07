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


def test_provider_is_opt_in_and_prompt_is_static(port, monkeypatch):
    from types import SimpleNamespace
    import json
    import openai

    client, factory = port
    monkeypatch.setenv("CORVO_PORTFOLIO_OPENAI", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-fixture-only")
    class MockOpenAI:
        chat = SimpleNamespace(completions=SimpleNamespace())
        messages = []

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
                                       "first_tool": "sourcing_comparison", "lead_with": "valuation",
                                   })))])

    monkeypatch.setattr(openai, "OpenAI", MockOpenAI)
    res = client.post("/api/investigations", json={"scenario": "unauthorized", "provider": "openai"})
    assert res.status_code == 422
    finish(client, "unauthorized")
    assert not MockOpenAI.messages
    custom = "Please investigate sourcing 500 pumps by 30 September 2027. User-supplied narrative."
    res = client.post("/api/investigations", json={"scenario": "unauthorized", "provider": "openai",
                                                 "fictional_prompt_approved": True, "question": custom})
    case = action(client, action(client, res.json(), "advance"), "advance")
    assert case["trace"][0]["input_tokens"] == 69
    assert case["brief"]["findings"][0]["text"].startswith("The engine valued")
    encoded = json.dumps(MockOpenAI.messages)
    assert case["question"] == custom and "User-supplied narrative" not in encoded
    assert case["id"] not in encoded and "PRIVATE-DO-NOT-DISCLOSE" not in encoded and "buyer" not in encoded
    with factory() as session:
        assert session.scalar(select(db.AIUsage)).status == "completed"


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
