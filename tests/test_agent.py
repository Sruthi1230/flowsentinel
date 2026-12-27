import importlib.util
import os
import random
from pathlib import Path

import pytest
from lxml import etree

pytestmark = pytest.mark.skipif(
    not (os.path.exists("artifacts/codebert") and os.path.exists("artifacts/gnn_s0.npz")),
    reason="trained models are not available")


def test_agent_clears_the_rule_check_on_an_injected_fault(tmp_path):
    from flowsentinel.agent.graph import FlowSentinelAgent
    from flowsentinel.injectors.faults import missing_timeout

    spec = importlib.util.spec_from_file_location("make_base_flows", Path("scripts/make_base_flows.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rng = random.Random(3)
    for i in range(1, 40):
        root = etree.fromstring(mod.build_flow(rng, i).encode("utf-8"))
        if missing_timeout(root, random.Random(1)) is not None:
            break
    path = tmp_path / "faulty.xml"
    etree.ElementTree(root).write(str(path), xml_declaration=True, encoding="UTF-8")

    report = FlowSentinelAgent(dense=False).run(path, workdir=str(tmp_path))["report"]
    assert "missing_timeout" in {f["fault"] for f in report["found"]}
    assert "missing_timeout" not in report["rule_faults_after"]
    assert Path(report["patched_file"]).exists()