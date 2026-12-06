from flowsentinel.parser.mule_parser import FEATURE_DIM, FEATURE_INDEX, parse_flow

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<mule xmlns="http://www.mulesoft.org/schema/mule/core"
      xmlns:http="http://www.mulesoft.org/schema/mule/http">
  <http:request-config name="Req">
    <http:request-connection host="x.com">
      <reconnection><reconnect count="3" frequency="2000"/></reconnection>
    </http:request-connection>
  </http:request-config>
  <flow name="f1">
    <http:request config-ref="Req" path="/a" responseTimeout="1000"/>
    <error-handler><on-error-propagate type="ANY"><logger message="x"/></on-error-propagate></error-handler>
  </flow>
</mule>"""


def _load(tmp_path):
    p = tmp_path / "a.xml"
    p.write_text(SAMPLE, encoding="utf-8")
    return parse_flow(p)


def test_node_types_and_shapes(tmp_path):
    fg = _load(tmp_path)
    types = {d["type"] for _, d in fg.graph.nodes(data=True)}
    assert {"flow", "request", "error-handler", "reconnect"} <= types
    n = fg.graph.number_of_nodes()
    assert fg.x.shape == (n, FEATURE_DIM)
    assert fg.adj.shape == (n, n)


def test_ref_edge_and_timeout_feature(tmp_path):
    fg = _load(tmp_path)
    assert "ref" in [d["kind"] for _, _, d in fg.graph.edges(data=True)]
    req = next(i for i, d in fg.graph.nodes(data=True) if d["type"] == "request")
    assert fg.x[req, FEATURE_INDEX["has_timeout"]] == 1.0