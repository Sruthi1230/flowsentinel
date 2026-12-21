from lxml import etree

from flowsentinel.code_model.rules import rule_labels
from flowsentinel.code_model.snippets import extract_snippets
from flowsentinel.code_model.synth import make_records

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<mule xmlns="http://www.mulesoft.org/schema/mule/core"
      xmlns:ee="http://www.mulesoft.org/schema/mule/ee/core"
      xmlns:doc="http://www.mulesoft.org/schema/mule/documentation"
      xmlns:salesforce="http://www.mulesoft.org/schema/mule/salesforce"
      xmlns:db="http://www.mulesoft.org/schema/mule/db">
  <flow name="f1">
    <ee:transform doc:description="input: a,b">
      <ee:message><ee:set-payload><![CDATA[%dw 2.0
output application/json
---
{ a: payload.a, b: payload.b }]]></ee:set-payload></ee:message>
    </ee:transform>
    <salesforce:query config-ref="SF"><salesforce:salesforce-query>SELECT Id FROM Account LIMIT 10</salesforce:salesforce-query></salesforce:query>
    <db:select config-ref="DB"><db:sql>SELECT * FROM orders</db:sql></db:select>
  </flow>
</mule>"""


def test_generator_labels_agree_with_rules():
    recs = make_records(300, seed=1)
    assert len(recs) > 300
    for r in recs:
        assert rule_labels(r["text"]) == (r["schema_mismatch"], r["sfdc_unbounded_query"]), r


def test_clean_snippets_are_unique():
    recs = make_records(300, seed=2)
    clean = [r["text"] for r in recs if not r["schema_mismatch"] and not r["sfdc_unbounded_query"]]
    assert len(clean) == len(set(clean))


def test_extract_snippets():
    snips = extract_snippets(etree.fromstring(SAMPLE.encode("utf-8")))
    assert [s["kind"] for s in snips] == ["transform", "soql", "sql"]
    assert snips[0]["text"].startswith("DATAWEAVE | input: a,b | %dw 2.0 output application/json ---")
    assert rule_labels(snips[0]["text"]) == (0, 0)