"""Independent rule-based detectors for every fault.

Uses: a second opinion next to the models, the second critic inside the agent, and an
evaluation oracle that does not depend on the neural models.
"""
from __future__ import annotations

from lxml import etree

from flowsentinel.code_model.rules import rule_schema, rule_soql
from flowsentinel.code_model.snippets import extract_snippets
from flowsentinel.injectors.faults import find_all, local
from flowsentinel.novelty import lint

REMOTE_ATTRS = ("host", "url", "jcoAsHost", "username")
LOCAL_OR_SERVER = ("listener", "sql", "file")


def reconnection_targets(root):
    """Connection elements of remote systems that have no reconnection strategy."""
    out = []
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        name = local(el)
        if not name.endswith(("connection", "connection-provider")):
            continue
        if any(k in name for k in LOCAL_OR_SERVER) or not any(a in el.attrib for a in REMOTE_ATTRS):
            continue
        if not any(local(c) == "reconnection" for c in el):
            out.append(el)
    return out


def _flows_without_handler(root):
    return any(not any(local(c) == "error-handler" for c in f) for f in find_all(root, "flow"))


def _manual_subscriber_without_ack(root):
    for f in find_all(root, "flow"):
        manual = any(local(c) == "subscriber" and c.get("acknowledgementMode") == "MANUAL" for c in f)
        if manual and not any(local(c) == "ack" for c in f.iter()):
            return True
    return False


def _sftp_without_known_hosts(root):
    return any(
        isinstance(el.tag, str)
        and (etree.QName(el).namespace or "").endswith("/sftp")
        and local(el).endswith("connection")
        and not el.get("knownHostsFile")
        for el in root.iter()
    )


def _lint_has(rule):
    return lambda root: any(f["rule"] == rule for f in lint(root))


DETECTORS = {
    "missing_error_handler": _flows_without_handler,
    "unbounded_retry": lambda r: bool(find_all(r, "reconnect-forever")),
    "missing_timeout": lambda r: any(not e.get("responseTimeout") for e in find_all(r, "request")),
    "schema_mismatch": lambda r: any(rule_schema(s["text"]) for s in extract_snippets(r)),
    "mq_missing_ack": _manual_subscriber_without_ack,
    "sfdc_unbounded_query": lambda r: any(rule_soql(s["text"]) for s in extract_snippets(r)),
    "hardcoded_credentials": _lint_has("literal_secret"),
    "scatter_gather_no_timeout": lambda r: any(not e.get("timeout") for e in find_all(r, "scatter-gather")),
    "parallel_foreach_unbounded": lambda r: any(not e.get("maxConcurrency") for e in find_all(r, "parallel-foreach")),
    "batch_unlimited_failures": lambda r: any(e.get("maxFailedRecords") == "-1" for e in find_all(r, "job")),
    "error_swallowed": lambda r: bool(find_all(r, "on-error-continue")),
    "objectstore_no_ttl": lambda r: any(not e.get("entryTtl") for e in find_all(r, "object-store")),
    "file_overwrite": lambda r: any(e.get("mode") == "OVERWRITE" for e in find_all(r, "write")),
    "sftp_no_host_verification": _sftp_without_known_hosts,
    "missing_reconnection": lambda r: bool(reconnection_targets(r)),
    "insecure_protocol": _lint_has("insecure_protocol"),
    "excessive_retries": _lint_has("excessive_retries"),
    "payload_logging": _lint_has("payload_logging"),
}


def detect_all(root) -> set[str]:
    return {name for name, fn in DETECTORS.items() if fn(root)}