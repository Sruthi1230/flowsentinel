"""Parse a Mule 4 XML file into a graph plus numpy arrays.

Known element names get their own feature column. Anything else is still described by
(a) a coarse category inferred from structure, (b) a hashed identity bucket,
(c) hashed attribute names and short attribute values, and (d) generic risk features,
so a connector never seen before still yields a useful vector.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass

import networkx as nx
import numpy as np
from lxml import etree

NODE_TYPES = [
    "mule", "flow", "sub-flow", "listener", "scheduler", "transform", "request", "select",
    "logger", "set-variable", "choice", "when", "otherwise", "until-successful",
    "flow-ref", "error-handler", "on-error-propagate", "on-error-continue",
    "listener-config", "request-config", "config", "reconnect", "reconnect-forever",
    "subscriber", "publish", "ack", "query", "sync-rfc", "send-idoc",
    "scatter-gather", "route", "foreach", "parallel-foreach", "async", "try",
    "job", "step", "execute", "write", "store",
    "other",
]
TYPE_INDEX = {t: i for i, t in enumerate(NODE_TYPES)}

CATEGORIES = ["trigger", "operation", "config", "connection", "scope", "router", "error", "other"]
CAT_INDEX = {c: i for i, c in enumerate(CATEGORIES)}

HASH_BUCKETS = 16
ATTR_BUCKETS = 64
EXTRA_NAMES = ["has_timeout", "depth", "has_literal_secret", "is_unknown"]

N_TYPES = len(NODE_TYPES)
HASH_OFFSET = N_TYPES + len(CATEGORIES)
ATTR_OFFSET = HASH_OFFSET + HASH_BUCKETS
EXTRA_OFFSET = ATTR_OFFSET + ATTR_BUCKETS
FEATURE_DIM = EXTRA_OFFSET + len(EXTRA_NAMES)
FEATURE_INDEX = {name: EXTRA_OFFSET + i for i, name in enumerate(EXTRA_NAMES)}

TIMEOUT_ATTRS = ("responseTimeout", "timeout", "connectionTimeout")
SECRET_NAME = re.compile(r"(password|passwd|secret|token|apikey|api-key|privatekey)", re.I)
SAFE_PREFIX = ("${", "#[", "p::", "secure::")
# attributes whose values are identifiers that differ between flows, so we don't hash their values
IGNORE_VALUE_KEYS = {"name", "jobName", "config-ref", "path", "key", "queueName", "destination",
                     "collection", "variableName", "host", "workingDir", "bootstrapServers",
                     "topic", "objectStore", "url"}

ROUTERS = {"choice", "scatter-gather", "round-robin", "first-successful"}
SCOPES = {"flow", "sub-flow", "try", "async", "foreach", "parallel-foreach", "until-successful",
          "job", "step", "process-records", "route", "when", "otherwise", "mule"}
PLAIN_OPERATIONS = {"logger", "set-variable", "transform", "flow-ref", "execute"}


@dataclass
class FlowGraph:
    graph: nx.DiGraph
    x: np.ndarray    # (n_nodes, FEATURE_DIM)
    adj: np.ndarray  # (n_nodes, n_nodes)


def _local(el):
    return etree.QName(el).localname


def _category(el, tag, root):
    if tag in ROUTERS:
        return "router"
    if tag in SCOPES:
        return "scope"
    if tag == "error-handler" or tag.startswith("on-error") or tag == "raise-error":
        return "error"
    if tag in ("listener", "scheduler", "subscriber") or tag.endswith(("-listener", "-trigger", "-consumer")):
        return "trigger"
    if tag == "connection" or tag.endswith(("-connection", "-connection-provider")):
        return "connection"
    if el.getparent() is root and (el.get("name") or el.get("jobName")):
        return "config"
    if tag in PLAIN_OPERATIONS or "config-ref" in el.attrib:
        return "operation"  # any connector operation is recognised by its config-ref
    return "other"


def _bucket(el):
    ns = (etree.QName(el).namespace or "").rsplit("/", 1)[-1]
    return zlib.crc32(f"{ns}:{_local(el)}".encode()) % HASH_BUCKETS  # crc32 is stable across runs


def _attr_buckets(attrs):
    """Hashed attribute names, plus hashed name=value for short, non-identifier, non-secret values."""
    out = set()
    for k, v in attrs.items():
        out.add(zlib.crc32(f"a:{k}".encode()) % ATTR_BUCKETS)
        if v and len(v) <= 12 and k not in IGNORE_VALUE_KEYS and not SECRET_NAME.search(k):
            out.add(zlib.crc32(f"v:{k}={v}".encode()) % ATTR_BUCKETS)
    return out


def _has_literal_secret(attrs):
    return any(
        SECRET_NAME.search(k) and v and not v.startswith(SAFE_PREFIX)
        for k, v in attrs.items()
    )


def parse_flow(path) -> FlowGraph:
    root = etree.parse(str(path)).getroot()
    elements = [e for e in root.iter() if isinstance(e.tag, str)]  # skip comments
    index = {e: i for i, e in enumerate(elements)}

    g = nx.DiGraph()
    for e in elements:
        tag = _local(e)
        attrs = {etree.QName(k).localname: v for k, v in e.attrib.items()}
        g.add_node(
            index[e],
            tag=tag,
            type=tag if tag in TYPE_INDEX else "other",
            category=_category(e, tag, root),
            bucket=_bucket(e),
            attrs=attrs,
            depth=len(list(e.iterancestors())),
        )

    # structural edges: parent -> child, and previous sibling -> next sibling
    for e in elements:
        parent = e.getparent()
        if parent is not None:
            g.add_edge(index[parent], index[e], kind="child")
        prev = e.getprevious()
        while prev is not None and not isinstance(prev.tag, str):
            prev = prev.getprevious()
        if prev is not None:
            g.add_edge(index[prev], index[e], kind="next")

    # reference edges: config-ref, objectStore and flow-ref/execute point at what they use
    named = {}
    for e in elements:
        if e.getparent() is root:
            key = e.get("name") or e.get("jobName")
            if key:
                named[key] = index[e]
    for e in elements:
        refs = [e.get("config-ref"), e.get("objectStore")]
        if _local(e) in ("flow-ref", "execute"):
            refs.append(e.get("name"))
        for ref in refs:
            if ref in named:
                g.add_edge(index[e], named[ref], kind="ref")

    n = len(elements)
    x = np.zeros((n, FEATURE_DIM))
    for i, d in g.nodes(data=True):
        unknown = d["type"] == "other"
        x[i, TYPE_INDEX[d["type"]]] = 1.0
        x[i, N_TYPES + CAT_INDEX[d["category"]]] = 1.0
        if unknown:
            x[i, HASH_OFFSET + d["bucket"]] = 1.0
        for b in _attr_buckets(d["attrs"]):
            x[i, ATTR_OFFSET + b] = 1.0
        x[i, FEATURE_INDEX["has_timeout"]] = 1.0 if any(k in d["attrs"] for k in TIMEOUT_ATTRS) else 0.0
        x[i, FEATURE_INDEX["depth"]] = min(d["depth"], 10) / 10
        x[i, FEATURE_INDEX["has_literal_secret"]] = 1.0 if _has_literal_secret(d["attrs"]) else 0.0
        x[i, FEATURE_INDEX["is_unknown"]] = 1.0 if unknown else 0.0
    adj = nx.to_numpy_array(g, nodelist=range(n))
    return FlowGraph(g, x, adj)