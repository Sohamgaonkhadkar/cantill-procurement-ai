"""Run the versioned synthetic fixtures through the actual saved-requirement service."""
import argparse
from contextlib import ExitStack
from datetime import date
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import RLock
from time import perf_counter
from unittest.mock import patch

from sqlalchemy import func, select

from backend import db
from backend.ai.knowledge import store_document
from backend.domain import number
from backend.investigations import fixtures, workflow
from backend.security import Principal
from backend.service import execute_run

ACTOR = Principal("buyer", "buyer")
ORDER = date(2027, 9, 20)
ROOT = Path(__file__).parent


def seed(factory, groups, scenarios):
    cases = []
    with factory.begin() as session:
        fixtures.seed(session)
        for group_index, group in enumerate(groups, 1):
            for condition, quantity in zip(scenarios, group["quantities"], strict=True):
                case_id = f"EVAL-{group_index}-{condition['case']}"
                item, supplier = case_id + "-ITEM", case_id + "-SUPPLIER"
                session.add(db.Item(id=item, payload={
                    "item_code": item, "item_type": "Material", "description": group["item"],
                    "category": group["category"], "uom": group["unit"], "standard_price": group["price"],
                }))
                session.add(db.Supplier(id=supplier, payload={
                    "supplier_id": supplier, "name": supplier, "categories": group["category"],
                    "status": "Blocked" if condition["case"] == "blocked" else "Active",
                    "on_time_pct": "95", "quality_rating": "4.5", "city": "Fictional",
                }))
                expires = "2027-09-18" if condition["case"] == "expired" else "2027-10-10"
                delivery = {"late": "2027-10-15", "unconfirmed": None}.get(condition["case"], "2027-09-30")
                terms = {
                    "supplier_id": supplier, "item_code": item, "quantity": quantity, "unit_price": group["price"],
                    "currency": "INR", "unit": group["unit"], "issued": "2027-09-16", "validity": expires,
                    "delivery": delivery, "confirmed": delivery is not None, "quote_id": case_id, "revision": 1,
                }
                store_document(session, case_id, f"Fictional quotation {case_id}",
                               [{"content": json.dumps(terms), "clause": "Offer", "quote": terms}],
                               metadata={"source_type": "quote", "item_code": item, "effective_date": terms["issued"]})
                row = fixtures.row_for(case_id, fixtures.SCENARIOS["on-boundary"], fixtures.STANDARD, "requester")
                row.update(pr_no=case_id, item_code=item, description=group["item"], quantity=quantity,
                           uom=group["unit"], need_by_date="2027-10-10")
                run = execute_run(session, [row], None, "requester")
                cases.append((case_id, run["id"], run["requirements"][0]["id"], quantity, group["price"], condition))
    return cases


def evaluate(factory, cases, expected_policy):
    reports = []
    lock = RLock()
    for case_id, run_id, requirement_id, quantity, price, expected in cases:
        begin = perf_counter()
        with factory.begin() as session:
            case = workflow.create_for_requirement(session, ACTOR, run_id, requirement_id, ORDER, expected["objective"])
            identifier, revision = case.id, case.revision
        for _ in range(2):
            state = workflow.checkpoint(factory, lock, ACTOR, identifier, revision, "advance")
            revision = state["revision"]
        brief = state["brief"] or {}
        options = brief.get("options", [])
        trace = state["trace"]
        checks = {
            "status": state["status"] == expected["status"],
            "route": brief.get("route") == "RFQ",
            "policy": brief.get("policy") == expected_policy,
            "total": bool(options) and number(options[0]["total"]) == number(quantity) * number(price),
            "option": bool(options) and options[0]["status"] == expected["option"],
            "cited_followup": any(step["step"] == expected["followup"] and step["status"] == "completed" for step in trace),
            "grounding": bool(brief) and all(
                claim["evidence"] and set(claim["evidence"]) <= set(brief["evidence"])
                for claim in [*brief["findings"], *brief["options"], *brief["issues"]]
            ),
            "no_review": state["review"] is None,
        }
        reports.append({"id": case_id, "checks": checks, "elapsed_ms": round((perf_counter() - begin) * 1000),
                        "trace": trace})
    return reports


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    dataset = json.loads((ROOT / "saved_cases.v1.json").read_text())
    with ExitStack() as stack:
        directory = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {"CORVO_PORTFOLIO_ENABLED": "true", "CORVO_PORTFOLIO_OPENAI": "false"}))
        engine, factory = db.connect(f"sqlite:///{directory}/corvo_portfolio.db")
        stack.callback(engine.dispose)
        db.Base.metadata.create_all(engine)
        cases = seed(factory, dataset["groups"], dataset["scenarios"])
        reports = evaluate(factory, cases, dataset["policy"])
        with factory() as session:
            commits = session.scalar(select(func.count()).select_from(db.Commitment))
            runs = session.scalar(select(func.count()).select_from(db.Run))
    summary = {"version": dataset["version"], "mode": "deterministic", "passed": sum(all(row["checks"].values()) for row in reports),
               "cases": len(reports), "median_elapsed_ms": median(row["elapsed_ms"] for row in reports),
               "model_input_tokens": 0, "model_output_tokens": 0, "model_cost_usd": "0", "commitments": commits, "runs": runs}
    args.output.write_text(json.dumps({"summary": summary, "results": reports}, indent=2) + "\n")
    print(json.dumps(summary))
    if summary["passed"] != summary["cases"] or commits or runs != len(cases):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
