"""Deterministic fixes, one per fault. Each edits a tree in place and returns a list of change
descriptions (empty when there is nothing to change, which makes every fixer idempotent)."""
from __future__ import annotations

import re

from lxml import etree

from flowsentinel.detectors import reconnection_targets
from flowsentinel.injectors.faults import DOC_DESC, DOC_NS, _where, find_all, local

CORE = "http://www.mulesoft.org/schema/mule/core"
DOC_NAME = f"{{{DOC_NS}}}name"
SECRET_NAME = re.compile(r"(password|passwd|secret|token|apikey|api-key|privatekey)", re.I)
SAFE_PREFIX = ("${", "#[", "p::", "secure::")


def _tag(name, ns=CORE):
    return f"{{{ns}}}{name}"


def _big(value):
    return bool(value) and value.isdigit() and int(value) > 10


def fix_missing_error_handler(root):
    changes = []
    for flow in find_all(root, "flow"):
        if any(local(c) == "error-handler" for c in flow):
            continue
        handler = etree.SubElement(flow, _tag("error-handler"))
        on_err = etree.SubElement(handler, _tag("on-error-propagate"), {"type": "ANY"})
        etree.SubElement(on_err, _tag("logger"),
                         {"level": "ERROR", "message": "#[error.description]", DOC_NAME: "Logger"})
        changes.append(f"flow {flow.get('name')}: added an error handler that logs and propagates")
    return changes


def fix_unbounded_retry(root):
    changes = []
    for el in find_all(root, "reconnect-forever"):
        el.tag = _tag("reconnect", etree.QName(el).namespace)
        el.set("count", "3")
        el.set("frequency", "2000")
        changes.append(f"{_where(el)}: reconnect-forever became 3 attempts, 2 s apart")
    return changes


def fix_missing_timeout(root):
    changes = []
    for el in find_all(root, "request"):
        if not el.get("responseTimeout"):
            el.set("responseTimeout", "15000")
            changes.append(f"{_where(el)}: set responseTimeout to 15000 ms")
    return changes


def fix_schema_mismatch(root):
    changes = []
    for el in find_all(root, "transform"):
        desc = el.get(DOC_DESC)
        payload = next((e for e in el.iter() if local(e) == "set-payload"), None)
        if not desc or payload is None or not payload.text:
            continue
        declared = [f.strip() for f in desc.replace("input:", "").split(",") if f.strip()]
        by_lower = {d.lower(): d for d in declared}

        def repl(m, declared=declared, by_lower=by_lower):
            name = m.group(1)
            if name in declared or name.lower() not in by_lower:
                return m.group(0)
            return f"payload.{by_lower[name.lower()]}"

        new = re.sub(r"payload\.(\w+)", repl, payload.text)
        if new != payload.text:
            payload.text = etree.CDATA(new)
            changes.append(f"{_where(el)}: aligned field names with the declared input")
    return changes


def fix_mq_missing_ack(root):
    changes = []
    for flow in find_all(root, "flow"):
        sub = next((c for c in flow if local(c) == "subscriber" and c.get("acknowledgementMode") == "MANUAL"), None)
        if sub is None or any(local(c) == "ack" for c in flow.iter()):
            continue
        ack = etree.Element(_tag("ack", etree.QName(sub).namespace),
                            {"config-ref": sub.get("config-ref"), "ackToken": "#[attributes.ackToken]",
                             DOC_NAME: "Ack"})
        handler = next((c for c in flow if local(c) == "error-handler"), None)
        if handler is not None:
            handler.addprevious(ack)
        else:
            flow.append(ack)
        changes.append(f"flow {flow.get('name')}: added an ack after processing")
    return changes


def fix_sfdc_unbounded_query(root):
    changes = []
    for el in find_all(root, "salesforce-query"):
        if el.text and "LIMIT" not in el.text.upper():
            el.text = el.text.rstrip() + " LIMIT 1000"
            changes.append(f"{_where(el)}: added LIMIT 1000 to the SOQL query")
    return changes


def fix_hardcoded_credentials(root):
    changes = []
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for key, value in list(el.attrib.items()):
            if SECRET_NAME.search(key) and value and not value.startswith(SAFE_PREFIX):
                attr = etree.QName(key).localname
                owner = _where(el)
                el.set(key, "${" + f"{owner}.{attr}" + "}")
                changes.append(f"{owner}: moved literal '{attr}' to a property placeholder (rotate the exposed secret)")
    return changes


def fix_scatter_gather_no_timeout(root):
    changes = []
    for el in find_all(root, "scatter-gather"):
        if not el.get("timeout"):
            el.set("timeout", "30000")
            changes.append(f"{_where(el)}: set scatter-gather timeout to 30000 ms")
    return changes


def fix_parallel_foreach_unbounded(root):
    changes = []
    for el in find_all(root, "parallel-foreach"):
        if not el.get("maxConcurrency"):
            el.set("maxConcurrency", "4")
            changes.append(f"{_where(el)}: set maxConcurrency to 4")
    return changes


def fix_batch_unlimited_failures(root):
    changes = []
    for el in find_all(root, "job"):
        if el.get("maxFailedRecords") == "-1":
            el.set("maxFailedRecords", "0")  # conservative: stop at the first failed record
            changes.append(f"{el.get('jobName')}: batch now stops on failures (maxFailedRecords=0)")
    return changes


def fix_error_swallowed(root):
    changes = []
    for el in find_all(root, "on-error-continue"):
        el.tag = _tag("on-error-propagate", etree.QName(el).namespace)
        changes.append(f"{_where(el)}: on-error-continue became on-error-propagate")
    return changes


def fix_objectstore_no_ttl(root):
    changes = []
    for el in find_all(root, "object-store"):
        if not el.get("entryTtl"):
            el.set("entryTtl", "1")
            el.set("entryTtlUnit", "HOURS")
            changes.append(f"{el.get('name')}: entries now expire after 1 hour")
    return changes


def fix_file_overwrite(root):
    changes = []
    for el in find_all(root, "write"):
        if el.get("mode") == "OVERWRITE":
            el.set("mode", "CREATE_NEW")
            changes.append(f"{_where(el)}: write mode OVERWRITE became CREATE_NEW")
    return changes


def fix_sftp_no_host_verification(root):
    changes = []
    for el in root.iter():
        if (isinstance(el.tag, str) and (etree.QName(el).namespace or "").endswith("/sftp")
                and local(el).endswith("connection") and not el.get("knownHostsFile")):
            el.set("knownHostsFile", "${sftp.knownHosts}")
            changes.append(f"{_where(el)}: configured knownHostsFile")
    return changes


def fix_missing_reconnection(root):
    changes = []
    for el in reconnection_targets(root):
        block = etree.SubElement(el, _tag("reconnection"))
        etree.SubElement(block, _tag("reconnect"), {"count": "3", "frequency": "2000"})
        changes.append(f"{_where(el)}: added a bounded reconnection strategy (3 attempts, 2 s apart)")
    return changes


def fix_insecure_protocol(root):
    changes = []
    for el in root.iter():
        if isinstance(el.tag, str) and el.get("protocol") == "HTTP":
            el.set("protocol", "HTTPS")
            if el.get("port") == "80":
                el.set("port", "443")
            changes.append(f"{_where(el)}: protocol HTTP became HTTPS")
    return changes


def fix_excessive_retries(root):
    changes = []
    for el in find_all(root, "reconnect"):
        if _big(el.get("count")):
            el.set("count", "3")
            changes.append(f"{_where(el)}: reconnect count reduced to 3")
    for el in find_all(root, "until-successful"):
        if _big(el.get("maxRetries")):
            el.set("maxRetries", "3")
            changes.append(f"{_where(el)}: maxRetries reduced to 3")
    return changes


def fix_payload_logging(root):
    changes = []
    for el in find_all(root, "logger"):
        if "#[payload]" in (el.get("message") or ""):
            el.set("message", "Processing request #[correlationId]")
            changes.append(f"{_where(el)}: logger no longer prints the whole payload")
    return changes


FIXERS = {
    "missing_error_handler": fix_missing_error_handler,
    "unbounded_retry": fix_unbounded_retry,
    "missing_timeout": fix_missing_timeout,
    "schema_mismatch": fix_schema_mismatch,
    "mq_missing_ack": fix_mq_missing_ack,
    "sfdc_unbounded_query": fix_sfdc_unbounded_query,
    "hardcoded_credentials": fix_hardcoded_credentials,
    "scatter_gather_no_timeout": fix_scatter_gather_no_timeout,
    "parallel_foreach_unbounded": fix_parallel_foreach_unbounded,
    "batch_unlimited_failures": fix_batch_unlimited_failures,
    "error_swallowed": fix_error_swallowed,
    "objectstore_no_ttl": fix_objectstore_no_ttl,
    "file_overwrite": fix_file_overwrite,
    "sftp_no_host_verification": fix_sftp_no_host_verification,
    "missing_reconnection": fix_missing_reconnection,
    "insecure_protocol": fix_insecure_protocol,
    "excessive_retries": fix_excessive_retries,
    "payload_logging": fix_payload_logging,
}


def apply_fixes(root, faults):
    """Returns ({fault: [changes]}, [faults that could not be fixed automatically])."""
    done, unfixed = {}, []
    for fault in faults:
        fn = FIXERS.get(fault)
        changes = fn(root) if fn else []
        if changes:
            done[fault] = changes
        else:
            unfixed.append(fault)
    return done, unfixed