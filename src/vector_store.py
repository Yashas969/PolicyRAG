"""
Vector store module for the PolicyRAG project.

Handles embedding generation, FAISS index creation, and persistence.
"""

import logging
import os
import pickle
from typing import List, Tuple, Any, Dict

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VectorStore:
    """
    A wrapper around FAISS for storing and searching embeddings.
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        index_path: str = None,
        metadata_path: str = None
    ):
        """
        Initialize the VectorStore.

        Args:
            model_name: Name of the sentence-transformers model to use.
            index_path: Path to save/load the FAISS index. If None, index is not saved automatically.
            metadata_path: Path to save/load the metadata (list of dicts). If None, metadata is not saved automatically.
        """
        self.model_name = model_name
        self.index_path = index_path
        self.metadata_path = metadata_path

        logger.info(f"Loading embedding model: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.embedding_dim = self.model.get_sentence_embedding_dimension()
        logger.info(f"Embedding dimension: {self.embedding_dim}")

        # Initialize an empty index (we'll build it when we add vectors)
        self.index = faiss.IndexFlatIP(self.embedding_dim)  # Inner product (for cosine similarity with normalized vectors)
        self.metadata: List[Dict[str, Any]] = []  # List to store metadata for each vector

    def _normalize_embeddings(self, embeddings: np.ndarray) -> np.ndarray:
        """
        Normalize embeddings to unit length for cosine similarity via inner product.

        Args:
            embeddings: Array of shape (n_samples, embedding_dim).

        Returns:
            Normalized embeddings.
        """
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        # Avoid division by zero
        norms[norms == 0] = 1e-10
        return embeddings / norms

    def add_embeddings(
        self,
        embeddings: np.ndarray,
        metadata: List[Dict[str, Any]]
    ) -> None:
        """
        Add embeddings and associated metadata to the index.

        Args:
            embeddings: Array of shape (n_samples, embedding_dim).
            metadata: List of dictionaries, one per embedding, containing metadata.
        """
        if embeddings.shape[0] != len(metadata):
            raise ValueError("Number of embeddings must match number of metadata entries.")

        # Normalize embeddings for cosine similarity
        normalized_embeddings = self._normalize_embeddings(embeddings)

        # Add to FAISS index
        self.index.add(normalized_embeddings.astype('float32'))
        self.metadata.extend(metadata)

        logger.info(f"Added {len(embeddings)} embeddings to the index. Total vectors: {self.index.ntotal}")

    def search(
        self,
        query: str,
        top_k: int = 5
    ) -> Tuple[List[float], List[Dict[str, Any]]]:
        """
        Search for the top_k most similar vectors to the query.

        Args:
            query: The query text.
            top_k: Number of results to return.

        Returns:
            Tuple of (scores, metadata_list) for the top_k results.
        """
        if self.index.ntotal == 0:
            logger.warning("Index is empty. Cannot perform search.")
            return [], []

        # Generate embedding for the query
        query_embedding = self.model.encode([query], convert_to_numpy=True)
        # Normalize the query embedding
        query_embedding = self._normalize_embeddings(query_embedding)

        # Search the index
        scores, indices = self.index.search(query_embedding.astype('float32'), top_k)

        # Map indices to metadata
        results_metadata = []
        for idx in indices[0]:
            if idx < len(self.metadata):
                results_metadata.append(self.metadata[idx])
            else:
                logger.warning(f"Index {idx} out of range for metadata of length {len(self.metadata)}.")
                results_metadata.append({})  # Return empty dict for out-of-range

        return scores[0].tolist(), results_metadata

    def save(self, index_path: str = None, metadata_path: str = None) -> None:
        """
        Save the FAISS index and metadata to disk.

        Args:
            index_path: Path to save the FAISS index. If None, uses the instance's index_path.
            metadata_path: Path to save the metadata. If None, uses the instance's metadata_path.
        """
        index_path = index_path or self.index_path
        metadata_path = metadata_path or self.metadata_path

        if index_path is not None:
            # Ensure directory exists
            os.makedirs(os.path.dirname(index_path), exist_ok=True)
            faiss.write_index(self.index, index_path)
            logger.info(f"FAISS index saved to {index_path}")

        if metadata_path is not None:
            os.makedirs(os.path.dirname(metadata_path), exist_ok=True)
            with open(metadata_path, 'wb') as f:
                pickle.dump(self.metadata, f)
            logger.info(f"Metadata saved to {metadata_path}")

    def load(self, index_path: str = None, metadata_path: str = None) -> None:
        """
        Load the FAISS index and metadata from disk.

        Args:
            index_path: Path to load the FAISS index from. If None, uses the instance's index_path.
            metadata_path: Path to load the metadata from. If None, uses the instance's metadata_path.
        """
        index_path = index_path or self.index_path
        metadata_path = metadata_path or self.metadata_path

        if index_path is not None and os.path.exists(index_path):
            self.index = faiss.read_index(index_path)
            logger.info(f"FAISS index loaded from {index_path}")
        else:
            logger.warning(f"Index file not found at {index_path}. Index remains empty.")

        if metadata_path is not None and os.path.exists(metadata_path):
            with open(metadata_path, 'rb') as f:
                self.metadata = pickle.load(f)
            logger.info(f"Metadata loaded from {metadata_path}")
        else:
            logger.warning(f"Metadata file not found at {metadata_path}. Metadata remains empty.")


if __name__ == "__main__":
    # Example usage
    vs = VectorStore()
    # Dummy data
    texts = ["This is a test document.", "Another test document."]
    embeddings = vs.model.encode(texts)
    metadata = [{"text": t, "id": i} for i, t in enumerate(texts)]
    vs.add_embeddings(embeddings, metadata)
    scores, meta = vs.search("test", top_k=2)
    print(f"Scores: {scores}")
    print(f"Metadata: {meta}")
    # Save and load example
    vs.save("data/vector_store/test.index", "data/vector_store/test_metadata.pkl")
    vs2 = VectorStore()
    vs2.load("data/vector_store/test.index", "data/vector_store/test_metadata.pkl")
    scores2, meta2 = vs2.search("test", top_k=2)
    print(f"Loaded scores: {scores2}")
    print(f"Loaded metadata: {meta2}")