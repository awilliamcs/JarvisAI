"""
Test data / seed generator template.

How to use:
1. Copy this file to your repo (e.g. scripts/seed/generate.py).
2. Adjust ENTITIES: entities, fields, generators and quantities from your schema.
3. Ensure the topological order of FKs in ENTITY_ORDER (parents before children).
4. Choose the volume profile (PROFILE) and/or override "count" per entity.
5. Run: python3 generate.py
   Outputs: seed.sql (batch INSERT) + seed.json (per entity).

Principles (do NOT break them):
- Fixed SEED => reproducible dataset. Never use random without a seed.
- Locale pt_BR by default (consistent names, CPF, phone, address).
- Every FK points to an already generated PK of the parent (topological order).
- UNIQUE, NOT NULL, CHECK and column size respected.
- Zero PII/real data: everything synthetic.

Prerequisite:
    python3 -c "import faker" 2>/dev/null || pip3 install --quiet faker
"""
import json
import random
from datetime import datetime, timedelta

from faker import Faker

# ============================================================
#  CONFIGURATION
# ============================================================
SEED = 42                     # deterministic seed — reproduces the SAME dataset
LOCALE = "pt_BR"              # change only if the domain is not Brazilian
PROFILE = "dev"              # "smoke" (~10) | "dev" (~1000) | "perf" (~100000)

PROFILES = {"smoke": 10, "dev": 1000, "perf": 100000}

OUT_SQL = "seed.sql"
OUT_JSON = "seed.json"

# Faker + random ALWAYS seeded (reproducibility)
fake = Faker(LOCALE)
Faker.seed(SEED)
random.seed(SEED)

# Pools to guarantee UNIQUE without repeating
_used = {}


def unique(pool_key, generator, max_tries=1000):
    """Generates a unique value per pool key (respects the UNIQUE constraint)."""
    seen = _used.setdefault(pool_key, set())
    for _ in range(max_tries):
        value = generator()
        if value not in seen:
            seen.add(value)
            return value
    raise RuntimeError(f"Could not generate a unique value for '{pool_key}' "
                       f"(pool exhausted). Reduce the volume or widen the generator.")


def email_from_name(name, key="email"):
    """Email consistent with the person's name, guaranteeing uniqueness."""
    base = (name.lower()
            .replace(" ", ".")
            .replace("ã", "a").replace("á", "a").replace("â", "a")
            .replace("é", "e").replace("ê", "e").replace("í", "i")
            .replace("ó", "o").replace("ô", "o").replace("ç", "c")
            .replace("ú", "u"))
    domain = random.choice(["example.com", "teste.com.br", "mail.dev"])
    return unique(key, lambda: f"{base}{random.randint(1, 9999)}@{domain}")


# ============================================================
#  ENTITY DEFINITIONS  (ADAPT THIS TO YOUR SCHEMA)
#
#  Concrete example of chained FKs:
#     customers  ->  orders  ->  order_items
#
#  Each generator receives (row_index, context) and returns a row dict.
#  context["rows"] holds the already generated rows of the PARENTS (to pick FKs).
# ============================================================

STATUS_PEDIDO = ["pendente", "pago", "enviado", "entregue", "cancelado"]


def gen_customer(i, ctx):
    name = fake.name()
    created = fake.date_time_between(start_date="-2y", end_date="-1d")
    updated = fake.date_time_between(start_date=created, end_date="now")
    return {
        "id": i + 1,                                   # PK
        "name": name[:120],                            # respects VARCHAR(120)
        "email": email_from_name(name, "customer_email"),  # UNIQUE
        "cpf": unique("cpf", fake.cpf),               # UNIQUE, valid/fictitious
        "phone": fake.phone_number()[:20],
        "city": fake.city(),
        "state": fake.estado_sigla(),
        "created_at": created.isoformat(sep=" ", timespec="seconds"),
        "updated_at": updated.isoformat(sep=" ", timespec="seconds"),  # >= created
    }


def gen_order(i, ctx):
    parent = random.choice(ctx["rows"]["customers"])   # valid FK (parent exists)
    created = fake.date_time_between(
        start_date=datetime.fromisoformat(parent["created_at"]),
        end_date="now",
    )
    return {
        "id": i + 1,
        "customer_id": parent["id"],                   # FK -> customers.id
        "status": random.choice(STATUS_PEDIDO),        # within the domain/CHECK
        "total": 0.0,                                  # computed after the items
        "created_at": created.isoformat(sep=" ", timespec="seconds"),
    }


def gen_order_item(i, ctx):
    parent = random.choice(ctx["rows"]["orders"])      # FK -> orders.id
    qty = random.randint(1, 5)
    price = round(random.uniform(5, 500), 2)           # realistic range, > 0
    return {
        "id": i + 1,
        "order_id": parent["id"],
        "product": fake.word().capitalize()[:80],
        "quantity": qty,
        "unit_price": price,
        "subtotal": round(qty * price, 2),
    }


# Metadata per entity. "count" overrides the PROFILE volume.
ENTITIES = {
    "customers":   {"gen": gen_customer,   "count": None},
    "orders":      {"gen": gen_order,      "count": None},
    "order_items": {"gen": gen_order_item, "count": None},
}

# TOPOLOGICAL ORDER: parents before children. Do NOT reorder without checking the FKs.
ENTITY_ORDER = ["customers", "orders", "order_items"]

# Volume multipliers per entity (relative to the PROFILE base).
# E.g. in "dev" (base 1000) => 1000 customers, ~2500 orders, ~7500 items.
VOLUME_FACTOR = {"customers": 1.0, "orders": 2.5, "order_items": 7.5}


# ============================================================
#  GENERATION
# ============================================================
def resolve_count(name):
    if ENTITIES[name]["count"] is not None:
        return ENTITIES[name]["count"]
    base = PROFILES[PROFILE]
    return max(1, int(base * VOLUME_FACTOR.get(name, 1.0)))


def generate():
    ctx = {"rows": {}}
    for name in ENTITY_ORDER:                 # parents before children
        n = resolve_count(name)
        gen = ENTITIES[name]["gen"]
        rows = [gen(i, ctx) for i in range(n)]
        ctx["rows"][name] = rows
    # Consistent post-processing: order total = sum of the item subtotals.
    totals = {}
    for item in ctx["rows"].get("order_items", []):
        totals[item["order_id"]] = totals.get(item["order_id"], 0.0) + item["subtotal"]
    for order in ctx["rows"].get("orders", []):
        order["total"] = round(totals.get(order["id"], 0.0), 2)
    return ctx["rows"]


# ============================================================
#  OUTPUT: SQL INSERT + JSON
# ============================================================
def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"   # escapes quotes


def emit_sql(data, path, batch=500):
    lines = ["-- Seed generated by data-generator (synthetic).",
             f"-- SEED={SEED} LOCALE={LOCALE} PROFILE={PROFILE}",
             "BEGIN;"]
    for name in ENTITY_ORDER:                        # topological order in the INSERT
        rows = data.get(name, [])
        if not rows:
            continue
        cols = list(rows[0].keys())
        col_list = ", ".join(cols)
        for start in range(0, len(rows), batch):     # batch INSERT (perf-friendly)
            chunk = rows[start:start + batch]
            values = ",\n".join(
                "  (" + ", ".join(sql_value(r[c]) for c in cols) + ")"
                for r in chunk
            )
            lines.append(f"INSERT INTO {name} ({col_list}) VALUES\n{values};")
    lines.append("COMMIT;")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def emit_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)


def emit_ndjson(data, prefix="seed"):
    """Optional: one .ndjson file per entity (good for fixtures/streaming)."""
    for name, rows in data.items():
        with open(f"{prefix}.{name}.ndjson", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")


def emit_csv(data, prefix="seed"):
    """Optional: one CSV per entity (good for COPY/bulk import)."""
    import csv
    for name, rows in data.items():
        if not rows:
            continue
        with open(f"{prefix}.{name}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


# ============================================================
#  MAIN
# ============================================================
if __name__ == "__main__":
    data = generate()
    emit_sql(data, OUT_SQL)
    emit_json(data, OUT_JSON)
    # emit_csv(data)     # uncomment if you want a CSV per entity
    # emit_ndjson(data)  # uncomment if you want an NDJSON per entity

    summary = ", ".join(f"{k}={len(v)}" for k, v in data.items())
    print(f"OK | SEED={SEED} PROFILE={PROFILE} LOCALE={LOCALE}")
    print(f"Entities: {summary}")
    print(f"Files: {OUT_SQL}, {OUT_JSON}")
    print("Apply (e.g.): psql -d my_database -f seed.sql")
