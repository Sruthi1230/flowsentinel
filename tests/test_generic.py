import random

from lxml import etree

from flowsentinel.injectors.registry import ALL_INJECTORS
from flowsentinel.novelty import lint
from flowsentinel.parser.mule_parser import (
    CATEGORIES, FEATURE_DIM, HASH_BUCKETS, HASH_OFFSET, N_TYPES, parse_flow,
)

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<mule xmlns="http://www.mulesoft.org/schema/mule/core"
      xmlns:kafka="http://www.mulesoft.org/schema/mule/kafka"
      xmlns:batch="http://www.mulesoft.org/schema/mule/batch">
  <kafka:producer-config name="K" bootstrapServers="b:9092" password="hunter2"/>
  <flow name="f1">
    <kafka:poll config-ref="K" topic="t"/>
    <scatter-gather timeout="30000"><route><logger message="a"/></route></scatter-gather>
    <parallel-foreach maxConcurrency="4"><logger message="b"/></parallel-foreach>
  </flow>
  <batch:job jobName="j" maxFailedRecords="0"/>
</mule>"""


def _root():
    return etree.fromstring(SAMPLE.encode("utf-8"))


def test_unknown_connector_still_gets_features(tmp_path):
    p = tmp_path / "k.xml"
    p.write_text(SAMPLE, encoding="utf-8")
    fg = parse_flow(p)
    assert fg.x.shape[1] == FEATURE_DIM
    poll = next(i for i, d in fg.graph.nodes(data=True) if d["tag"] == "poll")
    assert fg.graph.nodes[poll]["type"] == "other"
    assert fg.graph.nodes[poll]["category"] == "operation"
    assert fg.x[poll, N_TYPES + CATEGORIES.index("operation")] == 1.0
    assert fg.x[poll, HASH_OFFSET:HASH_OFFSET + HASH_BUCKETS].sum() == 1.0


def test_lint_finds_secret_in_unknown_connector():
    assert "literal_secret" in {f["rule"] for f in lint(_root())}


def test_new_injectors():
    for name, where in [("scatter_gather_no_timeout", "f1"),
                        ("parallel_foreach_unbounded", "f1"),
                        ("batch_unlimited_failures", "j")]:
        assert ALL_INJECTORS[name](_root(), random.Random(1)) == where


def test_registry_has_core_extra_and_plugin():
    assert len(ALL_INJECTORS) >= 18
    assert "payload_logging" in ALL_INJECTORS