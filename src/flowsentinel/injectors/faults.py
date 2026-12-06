"""Core fault injectors. Each edits a Mule XML tree in place and returns a location, or None."""
import re

from lxml import etree

DOC_NS = "http://www.mulesoft.org/schema/mule/documentation"
DOC_DESC = f"{{{DOC_NS}}}description"
SECRET_REF = re.compile(r"^\$\{[^}]*(password|secret|token)[^}]*\}$", re.IGNORECASE)


def local(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else None


def find_all(root, name):
    return [e for e in root.iter() if local(e) == name]


def _where(el):
    """Name of the nearest flow or config that contains this element."""
    for a in [el, *el.iterancestors()]:
        if a.get("name"):
            return a.get("name")
    return "unknown"


def missing_error_handler(root, rng):
    flows = [f for f in find_all(root, "flow") if any(local(c) == "error-handler" for c in f)]
    if not flows:
        return None
    flow = rng.choice(flows)
    for c in [c for c in flow if local(c) == "error-handler"]:
        flow.remove(c)
    return _where(flow)


def unbounded_retry(root, rng):
    cands = find_all(root, "reconnect")
    if not cands:
        return None
    el = rng.choice(cands)
    ns = etree.QName(el).namespace
    el.tag = f"{{{ns}}}reconnect-forever"
    el.attrib.pop("count", None)
    return _where(el)


def missing_timeout(root, rng):
    cands = [e for e in find_all(root, "request") if e.get("responseTimeout")]
    if not cands:
        return None
    el = rng.choice(cands)
    del el.attrib["responseTimeout"]
    return _where(el)


def schema_mismatch(root, rng):
    cands = [e for e in find_all(root, "transform") if e.get(DOC_DESC)]
    if not cands:
        return None
    el = rng.choice(cands)
    fields = el.get(DOC_DESC).replace("input:", "").strip().split(",")
    field = rng.choice(fields)
    script = next(e for e in el.iter() if local(e) == "set-payload")
    script.text = etree.CDATA(script.text.replace(f"payload.{field}", f"payload.{field.upper()}"))
    return _where(el)


def mq_missing_ack(root, rng):
    flows = [
        f for f in find_all(root, "flow")
        if any(local(c) == "subscriber" and c.get("acknowledgementMode") == "MANUAL" for c in f)
        and any(local(c) == "ack" for c in f.iter())
    ]
    if not flows:
        return None
    flow = rng.choice(flows)
    for ack in [c for c in flow.iter() if local(c) == "ack"]:
        ack.getparent().remove(ack)
    return _where(flow)


def sfdc_unbounded_query(root, rng):
    cands = [e for e in find_all(root, "salesforce-query") if e.text and "LIMIT" in e.text.upper()]
    if not cands:
        return None
    el = rng.choice(cands)
    el.text = re.sub(r"\s+LIMIT\s+\d+", "", el.text, flags=re.IGNORECASE)
    return _where(el)


def hardcoded_credentials(root, rng):
    cands = [
        (e, k)
        for e in root.iter() if isinstance(e.tag, str)
        for k, v in e.attrib.items() if SECRET_REF.match(v)
    ]
    if not cands:
        return None
    el, key = rng.choice(cands)
    el.set(key, "Passw0rd123")
    return _where(el)


INJECTORS = {
    "missing_error_handler": missing_error_handler,
    "unbounded_retry": unbounded_retry,
    "missing_timeout": missing_timeout,
    "schema_mismatch": schema_mismatch,
    "mq_missing_ack": mq_missing_ack,
    "sfdc_unbounded_query": sfdc_unbounded_query,
    "hardcoded_credentials": hardcoded_credentials,
}