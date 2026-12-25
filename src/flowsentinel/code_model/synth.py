"""Synthetic text snippets for training the code model.

Far more varied than the flow generator, so the model must learn the pattern instead of
memorising strings. Names in FLOW_FIELDS are excluded by default so that the flow-level
evaluation tests unseen field names.
"""
from __future__ import annotations

import random
import re

from flowsentinel.code_model.snippets import fmt_soql, fmt_sql, fmt_transform

FLOW_FIELDS = ["orderId", "customerId", "amount", "currency", "status", "createdAt", "email", "region"]
FIELD_POOL = [
    "invoiceNo", "shipDate", "carrier", "weight", "sku", "quantity", "unitPrice", "taxRate",
    "discount", "warehouse", "country", "postalCode", "phone", "firstName", "lastName", "company",
    "department", "managerId", "employeeId", "salary", "startDate", "endDate", "projectCode",
    "costCenter", "ledgerAccount", "vendorId", "poNumber", "deliveryTerm", "paymentTerm",
    "materialNo", "plant", "batchNo",
]
SOBJECTS = {
    "Account": ["Id", "Name", "Industry", "BillingCity", "Phone", "Type"],
    "Contact": ["Id", "FirstName", "LastName", "Email", "Title", "Department"],
    "Opportunity": ["Id", "Name", "Amount", "StageName", "CloseDate", "Probability"],
    "Case": ["Id", "Subject", "Status", "Priority", "Origin", "CreatedDate"],
    "Lead": ["Id", "Company", "Status", "LeadSource", "Rating", "Country"],
    "Order": ["Id", "OrderNumber", "Status", "TotalAmount", "EffectiveDate", "Type"],
}
SQL_TABLES = {
    "orders": ["id", "customer_id", "status", "total", "created_at", "region"],
    "customers": ["id", "name", "email", "country", "segment", "created_at"],
    "invoices": ["id", "order_id", "amount", "due_date", "paid", "currency"],
    "shipments": ["id", "order_id", "carrier", "shipped_at", "weight", "status"],
    "products": ["id", "sku", "name", "price", "stock", "category"],
    "employees": ["id", "first_name", "last_name", "department", "salary", "hired_at"],
}
VALUES = ["Open", "Closed", "New", "High", "Active", "Pending"]


def _transform(rng, pool):
    fields = rng.sample(pool, rng.randint(2, 6))
    declared = list(fields)
    if rng.random() < 0.3:  # decoys: declared but never used
        declared += rng.sample([f for f in pool if f not in fields], rng.randint(1, 2))
        rng.shuffle(declared)
    lines = []
    for f in fields:
        style = rng.choice(["plain", "plain", "rename", "default", "func"])
        if style == "plain":
            lines.append(f"{f}: payload.{f}")
        elif style == "rename":
            lines.append(f"{rng.choice(pool)}Out: payload.{f}")
        elif style == "default":
            lines.append(f"{f}: payload.{f} default 0")
        else:
            lines.append(f"{f}: upper(payload.{f})")
    script = "%dw 2.0\noutput application/json\n---\n{\n  " + ",\n  ".join(lines) + "\n}"
    desc = "input: " + ",".join(declared)
    bad = rng.choice(fields)
    mutated = re.sub(rf"payload\.{bad}\b", f"payload.{bad.upper()}", script)
    return fmt_transform(desc, script), fmt_transform(desc, mutated)


def _soql(rng):
    obj = rng.choice(list(SOBJECTS))
    cols = rng.sample(SOBJECTS[obj], rng.randint(2, 4))
    q = f"SELECT {', '.join(cols)} FROM {obj}"
    if rng.random() < 0.6:
        q += f" WHERE {rng.choice(cols)} = '{rng.choice(VALUES)}'"
    if rng.random() < 0.3:
        q += f" ORDER BY {rng.choice(cols)}"
    clean = q + f" LIMIT {rng.choice([10, 50, 100, 200, 500, 1000])}"
    return fmt_soql(clean), fmt_soql(re.sub(r"\s+LIMIT\s+\d+", "", clean))


def _sql(rng):
    table = rng.choice(list(SQL_TABLES))
    cols = "*" if rng.random() < 0.4 else ", ".join(rng.sample(SQL_TABLES[table], rng.randint(2, 4)))
    q = f"SELECT {cols} FROM {table}"
    if rng.random() < 0.5:
        q += f" WHERE {rng.choice(SQL_TABLES[table])} = {rng.randint(1, 500)}"
    if rng.random() < 0.4:
        q += f" LIMIT {rng.choice([10, 50, 100, 500])}"
    return fmt_sql(q), None  # plain SQL without LIMIT is NOT a fault: a hard negative


def _rec(group, kind, text, schema, soql):
    return {"group": group, "kind": kind, "text": text,
            "schema_mismatch": int(schema), "sfdc_unbounded_query": int(soql)}


def make_records(n_bases, seed=0, extra_fields=()):
    """Each base gives a clean snippet and (for transforms and SOQL) a mutated twin in the same group."""
    rng = random.Random(seed)
    pool = FIELD_POOL + list(extra_fields)
    records, seen = [], set()
    for gid in range(n_bases):
        kind = rng.choices(["transform", "soql", "sql"], weights=[45, 35, 20])[0]
        while True:
            if kind == "transform":
                clean, mutated = _transform(rng, pool)
            elif kind == "soql":
                clean, mutated = _soql(rng)
            else:
                clean, mutated = _sql(rng)
            if clean not in seen:
                break
        seen.add(clean)
        records.append(_rec(gid, kind, clean, 0, 0))
        if mutated:
            records.append(_rec(gid, kind, mutated, kind == "transform", kind == "soql"))
    return records