"""Parse a Mule 4 XML file into a graph plus numpy arrays."""
from __future__ import annotations

from dataclasses import dataclass

import networkx as nx
import numpy as np
from lxml import etree

NODE_TYPES = [
    "flow", "sub-flow", "listener", "scheduler", "transform", "request", "select",
    "logger", "set-variable", "choice", "when", "otherwise", "until-successful",
    "flow-ref", "error-handler", "on-error-propagate", "on-error-continue",
    "listener-config", "request-config", "config", "reconnect", "reconnect-forever",
    "other",
]
TYPE_INDEX = {t: i for i, t in enumerate(NODE_TYPES)}
N_EXTRA = 2  # has_timeout, depth


@dataclass
class FlowGraph:
    graph: nx.DiGraph
    x: np.ndarray    # (n_nodes, len(NODE_TYPES) + N_EXTRA)
    adj: np.ndarray  # (n_nodes, n_nodes)


def _local(el):
    return etree.QName(el).localname


def parse_flow(path) -> FlowGraph:
    root = etree.parse(str(path)).getroot()
    elements = [e for e in root.iter() if isinstance(e.tag, str)]  # skip comments
    index = {e: i for i, e in enumerate(elements)}

    g = nx.DiGraph()
    for e in elements:
        tag = _local(e)
        g.add_node(
            index[e],
            tag=tag,
            type=tag if tag in TYPE_INDEX else "other",
            attrs={etree.QName(k).localname: v for k, v in e.attrib.items()},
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

    # reference edges: config-ref and flow-ref point at the thing they use
    named = {
        e.get("name"): index[e]
        for e in elements
        if e.get("name") and _local(e) in ("flow", "sub-flow", "listener-config", "request-config", "config")
    }
    for e in elements:
        ref = e.get("name") if _local(e) == "flow-ref" else e.get("config-ref")
        if ref in named:
            g.add_edge(index[e], named[ref], kind="ref")

    n = len(elements)
    x = np.zeros((n, len(NODE_TYPES) + N_EXTRA))
    for i, d in g.nodes(data=True):
        x[i, TYPE_INDEX[d["type"]]] = 1.0
        x[i, -2] = 1.0 if "responseTimeout" in d["attrs"] else 0.0
        x[i, -1] = min(d["depth"], 10) / 10
    adj = nx.to_numpy_array(g, nodelist=range(n))
    return FlowGraph(g, x, adj)