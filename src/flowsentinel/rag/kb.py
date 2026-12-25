"""Turn the seed into documents (3 incidents + 1 runbook per fault) and evaluation queries."""
from flowsentinel.rag.kb_seed import SEED


def build_docs():
    docs = []
    for fault, e in SEED.items():
        title = fault.replace("_", " ")
        for i, symptom in enumerate(e["incidents"]):
            docs.append({"id": f"{fault}-inc{i}", "fault": fault, "kind": "incident",
                         "text": f"{symptom} Root cause: {e['cause']} Fix: {e['fix']}",
                         "cause": e["cause"], "fix": e["fix"], "prevention": e["prevention"]})
        docs.append({"id": f"{fault}-runbook", "fault": fault, "kind": "runbook",
                     "text": f"Runbook for {title}. {e['cause']} Fix: {e['fix']} Prevention: {e['prevention']}",
                     "cause": e["cause"], "fix": e["fix"], "prevention": e["prevention"]})
    return docs


def eval_queries():
    return [{"fault": f, "query": q} for f, e in SEED.items() for q in e["queries"]]