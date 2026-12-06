"""Scoped tools and deterministic reconciliation for the pump workflow."""
from collections import defaultdict
from datetime import date
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text

from .. import db
from ..ai.knowledge import lock_source
from ..ai.retrieval import authorized_statement, can_read, citation
from ..ai.safety import authorize_actor
from ..ai.tools import read_in_session
from ..domain import Data, digest, number
from ..engine import process
from ..service import current_data
from ..suppliers import eligible, history_for
from . import fixtures as fx

SUPPORTED_ROUTES = {"RFQ", "RFP", "CONTRACT_PO"}


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: str
    item_code: str
    unit_price: str
    quantity: int = Field(gt=0)
    delivery: date


def bound_transaction(session):
    if session.bind.dialect.name == "postgresql":
        session.execute(text("SET LOCAL statement_timeout = '3500ms'"))
        session.execute(text("SET LOCAL lock_timeout = '2500ms'"))


def snapshot(session, actor, scenario, item):
    authorize_actor(session, actor)
    data = current_data(session)
    db.transaction_lock(session, db.POLICY_CALENDAR_LOCK)
    policy = read_in_session(session, actor, "get_active_policy", {"as_of_date": scenario.as_of})["result"]["policy"]
    history_days = max(policy["parameters"]["history_days"], policy["parameters"]["preferred_days"])
    history = history_for(data, item, date.fromisoformat(scenario.as_of), history_days, active_only=False)
    contract_ids = {contract[0] for contract in fx.CONTRACTS}
    scoped = Data(
        {key: value for key, value in data.items.items() if key in fx.ITEMS},
        {key: value for key, value in data.suppliers.items() if key in fx.SUPPLIERS},
        {key: value for key, value in data.plants.items() if key == fx.PLANT},
        [record for record in history if record["supplier_id"] in fx.SUPPLIERS
         and record["po_number"].startswith("PORT-")],
        [record for record in data.contracts if record["contract_id"] in contract_ids],
    )
    return scoped, policy


def documents(session, actor, scenario, *, kind, version=None, expired=False):
    statement = authorized_statement(actor, date.fromisoformat(scenario.as_of), version, kind, expired)
    # Sharing a review requires workspace-visible evidence, even when the case
    # owner happens to have personal access to an additional document.
    statement = statement.where(db.KnowledgeDocument.owner_id.is_(None),
                                db.KnowledgeDocument.payload["visibility"].as_string() == "workspace")
    if kind == "portfolio_quote":
        scopes = ["common", "conflicting"] if scenario.conflict else ["common"]
        statement = statement.where(
            db.KnowledgeDocument.source_key.startswith("portfolio:quote:"),
            db.KnowledgeDocument.payload["portfolio_scope"].as_string().in_(scopes),
        )
    elif kind == "contract":
        statement = statement.where(db.KnowledgeDocument.source_key.in_(
            ["portfolio:contract:" + contract[0] for contract in fx.CONTRACTS]
        ))
    elif kind == "policy":
        statement = statement.where(db.KnowledgeDocument.source_key == "policy:" + version)
    rows = list(session.execute(statement.order_by(db.KnowledgeChunk.id).limit(51)))
    if len(rows) > 50:
        raise ValueError("Approved evidence exceeds the investigation source budget")
    return rows


def document_evidence(chunk, doc):
    mark = citation(chunk, doc)
    return {
        "id": mark["id"], "title": mark["title"], "kind": mark["source_type"],
        "source_id": mark["source_id"], "clause": mark["clause"], "effective_date": mark["effective_date"],
        "content_hash": mark["content_hash"], "document_id": doc.id, "value": None,
    }


def record_evidence(key, title, value):
    return {
        "id": "REC-" + digest([key, value])[:24], "title": title, "kind": "backend_record",
        "source_id": key, "clause": None, "effective_date": None,
        "content_hash": digest(value), "document_id": None, "value": value,
    }


def policy_contract_tool(session, actor, scenario, item, policy):
    """Read exact versioned clauses and contract terms, including historical expiry evidence."""
    policy_rows = documents(session, actor, scenario, kind="policy", version=policy["version"])
    contract_rows = documents(session, actor, scenario, kind="contract", expired=True)
    core = {key: policy[key] for key in ("version", "effective_date", "parameters", "rules")}
    references = {chunk.payload.get("section"): document_evidence(chunk, doc)
                  for chunk, doc in policy_rows if doc.source_hash == digest(core)}
    contracts = {}
    for chunk, doc in contract_rows:
        if chunk.payload.get("contract_terms", {}).get("item_code") == item:
            contracts.setdefault(doc.payload["contract_id"], []).append({
                "terms": chunk.payload["contract_terms"], "source": document_evidence(chunk, doc),
            })
    return {
        "policy": policy["version"], "effective_date": policy["effective_date"], "policy_hash": digest(policy),
        "policy_references": references, "contract_references": contracts,
    }


def sourcing_tool(session, actor, scenario, row, data, policy):
    """Simulate without creating any requirements, commitments, or ledger entries."""
    result = process([row], data, [policy])
    if result["issues"] or len(result["requirements"]) != 1:
        raise ValueError("Backend could not resolve the request under the applicable policy")
    decision = result["requirements"][0]
    quotes = []
    if not scenario.missing_quotes:
        for chunk, doc in documents(session, actor, scenario, kind="portfolio_quote"):
            quote = Quote.model_validate(chunk.payload["quote"])
            if quote.item_code == row["item_code"]:
                quotes.append({"quote": quote.model_dump(mode="json"), "source": document_evidence(chunk, doc)})
    return {
        "policy": policy["version"], "policy_hash": digest(policy), "decision": decision,
        "suppliers": data.suppliers, "quotes": quotes,
        "contracts": {contract["contract_id"]: contract for contract in data.contracts
                      if any(line["item_code"] == row["item_code"] for line in contract["lines"])},
        "history": data.history,
        "eligible_suppliers": sorted(key for key in data.suppliers if eligible(data, key, policy)),
    }


def execute_tool(session, actor, scenario, row, name):
    data, policy = snapshot(session, actor, scenario, row["item_code"])
    if name == "policy_and_contract_evidence":
        return policy_contract_tool(session, actor, scenario, row["item_code"], policy)
    if name == "sourcing_comparison":
        return sourcing_tool(session, actor, scenario, row, data, policy)
    raise ValueError("Unknown investigation tool")


def collect(session, actor, scenario, row):
    """Read both responsibilities from the same authoritative inputs for verification."""
    data, policy = snapshot(session, actor, scenario, row["item_code"])
    sources = ["policy:" + policy["version"]]
    sources.extend("portfolio:contract:" + contract[0] for contract in fx.CONTRACTS)
    sources.extend("portfolio:quote:" + key for key in ("DELTA", "HARBOR", "HARBOR-CONFLICT", "LOW", "NORTH-REV2"))
    for key in sorted(sources):
        lock_source(session, key, exclusive=False)
    return data, policy, {
        "policy_and_contract_evidence": policy_contract_tool(session, actor, scenario, row["item_code"], policy),
        "sourcing_comparison": sourcing_tool(session, actor, scenario, row, data, policy),
    }


def build_brief(outputs):
    policy = outputs["policy_and_contract_evidence"]
    sourcing = outputs["sourcing_comparison"]
    if policy["policy_hash"] != sourcing["policy_hash"]:
        raise ValueError("Policy evidence changed between reads")
    decision = sourcing["decision"]
    findings, options, issues = [], [], []
    sources = {}

    def refs(*evidence):
        sources.update((source["id"], source) for source in evidence)
        return [source["id"] for source in evidence]

    def issue(code, message, *evidence):
        issues.append({"code": code, "message": message, "evidence": refs(*evidence)})

    engine = record_evidence(
        decision["id"], "Deterministic routing and valuation",
        {key: decision[key] for key in ("route", "policy_version", "required_approvals", "quantity", "need_by_date")}
        | {"valuation": decision["evidence"]["valuation"], "rule_trace": decision["evidence"]["rule_trace"],
           "suggested_suppliers": decision["suggested_supplier_ids"].split(";") if decision["suggested_supplier_ids"] else []},
    )
    rule = next((entry["rule"] for entry in decision["evidence"]["rule_trace"] if entry["matched"]), None)
    clause = policy["policy_references"].get(rule)
    findings.append({
        "text": f"Policy {policy['policy']} (effective {policy['effective_date']}), clause {rule}, routes this request to {decision['route']}.",
        "evidence": refs(engine, *([clause] if clause else [])),
    })
    if not clause:
        issue("missing_policy_clause", "The applied policy clause has no approved indexed source. Ask the policy owner to reconcile it.", engine)
    valuation = decision["evidence"]["valuation"]
    findings.append({
        "text": f"The engine valued {valuation['quantity']} units at INR {valuation['unit_price']} each, for INR {valuation['exact_value']}, using {valuation['reference']}.",
        "evidence": refs(engine),
    })

    for candidate in decision["evidence"]["contracts"]:
        key = candidate["contract_id"]
        contract = sourcing["contracts"][key]
        line = next(line for line in contract["lines"] if line["item_code"] == decision["item_code"])
        expected = {"supplier_id": contract["supplier_id"], "item_code": line["item_code"],
                    "end_date": contract["end_date"], "rate": line["rate"], "value_cap": contract["value_cap"]}
        records = policy["contract_references"].get(key, [])
        compatible = len(records) == 1 and records[0]["terms"] == expected
        live = record_evidence(key, "Contract record and current ledger availability", {
            **candidate, "start_date": contract["start_date"], "end_date": contract["end_date"],
            "value_cap": contract["value_cap"], "consumed_value": contract["consumed_value"],
        })
        supplier = sourcing["suppliers"][candidate["supplier_id"]]
        status = "eligible" if candidate["usable"] and compatible else "rejected"
        reason = candidate["rejection"] or "Delivery and ceiling checks passed"
        if not compatible:
            reason = "Approved contract clause and backend terms could not be reconciled"
            issue("contract_source_conflict", f"Ask the contract owner to reconcile {key} against its backend terms.",
                  live, *(entry["source"] for entry in records))
        options.append({
            "id": key, "kind": "contract", "supplier_id": candidate["supplier_id"], "supplier": supplier["name"],
            "status": status, "reason": reason, "unit_price": candidate["rate"], "total": candidate["required"],
            "remaining": candidate["remaining"], "date": contract["end_date"],
            "evidence": refs(live, *(entry["source"] for entry in records)),
        })

    by_supplier = defaultdict(list)
    for entry in sourcing["quotes"]:
        by_supplier[entry["quote"]["supplier_id"]].append(entry)
    for supplier_id, entries in sorted(by_supplier.items()):
        supplier = sourcing["suppliers"].get(supplier_id)
        source_refs = [entry["source"] for entry in entries]
        if not supplier:
            issue("unknown_supplier", "An approved quote names a supplier absent from the master. Ask the master-data owner to reconcile it.", *source_refs)
            continue
        master = record_evidence(supplier_id, "Supplier eligibility and ranking evidence", {
            "status": supplier["status"], "eligible": supplier_id in sourcing["eligible_suppliers"],
            "ranking": next((entry for entry in decision["evidence"]["ranking"] if entry["supplier_id"] == supplier_id), None),
        })
        distinct = {digest(entry["quote"]) for entry in entries}
        if len(distinct) > 1:
            dates = sorted({entry["quote"]["delivery"] for entry in entries})
            issue("quote_conflict", f"Ask {supplier['name']}’s records owner to confirm the approved delivery date and price. Recorded dates are {', '.join(dates)}.", *source_refs)
        for entry in entries:
            quote = entry["quote"]
            price = number(quote["unit_price"])
            status, reason = "eligible", "Eligible for competitive sourcing; confirm quote terms during review"
            if supplier_id not in sourcing["eligible_suppliers"]:
                status, reason = "rejected", f"Supplier is {supplier['status']} or excluded by policy"
            elif len(distinct) > 1:
                status, reason = "unresolved", "Approved quotes disagree on offer terms"
            elif quote["delivery"] > decision["need_by_date"] or quote["quantity"] < int(decision["quantity"]) or price <= 0:
                status, reason = "rejected", "Offer does not meet the delivery, quantity or positive-price requirement"
            total = price * number(decision["quantity"])
            calc = record_evidence(entry["source"]["id"], "Exact quote extension", {
                "unit_price": str(price), "required_quantity": decision["quantity"], "total_inr": str(total),
            })
            options.append({
                "id": entry["source"]["id"], "kind": "indicative quote", "supplier_id": supplier_id,
                "supplier": supplier["name"], "status": status, "reason": reason, "unit_price": str(price),
                "total": str(total), "remaining": None, "date": quote["delivery"],
                "evidence": refs(master, calc, entry["source"]),
            })
        history = next((entry for entry in sourcing["history"] if entry["supplier_id"] == supplier_id), None)
        if history and len(distinct) == 1 and number(entries[0]["quote"]["unit_price"]) > number(history["unit_price"]):
            past = record_evidence(history["po_number"], "Historical purchase price", history)
            findings.append({
                "text": f"{supplier['name']} increased its indicated rate from INR {history['unit_price']} to INR {entries[0]['quote']['unit_price']} per unit.",
                "evidence": refs(past, entries[0]["source"]),
            })

    route = decision["route"]
    selected = decision["evidence"]["selected_contract"]
    comparison = sorted(options, key=lambda option: (option["status"] != "eligible", number(option["total"]), option["id"]))
    if route == "CONTRACT_PO":
        recommended = next((entry for entry in comparison if entry["id"] == selected and entry["status"] == "eligible"), None)
    else:
        recommended = next((entry for entry in comparison if entry["kind"] == "indicative quote" and entry["status"] == "eligible"), None)
    if route not in SUPPORTED_ROUTES or not recommended:
        issue("insufficient_evidence", "Confirm an approved, timely option before preparing a buyer review.", engine)
    action: Literal["prepare_review", "resolve_evidence"] = "resolve_evidence" if issues else "prepare_review"
    return {
        "route": route, "policy": policy["policy"], "effective_date": policy["effective_date"],
        "valuation": valuation["exact_value"], "options": comparison, "findings": findings,
        "issues": issues, "action": action, "recommended_option": recommended["id"] if recommended and not issues else None,
        "evidence": sources,
    }


def read_evidence(session, actor, source):
    if source["document_id"] is None:
        return source
    doc = session.get(db.KnowledgeDocument, source["document_id"])
    chunk = session.get(db.KnowledgeChunk, source["id"])
    if (not doc or not chunk or chunk.document_id != doc.id or not can_read(doc, actor)
            or doc.owner_id is not None or doc.payload.get("visibility") != "workspace"
            or chunk.content_hash != source["content_hash"]
            or sha256(chunk.content.encode()).hexdigest() != source["content_hash"]):
        return None
    return {**source, "value": chunk.content}
