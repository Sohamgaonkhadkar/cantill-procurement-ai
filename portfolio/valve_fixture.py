"""Seed the fictional control valve walkthrough in a bootstrapped local workspace."""
from copy import deepcopy

from backend import db
from backend.ai.knowledge import index_policy, store_document
from backend.investigations import fixtures as fx
from backend.investigations.workflow import external_fixture_key
from backend.domain import digest
from sqlalchemy import select
from backend.service import execute_run

ITEM = "FICTIONAL-CONTROL-VALVE"
PR = "VALVES-001"
POLICY = "PORT-VALVES-2027.1"


def save_quote(session, supplier, price, expiry, *, delivery="2027-10-12", owner=None):
    offer = {"supplier_id": supplier, "item_code": ITEM, "unit_price": price, "quantity": "120",
             "delivery": delivery, "validity": expiry, "confirmed": delivery is not None,
             "issued": "2027-09-16", "unit": "NOS", "currency": "INR",
             "specifications": {"pressure rating": "PN40"}}
    return store_document(
        session, f"valve-fixture:{supplier}:{owner or 'workspace'}", f"Fictional valve quote {supplier}",
        [{"clause": "Offer", "content": f"PN40 control valves at INR {price} for 120 units. "
                                       f"Valid through {expiry}. Delivery: {delivery or 'unconfirmed'}.",
          "quote": offer}],
        owner_id=owner, metadata={"source_type": "quote", "item_code": ITEM, "effective_date": "2027-09-16"},
    )


def seed(session):
    if not fx.enabled(session):
        raise ValueError("Run the fictional portfolio bootstrap with CORVO_PORTFOLIO_ENABLED=true first")
    marker = session.get(db.Dataset, "portfolio-valve-fixture")
    if marker:
        return marker.payload

    session.add(db.Item(id=ITEM, payload={
        "item_code": ITEM, "description": "Control valve", "item_type": "Material", "category": "Valves",
        "uom": "NOS", "standard_price": "4800", "investigation_specifications": {"pressure rating": ["PN16", "PN40"]},
    }))
    for supplier in ("VALVE-A", "VALVE-B", "VALVE-C"):
        session.add(db.Supplier(id=supplier, payload={
            "supplier_id": supplier, "name": supplier, "status": "Active", "categories": "Valves",
            "on_time_pct": "98", "quality_rating": "4.9", "city": "Fictional Port",
        }))
    payload = deepcopy(session.get(db.Policy, fx.POLICY_NEW).payload)
    payload.update(version=POLICY, effective_date="2027-09-16")
    payload["parameters"]["excluded_supplier_ids"] = ["VALVE-B"]
    session.add(db.Policy(id=POLICY, status="active", payload=payload))
    index_policy(session, payload, "active")
    workspace_quotes = [
        save_quote(session, "VALVE-A", "4800", "2027-10-11"),
        save_quote(session, "VALVE-B", "3900", "2027-10-11"),
        save_quote(session, "VALVE-C", "4400", "2027-09-18"),
    ]
    save_quote(session, "VALVE-A", "1", "2027-10-11", owner="admin")
    base = {
        "pr_no": PR, "pr_line": "1", "created_at": "2027-09-16T09:00:00",
        "requester": "requester", "department": "Portfolio simulation", "plant": fx.PLANT,
        "item_code": ITEM, "description": "Control valve", "uom": "NOS", "estimated_unit_price": "",
        "need_by_date": "2027-10-15", "urgency": "Normal",
    }
    run = execute_run(session, [
        {**base, "quantity": "90.5"},
        {**base, "pr_line": "2", "quantity": "29.5"},
    ], None, "requester")
    if len(run["requirements"]) != 1:
        raise ValueError("The fictional valve fixture did not consolidate into one requirement")
    source = {"run_id": run["id"], "requirement_id": run["requirements"][0]["id"],
              "proposed_order_date": "2027-09-20"}
    chunks = session.scalars(select(db.KnowledgeChunk).where(
        db.KnowledgeChunk.document_id.in_([doc.id for doc in workspace_quotes]),
    ))
    session.add(db.Dataset(id=external_fixture_key(source["run_id"], source["requirement_id"]), payload={
        "lines_hash": digest(run["requirements"][0]["lines"]), "policy": POLICY,
        "quotes": {chunk.id: chunk.content_hash for chunk in chunks},
    }))
    session.add(db.Dataset(id="portfolio-valve-fixture", payload=source))
    return source


if __name__ == "__main__":
    import json
    from backend.api import Session

    with Session.begin() as session:
        print(json.dumps(seed(session)))
