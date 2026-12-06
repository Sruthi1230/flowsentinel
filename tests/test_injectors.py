import random

from lxml import etree

from flowsentinel.injectors.faults import (
    find_all, hardcoded_credentials, mq_missing_ack, sfdc_unbounded_query,
)
from flowsentinel.parser.mule_parser import parse_flow

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<mule xmlns="http://www.mulesoft.org/schema/mule/core"
      xmlns:anypoint-mq="http://www.mulesoft.org/schema/mule/anypoint-mq"
      xmlns:salesforce="http://www.mulesoft.org/schema/mule/salesforce"
      xmlns:doc="http://www.mulesoft.org/schema/mule/documentation">
  <salesforce:sfdc-config name="SF">
    <salesforce:basic-connection username="u" password="${sfdc.password}"/>
  </salesforce:sfdc-config>
  <flow name="f1">
    <anypoint-mq:subscriber config-ref="MQ" destination="q" acknowledgementMode="MANUAL"/>
    <salesforce:query config-ref="SF">
      <salesforce:salesforce-query>SELECT Id FROM Account LIMIT 100</salesforce:salesforce-query>
    </salesforce:query>
    <anypoint-mq:ack config-ref="MQ" ackToken="#[attributes.ackToken]"/>
  </flow>
</mule>"""


def _root():
    return etree.fromstring(SAMPLE.encode("utf-8"))


def test_mq_missing_ack():
    root = _root()
    assert mq_missing_ack(root, random.Random(1)) == "f1"
    assert find_all(root, "ack") == []


def test_sfdc_unbounded_query():
    root = _root()
    assert sfdc_unbounded_query(root, random.Random(1)) == "f1"
    assert "LIMIT" not in find_all(root, "salesforce-query")[0].text


def test_hardcoded_credentials():
    root = _root()
    assert hardcoded_credentials(root, random.Random(1)) == "SF"
    assert "${" not in find_all(root, "basic-connection")[0].get("password")


def test_connector_nodes_parse(tmp_path):
    p = tmp_path / "mq.xml"
    p.write_text(SAMPLE, encoding="utf-8")
    graph = parse_flow(p).graph
    types = {d["type"] for _, d in graph.nodes(data=True)}
    categories = {d["category"] for _, d in graph.nodes(data=True)}
    assert {"subscriber", "ack", "query"} <= types
    assert "config" in categories