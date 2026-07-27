"""
RAG layer over the spec/module documentation.

Uses ChromaDB with its built-in local embedding model (sentence-transformers
all-MiniLM-L6-v2) - free, no API key required, runs fully on-device.

Each spec doc in data/spec_docs/ is indexed as one chunk (they're already
short, module-scoped descriptions, so no further splitting is needed).
Each chunk is tagged with metadata: {"module": "<filename without extension>"}
so we can retrieve either by semantic similarity or by exact module name.
"""

import os
import chromadb

SPEC_DOCS_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "spec_docs")

_client = chromadb.Client()  # in-memory, rebuilt each run - fine for our use case
_collection = _client.get_or_create_collection(name="uvm_spec_docs")

_index_built = False


def build_index() -> None:
    """Load all .txt files from data/spec_docs/ and index them in Chroma."""
    global _index_built
    if _index_built:
        return

    ids, documents, metadatas = [], [], []

    for filename in sorted(os.listdir(SPEC_DOCS_DIR)):
        if not filename.endswith(".txt"):
            continue

        module_name = filename[:-4]  # strip ".txt"
        filepath = os.path.join(SPEC_DOCS_DIR, filename)

        with open(filepath, "r") as f:
            text = f.read()

        ids.append(module_name)
        documents.append(text)
        metadatas.append({"module": module_name})

    _collection.add(ids=ids, documents=documents, metadatas=metadatas)
    _index_built = True


def retrieve_spec(query: str, n_results: int = 1) -> list[dict]:
    """
    Retrieve the most relevant spec chunk(s) for a given query
    (e.g. an assertion message, module name, or free-text question).

    Returns a list of {"module": str, "text": str, "distance": float}.
    """
    build_index()

    results = _collection.query(query_texts=[query], n_results=n_results)

    output = []
    for doc, meta, dist in zip(
        results["documents"][0], results["metadatas"][0], results["distances"][0]
    ):
        output.append({"module": meta["module"], "text": doc, "distance": dist})
    return output


def retrieve_spec_by_exact_module(module_name: str) -> str | None:
    """
    Retrieve a spec doc by exact module filename match (no embedding needed).
    Useful when we already know the leaf module name from a component_path.
    """
    build_index()
    result = _collection.get(ids=[module_name])
    if result["documents"]:
        return result["documents"][0]
    return None


if __name__ == "__main__":
    # Quick manual sanity check
    print("--- Semantic query: 'wr_ptr overflow FIFO full flag' ---")
    for r in retrieve_spec("wr_ptr overflow FIFO full flag", n_results=2):
        print(f"  module={r['module']}  distance={r['distance']:.4f}")

    print("\n--- Semantic query: 'PLL clock lock timeout' ---")
    for r in retrieve_spec("PLL clock lock timeout", n_results=2):
        print(f"  module={r['module']}  distance={r['distance']:.4f}")

    print("\n--- Exact lookup: 'u_fifo' ---")
    text = retrieve_spec_by_exact_module("u_fifo")
    print(text[:150] + "...")