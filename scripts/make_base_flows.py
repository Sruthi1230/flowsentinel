"""Generate clean (fault-free) Mule 4 flows from random components."""
import argparse
import random
from pathlib import Path

from lxml import etree

HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<mule xmlns="http://www.mulesoft.org/schema/mule/core"
      xmlns:http="http://www.mulesoft.org/schema/mule/http"
      xmlns:ee="http://www.mulesoft.org/schema/mule/ee/core"
      xmlns:db="http://www.mulesoft.org/schema/mule/db"
      xmlns:doc="http://www.mulesoft.org/schema/mule/documentation">
"""
FOOTER = "</mule>\n"
FIELDS = ["orderId", "customerId", "amount", "currency", "status", "createdAt", "email", "region"]
PATHS = ["/v1/orders", "/v1/customers", "/v2/invoices", "/v1/shipments"]

LISTENER_CFG = """  <http:listener-config name="HTTP_Listener_config">
    <http:listener-connection host="0.0.0.0" port="8081"/>
  </http:listener-config>
"""
REQUEST_CFG = """  <http:request-config name="HTTP_Request_config">
    <http:request-connection host="api.example.com" port="443" protocol="HTTPS">
      <reconnection>
        <reconnect count="3" frequency="2000"/>
      </reconnection>
    </http:request-connection>
  </http:request-config>
"""
DB_CFG = """  <db:config name="Database_Config">
    <db:my-sql-connection host="localhost" port="3306" user="${db.user}" password="${db.password}" database="shop"/>
  </db:config>
"""


def logger(msg="Processing"):
    return f'    <logger level="INFO" message="{msg}" doc:name="Logger"/>\n'


def set_var():
    return '    <set-variable variableName="correlation" value="#[correlationId]" doc:name="Set Variable"/>\n'


def transform(rng):
    src = rng.sample(FIELDS, 3)
    mapping = ",\n".join(f"  {f}: payload.{f}" for f in src)
    return (
        f'    <ee:transform doc:name="Transform Message" doc:description="input: {",".join(src)}">\n'
        "      <ee:message>\n"
        "        <ee:set-payload><![CDATA[%dw 2.0\n"
        "output application/json\n"
        "---\n"
        "{\n" + mapping + "\n}]]></ee:set-payload>\n"
        "      </ee:message>\n"
        "    </ee:transform>\n"
    )


def http_request(rng):
    return (
        '    <http:request method="POST" config-ref="HTTP_Request_config" '
        f'path="{rng.choice(PATHS)}" responseTimeout="{rng.choice([10000, 15000, 30000])}" doc:name="Request"/>\n'
    )


def retry_request(rng):
    inner = http_request(rng).replace("    <http", "      <http")
    return (
        '    <until-successful maxRetries="3" millisBetweenRetries="2000" doc:name="Until Successful">\n'
        + inner
        + "    </until-successful>\n"
    )


def db_select():
    return (
        '    <db:select config-ref="Database_Config" doc:name="Select">\n'
        "      <db:sql>SELECT * FROM orders</db:sql>\n"
        "    </db:select>\n"
    )


def choice():
    return (
        '    <choice doc:name="Choice">\n'
        '      <when expression="#[payload.amount &gt; 1000]">\n'
        '        <logger level="INFO" message="High value" doc:name="Logger"/>\n'
        "      </when>\n"
        "      <otherwise>\n"
        '        <logger level="INFO" message="Standard" doc:name="Logger"/>\n'
        "      </otherwise>\n"
        "    </choice>\n"
    )


def error_handler(rng):
    kind = rng.choice(["on-error-propagate", "on-error-continue"])
    return (
        "    <error-handler>\n"
        f'      <{kind} type="ANY">\n'
        '        <logger level="ERROR" message="#[error.description]" doc:name="Logger"/>\n'
        f"      </{kind}>\n"
        "    </error-handler>\n"
    )


def build_flow(rng, idx):
    name = f"flow{idx:02d}"
    http_trigger = rng.random() < 0.7
    pool = ["log", "var", "transform", "http", "retry", "db", "choice", "subflow"]
    kinds = ["transform", rng.choice(["http", "retry"])] + rng.sample(pool, rng.randint(1, 3))
    rng.shuffle(kinds)

    body, subflows = [], []
    uses_http = uses_db = False
    for n, kind in enumerate(kinds):
        if kind == "log":
            body.append(logger(f"step {n}"))
        elif kind == "var":
            body.append(set_var())
        elif kind == "transform":
            body.append(transform(rng))
        elif kind == "http":
            body.append(http_request(rng))
            uses_http = True
        elif kind == "retry":
            body.append(retry_request(rng))
            uses_http = True
        elif kind == "db":
            body.append(db_select())
            uses_db = True
        elif kind == "choice":
            body.append(choice())
        elif kind == "subflow":
            sub = f"{name}_sub{n}"
            body.append(f'    <flow-ref name="{sub}" doc:name="Flow Reference"/>\n')
            subflows.append(f'  <sub-flow name="{sub}">\n' + logger("in subflow") + "  </sub-flow>\n")

    if http_trigger:
        trigger = f'    <http:listener config-ref="HTTP_Listener_config" path="/{name}" doc:name="Listener"/>\n'
    else:
        trigger = (
            '    <scheduler doc:name="Scheduler">\n'
            "      <scheduling-strategy>\n"
            '        <fixed-frequency frequency="60000"/>\n'
            "      </scheduling-strategy>\n"
            "    </scheduler>\n"
        )
    configs = (LISTENER_CFG if http_trigger else "") + (REQUEST_CFG if uses_http else "") + (DB_CFG if uses_db else "")
    flow = f'  <flow name="{name}">\n' + trigger + "".join(body) + error_handler(rng) + "  </flow>\n"
    return HEADER + configs + flow + "".join(subflows) + FOOTER


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=20)
    ap.add_argument("--out", default="data/raw_flows")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(1, args.count + 1):
        xml = build_flow(rng, i)
        etree.fromstring(xml.encode("utf-8"))  # raises if the XML is malformed
        (out / f"flow{i:02d}.xml").write_text(xml, encoding="utf-8")
    print(f"Wrote {args.count} flows to {out}")


if __name__ == "__main__":
    main()