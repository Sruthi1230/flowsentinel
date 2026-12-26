"""Ask the knowledge base about a symptom in plain words."""
import sys

from flowsentinel.rag.kb import build_docs
from flowsentinel.rag.retriever import Retriever


def main():
    query = " ".join(sys.argv[1:]) or "messages keep coming back from the queue"
    for h in Retriever(build_docs()).search(query, k=3):
        print(f"{h['rank']}. [{h['fault']}] {h['text'].split(' Root cause:')[0]}\n   fix: {h['fix']}")


if __name__ == "__main__":
    main()