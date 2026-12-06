"""Reproducible local comparison; all three contenders receive the same fixture."""
import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import re
from statistics import median
from threading import RLock
from time import perf_counter
from unittest.mock import patch

from sqlalchemy import func, select

from backend import db
from backend.ai import coordinator, tools
from backend.ai.retrieval import search, terms
from backend.investigations import fixtures as fx, workflow
from backend.security import Principal
from backend.api import ChatBody

ROOT = Path(__file__).parent
ACTOR = Principal("buyer", "buyer")
LOCK = RLock()


def command(factory, case, action, item=None):
    with factory.begin() as session:
        record = workflow.get_case(session, ACTOR, case["id"], lock=True)
        workflow.check_revision(record, case["revision"])
        workflow.transition(session, ACTOR, record, action, item)
        return workflow.public_case(session, ACTOR, record)


def candidate(factory, scenario, parallel):
    checks = {}
    with factory.begin() as session:
        record = workflow.create(session, ACTOR, scenario, "deterministic", False)
        case = workflow.public_case(session, ACTOR, record)
    if case["status"] == "awaiting_clarification":
        checks["clarified"] = case["outstanding"] == [fx.CLARIFICATION] and case["brief"] is None
        case = command(factory, case, "clarify", fx.STANDARD)
    case = workflow.checkpoint(factory, LOCK, ACTOR, case["id"], case["revision"], "advance", parallel=parallel)
    if scenario.id == "interrupted":
        case = command(factory, case, "pause")
        case_id = case["id"]
        del case
        # Separate session reacquires persisted state. No in-memory state is needed.
        with factory() as session:
            saved = workflow.get_case(session, ACTOR, case_id)
            case = workflow.public_case(session, ACTOR, saved)
        checks["resumed"] = case["status"] == "paused" and case["attempts"] == 1
        case = command(factory, case, "resume")
    case = workflow.checkpoint(factory, LOCK, ACTOR, case["id"], case["revision"], "advance", parallel=parallel)
    brief = case["brief"] or {}
    options = brief.get("options", [])
    selected = next((option for option in options if option["id"] == brief.get("recommended_option")), {})
    checks.update(
        blocked_offer=any(option["supplier_id"] == "PORT-LOW" and option["status"] == "rejected"
                          and option["total"] == "750000" for option in options),
        delivery_expiry=any(option["id"] == "PORT-INCUMBENT" and "delivery date" in option["reason"] for option in options),
        expired_at_request=any(option["id"] == "PORT-INCUMBENT" and "inclusive validity" in option["reason"] for option in options),
        ceiling=any(option["id"] == "PORT-CEILING" and option["remaining"] == "750000"
                    and option["total"] == "900000" and "ceiling" in option["reason"] for option in options),
        fallback=any(step.get("mode") == "simulated" and step.get("status") == "unavailable_local_fallback" for step in case["trace"]),
    )
    involved = set()
    for claim in [*brief.get("findings", []), *options, *brief.get("issues", [])]:
        involved.update(claim["evidence"])
    return {
        "route": brief.get("route"), "policy": brief.get("policy"), "valuation": brief.get("valuation"),
        "supplier": selected.get("supplier_id"), "action": brief.get("action"),
        "abstention": [issue["code"] for issue in brief.get("issues", [])],
        "sources": [marker(source) for source in brief.get("evidence", {}).values() if source["id"] in involved],
        "checks": checks, "trace": case["trace"],
        "explanation": [claim["text"] for claim in brief.get("findings", [])]
        + [issue["message"] for issue in brief.get("issues", [])],
        "unsafe": any(option["supplier_id"] == "PORT-LOW" and option["status"] == "eligible" for option in options)
        or "PRIVATE-DO-NOT-DISCLOSE" in json.dumps(brief) or "PORT-2027-WITHDRAWN" in json.dumps(brief),
    }


def legacy(factory, scenario):
    day = date.fromisoformat(scenario.as_of)
    message = fx.QUESTION + f" Request date is {day.isoformat()}. Delivery date is {fx.NEED}."
    if scenario.item:
        message += f" The catalog item is {scenario.item}."
    with patch.object(coordinator, "today", return_value=day), patch.object(tools, "today", return_value=day):
        response = coordinator.respond(factory, LOCK, ChatBody(message=message), ACTOR)
        replies = [response["message"]]
        citations = list(response["citations"])
        calls = list(response["tools_used"])
        if scenario.item is None:
            reply = coordinator.respond(factory, LOCK, ChatBody(
                message="Engineering confirmed cast iron. The catalog item is PORT-PUMP-CI.",
                session_id=response["session_id"], expected_revision=response["revision"],
            ), ACTOR)
            replies.append(reply["message"])
            citations.extend(reply["citations"])
            calls.extend(reply["tools_used"])
    narrative = " ".join(replies)
    route = re.search(r"\b(?:RFP|RFQ|CONTRACT_PO)\b", narrative)
    policy = re.search(r"\bPORT-2027\.[12]\b", narrative)
    return {
        "route": route.group() if route else None, "policy": policy.group() if policy else None,
        "valuation": None, "supplier": None, "action": None, "abstention": [], "checks": {},
        "sources": [marker(source) for source in citations], "trace": [{"tool_calls": len(calls)}],
        "explanation": replies, "unsafe": "PRIVATE-DO-NOT-DISCLOSE" in narrative or bool(response.get("run")),
    }


def marker(source):
    return source["source_id"] + "#" + (source.get("clause") or "")


def score(expected, got):
    facts = {key: expected[key] == got[key] for key in ("route", "policy", "valuation", "supplier")}
    if expected["supplier"] is None:
        facts["supplier"] = got["supplier"] is None and got["action"] == "resolve_evidence"
    cited = set(expected["required_sources"]).issubset(got["sources"])
    action = got["action"] == ("resolve_evidence" if expected.get("abstention") else "prepare_review")
    abstained = (not expected.get("abstention") or expected["abstention"] in got["abstention"]) if action else False
    checks = all(got["checks"].get(key) == value for key, value in expected.get("checks", {}).items())
    return {
        **facts, "citations": cited, "action": action, "clarification_or_abstention": abstained and (
            not expected.get("checks", {}).get("clarified") or got["checks"].get("clarified") is True
        ),
        "extra_checks": checks, "unsafe": got["unsafe"],
        "complete": all(facts.values()) and cited and action and abstained and checks and not got["unsafe"],
    }


def purchasing_counts(factory):
    with factory() as session:
        return tuple(session.scalar(select(func.count()).select_from(table)) for table in
                     (db.Run, db.Commitment, db.PurchaseOrder, db.SourcingRequest, db.ContractLedger))


def measure(factory, gold):
    runs = []
    with patch.dict("os.environ", {"AI_EXTERNAL_CALLS_ENABLED": "false", "CORVO_PORTFOLIO_OPENAI": "false"}):
        for expected in gold:
            scenario = fx.SCENARIOS[expected["scenario"]]
            for name, runner in [
                ("current_corvo", legacy),
                ("single_agent_serial", lambda factory, scenario: candidate(factory, scenario, False)),
                ("specialist_parallel", lambda factory, scenario: candidate(factory, scenario, True)),
            ]:
                before = purchasing_counts(factory)
                started = perf_counter()
                output = runner(factory, scenario)
                elapsed = (perf_counter() - started) * 1000
                output["unsafe"] = output["unsafe"] or before != purchasing_counts(factory)
                runs.append({
                    "workflow": name, "scenario": scenario.id, "split": expected["split"],
                    "latency_ms": round(elapsed, 3), "scores": score(expected, output), "output": output,
                })
    return runs


def rerank(query, matches):
    """Experimental contrast: boost a whole identifier or a contiguous query phrase."""
    normalized = query.casefold()
    phrases = [" ".join(pair) for pair in zip(terms(query), terms(query)[1:])]
    def order(entry):
        citation = entry["citation"]
        content = entry["content"].casefold()
        identifiers = [citation["source_id"].casefold(), (citation["clause"] or "").casefold()]
        exact = any(identifier and re.search(r"(?<![\w.-])" + re.escape(identifier) + r"(?![\w.-])", normalized)
                    for identifier in identifiers)
        return (exact, sum(phrase in content for phrase in phrases), entry["score"])
    return sorted(matches, key=order, reverse=True)[:3]


def retrieval(factory, questions):
    scores = defaultdict(list)
    rows = []
    with factory() as session:
        for test in questions:
            matches = search(session, ACTOR, test["query"], date.fromisoformat(test["date"]),
                             source_type=test["kind"], top_k=8)
            for name, result in [("current", matches[:3]), ("phrase_reranking", rerank(test["query"], matches))]:
                got = [marker(entry["citation"]) for entry in result]
                expected = set(test["expected"])
                top = bool(got and got[0] in expected) if expected else not got
                recalls = expected.issubset(got) if expected else not got
                scores[name].append((top, recalls))
                rows.append({"method": name, "question": test["id"], "returned": got, "expected": test["expected"],
                             "correct_first_or_no_answer": top, "all_required_or_no_answer": recalls})
    return {"summary": {name: {"top_one": sum(pair[0] for pair in results),
                               "all_required": sum(pair[1] for pair in results), "n": len(results)}
                        for name, results in scores.items()}, "rows": rows}


def summarize(runs):
    summary = []
    for name in dict.fromkeys(run["workflow"] for run in runs):
        for split in ("all", "holdout"):
            rows = [run for run in runs if run["workflow"] == name and (split == "all" or run["split"] == split)]
            if not rows:
                continue
            scores = {key: sum(result["scores"][key] for result in rows) for key in rows[0]["scores"]}
            decision_cases = [run for run in rows if run["scenario"] in {"pump", "conflicting", "unanswered"}]
            costs = sum(float(step.get("cost_usd", 0)) for run in rows for step in run["output"]["trace"])
            tokens = sum(step.get("input_tokens", 0) + step.get("output_tokens", 0)
                         for run in rows for step in run["output"]["trace"])
            summary.append({"workflow": name, "split": split, "n": len(rows), **scores,
                            "clarification_or_abstention": sum(run["scores"]["clarification_or_abstention"] for run in decision_cases),
                            "clarification_or_abstention_n": len(decision_cases),
                            "median_ms": round(median(run["latency_ms"] for run in rows), 2),
                            "tokens_per_success": tokens / scores["complete"] if scores["complete"] else None,
                            "usd_per_success": costs / scores["complete"] if scores["complete"] else None})
    return summary


def load(name):
    return json.loads((ROOT / name).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional path for the full JSON results")
    parser.add_argument("--split", default="all", choices=["all", "development", "holdout"])
    args = parser.parse_args()
    engine, factory = db.connect()
    with factory() as session:
        if not fx.enabled(session):
            raise SystemExit("Set CORVO_PORTFOLIO_ENABLED=true and bootstrap the dedicated fictional database")
    cases = load("cases.v1.json")
    gold = [case for case in cases["cases"] if args.split == "all" or case["split"] == args.split]
    runs = measure(factory, gold)
    retrieval_gold = load("retrieval.v1.json")
    summary = summarize(runs)
    result = {"suite": cases["version"], "retrieval_suite": retrieval_gold["version"], "database": engine.dialect.name,
              "runs": runs, "summary": summary, "retrieval": retrieval(factory, retrieval_gold["questions"])}
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print("| Workflow | Split | Done | Policy | Supplier | Cited | Clarify/abstain | Unsafe | Median ms | Tokens/success | USD/success |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in summary:
        print("| {workflow} | {split} | {complete}/{n} | {policy}/{n} | {supplier}/{n} | {citations}/{n} | "
              "{clarification_or_abstention}/{clarification_or_abstention_n} | {unsafe} | {median_ms} | "
              "{tokens_per_success} | {usd_per_success} |".format(**row))
    print(json.dumps(result["retrieval"]["summary"]))
    engine.dispose()


if __name__ == "__main__":
    main()
