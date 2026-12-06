"""10 more fault injectors. Several are connector-agnostic and work on connectors never listed."""
from lxml import etree

from flowsentinel.injectors.faults import _where, find_all


def _small_int(value):
    return bool(value) and value.isdigit() and int(value) <= 10


def scatter_gather_no_timeout(root, rng):
    cands = [e for e in find_all(root, "scatter-gather") if e.get("timeout")]
    if not cands:
        return None
    el = rng.choice(cands)
    del el.attrib["timeout"]
    return _where(el)


def parallel_foreach_unbounded(root, rng):
    cands = [e for e in find_all(root, "parallel-foreach") if e.get("maxConcurrency")]
    if not cands:
        return None
    el = rng.choice(cands)
    del el.attrib["maxConcurrency"]
    return _where(el)


def batch_unlimited_failures(root, rng):
    cands = [e for e in find_all(root, "job") if e.get("maxFailedRecords") == "0"]
    if not cands:
        return None
    el = rng.choice(cands)
    el.set("maxFailedRecords", "-1")
    return el.get("jobName")


def error_swallowed(root, rng):
    cands = find_all(root, "on-error-propagate")
    if not cands:
        return None
    el = rng.choice(cands)
    ns = etree.QName(el).namespace
    el.tag = f"{{{ns}}}on-error-continue"
    return _where(el)


def objectstore_no_ttl(root, rng):
    cands = [e for e in find_all(root, "object-store") if e.get("entryTtl")]
    if not cands:
        return None
    el = rng.choice(cands)
    el.attrib.pop("entryTtl", None)
    el.attrib.pop("entryTtlUnit", None)
    return el.get("name")


def file_overwrite(root, rng):
    cands = [e for e in find_all(root, "write") if e.get("mode") == "CREATE_NEW"]
    if not cands:
        return None
    el = rng.choice(cands)
    el.set("mode", "OVERWRITE")
    return _where(el)


def sftp_no_host_verification(root, rng):
    cands = [e for e in root.iter() if isinstance(e.tag, str) and e.get("knownHostsFile")]
    if not cands:
        return None
    el = rng.choice(cands)
    del el.attrib["knownHostsFile"]
    return _where(el)


# ---- connector-agnostic: these work on any connector, including ones not listed anywhere ----

def missing_reconnection(root, rng):
    cands = [
        r for r in find_all(root, "reconnection")
        if any(isinstance(c.tag, str) and c.tag.endswith("}reconnect") for c in r)
    ]
    if not cands:
        return None
    el = rng.choice(cands)
    where = _where(el)  # compute before the element is detached
    el.getparent().remove(el)
    return where


def insecure_protocol(root, rng):
    cands = [e for e in root.iter() if isinstance(e.tag, str) and e.get("protocol") == "HTTPS"]
    if not cands:
        return None
    el = rng.choice(cands)
    el.set("protocol", "HTTP")
    return _where(el)


def excessive_retries(root, rng):
    cands = [(e, "count") for e in find_all(root, "reconnect") if _small_int(e.get("count"))]
    cands += [(e, "maxRetries") for e in find_all(root, "until-successful") if _small_int(e.get("maxRetries"))]
    if not cands:
        return None
    el, attr = rng.choice(cands)
    el.set(attr, "1000")
    return _where(el)


EXTRA_INJECTORS = {
    "scatter_gather_no_timeout": scatter_gather_no_timeout,
    "parallel_foreach_unbounded": parallel_foreach_unbounded,
    "batch_unlimited_failures": batch_unlimited_failures,
    "error_swallowed": error_swallowed,
    "objectstore_no_ttl": objectstore_no_ttl,
    "file_overwrite": file_overwrite,
    "sftp_no_host_verification": sftp_no_host_verification,
    "missing_reconnection": missing_reconnection,
    "insecure_protocol": insecure_protocol,
    "excessive_retries": excessive_retries,
}