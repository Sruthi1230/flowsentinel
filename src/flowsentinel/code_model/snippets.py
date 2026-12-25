"""Text snippets the code model reads: DataWeave transforms, SOQL queries and SQL queries."""
from __future__ import annotations

from flowsentinel.injectors.faults import DOC_DESC, _where, find_all, local


def norm(text: str) -> str:
    return " ".join((text or "").split())


def fmt_transform(description: str, script: str) -> str:
    return f"DATAWEAVE | {norm(description)} | {norm(script)}"


def fmt_soql(query: str) -> str:
    return f"SOQL | {norm(query)}"


def fmt_sql(query: str) -> str:
    return f"SQL | {norm(query)}"


def extract_snippets(root) -> list[dict]:
    """Every text-bearing element of a flow as {kind, text, where}."""
    out = []
    for el in find_all(root, "transform"):
        desc = el.get(DOC_DESC)
        payload = next((e for e in el.iter() if local(e) == "set-payload"), None)
        if desc and payload is not None and payload.text:
            out.append({"kind": "transform", "text": fmt_transform(desc, payload.text), "where": _where(el)})
    for el in find_all(root, "salesforce-query"):
        if el.text:
            out.append({"kind": "soql", "text": fmt_soql(el.text), "where": _where(el)})
    for el in find_all(root, "sql"):
        if el.text:
            out.append({"kind": "sql", "text": fmt_sql(el.text), "where": _where(el)})
    return out