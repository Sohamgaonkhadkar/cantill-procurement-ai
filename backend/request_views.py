"""Requester-facing views of procurement results."""
from .security import role_of


def visible_requirement(requirement, actor):
    if role_of(actor) != "requester":
        return requirement
    return {
        **requirement,
        "reason": "Review the request status for the next step.",
        "evidence": {
            **requirement["evidence"],
            "facts": {},
            "rule_trace": [],
            "valuation": {**requirement["evidence"]["valuation"], "lookback_days": None},
        },
    }


def visible_run(run, actor):
    if role_of(actor) != "requester":
        return run
    return {
        **run,
        "policy_snapshots": [],
        "requirements": [visible_requirement(requirement, actor) for requirement in run["requirements"]],
        "rows": [{**row, "reason": "Review the request status for the next step."} for row in run["rows"]],
    }
