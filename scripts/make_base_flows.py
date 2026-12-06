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
      xmlns:doc="http://www.mulesoft.org/schema/mule/documentation"
      xmlns:anypoint-mq="http://www.mulesoft.org/schema/mule/anypoint-mq"
      xmlns:salesforce="http://www.mulesoft.org/schema/mule/salesforce"
      xmlns:sap="http://www.mulesoft.org/schema/mule/sap"
      xmlns:batch="http://www.mulesoft.org/schema/mule/batch"
      xmlns:sftp="http://www.mulesoft.org/schema/mule/sftp"
      xmlns:vm="http://www.mulesoft.org/schema/mule/vm"
      xmlns:file="http://www.mulesoft.org/schema/mule/file"
      xmlns:os="http://www.mulesoft.org/schema/mule/os">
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
MQ_CFG = """  <anypoint-mq:config name="Anypoint_MQ_Config">
    <anypoint-mq:connection url="https://mq-us-east-1.anypoint.mulesoft.com/api/v1" clientId="${mq.client.id}" clientSecret="${mq.client.secret}">
      <reconnection>
        <reconnect count="3" frequency="2000"/>
      </reconnection>
    </anypoint-mq:connection>
  </anypoint-mq:config>
"""
SFDC_CFG = """  <salesforce:sfdc-config name="Salesforce_Config">
    <salesforce:basic-connection username="${sfdc.user}" password="${sfdc.password}" securityToken="${sfdc.token}">
      <reconnection>
        <reconnect count="3" frequency="2000"/>
      </reconnection>
    </salesforce:basic-connection>
  </salesforce:sfdc-config>
"""
SAP_CFG = """  <sap:sap-config name="SAP_Config">
    <sap:simple-connection-provider jcoAsHost="sap.example.com" jcoSysnr="00" jcoClient="100" jcoUser="${sap.user}" jcoPasswd="${sap.password}">
      <reconnection>
        <reconnect count="3" frequency="2000"/>
      </reconnection>
    </sap:simple-connection-provider>
  </sap:sap-config>
"""
SFTP_CFG = """  <sftp:config name="SFTP_Config">
    <sftp:connection host="sftp.example.com" port="22" username="${sftp.user}" password="${sftp.password}" knownHostsFile="${sftp.knownHosts}">
      <reconnection>
        <reconnect count="3" frequency="2000"/>
      </reconnection>
    </sftp:connection>
  </sftp:config>
"""
VM_CFG = """  <vm:config name="VM_Config">
    <vm:queues>
      <vm:queue queueName="internal-q"/>
    </vm:queues>
  </vm:config>
"""
FILE_CFG = """  <file:config name="File_Config">
    <file:connection workingDir="${app.home}/data"/>
  </file:config>
"""
OS_CFG = """  <os:object-store name="Object_store" persistent="true" entryTtl="1" entryTtlUnit="HOURS" maxEntries="1000"/>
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


def mq_publish():
    return '    <anypoint-mq:publish config-ref="Anypoint_MQ_Config" destination="orders-queue" doc:name="Publish"/>\n'


def mq_ack():
    return '    <anypoint-mq:ack config-ref="Anypoint_MQ_Config" ackToken="#[attributes.ackToken]" doc:name="Ack"/>\n'


def sfdc_query():
    return (
        '    <salesforce:query config-ref="Salesforce_Config" doc:name="Query">\n'
        "      <salesforce:salesforce-query>SELECT Id, Name FROM Account LIMIT 100</salesforce:salesforce-query>\n"
        "    </salesforce:query>\n"
    )


def sap_rfc():
    return '    <sap:sync-rfc config-ref="SAP_Config" key="BAPI_SALESORDER_CREATEFROMDAT2" doc:name="Sync RFC"/>\n'


def scatter_gather():
    return (
        '    <scatter-gather timeout="30000" doc:name="Scatter-Gather">\n'
        "      <route>\n"
        '        <logger level="INFO" message="route a" doc:name="Logger"/>\n'
        "      </route>\n"
        "      <route>\n"
        '        <logger level="INFO" message="route b" doc:name="Logger"/>\n'
        "      </route>\n"
        "    </scatter-gather>\n"
    )


def foreach():
    return (
        '    <foreach collection="#[payload.items]" doc:name="For Each">\n'
        '      <logger level="INFO" message="item" doc:name="Logger"/>\n'
        "    </foreach>\n"
    )


def parallel_foreach():
    return (
        '    <parallel-foreach collection="#[payload.items]" maxConcurrency="4" doc:name="Parallel For Each">\n'
        '      <logger level="INFO" message="item" doc:name="Logger"/>\n'
        "    </parallel-foreach>\n"
    )


def async_scope():
    return (
        '    <async doc:name="Async">\n'
        '      <logger level="INFO" message="async work" doc:name="Logger"/>\n'
        "    </async>\n"
    )


def try_scope():
    return (
        '    <try doc:name="Try">\n'
        '      <logger level="INFO" message="guarded" doc:name="Logger"/>\n'
        "      <error-handler>\n"
        '        <on-error-propagate type="ANY">\n'
        '          <logger level="ERROR" message="#[error.description]" doc:name="Logger"/>\n'
        "        </on-error-propagate>\n"
        "      </error-handler>\n"
        "    </try>\n"
    )


def batch_job(job_name):
    return (
        f'  <batch:job jobName="{job_name}" maxFailedRecords="0">\n'
        "    <batch:process-records>\n"
        '      <batch:step name="Step1">\n'
        '        <logger level="INFO" message="record" doc:name="Logger"/>\n'
        "      </batch:step>\n"
        "    </batch:process-records>\n"
        "  </batch:job>\n"
    )


def sftp_write():
    return '    <sftp:write config-ref="SFTP_Config" path="out/data.json" doc:name="Write"/>\n'


def vm_publish():
    return '    <vm:publish config-ref="VM_Config" queueName="internal-q" doc:name="Publish"/>\n'


def file_write():
    return '    <file:write config-ref="File_Config" path="out/data.json" mode="CREATE_NEW" doc:name="Write"/>\n'


def os_store():
    return '    <os:store key="#[correlationId]" objectStore="Object_store" doc:name="Store"/>\n'


def build_flow(rng, idx):
    name = f"flow{idx:02d}"
    trigger_kind = rng.choices(["http", "scheduler", "mq"], weights=[55, 25, 20])[0]
    pool = ["log", "var", "transform", "http", "retry", "db", "choice", "subflow",
            "mq_publish", "sfdc_query", "sap_rfc",
            "scatter", "foreach", "pforeach", "async", "try", "batch",
            "sftp_write", "vm_publish", "file_write", "os_store"]
    kinds = ["transform", rng.choice(["http", "retry"])] + rng.sample(pool, rng.randint(2, 4))
    rng.shuffle(kinds)

    body, tail, uses = [], [], set()
    for n, kind in enumerate(kinds):
        if kind == "log":
            body.append(logger(f"step {n}"))
        elif kind == "var":
            body.append(set_var())
        elif kind == "transform":
            body.append(transform(rng))
        elif kind == "http":
            body.append(http_request(rng))
            uses.add("http")
        elif kind == "retry":
            body.append(retry_request(rng))
            uses.add("http")
        elif kind == "db":
            body.append(db_select())
            uses.add("db")
        elif kind == "choice":
            body.append(choice())
        elif kind == "mq_publish":
            body.append(mq_publish())
            uses.add("mq")
        elif kind == "sfdc_query":
            body.append(sfdc_query())
            uses.add("sfdc")
        elif kind == "sap_rfc":
            body.append(sap_rfc())
            uses.add("sap")
        elif kind == "scatter":
            body.append(scatter_gather())
        elif kind == "foreach":
            body.append(foreach())
        elif kind == "pforeach":
            body.append(parallel_foreach())
        elif kind == "async":
            body.append(async_scope())
        elif kind == "try":
            body.append(try_scope())
        elif kind == "batch":
            body.append(f'    <batch:execute name="{name}_job" doc:name="Batch Execute"/>\n')
            tail.append(batch_job(f"{name}_job"))
        elif kind == "sftp_write":
            body.append(sftp_write())
            uses.add("sftp")
        elif kind == "vm_publish":
            body.append(vm_publish())
            uses.add("vm")
        elif kind == "file_write":
            body.append(file_write())
            uses.add("file")
        elif kind == "os_store":
            body.append(os_store())
            uses.add("os")
        elif kind == "subflow":
            sub = f"{name}_sub{n}"
            body.append(f'    <flow-ref name="{sub}" doc:name="Flow Reference"/>\n')
            tail.append(f'  <sub-flow name="{sub}">\n' + logger("in subflow") + "  </sub-flow>\n")

    if trigger_kind == "http":
        trigger = f'    <http:listener config-ref="HTTP_Listener_config" path="/{name}" doc:name="Listener"/>\n'
        uses.add("listener")
    elif trigger_kind == "mq":
        trigger = (
            '    <anypoint-mq:subscriber config-ref="Anypoint_MQ_Config" destination="orders-queue" '
            'acknowledgementMode="MANUAL" doc:name="Subscriber"/>\n'
        )
        uses.add("mq")
        body.append(mq_ack())
    else:
        trigger = (
            '    <scheduler doc:name="Scheduler">\n'
            "      <scheduling-strategy>\n"
            '        <fixed-frequency frequency="60000"/>\n'
            "      </scheduling-strategy>\n"
            "    </scheduler>\n"
        )

    cfg_table = [("listener", LISTENER_CFG), ("http", REQUEST_CFG), ("db", DB_CFG),
                 ("mq", MQ_CFG), ("sfdc", SFDC_CFG), ("sap", SAP_CFG),
                 ("sftp", SFTP_CFG), ("vm", VM_CFG), ("file", FILE_CFG), ("os", OS_CFG)]
    configs = "".join(cfg for key, cfg in cfg_table if key in uses)
    flow = f'  <flow name="{name}">\n' + trigger + "".join(body) + error_handler(rng) + "  </flow>\n"
    return HEADER + configs + flow + "".join(tail) + FOOTER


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