import copy
import importlib.util
import random
from pathlib import Path

from lxml import etree

from flowsentinel.detectors import DETECTORS, detect_all
from flowsentinel.fixers import FIXERS
from flowsentinel.injectors.registry import ALL_INJECTORS


def _flows(n=60):
    spec = importlib.util.spec_from_file_location("make_base_flows", Path("scripts/make_base_flows.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rng = random.Random(5)
    return [etree.fromstring(mod.build_flow(rng, i).encode("utf-8")) for i in range(1, n + 1)]


FLOWS = _flows()


def test_registries_are_complete():
    assert set(FIXERS) == set(DETECTORS) == set(ALL_INJECTORS)


def test_clean_flows_trigger_no_detector():
    for root in FLOWS:
        assert detect_all(root) == set()


def test_inject_detect_fix_roundtrip():
    for fault, inject in ALL_INJECTORS.items():
        tried = 0
        for root in FLOWS:
            broken = copy.deepcopy(root)
            if inject(broken, random.Random(1)) is None:
                continue
            tried += 1
            assert fault in detect_all(broken), fault
            assert FIXERS[fault](broken), fault
            assert fault not in detect_all(broken), fault
            assert FIXERS[fault](broken) == [], fault  # idempotent
        assert tried > 0, f"no flow could host {fault}"