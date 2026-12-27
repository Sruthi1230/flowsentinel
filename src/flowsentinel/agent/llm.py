"""Short plain-English summary of a report. Works with no API key.

Order of preference:
1. Anthropic API, if ANTHROPIC_API_KEY is set (paid, optional)
2. a local Ollama model, if FLOWSENTINEL_OLLAMA_MODEL is set and Ollama is running (free)
3. a deterministic template (default: no key, no cost, no network)
"""
from __future__ import annotations

import json
import os
import urllib.request

SYSTEM = ("You summarise an automated integration-flow review for a developer. Use only the facts "
          "in the JSON. Do not invent faults, fixes or numbers. Write 4 to 6 sentences.")


def template_summary(report: dict) -> str:
    if report["status"] == "clean":
        return "## Summary\nNo faults were found by the models or the rule checks."
    n = len(report["found"])
    names = ", ".join(f["fault"].replace("_", " ") for f in report["found"])
    text = f"## Summary\nFlowSentinel found {n} issue{'s' if n != 1 else ''}: {names}. "
    left = ", ".join(x.replace("_", " ") for x in report["needs_human"])
    if report["status"] == "fixed":
        rounds = report["rounds"]
        text += (f"All were fixed automatically in {rounds} round{'s' if rounds != 1 else ''}, and the "
                 "patched flow passed both the model and the rule checks. Review the diff before merging.")
    elif report["status"] == "partially_fixed":
        text += f"Some were fixed automatically; these still need human review: {left}."
    else:
        text += f"None could be fixed automatically. Review manually: {left}."
    if report["unseen_elements"]:
        text += " The flow contains elements the models have never seen, so treat model scores with caution."
    return text


def _anthropic(report):
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=os.environ.get("FLOWSENTINEL_MODEL", "claude-haiku-5-5"), max_tokens=400, system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(report)[:12000]}])
    return msg.content[0].text


def _ollama(report, model):
    body = json.dumps({"model": model, "system": SYSTEM, "prompt": json.dumps(report)[:12000],
                       "stream": False}).encode()
    req = urllib.request.Request(os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate"),
                                 data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())["response"].strip()


def summarize(report: dict) -> str:
    try:
        if os.environ.get("ANTHROPIC_API_KEY"):
            return "## Summary\n" + _anthropic(report)
        if os.environ.get("FLOWSENTINEL_OLLAMA_MODEL"):
            return "## Summary\n" + _ollama(report, os.environ["FLOWSENTINEL_OLLAMA_MODEL"])
    except Exception:
        pass  # any failure falls back to the template
    return template_summary(report)