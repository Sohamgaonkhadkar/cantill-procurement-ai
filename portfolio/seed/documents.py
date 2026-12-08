"""Generate uploadable documents and verify their readers before packaging."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from xml.sax.saxutils import escape

from openpyxl import Workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend import intake
from backend.domain import INPUT_COLUMNS, csv_bytes, number
from backend.engine import process
from backend.ingest import extract_contract, pdf_text
from backend.investigations.quotations import LABELS, ReviewedQuotation, extract_candidate
from backend.policy import initial_policy
from portfolio.seed.generate import REFERENCE, money

NOTICE = "FICTIONAL DEMONSTRATION ONLY - no legal or commercial effect"
HEADERS = {
    "pr_no": "Requisition Number", "pr_line": "Line No", "item_code": "SKU", "quantity": "Order Quantity",
    "need_by_date": "Delivery Date", "uom": "Unit of Measure", "plant": "Facility",
}


@dataclass
class Document:
    path: str
    content: bytes
    destination: str
    check: dict


def pdf(title, pages, *, footer=True):
    writer = PdfWriter()
    writer.add_metadata({"/Title": title, "/Author": "Banyan Forge Systems (fictional)",
                         "/Subject": NOTICE})
    font = writer._add_object(DictionaryObject({NameObject("/Type"):NameObject("/Font"),
              NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")}))
    for index, lines in enumerate(pages,1):
        page=writer.add_blank_page(width=612,height=792)
        page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
        strings=["0.06 0.18 0.23 rg 0 712 612 80 re f", "1 1 1 rg"]
        def text(line, size, y):
            value=line.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")
            strings.append(f"BT /F1 {size} Tf 48 {y} Td ({value}) Tj ET")
        text("BANYAN FORGE SYSTEMS",11,754)
        text(title,20,728)
        strings.append("0.08 0.16 0.21 rg")
        text(NOTICE,10,684)
        for row,line in enumerate(lines):
            text(line,10,655-row*18)
        if footer:
            text(f"Demonstration copy | Page {index} of {len(pages)}",9,42)
        stream=DecodedStreamObject()
        stream.set_data("\n".join(strings).encode("ascii"))
        page[NameObject("/Contents")]=writer._add_object(stream)
    target=BytesIO()
    writer.write(target)
    return target.getvalue()


def docx(lines):
    target=BytesIO()
    ns="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    content='<w:document xmlns:w="'+ns+'"><w:body>'+''.join(f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in [NOTICE,*lines])+'</w:body></w:document>'
    types='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    relationships='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    with ZipFile(target,"w",ZIP_DEFLATED) as z:
        for path, value in (("[Content_Types].xml",types),("_rels/.rels",relationships),("word/document.xml",content)):
            zip_write(z,path,value.encode())
    return target.getvalue()


def xlsx(rows):
    workbook=Workbook()
    workbook.properties.created = datetime(2028, 4, 1)
    workbook.active.title="Request lines"
    workbook.active.append([NOTICE])
    workbook.active.append(INPUT_COLUMNS)
    for row in rows:
        workbook.active.append([row[field] for field in INPUT_COLUMNS])
    workbook.active.freeze_panes="D3"
    target=BytesIO()
    workbook.save(target)
    stable=BytesIO()
    with ZipFile(target) as initial, ZipFile(stable,"w",ZIP_DEFLATED) as normalized:
        for name in initial.namelist():
            content=initial.read(name)
            if name=="docProps/core.xml":
                from re import sub
                content=sub(rb"(<dcterms:modified[^>]*>)[^<]+", rb"\g<1>2028-04-01T00:00:00Z", content)
            zip_write(normalized,name,content)
    return stable.getvalue()


def request_examples(data, rows):
    anchor = {**rows[0], "urgency": "Normal", "need_by_date": "2028-04-27"}
    grouping = [
        {**anchor, "pr_no": f"DEMO-PR-BFS-KIT-GROUP-{index}", "created_at": f"2028-04-{day}T09:00:00"}
        for index, day in enumerate(("01", "13"), 1)
    ]
    groups=[
        ("single",rows[:1]),("multi-item",rows[1:5]),("multi-plant",rows[:120]),
        ("workbook",rows[8:18]),("word-order",rows[18:21]),("pdf-order",rows[21:24]),
        ("json-order",rows[24:28]),("text-order",rows[28:31]),("emergency",[next(r for r in rows if r["urgency"]=="Emergency")]),
        ("capital",[next(r for r in rows if data.items[r["item_code"]]["item_type"]=="Capex")]),
        ("fractional",[{**rows[0],"quantity":"2.50"}]),("alternate-headers",rows[31:36]),
        ("policy-impact",rows[36:80]),("maintenance",rows[80:89]),
        ("grouping-window", grouping),
    ]
    extensions={"workbook":"xlsx","word-order":"docx","pdf-order":"pdf","json-order":"json","text-order":"txt"}
    for index,(name,source) in enumerate(groups,1):
        path=f"purchase_requests/{index:02}-{name}.{extensions.get(name,'csv')}"
        entries=[{**row,"pr_no":f"{row['pr_no']}-KIT-{index:02}","department":"Fictional demonstration"} for row in source]
        if name=="workbook":
            raw=xlsx(entries)
        elif name in {"word-order","pdf-order","text-order"}:
            columns=("pr_no","pr_line","created_at","plant","item_code","quantity","uom","need_by_date","urgency")
            lines=[";".join(columns),*[";".join(row[key] for key in columns) for row in entries]]
            raw=docx(lines) if name=="word-order" else pdf("Purchase requisition",[lines],footer=False) if name=="pdf-order" else (NOTICE+"\n"+"\n".join(lines)).encode()
        elif name=="json-order":
            raw=json.dumps(entries,indent=2).encode()
        elif name=="alternate-headers":
            raw=csv_bytes([{HEADERS.get(k,k):v for k,v in row.items()} for row in entries],[HEADERS.get(k,k) for k in INPUT_COLUMNS])
        else:
            raw=csv_bytes(entries,INPUT_COLUMNS)
        parsed, warnings, mode=intake.extract_file(raw,path,data)
        result=intake.drafts(parsed,warnings,data,"requester",generated="DEMO-KIT")
        if result["issues"] or len(result["rows"])!=len(entries):
            raise ValueError(f"Example did not normalize: {path}: {result['issues']}")
        processed=process(entries,data,[initial_policy()])
        if processed["issues"]:
            raise ValueError(f"Engine rejected {path}")
        from collections import Counter
        check={"validated_lines":len(entries),"routes_under_policy_5_0":dict(Counter(row["route"] for row in processed["rows"])),
               "first_pr_number":entries[0]["pr_no"],"mode":mode}
        if name == "grouping-window":
            draft = initial_policy()
            draft["parameters"]["group_days"] = 11
            split = process(entries, data, [draft])
            assert len(processed["requirements"]) == 1 and len(split["requirements"]) == 2
            check.update(baseline_requirements=1, simulated_requirements=2)
        yield Document(path,raw,"Request Studio · Files and multiple items",check)


def negative_requests(data, rows):
    for name, changes in (
        ("invalid-quantity", {"quantity": "-3"}),
        ("unknown-catalog-id", {"item_code": "DEMO-NOT-IN-CATALOG"}),
        ("ambiguous-specification", {"item_code": "", "description": "Unspecified motor, specification to be confirmed"}),
    ):
        row = {**rows[0], **changes, "department": "Fictional demonstration"}
        path = f"invalid_examples/{name}.csv"
        raw = csv_bytes([row], INPUT_COLUMNS)
        extracted, warnings, _ = intake.extract_file(raw, path, data)
        result = intake.drafts(extracted, warnings, data, "requester", generated="DEMO-NEGATIVE")
        if not result["issues"]:
            raise ValueError(f"Expected {name} to fail validation")
        yield Document(path, raw, "Request Studio · Files and multiple items",
                       {"expected_rejection": True, "issues": result["issues"]})


def quotation_examples(data, quotes):
    variants=("valid","excluded-supplier-review","expired","late-delivery","revised","missing-delivery","conflict-a","conflict-b","fractional-offer","premium-offer")
    excerpt_labels={field:label.title() for label,field in LABELS.items()}
    for i,variant in enumerate(variants):
        terms=dict(quotes[(0 if i in {0,4} else 6 if i in {6,7} else i)%len(quotes)])
        terms.update(issued="2028-03-26",validity="2028-04-21",
                     delivery="2028-04-12",confirmed=True,quantity="120")
        if variant=="excluded-supplier-review":
            item=data.items[terms["item_code"]]
            alternate=next((s for s in data.suppliers.values() if s["status"]=="Blocked" and item["category"] in s["categories"].split(";")),None)
            if alternate is None:
                alternate=next(s for s in data.suppliers.values() if s["status"]=="Blocked")
                item=next(item for item in data.items.values() if item["category"] in alternate["categories"].split(";"))
                terms.update(item_code=item["item_code"],unit=item["uom"])
            terms.update(supplier_id=alternate["supplier_id"],unit_price="1.00")
        if variant=="expired":
            terms["validity"]="2028-03-30"
        if variant=="late-delivery":
            terms["delivery"]="2028-06-01"
        if variant=="revised":
            terms.update(revision=2,unit_price=money(number(terms["unit_price"])*number("1.04")))
        if variant=="missing-delivery":
            terms.update(delivery=None,confirmed=False)
        if variant=="conflict-b":
            terms["delivery"]="2028-04-30"
        if variant=="fractional-offer":
            terms["quantity"]="18.50"
        doc={**terms,"reason":"Fictional Banyan Forge commercial schedule for human review",
             "demonstration_notice":NOTICE,"supplier_name":data.suppliers[terms["supplier_id"]]["name"],
             "line_value":money(number(terms["quantity"])*number(terms["unit_price"]))}
        ReviewedQuotation.model_validate({k:doc[k] for k in ReviewedQuotation.model_fields})
        lines=[f"{label}: {str(terms[key]).lower() if isinstance(terms[key],bool) else terms[key]}"
               for key,label in excerpt_labels.items() if terms.get(key) is not None]
        ext=("json","pdf","txt")[i%3]
        raw=json.dumps(doc,indent=2).encode() if ext=="json" else pdf("Supplier quotation",[lines]) if ext=="pdf" else ("\n".join([NOTICE,*lines])+"\n").encode()
        path=f"supplier_quotations/{i+1:02}-{variant}.{ext}"
        _,fields,_=extract_candidate(raw,path)
        if fields.get("unit_price")!=terms["unit_price"] or fields.get("supplier_id")!=terms["supplier_id"]:
            raise ValueError(f"Incorrect quotation extraction for {path}")
        yield Document(path,raw,"Investigations · Review a supplier quotation",{"quote_id":terms["quote_id"],
                       "supplier_id":terms["supplier_id"],"extended_inr":doc["line_value"],"manual_review":True})


def contracts(data):
    labels=("expired","expiring","exhausted","active","future-effective","near-ceiling","multi-item","incomplete")
    for index,name in enumerate(labels):
        terms=data.contracts[index]
        lines=[f"Contract ID {terms['contract_id']}",f"Supplier ID {terms['supplier_id']}",
               f"Valid from {terms['start_date']} Valid through {terms['end_date']}",
               f"Value cap (INR) {terms['value_cap']} Consumed value (INR) {terms['consumed_value']}",
               "1. The fictional parties use this document for evaluation only.",
               "2. The item schedule gives the illustrative rates on page 2.",
               ("3. Delivery must occur within contract validity." if terms["delivery_within_validity"] else
                "3. An order placed within validity may allow later delivery."),
               "4. Procurement approval and ceiling checks still apply."]
        schedule=[]
        for line in terms["lines"]:
            schedule.extend([f"Item code {line['item_code']} Description {data.items[line['item_code']]['description']}",
               f"Unit of measure {line['uom']} Unit rate (INR) {line['rate']}"])
        if name=="incomplete":
            schedule.pop()
        raw=pdf("Fictional supply agreement",[lines,schedule])
        try:
            result=extract_contract(raw,demo=True)
        except ValueError:
            if name!="incomplete":
                raise
        else:
            if name=="incomplete" or result["value_cap"]!=terms["value_cap"] or len(result["lines"])!=len(terms["lines"]):
                raise ValueError(f"Incorrect contract extraction for {name}")
        yield Document(f"contracts/{index+1:02}-{name}.pdf",raw,"Contract Vault · Upload proposal",
                       {"contract_id":terms["contract_id"],"manual_review":True,"incomplete_schedule":name=="incomplete",
                        "already_seeded":True,"ceiling_inr":terms["value_cap"]})


def policy_examples(data):
    plant = next(iter(data.plants))
    supplier = next(iter(data.suppliers))
    definitions = (
        ("01-proposal.txt", ("Change the grouping window to ten calendar days.",), "supported"),
        ("02-proposal.docx", ("Set the preferred supplier count for RFQ to four.",), "supported"),
        ("03-proposal.pdf", ("Set the history window to 365 days.",), "supported"),
        ("04-proposal.txt", ("Set delivery ranking weight to 20.", f"Exclude supplier {supplier}."), "supported"),
        ("05-proposal.docx", ("Set spot limit to INR 185000.",), "supported"),
        ("06-proposal.pdf", ("Set emergency limit to INR 430000.",), "supported"),
        ("07-proposal.txt", ("Set RFP threshold to INR 850000.",), "supported"),
        ("08-proposal.docx", ("Require a handwritten executive guarantee on every invoice.",), "unsupported"),
        ("10-scoped-approval.pdf", (f"If plant is {plant} and category is Bearings and value exceeds INR 75000 require RFQ.",
                                    "For capital equipment, require an additional sourcing approval."), "supported"),
        ("11-conflicting-thresholds.txt", ("Set spot limit to INR 75000.", "Set spot limit to INR 80000."), "conflict"),
    )
    for name, statements, expected in definitions:
        ext = name.rsplit(".", 1)[1]
        raw=docx(statements) if ext=="docx" else pdf("Policy amendment",[statements]) if ext=="pdf" else ("\n".join((NOTICE, *statements))+"\n").encode()
        content=intake.docx_text(raw) if ext=="docx" else pdf_text(raw) if ext=="pdf" else raw.decode()
        if any(statement not in content for statement in statements):
            raise ValueError(f"Amendment source text did not round trip: {name}")
        from backend.language import interpret
        version=f"KIT-BFS-{name[:2]}"
        interpreted=interpret(initial_policy(),content,version,str(REFERENCE),data,fictional_document=True)
        if interpreted["complete"] != (expected == "supported") or bool(interpreted["conflicts"]) != (expected == "conflict"):
            raise ValueError(f"Unexpected amendment interpretation for {name}: {interpreted['unresolved_clauses']}")
        yield Document(f"policy_amendments/{name}",raw,"Policy Reactor · Upload amendment",
                       {"source_text_readable":True,"manual_review":True,"base_policy":"5.0",
                        "version":version,"effective_date":str(REFERENCE),
                        "detected_changes":interpreted["detected_changes"],
                        "unresolved_clauses":len(interpreted["unresolved_clauses"]),
                        "expected_resolution":expected})
    definition=initial_policy()
    definition.update(version="KIT-BFS-STRUCTURED",effective_date=str(REFERENCE),fictional_notice=NOTICE)
    definition["parameters"]["group_days"]=11
    yield Document("policy_amendments/09-structured-grouping.json",json.dumps(definition,indent=2).encode(),
                   "Policy Reactor · Upload amendment",{"base_policy":"5.0","manual_review":True,
                   "version":"KIT-BFS-STRUCTURED","effective_date":str(REFERENCE),"group_days":11})


def zip_write(archive, name, value):
    entry=ZipInfo(name,date_time=(2028,4,1,0,0,0))
    entry.compress_type=ZIP_DEFLATED
    archive.writestr(entry,value)


def build_kit(path, generated, profile, seed):
    data,rows,quotes,report=generated
    files=[*request_examples(data,rows),*quotation_examples(data,quotes),*contracts(data),*policy_examples(data),*negative_requests(data,rows)]
    manifest={"notice":NOTICE,"reference_date":str(REFERENCE),"profile":profile,"seed":seed,
              "dataset_snapshot_hash":report["snapshot_hash"],
              "upload_files":[{"file":d.path,"sha256":sha256(d.content).hexdigest(),"upload":d.destination,
                               "expected":d.check} for d in files]}
    guide=(f"# Banyan Forge demonstration package\n\n{NOTICE}\n\n"
           f"Prepare the isolated local fixture with `python -m portfolio.seed seed --profile {profile} --seed {seed}`. "
           "See MANIFEST.json for upload locations and file-specific checks.\n\n"
           "1. As Requester, upload the single or multi-item example in Request Studio and check the reviewed lines. "
           "In Decision X-Ray, compare the calculated route and evidence.\n"
           "2. As Buyer, investigate a seeded requirement. In the separate VALVES-001 fixture the eligible quote is INR 576,000. "
           "Inspect supplier eligibility and expiry evidence.\n"
           "3. As Admin, load a policy amendment as a new draft. Review extracted clauses and precedence before simulation. "
           "The unsupported example needs reconciliation.\n"
           "4. Use the Contract Vault proposal preview for registered contracts. IDs already present in the seed cannot be approved as new contracts.\n"
           "5. Review the supplier quotation documents. Uploading a draft does not replace approved evidence until authorized review.\n")
    scenarios={
        "01-pump.txt":"Open the built-in pump investigation and compare clarifiers, quote evidence and contract ceilings.",
        "02-control-valve.txt":"Open VALVES-001, use 2027-09-20 and select PN40. Expect RFQ at INR 576,000.",
        "03-bearings.txt":"Search for Bearings, then investigate a pending request and compare dated approved quotes.",
        "04-electric-motor.txt":"Filter catalog items by Motors. Compare offer and contract evidence on a pending run.",
        "05-hydraulic.txt":"Find a Hydraulics requirement. Verify the unit of measure is consistent throughout the case.",
        "06-emergency.txt":"Upload the emergency requisition. Review urgency, eligible supplier evidence and Policy 5.0 thresholds.",
        "07-policy-impact.txt":"Open any seeded run, select BFS-01 in Policy Reactor and simulate using the selected policy only.",
        "08-conflicting-offers.txt":"Use the built-in pump conflict fixture or compare matching quote IDs. Review the source revisions separately.",
        "09-stale-evidence.txt":"Reopen a reviewed case after correcting the need-by date. Inspect which facts require review before continuing.",
        "10-private-source.txt":"The valve fixture retains an owner-only quote for the admin. As Buyer, confirm it is absent.",
    }
    path.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(path,"w",ZIP_DEFLATED) as archive:
        for item in files:
            zip_write(archive,item.path,item.content)
        for name, instructions in scenarios.items():
            zip_write(archive,"investigation_scenarios/"+name,(NOTICE+"\n"+instructions+"\n").encode())
        zip_write(archive,"README.md",guide.encode())
        handbook = Path(__file__).resolve().parents[1] / "demo_documents" / "DEMO_GUIDE.md"
        branch = "https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/blob/portfolio/corvo-2/"
        standalone = handbook.read_text(encoding="utf-8").replace("](../README.md)", f"]({branch}portfolio/README.md)").replace(
            "](../../docs/BANYAN_FORGE_PORTFOLIO.md", f"]({branch}docs/BANYAN_FORGE_PORTFOLIO.md")
        zip_write(archive,"DEMO_GUIDE.md",standalone.encode())
        zip_write(archive,"MANIFEST.json",(json.dumps(manifest,indent=2)+"\n").encode())
    with ZipFile(path) as archive:
        if archive.testzip():
            raise ValueError("ZIP integrity check failed")
    return {"zip":str(path),"upload_files":len(files),"total_files":len(files)+len(scenarios)+3,"sha256":sha256(path.read_bytes()).hexdigest()}
