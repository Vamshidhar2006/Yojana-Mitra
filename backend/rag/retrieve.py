
"""Semantic search over the existing Yojana Mitra ChromaDB collection."""

import sys
from pathlib import Path

import chromadb

BASE_DIR = Path(__file__).resolve().parents[2]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.rag.embeddings import create_embeddings


CHROMA_PATH = BASE_DIR / "data" / "chroma"
COLLECTION_NAME = "yojana_schemes"

# Connect to the existing database. Do not recreate or delete it.
client = chromadb.PersistentClient(path=str(CHROMA_PATH))
collection = client.get_collection(name=COLLECTION_NAME)


def search_schemes(query, top_k=5):
    """
    Search the existing scheme collection using semantic similarity.

    Args:
        query: User's search query.
        top_k: Maximum number of results to return.

    Returns:
        ChromaDB query results, preserving the original result structure.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise ValueError("top_k must be a positive integer.")

    if collection.count() == 0:
        return {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }

    # Avoid requesting more records than the collection contains.
    result_count = min(top_k, collection.count())

    # Convert the query into an embedding.
    embedding_result = create_embeddings([query])

    if embedding_result is None or len(embedding_result) == 0:
        raise ValueError("Embedding generation returned no results.")

    query_embedding = embedding_result[0]

    # Support both NumPy arrays and ordinary Python lists.
    if hasattr(query_embedding, "tolist"):
        query_embedding = query_embedding.tolist()
    else:
        query_embedding = list(query_embedding)

    # Search ChromaDB without modifying the stored collection.
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=result_count,
        include=["documents", "metadatas", "distances"],
    )

    return results


if __name__ == "__main__":
    query = "scholarship schemes for students in Telangana"

    try:
        results = search_schemes(query, top_k=5)

        print("\nSearch results:\n")

        documents = results.get("documents") or [[]]
        metadatas = results.get("metadatas") or [[]]
        distances = results.get("distances") or [[]]

        found_documents = documents[0] if documents else []

        if not found_documents:
            print("No matching schemes found.")
        else:
            for i, document in enumerate(found_documents):
                metadata = (
                    metadatas[0][i]
                    if metadatas and metadatas[0] and i < len(metadatas[0])
                    else {}
                )

                distance = (
                    distances[0][i]
                    if distances and distances[0] and i < len(distances[0])
                    else None
                )

                print(f"Result {i + 1}")
                print("Scheme:", metadata.get("scheme_name", "Not available"))
                print("State:", metadata.get("state", "Not available"))
                print("Category:", metadata.get("category", "Not available"))
                print(
                    "Source:",
                    metadata.get("official_source_url", "Not available"),
                )

                if distance is not None:
                    print("Distance:", distance)

                print("Document:", (document or "")[:300], "...")
                print("-" * 70)

    except Exception as exc:
        print(f"Search failed: {exc}")
