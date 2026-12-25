"""Plain-rule detectors for the two text faults: a sanity baseline and a check on the labels."""
import re

_TRANSFORM = re.compile(r"DATAWEAVE \| input: ([^|]*) \| (.*)")


def rule_schema(text: str) -> int:
    m = _TRANSFORM.match(text)
    if not m:
        return 0
    declared = {f.strip() for f in m.group(1).split(",") if f.strip()}
    used = set(re.findall(r"payload\.(\w+)", m.group(2)))
    return int(any(u not in declared for u in used))


def rule_soql(text: str) -> int:
    return int(text.startswith("SOQL |") and "LIMIT" not in text.upper())


def rule_labels(text: str) -> tuple[int, int]:
    return rule_schema(text), rule_soql(text)