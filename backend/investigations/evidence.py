"""Scoped evidence reads and deterministic commercial reconciliation."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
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
from .context import RequirementContext, inputs, signature

SUPPORTED_ROUTES = {"RFQ", "RFP", "CONTRACT_PO"}


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: str
    item_code: str
    unit_price: str
    quantity: Decimal = Field(gt=0)
    delivery: date | None = None
    validity: date | None = None
    issued: date | None = None
    quote_id: str | None = None
    revision: int | None = None
    unit: str | None = None
    currency: str | None = None
    confirmed: bool = False
    specifications: dict[str, str] = Field(default_factory=dict)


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
    if isinstance(scenario, RequirementContext):
        return Data(
            data.items, data.suppliers, data.plants, history,
            [contract for contract in data.contracts
             if any(line["item_code"] == item for line in contract["lines"])],
        ), policy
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


def documents(session, actor, scenario, *, kind, version=None, expired=False, source_keys=()):
    generic = isinstance(scenario, RequirementContext)
    day = scenario.order_date if generic and kind == "quote" else scenario.as_of
    statement = authorized_statement(actor, date.fromisoformat(day), version, kind, expired)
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
    elif kind == "quote":
        statement = statement.where(
            db.KnowledgeDocument.payload["item_code"].as_string() == scenario.source["item_code"],
        )
    elif kind == "contract":
        keys = source_keys if generic else ["portfolio:contract:" + contract[0] for contract in fx.CONTRACTS]
        statement = statement.where(db.KnowledgeDocument.source_key.in_(keys))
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


def policy_contract_tool(session, actor, scenario, item, data, policy):
    """Read exact versioned clauses and contract terms, including historical expiry evidence."""
    policy_rows = documents(session, actor, scenario, kind="policy", version=policy["version"])
    contract_rows = documents(
        session, actor, scenario, kind="contract", expired=True,
        source_keys=["contract:" + contract["contract_id"] for contract in data.contracts],
    )
    by_contract = {contract["contract_id"]: contract for contract in data.contracts}
    core = {key: policy[key] for key in ("version", "effective_date", "parameters", "rules")}
    references = {chunk.payload.get("section"): document_evidence(chunk, doc)
                  for chunk, doc in policy_rows if doc.source_hash == digest(core)}
    contracts = {}
    for chunk, doc in contract_rows:
        terms = chunk.payload.get("contract_terms", {})
        if isinstance(scenario, RequirementContext):
            contract = by_contract.get(doc.payload.get("contract_id"))
            if contract and chunk.payload.get("section") == "validated terms":
                core = {key: contract[key] for key in ("contract_id", "supplier_id", "start_date", "end_date", "value_cap", "lines")}
                if "delivery_within_validity" in contract:
                    core["delivery_within_validity"] = contract["delivery_within_validity"]
                line = next((line for line in contract["lines"] if line["item_code"] == item), None)
                if line and doc.source_hash == digest(core):
                    terms = contract_terms(contract, line, generic=True)
        if terms.get("item_code") == item:
            contracts.setdefault(doc.payload["contract_id"], []).append({
                "terms": terms, "source": document_evidence(chunk, doc),
            })
    return {
        "policy": policy["version"], "effective_date": policy["effective_date"], "policy_hash": digest(policy),
        "policy_references": references, "contract_references": contracts,
        "delivery_within_validity": policy["parameters"].get("contract_requires_delivery_within_validity", False),
    }


def sourcing_tool(session, actor, scenario, row, data, policy):
    """Simulate without creating any requirements, commitments, or ledger entries."""
    generic = isinstance(scenario, RequirementContext)
    target = inputs(session, actor, scenario) if generic else None
    rows = target["lines"] if generic else [row]
    result = process(rows, data, [policy])
    if result["issues"] or len(result["requirements"]) != 1:
        raise ValueError("Backend could not resolve the request under the applicable policy")
    decision = result["requirements"][0]
    quotes = []
    if not scenario.missing_quotes:
        kind = "quote" if generic else "portfolio_quote"
        for chunk, doc in documents(session, actor, scenario, kind=kind, expired=generic):
            if "quote" not in chunk.payload:
                continue
            quote = Quote.model_validate(chunk.payload["quote"])
            if quote.item_code == row["item_code"]:
                terms = quote.model_dump(mode="json")
                if generic:
                    bounds = [day for day in (terms["validity"], doc.payload.get("expires_at")) if day]
                    terms["validity"] = min(bounds) if bounds else None
                quotes.append({"quote": terms, "source": document_evidence(chunk, doc)})
    return {
        "policy": policy["version"], "policy_hash": digest(policy), "decision": decision,
        "category": data.items.get(row["item_code"], {}).get("category"),
        "suppliers": data.suppliers, "quotes": quotes,
        "contracts": {contract["contract_id"]: contract for contract in data.contracts
                      if any(line["item_code"] == row["item_code"] for line in contract["lines"])},
        "history": data.history,
        **({"source": scenario.source, "original": signature(target)} if generic else {}),
        "eligible_suppliers": sorted(key for key in data.suppliers if eligible(data, key, policy)),
    }


def execute_tool(session, actor, scenario, row, name):
    data, policy = snapshot(session, actor, scenario, row["item_code"])
    if name == "policy_and_contract_evidence":
        return policy_contract_tool(session, actor, scenario, row["item_code"], data, policy)
    if name == "sourcing_comparison":
        return sourcing_tool(session, actor, scenario, row, data, policy)
    raise ValueError("Unknown investigation tool")


def collect(session, actor, scenario, row):
    """Read both responsibilities from the same authoritative inputs for verification."""
    data, policy = snapshot(session, actor, scenario, row["item_code"])
    sources = ["policy:" + policy["version"]]
    if isinstance(scenario, RequirementContext):
        sources.extend("contract:" + contract["contract_id"] for contract in data.contracts)
        sources.append("quote-item:" + row["item_code"])
    else:
        sources.extend("portfolio:contract:" + contract[0] for contract in fx.CONTRACTS)
        sources.extend("portfolio:quote:" + key for key in ("DELTA", "HARBOR", "HARBOR-CONFLICT", "LOW", "NORTH-REV2"))
    for key in sorted(sources):
        lock_source(session, key, exclusive=False)
    return data, policy, {
        "policy_and_contract_evidence": policy_contract_tool(session, actor, scenario, row["item_code"], data, policy),
        "sourcing_comparison": sourcing_tool(session, actor, scenario, row, data, policy),
    }


def followups(outputs):
    sourcing = outputs["sourcing_comparison"]
    eligible = ["policy_boundary", "none"]
    if sourcing["quotes"]:
        eligible.extend(["quote_lifecycle", "delivery_readiness"])
    return eligible


def followup_evidence(session, actor, scenario, name, outputs):
    """Perform a bounded contextual read using server-selected, already authorized inputs."""
    if name == "policy_boundary":
        current = outputs["policy_and_contract_evidence"]
        try:
            result = read_in_session(session, actor, "get_active_policy", {"as_of_date": scenario.order_date})["result"]["policy"]
        except ValueError:
            return None
        clause = next(iter(documents(session, actor, scenario, kind="policy", version=current["policy"])), None)
        sources = [] if not clause else [document_evidence(*clause)]
        record = record_evidence(result["version"], "Policy calendar comparison", {
            "request_date": scenario.as_of, "request_policy": current["policy"],
            "proposed_order_date": scenario.order_date, "order_date_policy": result["version"],
            "order_policy_effective_date": result["effective_date"],
        })
        return (f"The proposed order date falls under policy {result['version']}. "
                f"The saved request is evaluated under policy {current['policy']}.", [record, *sources])

    sourcing = outputs["sourcing_comparison"]
    if name not in {"quote_lifecycle", "delivery_readiness"}:
        return None
    # These facts come from the same repeatable snapshot checked for the main brief.
    # Limit the optional explanation and do not accept model-selected identifiers.
    quotes = sourcing["quotes"][:12]
    if name == "quote_lifecycle":
        fields = ("quote_id", "revision", "issued", "validity")
        heading = "Quotation issue, expiry, and revision"
        statement = "Quotation dates and revisions were checked against the proposed order date."
    else:
        fields = ("quantity", "delivery", "confirmed")
        heading = "Offer fulfillment evidence"
        statement = "Supplier delivery confirmations and offered quantities were compared with the requested delivery."
    record = record_evidence(scenario.source["requirement_id"], heading, {
        "proposed_order_date": scenario.order_date, "required_delivery": scenario.source["need_by_date"],
        "offers": [{"source_id": entry["source"]["id"], **{key: entry["quote"][key] for key in fields}} for entry in quotes],
    })
    return statement, [record, *(entry["source"] for entry in quotes)]


def contract_terms(contract, line, *, generic):
    terms = {"supplier_id": contract["supplier_id"], "item_code": line["item_code"],
             "end_date": contract["end_date"], "rate": line["rate"], "value_cap": contract["value_cap"]}
    if generic:
        terms.update(delivery_within_validity=contract.get("delivery_within_validity"),
                     delivery_commitment=line.get("delivery_commitment"))
    return terms


def contract_delivery(source, contract, line, *, policy_requires_coverage):
    order, deadline = source["proposed_order_date"], source["need_by_date"]
    if not contract["start_date"] <= order <= contract["end_date"]:
        return "rejected", "Contract does not cover the proposed order date"
    if source["specifications"]:
        return "unresolved", "Contract evidence does not confirm the required specifications"
    commitment = line.get("delivery_commitment")
    if not commitment:
        return "unresolved", "Contract terms do not establish a confirmed delivery commitment"
    scheduled = commitment["date"]
    if not order <= scheduled <= deadline or number(commitment["quantity"]) < number(source["quantity"]):
        return "rejected", "Contract delivery commitment does not cover the requested quantity and dates"
    if (contract.get("delivery_within_validity") or policy_requires_coverage) and scheduled > contract["end_date"]:
        return "rejected", "Confirmed delivery falls after contractual or policy validity"
    return "eligible", "Contract terms, commitment, and headroom support the planned purchase"


def build_brief(outputs):
    policy = outputs["policy_and_contract_evidence"]
    sourcing = outputs["sourcing_comparison"]
    if policy["policy_hash"] != sourcing["policy_hash"]:
        raise ValueError("Policy evidence changed between reads")
    decision = sourcing["decision"]
    source = sourcing.get("source")
    required_delivery = source["need_by_date"] if source else decision["need_by_date"]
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
    if source:
        original = record_evidence(source["requirement_id"], "Original purchase requirement", sourcing["original"] | source)
        findings.append({"text": "The brief is linked to the saved purchase requirement.", "evidence": refs(original)})
        if source["need_by_date"] != source.get("original_need_by_date", source["need_by_date"]):
            issue("requirement_delivery_changed", "The delivery change is a scenario. Submit the corrected purchase request before preparing purchasing review.", original)
        if signature(decision) != sourcing["original"]:
            issue("requirement_decision_changed", "The current engine decision differs from the saved decision. Reprocess the requirement before preparing review.", original, engine)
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
        expected = contract_terms(contract, line, generic=bool(source))
        records = policy["contract_references"].get(key, [])
        compatible = len(records) == 1 and records[0]["terms"] == expected
        live = record_evidence(key, "Contract record and current ledger availability", {
            **candidate, "start_date": contract["start_date"], "end_date": contract["end_date"],
            "value_cap": contract["value_cap"], "consumed_value": contract["consumed_value"],
            **({"delivery_within_validity": expected["delivery_within_validity"],
                "delivery_commitment": expected["delivery_commitment"]} if source else {}),
        })
        supplier = sourcing["suppliers"][candidate["supplier_id"]]
        status = "eligible" if candidate["usable"] and compatible else "rejected"
        reason = candidate["rejection"] or "Delivery and ceiling checks passed"
        if source and candidate["usable"]:
            status, reason = contract_delivery(
                source, contract, line, policy_requires_coverage=policy["delivery_within_validity"],
            )
        if not compatible:
            status = "unresolved" if source else "rejected"
            reason = "Approved contract clause and backend terms could not be reconciled"
            issue("contract_source_conflict", f"Ask the contract owner to reconcile {key} against its backend terms.",
                  live, *(entry["source"] for entry in records))
        options.append({
            "id": key, "kind": "contract", "supplier_id": candidate["supplier_id"], "supplier": supplier["name"],
            "status": status, "reason": reason, "unit_price": candidate["rate"], "total": candidate["required"],
            "remaining": candidate["remaining"], "date": contract["end_date"], "currency": "INR",
            "evidence": refs(live, *(entry["source"] for entry in records)),
        })

    by_supplier = defaultdict(list)
    for entry in sourcing["quotes"]:
        offer = entry["quote"]
        by_supplier[(offer["supplier_id"], (offer.get("quote_id") or "") if source else "")].append(entry)
    for (supplier_id, _), entries in sorted(by_supplier.items()):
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
        if len(distinct) > 1 and supplier_id in sourcing["eligible_suppliers"]:
            dates = sorted({entry["quote"]["delivery"] or "unconfirmed" for entry in entries})
            issue("quote_conflict", f"Ask {supplier['name']}’s records owner to confirm the approved delivery date and price. Recorded dates are {', '.join(dates)}.", *source_refs)
        for entry in entries:
            quote = entry["quote"]
            price = number(quote["unit_price"])
            status, reason = "eligible", "Eligible for competitive sourcing; confirm quote terms during review"
            if supplier_id not in sourcing["eligible_suppliers"]:
                reason = "Supplier is excluded by policy" if supplier["status"] == "Active" else f"Supplier is {supplier['status']}"
                status = "rejected"
            elif source and sourcing["category"] and sourcing["category"] not in supplier.get("categories", "").split(";"):
                status, reason = "rejected", "Supplier is not qualified for this item category"
            elif len(distinct) > 1:
                status, reason = "unresolved", "Approved quotes disagree on offer terms"
            elif source and (not quote["unit"] or not quote["currency"]):
                status, reason = "unresolved", "Quotation unit and currency must be confirmed"
            elif source and ((quote["unit"] and quote["unit"].upper() != source["unit"].upper())
                             or (quote["currency"] and quote["currency"] != "INR")):
                status, reason = "rejected", "Quotation unit or currency is incompatible"
            elif source and quote["issued"] and quote["issued"] > source["proposed_order_date"]:
                status, reason = "rejected", "Quotation was issued after the proposed order date"
            elif source and quote["validity"] and quote["validity"] < source["proposed_order_date"]:
                status, reason = "rejected", "Quotation expires before the proposed order date"
            elif source and any(quote["specifications"].get(key) != value for key, value in source["specifications"].items()):
                status, reason = "rejected", "Quotation does not confirm the required specifications"
            elif not quote["delivery"] or (source and (not quote["confirmed"] or not quote["validity"])):
                status, reason = "unresolved", "Confirmed delivery and quotation validity are required"
            elif quote["delivery"] > required_delivery or number(quote["quantity"]) < number(decision["quantity"]) or price <= 0:
                status, reason = "rejected", "Offer does not meet the delivery, quantity or positive-price requirement"
            total = price * number(decision["quantity"])
            calc = record_evidence(entry["source"]["id"], "Exact quote extension", {
                "unit_price": str(price), "required_quantity": decision["quantity"], "total": str(total),
                "currency": quote["currency"] or ("INR" if not source else None),
            })
            options.append({
                "id": entry["source"]["id"], "kind": "indicative quote", "supplier_id": supplier_id,
                "supplier": supplier["name"], "status": status, "reason": reason, "unit_price": str(price),
                "total": str(total), "remaining": None, "date": quote["delivery"] or "Unconfirmed",
                "currency": quote["currency"] or ("INR" if not source else None),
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
    if route not in SUPPORTED_ROUTES:
        issue("unsupported_review_route", "This route can be inspected here. The investigation review supports RFQ, RFP and contract PO.", engine)
    elif not recommended:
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
