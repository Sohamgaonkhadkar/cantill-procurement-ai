"""Resolve saved purchase requirements into investigation inputs."""
from dataclasses import dataclass
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select

from .. import db
from ..ai.safety import authorize_actor
from ..domain import digest
from ..matching import catalog_specifications, mentioned_specifications


@dataclass(frozen=True)
class RequirementContext:
    source: dict
    id = "requirement"
    missing_quotes = False

    @property
    def as_of(self):
        return self.source["request_date"]

    @property
    def order_date(self):
        return self.source["proposed_order_date"]


def requirement(session, actor, run_id, requirement_id, *, lock=False):
    authorize_actor(session, actor)
    query = select(db.RequirementRecord).where(
        db.RequirementRecord.run_id == run_id,
        db.RequirementRecord.id == run_id + ":" + requirement_id,
    )
    record = session.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise HTTPException(404, "Purchase requirement not found")
    return record


def signature(target):
    return {key: target[key] for key in (
        "id", "item_code", "plant", "quantity", "route", "policy_version",
        "supplier_id", "unit_price", "group_value_inr", "required_approvals",
    )} | {"selected_contract": target["evidence"]["selected_contract"]}


def from_record(record, proposed_order_date):
    target = record.payload
    if target["approval_status"] != "pending" or target["route"] == "NOT_PROCESSED":
        raise HTTPException(409, "Investigations start from a pending, valid purchase requirement")
    request_date = target["created_at"][:10]
    proposed = proposed_order_date.isoformat() if proposed_order_date else request_date
    need_by = min(line["need_by_date"] for line in target["lines"])
    if not date.fromisoformat(request_date) <= date.fromisoformat(proposed) <= date.fromisoformat(need_by):
        raise HTTPException(422, "The proposed order date must fall between request creation and required delivery")
    return {
        "run_id": record.run_id, "requirement_id": record.group_id,
        "purchase_requests": sorted({line["pr_no"] for line in target["lines"]}),
        "plant": target["plant"], "description": target["description"],
        "quantity": target["quantity"], "unit": target["lines"][0]["uom"],
        "urgencies": sorted({line["urgency"] for line in target["lines"]}),
        "item_code": target["item_code"], "request_date": request_date,
        "proposed_order_date": proposed, "need_by_date": need_by, "original_need_by_date": need_by,
        "lines_hash": digest(target["lines"]),
    }


def inputs(session, actor, context):
    source = context.source
    record = requirement(session, actor, source["run_id"], source["requirement_id"])
    target = record.payload
    if digest(target["lines"]) != source["lines_hash"]:
        raise ValueError("Purchase requirement membership changed")
    if digest(specifications(session, source["item_code"])) != source["specification_options_hash"]:
        raise ValueError("Catalog specification options changed")
    return target


def specifications(session, item_code):
    item = session.get(db.Item, item_code)
    # Catalog administrators supply the accepted options for each required field.
    return catalog_specifications(item.payload) if item else {}

def confirmed_specifications(options, lines):
    per_line = [mentioned_specifications({"investigation_specifications": options}, line["description"])
                for line in lines]
    return {field: values[0] for field, values in per_line[0].items()
            if len(values) == 1 and all(line.get(field) == values for line in per_line)}
