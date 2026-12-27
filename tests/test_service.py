import importlib.util
import os
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lxml import etree

from flowsentinel.api import app
from flowsentinel.service import BadXML, validate, xml_diff

client = TestClient(app)
HAS_MODELS = os.path.exists("artifacts/codebert") and os.path.exists("artifacts/gnn_s0.npz")


def test_validate_rejects_bad_input():
    bad_inputs = ["", "   ", "<mule>",
                  '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><mule/>',
                  "<a/>" + " " * 1_100_000]
    for bad in bad_inputs:
        with pytest.raises(BadXML):
            validate(bad)
    validate("<mule/>")


def test_xml_diff_shows_only_the_change():
    a = ('<?xml version="1.0" encoding="UTF-8"?><mule xmlns="http://www.mulesoft.org/schema/mule/core">'
         '<flow name="f"><logger message="a"/></flow></mule>')
    diff = xml_diff(a, a.replace('message="a"', 'message="b"'))
    assert '-    <logger message="a"/>' in diff and '+    <logger message="b"/>' in diff


def test_api_health_and_rejection():
    assert client.get("/health").json() == {"status": "ok"}
    assert client.post("/analyze", json={"xml": "<!DOCTYPE x><mule/>"}).status_code == 422
    assert client.post("/review", json={"xml": ""}).status_code == 422


@pytest.mark.skipif(not HAS_MODELS, reason="trained models are not available")
def test_api_review_fixes_a_flow():
    from flowsentinel.injectors.faults import missing_timeout

    spec = importlib.util.spec_from_file_location("make_base_flows", Path("scripts/make_base_flows.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rng = random.Random(3)
    for i in range(1, 40):
        root = etree.fromstring(mod.build_flow(rng, i).encode("utf-8"))
        if missing_timeout(root, random.Random(1)) is not None:
            break
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode("utf-8")

    result = client.post("/review", json={"xml": xml, "summary": False}).json()
    assert "missing_timeout" in {f["fault"] for f in result["report"]["found"]}
    assert "missing_timeout" not in result["report"]["rule_faults_after"]
    assert "responseTimeout" in result["patched_xml"] and result["diff"]