"""Compare local and opt-in OpenAI follow-up selection for a seeded synthetic case."""
import argparse
import json
import os
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock

from backend import db
from backend.investigations import fixtures, workflow
from backend.security import Principal
from portfolio import valve_fixture


def run(factory, actor, target, provider, objective):
    lock = RLock()
    with factory.begin() as session:
        case = workflow.create_for_requirement(
            session, actor, target["run_id"], target["requirement_id"],
            date.fromisoformat(target["proposed_order_date"]), objective, provider, provider == "openai",
        )
        workflow.transition(session, actor, case, "clarify", specification="PN40")
        identifier, revision = case.id, case.revision
    for _ in range(2):
        state = workflow.checkpoint(factory, lock, actor, identifier, revision, "advance")
        revision = state["revision"]
    if not state.get("brief"):
        raise RuntimeError("Case produced no verified brief")
    return {"trace": state["trace"], "route": state["brief"]["route"],
            "findings": state["brief"]["findings"], "recommended_option": state["brief"]["recommended_option"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve-fictional-egress", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.approve_fictional_egress or not os.getenv("OPENAI_API_KEY"):
        parser.error("A server-side OpenAI key and explicit fictional-egress approval are required")
    os.environ["CORVO_PORTFOLIO_ENABLED"] = "true"
    os.environ["CORVO_PORTFOLIO_OPENAI"] = "true"
    with TemporaryDirectory() as directory:
        engine, factory = db.connect(f"sqlite:///{directory}/corvo_portfolio.db")
        try:
            db.Base.metadata.create_all(engine)
            with factory.begin() as session:
                fixtures.seed(session)
                target = valve_fixture.seed(session)
            actor = Principal("buyer", "buyer")
            objective = "verify_delivery"
            local = run(factory, actor, target, "deterministic", objective)
            assisted = run(factory, actor, target, "openai", objective)
        finally:
            engine.dispose()
    actual = any(step.get("mode") == "actual" for step in assisted["trace"])
    report = {"live_provider_completed": actual, "objective": objective, "local": local, "assisted": assisted,
              "commercial_agreement": all(local[field] == assisted[field] for field in ("route", "recommended_option"))}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if not actual or not report["commercial_agreement"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
