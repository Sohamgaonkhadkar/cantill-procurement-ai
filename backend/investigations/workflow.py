"""Checkpointed coordination, evidence fencing, and guarded buyer handoff."""
from concurrent.futures import ThreadPoolExecutor, wait
from copy import deepcopy
from time import monotonic, time
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .. import db
from ..ai.safety import authorize_actor
from ..domain import digest
from ..security import require
from ..service import audit, execute_run
from . import context, evidence, fixtures as fx, planning

MAX_ATTEMPTS = 10
STEP_TIMEOUT = 12
LEASE_SECONDS = 20
STALE_MESSAGE = "Evidence changed. Refresh the investigation and review the new brief before approving."


def require_workspace(session, actor):
    require(actor, "buyer", "admin")
    authorize_actor(session, actor)
    if not fx.enabled(session):
        raise HTTPException(404, "Portfolio investigations require the local fictional workspace")


def get_case(session, actor, case_id, *, lock=False):
    query = select(db.Investigation).where(db.Investigation.id == case_id, db.Investigation.actor == str(actor))
    case = session.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if not case:
        raise HTTPException(404, "Investigation not found")
    return case


def create(session, actor, scenario, provider, acknowledged, *, question=None):
    require_workspace(session, actor)
    if provider == "openai" and not acknowledged:
        raise HTTPException(422, "Confirm approval of the built-in fictional prompt")
    case = db.Investigation(id=uuid4().hex, actor=str(actor), revision=0, updated_at=db.now(), payload={
        "fixture": fx.VERSION, "workspace": fx.WORKSPACE, "scenario": scenario.id,
        "question": fx.question_for_pumps(question) if question is not None else fx.QUESTION, "request_revision": 1, "item": scenario.item,
        "status": "ready_to_gather" if scenario.item else "awaiting_clarification", "attempts": 0,
        "outstanding": [] if scenario.item else [fx.CLARIFICATION],
        "trace": [], "outputs": {}, "brief": None, "provider": provider, "acknowledged": acknowledged,
    })
    session.add(case)
    audit(session, actor, "investigation.started", {"id": case.id, "scenario": scenario.id})
    return case


def create_for_requirement(session, actor, run_id, requirement_id, proposed_order_date):
    record = context.requirement(session, actor, run_id, requirement_id, lock=True)
    source = context.from_record(record, proposed_order_date)
    specification_options = context.specifications(session, source["item_code"])
    source["specification_options_hash"] = digest(specification_options)
    prior = session.scalar(select(db.Investigation).where(
        db.Investigation.actor == str(actor),
        db.Investigation.payload["source"]["run_id"].as_string() == run_id,
        db.Investigation.payload["source"]["requirement_id"].as_string() == requirement_id,
        db.Investigation.payload["source"]["proposed_order_date"].as_string() == source["proposed_order_date"],
        db.Investigation.payload["source"]["lines_hash"].as_string() == source["lines_hash"],
        db.Investigation.payload["source"]["specification_options_hash"].as_string() == source["specification_options_hash"],
    ).order_by(db.Investigation.updated_at.desc()).limit(1))
    if prior:
        return prior
    source["specifications"] = {}
    clarification = next(iter(specification_options), None)
    case = db.Investigation(id=uuid4().hex, actor=str(actor), revision=0, updated_at=db.now(), payload={
        "fixture": fx.VERSION, "workspace": fx.WORKSPACE, "scenario": "requirement", "source": source,
        "specification_options": specification_options,
        "question": "Verify the saved requirement and compare eligible sourcing options.",
        "request_revision": 1, "item": source["item_code"], "attempts": 0,
        "status": "awaiting_clarification" if clarification else "ready_to_gather",
        "outstanding": [f"Confirm {clarification} before comparing supplier offers."] if clarification else [],
        "trace": [], "outputs": {}, "brief": None, "provider": "deterministic",
        "acknowledged": False,
    })
    session.add(case)
    audit(session, actor, "investigation.started", {"id": case.id, "run_id": run_id, "requirement_id": requirement_id})
    return case


def case_label(payload):
    source = payload.get("source")
    return f"{source['item_code']} · {source['requirement_id']}" if source else fx.SCENARIOS[payload["scenario"]].label


def lock_review_inputs(session, actor, case):
    evidence.bound_transaction(session)
    db.transaction_lock(session, db.CATALOG_LOCK)
    db.transaction_lock(session, db.POLICY_CALENDAR_LOCK)
    if source := case.payload.get("source"):
        context.requirement(session, actor, source["run_id"], source["requirement_id"], lock=True)


def public_case(session, actor, case):
    payload = case.payload
    brief = payload["brief"]
    blocked = bool(brief and any(evidence.read_evidence(session, actor, source) is None
                                 for source in brief["evidence"].values()))
    source = payload.get("source")
    if source:
        target = context.requirement(session, actor, source["run_id"], source["requirement_id"]).payload
        source = {**source, "approval_status": target["approval_status"]}
    else:
        scenario = fx.SCENARIOS[payload["scenario"]]
    return {
        "clarification": clarification_for(payload),
        "id": case.id, "actor": case.actor, "updated_at": case.updated_at, "revision": case.revision,
        "fixture": payload["fixture"], "scenario": payload["scenario"], "label": case_label(payload), "question": payload["question"],
        "request_revision": payload["request_revision"], "item": payload["item"],
        "request_date": source["request_date"] if source else scenario.as_of,
        "need_by_date": source["need_by_date"] if source else fx.NEED,
        "quantity": source["quantity"] if source else 500, "source": source,
        "status": "stale" if blocked else payload["status"], "attempts": payload["attempts"],
        "outstanding": [STALE_MESSAGE] if blocked else payload["outstanding"],
        "retry_available": payload["status"] == "failed" or (
            payload["status"] == "running" and time() >= payload["lease"]["until"]
        ),
        "trace": payload["trace"], "review": None if blocked else payload.get("review"),
        "brief": None if blocked or not brief else {
            **brief, "evidence": {key: {k: v for k, v in value.items() if k not in {"value", "document_id"}}
                                  for key, value in brief["evidence"].items()},
        },
    }


def save(case, payload):
    case.payload = payload
    case.revision += 1
    case.updated_at = db.now()


def check_revision(case, expected):
    if case.revision != expected:
        raise HTTPException(409, "Investigation revision changed. Reload the case.")


def clarification_for(payload):
    if payload["status"] != "awaiting_clarification" or not payload.get("source"):
        return None
    specifications = payload["source"]["specifications"]
    return next(({"field": field, "options": values}
                 for field, values in payload["specification_options"].items()
                 if field not in specifications), None)


def transition(session, actor, case, command, item=None, specification=None):
    payload = deepcopy(case.payload)
    status = payload["status"]
    field = clarification_for(payload)
    if command == "clarify" and field and specification in field["options"]:
        payload["source"]["specifications"][field["field"]] = specification
        field = clarification_for(payload)
        payload.update(
            request_revision=payload["request_revision"] + 1,
            status="awaiting_clarification" if field else "ready_to_gather",
            outstanding=[f"Confirm {field['field']} before comparing supplier offers."] if field else [],
        )
    elif command == "clarify" and status == "awaiting_clarification" and not field and item in fx.ITEMS:
        payload.update(item=item, request_revision=payload["request_revision"] + 1, status="ready_to_gather", outstanding=[])
    elif command == "pause" and status in {"ready_to_gather", "ready_to_verify"}:
        payload.update(status="paused", checkpoint=status)
    elif command == "resume" and status == "paused":
        payload["status"] = payload.pop("checkpoint")
    elif command == "refresh" and status in {"stale", "completed", "needs_evidence"}:
        payload.update(status="ready_to_gather", outputs={}, brief=None, review=None, outstanding=[])
    elif command in {"prepare_review", "recheck"} and status == "completed":
        payload = review(session, actor, case, payload, prepare=command == "prepare_review")
    else:
        raise HTTPException(409, f"Action is unavailable while the investigation is {status.replace('_', ' ')}")
    save(case, payload)
    audit(session, actor, "investigation." + command, {"id": case.id, "state": payload["status"]})


def run_inputs(case_id, payload, actor):
    if source := payload.get("source"):
        return context.RequirementContext(source), {"item_code": source["item_code"]}
    scenario = fx.SCENARIOS[payload["scenario"]]
    return scenario, fx.row_for(case_id, scenario, payload["item"], actor)


def step_trace(name, started, **fields):
    return {"step": name, "latency_ms": round((monotonic() - started) * 1000), **fields}


def before_deadline(operation, deadline):
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(operation).result(timeout=max(0, deadline - monotonic()))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def gather(factory, actor, payload, scenario, row, deadline, *, parallel=True):
    def plan_reads():
        return planning.choose(
            factory, actor, deadline=deadline, external=payload["provider"] == "openai",
            acknowledged=payload["acknowledged"], simulate_failure=scenario.id == "provider-down",
        )

    plan, provider = before_deadline(plan_reads, deadline)
    payload["trace"].append({"step": "read_plan", **provider})
    tools = [plan.first_tool, next(name for name in planning.TOOL_NAMES if name != plan.first_tool)]

    def call(name):
        started = monotonic()
        with factory.begin() as session:
            evidence.bound_transaction(session)
            output = evidence.execute_tool(session, actor, scenario, row, name)
        return output, step_trace(name, started, status="completed", source_hash=digest(output), tool_calls=1)

    pool = ThreadPoolExecutor(max_workers=2 if parallel else 1)
    jobs = {name: pool.submit(call, name) for name in tools}
    try:
        _, pending = wait(jobs.values(), timeout=max(0, deadline - monotonic()))
        if pending:
            raise TimeoutError
        completed = {name: job.result() for name, job in jobs.items()}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    payload["trace"].extend(trace for _, trace in completed.values())
    payload.update(status="ready_to_verify", outputs={name: result for name, (result, _) in completed.items()},
                   lead_with=plan.lead_with, outstanding=[])


def verify(factory, actor, payload, scenario, row, deadline):
    started = monotonic()

    def read():
        with factory.begin() as session:
            evidence.bound_transaction(session)
            _, _, authoritative = evidence.collect(session, actor, scenario, row)
            return authoritative

    authoritative = before_deadline(read, deadline)
    fingerprint = digest(authoritative)
    if fingerprint != digest(payload["outputs"]):
        payload.update(status="stale", outstanding=[STALE_MESSAGE])
    else:
        brief = {"verified_at": db.now(), **evidence.build_brief(authoritative)}
        if payload["lead_with"] == "valuation" and not payload.get("source"):
            brief["findings"][:2] = reversed(brief["findings"][:2])
        payload.update(
            status="completed" if brief["action"] == "prepare_review" else "needs_evidence",
            brief=brief, outstanding=[issue["message"] for issue in brief["issues"]], fingerprint=fingerprint,
        )
    payload["trace"].append(step_trace("verify_against_backend", started, status=payload["status"],
                                      source_hash=fingerprint, tool_calls=2))


def checkpoint(factory, lock, actor, case_id, revision, command, *, parallel=True):
    start = monotonic()
    with lock, factory.begin() as session:
        require_workspace(session, actor)
        case = get_case(session, actor, case_id, lock=True)
        check_revision(case, revision)
        payload = deepcopy(case.payload)
        status = payload["status"]
        if command == "retry" and (status == "failed" or (status == "running" and time() >= payload["lease"]["until"])):
            target = payload["lease"]["target"]
        elif command == "advance" and status in {"ready_to_gather", "ready_to_verify"}:
            target = status
        else:
            raise HTTPException(409, "This action is unavailable at the current checkpoint")
        if payload["attempts"] >= MAX_ATTEMPTS:
            raise HTTPException(409, "Checkpoint budget exhausted. Start a new case.")
        lease = uuid4().hex
        payload.update(status="running", lease={"id": lease, "target": target, "until": time() + LEASE_SECONDS},
                       attempts=payload["attempts"] + 1)
        save(case, payload)
        reserved_revision = case.revision

    scenario, row = run_inputs(case_id, payload, actor)
    try:
        if target == "ready_to_gather":
            gather(factory, actor, payload, scenario, row, start + STEP_TIMEOUT, parallel=parallel)
        else:
            verify(factory, actor, payload, scenario, row, start + STEP_TIMEOUT)
        if monotonic() - start > STEP_TIMEOUT:
            raise TimeoutError
    except (SQLAlchemyError, ValueError, TimeoutError):
        payload.update(status="failed", outstanding=["This checkpoint could not finish. Retry from the saved case."])
        payload["trace"].append(step_trace(target, start, status="retryable_error"))

    with lock, factory.begin() as session:
        require_workspace(session, actor)
        case = get_case(session, actor, case_id, lock=True)
        if case.revision != reserved_revision or case.payload["lease"]["id"] != lease or time() > case.payload["lease"]["until"]:
            raise HTTPException(409, "Checkpoint lease changed. Reload the case before retrying.")
        if payload["status"] != "failed":
            payload.pop("lease")
        save(case, payload)
        audit(session, actor, "investigation.checkpoint", {"id": case.id, "status": payload["status"], "attempt": payload["attempts"]})
        return public_case(session, actor, case)


def review(session, actor, case, payload, *, prepare):
    scenario, row = run_inputs(case.id, payload, case.actor)
    evidence.bound_transaction(session)
    try:
        data, policy, current = evidence.collect(session, actor, scenario, row)
        matches = digest(current) == payload["fingerprint"]
    except ValueError:
        matches = False
    if not matches:
        return {**payload, "status": "stale", "outstanding": [STALE_MESSAGE], "review": None}
    if not prepare or payload.get("review"):
        return payload
    if isinstance(scenario, context.RequirementContext):
        source = scenario.source
        record = context.requirement(session, actor, source["run_id"], source["requirement_id"], lock=True)
        if record.payload["approval_status"] != "pending":
            raise HTTPException(409, "This purchase requirement has already been actioned")
        binding = session.get(db.RequirementInvestigationReview, record.id)
        if binding and binding.investigation_id != case.id:
            prior = session.get(db.Investigation, binding.investigation_id)
            if prior.actor != case.actor and prior.payload["status"] == "completed":
                raise HTTPException(409, "A buyer has already prepared an investigation review for this requirement")
        if not binding:
            binding = db.RequirementInvestigationReview(record_id=record.id)
            session.add(binding)
        binding.investigation_id = case.id
        binding.fingerprint = payload["fingerprint"]
        binding.request_revision = payload["request_revision"]
        return {**payload, "review": {"run_id": source["run_id"], "requirement_id": source["requirement_id"]}}
    run = execute_run(session, [row], None, actor, data=data, policy_list=[policy])
    requirement_id = run["requirements"][0]["id"]
    binding = session.get(db.InvestigationReview, run["id"])
    if binding:
        binding.fingerprint = payload["fingerprint"]
        binding.request_revision = payload["request_revision"]
    else:
        session.add(db.InvestigationReview(run_id=run["id"], investigation_id=case.id,
                                          requirement_id=requirement_id, request_revision=payload["request_revision"],
                                          fingerprint=payload["fingerprint"]))
    return {**payload, "review": {"run_id": run["id"], "requirement_id": requirement_id}}


def check_approval(session, actor, run_id, requirement_id, *, override=False, target=None):
    binding = session.get(db.RequirementInvestigationReview, run_id + ":" + requirement_id)
    if not binding:
        binding = session.get(db.InvestigationReview, run_id)
    if not binding:
        if target and any(line["pr_no"].startswith("PORT-PR-") and
                          session.get(db.Investigation, line["pr_no"].removeprefix("PORT-PR-"))
                          for line in target["lines"]):
            raise HTTPException(409, "Open the investigation and prepare its guarded review")
        return
    if (not fx.enabled(session) or override
            or isinstance(binding, db.InvestigationReview) and binding.requirement_id != requirement_id):
        raise HTTPException(409, "Return to the investigation and use its verified buyer review")
    case = session.scalar(select(db.Investigation).where(
        db.Investigation.id == binding.investigation_id).with_for_update())
    evidence.bound_transaction(session)
    payload = case.payload
    if (payload["status"] != "completed" or payload["request_revision"] != binding.request_revision
            or payload.get("review") != {"run_id": run_id, "requirement_id": requirement_id}):
        raise HTTPException(409, STALE_MESSAGE)
    scenario, row = run_inputs(case.id, payload, case.actor)
    try:
        _, _, current = evidence.collect(session, actor, scenario, row)
    except ValueError:
        raise HTTPException(409, STALE_MESSAGE) from None
    if digest(current) != binding.fingerprint:
        raise HTTPException(409, STALE_MESSAGE)
