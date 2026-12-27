from flowsentinel.rag.kb import build_docs
from flowsentinel.rag.retriever import Retriever


def test_fault_filter_only_returns_that_fault():
    hits = Retriever(build_docs(), dense=False).search("redelivered again", k=3, fault="mq_missing_ack")
    assert hits and all(h["fault"] == "mq_missing_ack" for h in hits)