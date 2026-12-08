"""Build and measure an expanded local fictional portfolio."""
import argparse
from collections import Counter, defaultdict, deque
from copy import deepcopy
from datetime import date, timedelta
import json
import os
from pathlib import Path
from time import perf_counter

from fastapi import HTTPException
from sqlalchemy import func, select

from backend import db
from backend.ai.knowledge import index_policy, store_document, sync_core_sources
from backend.domain import number
from backend.investigations.fixtures import enabled, workspace_database
from backend.policy import validate_policy
from backend.security import Principal
from backend.service import current_data, execute_run, save_data
from backend.workspace import hosted_portfolio_requested, isolated_demo
from portfolio.seed.generate import PROFILES, REFERENCE, generate

ADMIN = Principal("admin", "admin")
BUYER = Principal("buyer", "buyer")
MARKER = "portfolio-banyan-forge-v1"
REASON = "Synthetic Banyan Forge demonstration with reviewed fictional records"


def check_workspace(url):
    if not url or os.getenv("VERCEL") or hosted_portfolio_requested() or isolated_demo() or not workspace_database(url):
        raise SystemExit("Use a bootstrapped local fictional corvo_portfolio database")


def save_quotation(session, terms):
    store_document(session, f"banyan:quote:{terms['quote_id']}", "Fictional Banyan Forge quotation", [{
        "section": "Commercial schedule", "clause": "Quotation",
        "content": "Fictional demonstration quotation. " + json.dumps(terms, sort_keys=True), "quote": terms,
    }], metadata={"source_type": "quote", "item_code": terms["item_code"], "effective_date": terms["issued"],
                  "expires_at": terms["validity"], "fictional": True})


def save_catalog_guides(session, data, variants):
    by_category = defaultdict(list)
    for item in data.items.values():
        by_category[item["category"]].append(item)
    for category, items in sorted(by_category.items()):
        for first in range(0, variants, 5):
            section = items[first:first + 5]
            key = section[0]["item_code"]
            excerpts = [{
                "section": "Catalog specification and planning rate",
                "clause": item["item_code"],
                "content": (
                    f"Fictional Banyan Forge specification. {item['description']} ({item['item_code']}) "
                    f"is classified under {category}. Order unit {item['uom']}. "
                    f"The catalog planning rate is INR {item['standard_price']} per {item['uom']}. "
                    "Confirm the exact specification and unit before approving the requirement. "
                    "Verify an approved quotation separately before using commercial terms."
                ),
            } for item in section]
            store_document(session, f"banyan:guide:{key}", f"Fictional {category} specification sheet {first // 5 + 1}",
                           excerpts, metadata={"source_type": "catalog_guide", "category": category,
                                               "item_codes": [item["item_code"] for item in section],
                                               "effective_date": str(REFERENCE), "fictional": True})


def policy_definitions(base, excluded):
    fields = ("version", "effective_date", "parameters", "rules")
    for i in range(8):
        definition = {key: deepcopy(base[key]) for key in fields}
        effective = date(2027, 10, 1)+timedelta(days=25*i)
        if i >= 6:
            effective = REFERENCE+timedelta(days=30*(i-5))
        definition.update(version=f"BFS-{i+1:02}", effective_date=str(effective))
        parameters = definition["parameters"]
        parameters.update(group_days=10+i, need_days=5+i, contract_requires_delivery_within_validity=i%2==0,
                          excluded_supplier_ids=[excluded] if i % 2 else [],
                          contract_excluded_supplier_ids=[excluded] if i in {3,4} else [],
                          additional_sourcing_approvals={"Capex": 1} if i in {4,5,6} else {})
        parameters["weights"].update(frequency=25-i, delivery=15+i)
        parameters["suggestions"]["RFQ"] = 3 + i%3
        for rule in definition["rules"]:
            if rule["id"] == "5.4":
                rule["when"]["all"][0]["value"] = str(170000+i*4000)
            if rule["id"] in {"5.5","5.6"}:
                rule["when"]["value"] = str(640000+i*35000)
        validate_policy(definition)
        yield definition


def install_policies(api, excluded):
    with api.Session() as session:
        base = session.get(db.Policy,"5.0").payload
    for i, definition in enumerate(policy_definitions(base, excluded)):
        version=definition["version"]
        with api.Session() as session:
            policy=session.get(db.Policy,version)
            status=policy.status if policy else None
            reviewed=bool(policy and policy.payload.get("governance",{}).get("reviewed"))
        if status is None:
            api.create_policy(api.PolicyBody(policy=definition, base_version="5.0",
                              source_text=f"{REASON}. Change {i+1} · grouping, supplier and sourcing thresholds."),ADMIN)
            status="draft"
        if i<7 and status=="draft" and not reviewed:
            api.review_policy(version,api.PolicyReviewBody(reason=REASON,precedence_acknowledged=True),ADMIN)
        if i<7 and status=="draft":
            api.approve_policy(version,api.Note(reason=REASON),ADMIN)
            status="approved"
        if i<6 and status=="approved":
            api.activate_policy(version,api.Note(reason=REASON),ADMIN)
        with api.Session.begin() as session:
            policy=session.get(db.Policy,version)
            index_policy(session,policy.payload,policy.status)


def batches(rows):
    batch=[]
    for row in rows:
        if len(batch)>=450 and row["pr_line"]=="1":
            yield batch
            batch=[]
        batch.append(row)
    if batch:
        yield batch


def authoritative_runs(api, rows, profile):
    from backend.investigations.workflow import create_for_requirement

    with api.Session.begin() as session:
        state=session.get(db.Dataset,MARKER)
        if state.payload.get("run_ids"):
            return state.payload["run_ids"]
        data=current_data(session)
        runs=[execute_run(session,batch,None,"requester",data=data,policy_mode="calendar") for batch in batches(rows)]
        if any(run["issues"] for run in runs):
            raise ValueError("The procurement engine rejected generated purchase lines")
        selected = set()
        by_category = defaultdict(deque)
        for run in runs:
            for req in run["requirements"]:
                item = req["item_code"]
                if item in selected or req["route"] == "NOT_PROCESSED":
                    continue
                by_category[data.items[item]["category"]].append((run["id"], req))
                selected.add(item)
        count = 0
        categories = deque(by_category[category] for category in sorted(by_category))
        while categories and count < profile.cases:
            category = categories.popleft()
            run_id, req = category.popleft()
            create_for_requirement(session, BUYER, run_id, req["id"], date.fromisoformat(req["created_at"][:10]))
            count += 1
            if category:
                categories.append(category)
        state.payload={**state.payload,"run_ids":[run["id"] for run in runs],"seeded_cases":count}
        return state.payload["run_ids"]


def seed_approvals(api, run_ids, target):
    with api.Session.begin() as session:
        marker=session.get(db.Dataset,MARKER)
        if "approval_actions" in marker.payload:
            return
        successes=0
        for run_id in run_ids:
            candidates = select(db.RequirementRecord).where(db.RequirementRecord.run_id == run_id).order_by(db.RequirementRecord.id)
            for candidate in session.scalars(candidates):
                if successes>=target:
                    break
                try:
                    with session.begin_nested():
                        api.commit_requirement(session,run_id,candidate.group_id,BUYER,REASON)
                except HTTPException as error:
                    if error.status_code!=409:
                        raise
                else:
                    successes+=1
            if successes>=target:
                break
        marker.payload={**marker.payload,"approval_actions":successes}


def simulation(api, run_id):
    with api.Session() as session:
        before=session.scalar(select(func.count()).select_from(db.Commitment))
    started=perf_counter()
    result=api.simulate_policy("BFS-01",api.Simulation(run_id=run_id,policy_mode="pinned"),BUYER)
    elapsed=round(perf_counter()-started,3)
    with api.Session() as session:
        if session.scalar(select(func.count()).select_from(db.Commitment)) != before:
            raise ValueError("Simulation unexpectedly changed purchasing commitments")
    if result["result"]["issues"]:
        raise ValueError("Policy demonstration has invalid comparison rows")
    delta=result["comparison"]
    pairs=Counter((item["changes"]["route"]["before"],item["changes"]["route"]["after"])
                  for item in delta["changes"] if "route" in item["changes"])
    return {"run":run_id,"policy":"BFS-01","affected_lines":delta["affected_lines"],
            "routes":{left+" → "+right:count for (left,right),count in pairs.items()},
            "seconds":elapsed,"commitment_count":before}


def seed_database(profile_name, seed, generated):
    check_workspace(os.getenv("DATABASE_URL", ""))
    from backend import api

    data, rows, quotes, report=generated
    start=perf_counter()
    with api.Session.begin() as session:
        if not enabled(session):
            raise SystemExit("Initialize the fictional marker before running the expanded seed")
        state=session.get(db.Dataset,MARKER)
        if state:
            if state.payload["hash"]!=report["snapshot_hash"]:
                raise SystemExit("This workspace has another expanded profile or seed. Use a fresh fictional database.")
        else:
            if session.scalar(select(db.Item.id).where(db.Item.id.startswith("DEMO-M-")).limit(1)):
                raise SystemExit("Generated catalog IDs already exist without the expected marker")
            save_data(session,data)
            for quote in quotes:
                save_quotation(session,quote)
            sync_core_sources(session)
            state = db.Dataset(id=MARKER, payload={"hash":report["snapshot_hash"],"profile":profile_name,"seed":seed})
            session.add(state)
        if not state.payload.get("catalog_guides_indexed"):
            save_catalog_guides(session, data, PROFILES[profile_name].variants)
            state.payload = {**state.payload, "catalog_guides_indexed": True}
    install_policies(api, next(iter(data.suppliers)))
    run_ids=authoritative_runs(api,rows,PROFILES[profile_name])
    seed_approvals(api,run_ids,PROFILES[profile_name].approvals)
    with api.Session() as session:
        tables=(db.Plant,db.Item,db.Supplier,db.Contract,db.ContractLine,db.History,db.Requisition,
                db.RequisitionLine,db.Run,db.RequirementRecord,db.Membership,db.Policy,db.PolicyApproval,
                db.KnowledgeDocument,db.KnowledgeChunk,db.Investigation,db.PurchaseOrder,db.SourcingRequest,
                db.Commitment,db.ContractLedger,db.Audit)
        report["tables"]={table.__tablename__:session.scalar(select(func.count()).select_from(table)) for table in tables}
        report["catalog_guides"] = session.scalar(select(func.count()).select_from(db.KnowledgeDocument).where(
            db.KnowledgeDocument.source_key.startswith("banyan:guide:")))
        report["policy_inventory"]={row.id:row.status for row in session.scalars(select(db.Policy))}
        report["seed_state"]=session.get(db.Dataset,MARKER).payload
        for contract in current_data(session).contracts:
            if number(contract["consumed_value"])>number(contract["value_cap"]):
                raise ValueError("Seeded commitments exceeded the contract ceiling")
    report["policy_impact"]=simulation(api,run_ids[0])
    report["elapsed_seconds"]=round(perf_counter()-start,3)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["validate","seed","kit"])
    parser.add_argument("--profile",choices=PROFILES,default="standard")
    parser.add_argument("--seed",type=int,default=202812)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    generated=generate(args.profile,args.seed)
    if args.command=="seed":
        report=seed_database(args.profile,args.seed,generated)
    elif args.command=="kit":
        if args.output is None:
            parser.error("kit requires --output")
        from portfolio.seed.documents import build_kit
        report=build_kit(args.output,generated,args.profile,args.seed)
    else:
        report=generated[-1]
    result=json.dumps(report,indent=2,ensure_ascii=False)+"\n"
    if args.output and args.command!="kit":
        args.output.write_text(result)
    print(result,end="")


if __name__=="__main__":
    main()
