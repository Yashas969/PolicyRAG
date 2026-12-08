"""
Baseline semantic retriever for the PolicyRAG project.

This module provides a function to retrieve relevant document chunks
based on semantic similarity using a pre-built FAISS index.
"""

import logging
import os
from typing import List, Dict, Any

from .vector_store import VectorStore

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def retrieve(
    query: str,
    top_k: int = 5,
    index_path: str = "data/vector_store/faiss.index",
    metadata_path: str = "data/vector_store/metadata.pkl"
) -> List[Dict[str, Any]]:
    """
    Retrieve the top_k most relevant chunks for a given query.

    Args:
        query: The query text.
        top_k: Number of results to return.
        index_path: Path to the saved FAISS index.
        metadata_path: Path to the saved metadata.

    Returns:
        A list of dictionaries, each representing a retrieved chunk with:
            - rank: int (1-based)
            - similarity_score: float
            - policy_id: str
            - title: str
            - version: str
            - effective_date: str
            - access_level: str
            - text: str
    """
    # Check if the index and metadata files exist
    if not os.path.exists(index_path):
        logger.error(f"FAISS index not found at {index_path}")
        return []
    if not os.path.exists(metadata_path):
        logger.error(f"Metadata not found at {metadata_path}")
        return []

    # Load the vector store
    vector_store = VectorStore(index_path=index_path, metadata_path=metadata_path)
    vector_store.load(index_path, metadata_path)

    if vector_store.index.ntotal == 0:
        logger.warning("Vector store index is empty.")
        return []

    # Perform search
    scores, metadata_list = vector_store.search(query, top_k=top_k)

    # Format results
    results = []
    for rank, (score, meta) in enumerate(zip(scores, metadata_list), start=1):
        # Extract required fields from metadata, providing defaults if missing
        result = {
            "rank": rank,
            "similarity_score": float(score),
            "policy_id": meta.get("policy_id", "UNKNOWN"),
            "title": meta.get("title", "UNKNOWN"),
            "version": meta.get("version", "UNKNOWN"),
            "effective_date": meta.get("effective_date", "UNKNOWN"),
            "access_level": meta.get("access_level", "UNKNOWN"),
            "text": meta.get("text", "")
        }
        results.append(result)

    logger.info(f"Retrieved {len(results)} results for query: '{query}'")
    return results


if __name__ == "__main__":
    # Example usage (requires a built index)
    # This is just for demonstration; in practice, you would build the index first.
    import sys
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = "What is the current remote work policy?"

    try:
        results = retrieve(query, top_k=3)
        print(f"\nQUERY:\n{query}\n")
        for res in results:
            print(f"RESULT {res['rank']}")
            print(f"Policy: {res['policy_id']}")
            print(f"Title: {res['title']}")
            print(f"Version: {res['version']}")
            print(f"Effective: {res['effective_date']}")
            print(f"Access Level: {res['access_level']}")
            print(f"Score: {res['similarity_score']:.4f}")
            print(f"Text:\n{res['text'][:200]}...")  # Print first 200 chars of text
            print("-" * 80)
    except Exception as e:
        logger.error(f"Error during retrieval: {e}")