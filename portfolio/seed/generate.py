"""Deterministic fictional procurement records for Banyan Forge Systems."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
import random

from backend.domain import Data, digest, number
from backend.engine import validate_lines
from backend.ingest import validate_contract

REFERENCE = date(2028, 4, 1)
DEPARTMENTS = (
    "Mechanical maintenance", "Electrical maintenance", "Instrumentation", "Production", "Process engineering",
    "Utilities", "Quality assurance", "Workplace safety", "Research engineering", "Projects", "Warehouse",
    "Facilities", "Information technology", "Procurement", "Administration", "Service engineering",
)
SITES = (
    ("Pune", "Drive Assembly"), ("Nashik", "Process Controls"), ("Kolhapur", "Casting Lab"),
    ("Nagpur", "Utilities Works"), ("Ahmedabad", "Fabrication"), ("Vadodara", "Fluid Systems"),
    ("Surat", "Packaging"), ("Chennai", "Power Equipment"), ("Bengaluru", "Instrumentation"),
    ("Hyderabad", "Materials Lab"), ("Jamshedpur", "Heavy Machining"), ("Durgapur", "Mill Services"),
)
CATEGORIES = (
    ("Bearings", "Sealed radial bearing", "NOS", 1250), ("Pumps", "Centrifugal transfer pump", "SET", 18500),
    ("Valves", "Flanged isolation valve", "NOS", 9500), ("Hydraulics", "Hydraulic hose assembly", "MTR", 460),
    ("Motors", "Three phase induction motor", "NOS", 28500), ("Fasteners", "High tensile anchor bolt", "BOX", 375),
    ("Electrical", "Insulated power cable", "MTR", 620), ("Automation", "Programmable relay module", "NOS", 8400),
    ("Filtration", "Pleated process cartridge", "NOS", 1650), ("Seals", "Mechanical cartridge seal", "SET", 4600),
    ("Safety", "Chemical splash goggles", "NOS", 380), ("Packaging", "Eco industrial carton", "BOX", 82),
    ("Pneumatics", "Pneumatic linear actuator", "NOS", 7900), ("Tools", "Calibrated torque driver", "NOS", 3900),
    ("Lubricants", "Synthetic gear lubricant", "LTR", 710), ("Fabrication", "Laser cut steel bracket", "NOS", 520),
    ("Utilities", "Steam condensate trap", "NOS", 8300), ("Instrumentation", "Differential pressure transmitter", "NOS", 15400),
    ("Capital Equipment", "Precision machining cell", "SET", 2140000), ("Electrical Protection", "Industrial circuit breaker", "NOS", 6400),
)
SUPPLIER_NAMES = ("Amberglen", "Birchspan", "Cinderlake", "Deepwillow", "Embercrest", "Fernquay", "Granitewell",
                  "Harborpine", "Ironvale", "Juniperbend", "Kestrelmere", "Larchpoint", "Maplewick", "Nettleford",
                  "Oakbridge", "Pebblefen", "Quartzwood", "Ridgewren", "Slateheath", "Thornbay")
SPECIALTIES = ("Works", "Industrial Supply", "Mechatronics", "Engineering", "Trade House", "Technical Systems",
               "Components", "Process Supply", "Materials", "Equipment Service", "Fabrication", "Plant Products")


@dataclass(frozen=True)
class Profile:
    plants: int
    variants: int
    suppliers: int
    contracts: int
    history: int
    requests: int
    quotes: int
    cases: int
    approvals: int


PROFILES = {
    "small": Profile(4, 4, 40, 24, 450, 140, 120, 8, 4),
    "standard": Profile(12, 30, 160, 225, 12000, 2400, 1440, 45, 45),
    "large": Profile(12, 45, 220, 330, 20000, 4000, 2700, 60, 70),
}


def money(value):
    return str(Decimal(value).quantize(Decimal("0.01")))


def masters(rng, profile):
    plants = {f"DEMO-P-{i:02}": {"plant": f"DEMO-P-{i:02}", "name": f"Banyan Forge {division}",
                                  "city": city, "organization": "Banyan Forge Systems (fictional)"}
              for i, (city, division) in enumerate(SITES[:profile.plants], 1)}
    items = {}
    for j, (category, name, unit, price) in enumerate(CATEGORIES, 1):
        for i in range(1, profile.variants + 1):
            code = f"DEMO-M-{j:02}-{i:03}"
            items[code] = {"item_code": code, "description": f"{name} BFS-{j:02}-{i:03}",
                           "category": category, "uom": unit, "standard_price": money(price * (100 + i * 3) / Decimal(100)),
                           "item_type": "Capex" if category == "Capital Equipment" else "Material"}
    suppliers = {}
    for i in range(profile.suppliers):
        code = f"DEMO-S-BFS-{i + 1:03}"
        categories = [CATEGORIES[i % len(CATEGORIES)][0], CATEGORIES[(i + 7) % len(CATEGORIES)][0]]
        status = "Blocked" if i % 19 == 18 else "Inactive" if i % 11 == 10 else "Active"
        suppliers[code] = {"supplier_id": code, "name": f"{SUPPLIER_NAMES[i % 20]} {SPECIALTIES[i // 20]}",
                           "status": status, "categories": ";".join(categories),
                           "city": SITES[(i * 7) % len(SITES)][0],
                           "on_time_pct": str(rng.randint(72, 99)), "quality_rating": str(Decimal(rng.randint(32, 50)) / 10)}
    return Data(items, suppliers, plants, [], [])


def choices(data):
    items = defaultdict(list)
    suppliers = defaultdict(list)
    for item in data.items.values():
        items[item["category"]].append(item)
    for supplier in data.suppliers.values():
        for category in supplier["categories"].split(";"):
            suppliers[category].append(supplier)
    return items, suppliers


def add_procurement_history(rng, data, profile):
    item_groups, supplier_groups = choices(data)
    items = list(data.items.values())
    everyday = [item for item in items if item["item_type"] == "Material"]
    established = sorted(data.suppliers)[:int(profile.suppliers * .85)]
    plants = list(data.plants)
    for i in range(profile.history):
        item = rng.choice(items if i % 17 == 0 else everyday[:max(1, len(everyday) // 3)])
        suppliers = supplier_groups[item["category"]]
        supplier = rng.choice([s for s in suppliers if s["supplier_id"] in established] or suppliers[:1])
        age = rng.randrange(1, 1096) if i % 4 == 0 else rng.randrange(1, 560)
        factor = Decimal(rng.randint(83, 111) + (1095-age)//183) / 100
        data.history.append({
            "po_number": f"DEMO-HIST-{i+1:06}", "po_date": str(REFERENCE-timedelta(days=age)),
            "item_code": item["item_code"], "supplier_id": supplier["supplier_id"], "plant": rng.choice(plants),
            "quantity": str(1 if item["item_type"] == "Capex" else rng.randint(4, 200)),
            "unit_price": money(number(item["standard_price"]) * factor), "uom": item["uom"],
            "delivered_on_time": str(rng.randint(1, 100)<=int(supplier["on_time_pct"])), "fictional": True,
        })
    start_offsets = (-410, -340, -180, -270, 25, -220)
    end_offsets = (-25, 18, 180, 90, 360, 280)
    suppliers = list(data.suppliers.values())
    for i in range(profile.contracts):
        supplier = suppliers[i % len(suppliers)]
        start, end = [str(REFERENCE + timedelta(days=offsets[i%6])) for offsets in (start_offsets, end_offsets)]
        pool = [item for category in supplier["categories"].split(";") for item in item_groups[category]]
        lines = [{"item_code": item["item_code"], "uom": item["uom"],
                  "rate": money(number(item["standard_price"]) * Decimal(rng.randint(84, 114)) / 100)}
                 for item in rng.sample(pool, 5)]
        cap = max(number(line["rate"]) for line in lines) * rng.randint(80, 400)
        consumed = cap * Decimal((25, 85, 100, 60, 0, 97)[i % 6]) / 100
        data.contracts.append({"contract_id": f"DEMO-C-BFS-{i+1:04}", "supplier_id": supplier["supplier_id"],
                               "start_date": start, "end_date": end, "value_cap": money(cap),
                               "consumed_value": money(consumed), "lines": lines,
                               "delivery_within_validity": i % 5 == 0,
                               "provenance": {"type": "synthetic_contract_register", "fictional": True}})


def orders_and_quotes(rng, data, profile):
    items = list(data.items.values())
    _, suppliers = choices(data)
    rows = []
    for i in range(profile.requests):
        plant = list(data.plants)[i % len(data.plants)]
        created = REFERENCE - timedelta(days=2+i%175)
        due = created + timedelta(days=5 if i % 13==0 else 21 + i%14)
        base = {"pr_no": f"DEMO-PR-BFS-{i+1:05}", "created_at": f"{created}T09:00:00",
                "plant": plant, "requester": "requester", "department": DEPARTMENTS[i % len(DEPARTMENTS)],
                "need_by_date": str(due), "urgency": "Emergency" if i % 13 == 0 else "Normal",
                "estimated_unit_price": ""}
        for j in range(1 if i % 8 == 0 else 2 + (i % 5 == 0)):
            item = items[(i*17+j*87)%len(items)]
            qty = 1 if item["item_type"]=="Capex" else rng.randint(1, 115 if i % 6 else 450)
            rows.append({**base, "pr_line": str(j+1), "item_code": item["item_code"],
                         "description": item["description"], "quantity": str(qty), "uom": item["uom"]})
    quotes = []
    for i in range(profile.quotes):
        item = items[(i//3) % len(items)]
        offered = suppliers[item["category"]]
        supplier = offered[(i % 3) % len(offered)]
        issued = REFERENCE - timedelta(days=180)
        valid = REFERENCE - timedelta(days=100) if i % 11 == 0 else REFERENCE + timedelta(days=30)
        delivery = None if i % 13 == 0 else str(REFERENCE + timedelta(days=i % 20 - 70))
        quotes.append({"quote_id": f"DEMO-Q-BFS-{i+1:05}", "revision": 1, "supplier_id": supplier["supplier_id"],
                       "item_code": item["item_code"], "unit_price": money(number(item["standard_price"])*Decimal(85+i%29)/100),
                       "quantity": "10" if i % 17 == 0 else "600", "unit": item["uom"], "currency": "INR",
                       "issued": str(issued), "validity": str(valid), "delivery": delivery,
                       "confirmed": delivery is not None, "specifications": {}})
    return rows, quotes


def validate(data, rows, quotes):
    keys = [(row["pr_no"],row["pr_line"]) for row in rows]
    if len(keys) != len(set(keys)) or any(line.errors for line in validate_lines(rows, data)):
        raise ValueError("Duplicate or invalid generated PR lines")
    for h in data.history:
        item, supplier = data.items[h["item_code"]], data.suppliers[h["supplier_id"]]
        if (h["plant"] not in data.plants or item["category"] not in supplier["categories"].split(";")
                or h["uom"] != item["uom"] or number(h["quantity"]) <= 0 or number(h["unit_price"]) <= 0
                or date.fromisoformat(h["po_date"]) >= REFERENCE):
            raise ValueError("Invalid generated purchase history")
    for contract in data.contracts:
        validate_contract(contract,data)
        if any(data.items[line["item_code"]]["category"] not in data.suppliers[contract["supplier_id"]]["categories"].split(";")
               for line in contract["lines"]):
            raise ValueError("Invalid generated supplier contract coverage")
    for quote in quotes:
        item = data.items[quote["item_code"]]
        if (quote["unit"] != item["uom"] or item["category"] not in data.suppliers[quote["supplier_id"]]["categories"].split(";")
                or number(quote["quantity"]) <= 0 or number(quote["unit_price"]) <= 0
                or quote["issued"] > quote["validity"]
                or (quote["delivery"] and quote["delivery"] < quote["issued"])):
            raise ValueError("Invalid generated quotation")
    return {"snapshot_hash": digest([data.snapshot(),rows,quotes]), "plants": len(data.plants),
            "items": len(data.items), "suppliers": len(data.suppliers), "contracts": len(data.contracts),
            "contract_lines": sum(len(c["lines"]) for c in data.contracts), "history": len(data.history),
            "requests": len({row["pr_no"] for row in rows}), "request_lines": len(rows), "quotations": len(quotes),
            "item_categories": dict(Counter(i["category"] for i in data.items.values())),
            "supplier_status": dict(Counter(s["status"] for s in data.suppliers.values()))}


def generate(profile, seed):
    rng = random.Random(seed)
    data = masters(rng, PROFILES[profile])
    add_procurement_history(rng, data, PROFILES[profile])
    rows, quotes = orders_and_quotes(rng,data,PROFILES[profile])
    return data, rows, quotes, validate(data,rows,quotes)
