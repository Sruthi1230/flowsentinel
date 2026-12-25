from flowsentinel.injectors.registry import ALL_INJECTORS
from flowsentinel.rag.kb import build_docs, eval_queries
from flowsentinel.rag.kb_seed import SEED
from flowsentinel.rag.retriever import BM25


def test_every_fault_has_knowledge_base_entries():
    assert set(SEED) == set(ALL_INJECTORS)  # a new fault must get a KB entry too
    for fault, e in SEED.items():
        assert len(e["incidents"]) >= 3 and len(e["queries"]) >= 3, fault


def test_document_and_query_counts():
    assert len(build_docs()) == len(SEED) * 4
    assert len(eval_queries()) == len(SEED) * 3


def test_bm25_ranks_matching_document_first():
    docs = ["messages are redelivered because they are never acknowledged",
            "heap error after querying a large object",
            "password written in plain text"]
    bm = BM25(docs)
    assert int(bm.scores("same message redelivered again").argmax()) == 0
    assert int(bm.scores("plain text password").argmax()) == 2