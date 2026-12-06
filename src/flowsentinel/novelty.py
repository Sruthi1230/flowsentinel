"""Handling for things the models have never seen: unseen elements and connector-agnostic rules."""
from __future__ import annotations

import json
import re
from pathlib import Path

from lxml import etree

from flowsentinel.injectors.faults import _where

SECRET_NAME = re.compile(r"(password|passwd|secret|token|apikey|api-key|privatekey)", re.I)
SAFE_PREFIX = ("${", "#[", "p::", "secure::")


def element_key(el) -> str:
    q = etree.QName(el)
    return f"{(q.namespace or '').rsplit('/', 1)[-1]}:{q.localname}"


def element_keys(root) -> set[str]:
    return {element_key(e) for e in root.iter() if isinstance(e.tag, str)}


def _elements(root):
    return [e for e in root.iter() if isinstance(e.tag, str)]


def _literal_secret(root):
    for e in _elements(root):
        for k, v in e.attrib.items():
            if SECRET_NAME.search(k) and v and not v.startswith(SAFE_PREFIX):
                yield e, f"literal value in '{etree.QName(k).localname}'"


def _reconnect_forever(root):
    for e in _elements(root):
        if etree.QName(e).localname == "reconnect-forever":
            yield e, "reconnection never gives up"


def _excessive_retries(root):
    for e in _elements(root):
        for attr in ("count", "maxRetries"):
            v = e.get(attr)
            if v and v.isdigit() and int(v) > 10 and etree.QName(e).localname in ("reconnect", "until-successful"):
                yield e, f"{attr}={v}"


def _insecure_protocol(root):
    for e in _elements(root):
        if e.get("protocol") == "HTTP":
            yield e, "plain HTTP"


def _payload_logging(root):
    for e in _elements(root):
        if etree.QName(e).localname == "logger" and "#[payload]" in (e.get("message") or ""):
            yield e, "logs the whole payload"


def _operations_without_error_handling(root):
    for f in _elements(root):
        if etree.QName(f).localname != "flow":
            continue
        has_ops = any(c.get("config-ref") for c in f.iter() if isinstance(c.tag, str))
        has_handler = any(etree.QName(c).localname == "error-handler" for c in f if isinstance(c.tag, str))
        if has_ops and not has_handler:
            yield f, "connector operations but no error handler"


RULES = {
    "literal_secret": _literal_secret,
    "reconnect_forever": _reconnect_forever,
    "excessive_retries": _excessive_retries,
    "insecure_protocol": _insecure_protocol,
    "payload_logging": _payload_logging,
    "no_error_handling": _operations_without_error_handling,
}


def lint(root) -> list[dict]:
    """Connector-agnostic findings. Works on any XML, including connectors never seen in training."""
    return [
        {"rule": rule, "where": _where(el), "detail": detail}
        for rule, fn in RULES.items()
        for el, detail in fn(root)
    ]


def novelty_report(path, vocab_path="data/synthetic/vocab.json") -> dict:
    """Which elements were never seen in training, plus generic rule findings."""
    root = etree.parse(str(path)).getroot()
    vocab = set(json.loads(Path(vocab_path).read_text(encoding="utf-8")))
    keys = element_keys(root)
    unseen = sorted(keys - vocab)
    return {
        "unseen_elements": unseen,
        "unseen_fraction": round(len(unseen) / max(len(keys), 1), 3),
        "findings": lint(root),
    }