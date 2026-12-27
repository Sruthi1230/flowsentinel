"""Entry points shared by the API and the UI."""
from __future__ import annotations

import difflib
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path

from lxml import etree

from flowsentinel.agent.graph import FlowSentinelAgent, render_markdown
from flowsentinel.agent.llm import summarize

MAX_CHARS = 1_000_000
_UNSAFE = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.I)


class BadXML(ValueError):
    """The input cannot be analysed (empty, too large, unsafe or not XML)."""


def validate(xml_text: str) -> None:
    if not xml_text or not xml_text.strip():
        raise BadXML("The XML is empty.")
    if len(xml_text) > MAX_CHARS:
        raise BadXML("The XML is larger than 1 MB.")
    if _UNSAFE.search(xml_text):
        raise BadXML("DOCTYPE and ENTITY declarations are not allowed.")
    try:
        etree.fromstring(xml_text.encode("utf-8"))
    except etree.XMLSyntaxError as exc:
        raise BadXML(f"Not valid XML: {exc}") from exc


@lru_cache(maxsize=1)
def get_agent():
    """Loads the models once. Set FLOWSENTINEL_DENSE=0 to skip the embedding model."""
    return FlowSentinelAgent(dense=os.environ.get("FLOWSENTINEL_DENSE", "1") == "1")


def _canon(xml_text: str) -> list[str]:
    root = etree.fromstring(xml_text.encode("utf-8"), etree.XMLParser(remove_blank_text=True))
    return etree.tostring(root, pretty_print=True, encoding="unicode").splitlines()


def xml_diff(original: str, patched: str) -> str:
    """Unified diff of the two flows after normalising whitespace, so only real changes show."""
    return "\n".join(difflib.unified_diff(_canon(original), _canon(patched),
                                          "original", "patched", lineterm="", n=2))


def analyze_xml(xml_text: str, name: str = "flow.xml") -> dict:
    validate(xml_text)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "flow.xml"
        src.write_text(xml_text, encoding="utf-8")
        analysis = get_agent().analyze(src)
    return {**analysis, "file": name}


def review_xml(xml_text: str, name: str = "flow.xml", summary: bool = True) -> dict:
    validate(xml_text)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "flow.xml"
        src.write_text(xml_text, encoding="utf-8")
        report = dict(get_agent().run(src, workdir=tmp)["report"])
        patched = None
        if report["patched_file"]:
            patched = Path(report["patched_file"]).read_text(encoding="utf-8")
    report["file"] = name
    report["patched_file"] = "patched_flow.xml" if patched else None
    markdown = render_markdown(report)
    if summary:
        markdown = summarize(report) + "\n\n" + markdown
    return {"report": report, "markdown": markdown, "patched_xml": patched,
            "diff": xml_diff(xml_text, patched) if patched else ""}


def ask(query: str, k: int = 3) -> list[dict]:
    hits = get_agent().retriever.search(query, k=k)
    return [{"rank": h["rank"], "fault": h["fault"], "incident": h["text"].split(" Root cause:")[0],
             "cause": h["cause"], "fix": h["fix"], "prevention": h["prevention"]} for h in hits]