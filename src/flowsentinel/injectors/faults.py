"""Fault injectors. Each edits a Mule XML tree in place and returns a location, or None."""
from lxml import etree

DOC_NS = "http://www.mulesoft.org/schema/mule/documentation"
DOC_DESC = f"{{{DOC_NS}}}description"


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


INJECTORS = {
    "missing_error_handler": missing_error_handler,
    "unbounded_retry": unbounded_retry,
    "missing_timeout": missing_timeout,
    "schema_mismatch": schema_mismatch,
}