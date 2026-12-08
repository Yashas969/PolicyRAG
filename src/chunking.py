"""
Document chunking module for the PolicyRAG project.

This module provides functions to split text into chunks with configurable
size and overlap, suitable for preparing documents for embedding and retrieval.
"""

import logging
import re
from typing import List, Tuple

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def chunk_text(
    text: str,
    chunk_size: int = 500,
    overlap: int = 100
) -> List[str]:
    """
    Split text into chunks of approximately `chunk_size` words with `overlap` words overlap.

    Args:
        text: The input text to be chunked.
        chunk_size: Target number of words per chunk (default: 500).
        overlap: Number of words to overlap between consecutive chunks (default: 100).

    Returns:
        A list of text chunks.
    """
    if not text:
        logger.warning("Received empty text for chunking.")
        return []

    # Split text into words (simple whitespace splitting)
    words = text.split()
    total_words = len(words)

    if total_words <= chunk_size:
        logger.debug(f"Text length ({total_words} words) is less than chunk size ({chunk_size}). Returning as single chunk.")
        return [text]

    chunks = []
    start = 0

    while start < total_words:
        end = min(start + chunk_size, total_words)
        chunk_words = words[start:end]
        chunk = " ".join(chunk_words)
        chunks.append(chunk)

        # Move start forward by (chunk_size - overlap) for next chunk
        start += chunk_size - overlap

        # Ensure we don't get stuck if overlap >= chunk_size
        if chunk_size - overlap <= 0:
            logger.warning("Overlap must be less than chunk size to avoid infinite loop. Adjusting overlap.")
            overlap = chunk_size // 2  # Reset to a reasonable value
            start += chunk_size - overlap

    logger.info(f"Created {len(chunks)} chunks from text of {total_words} words (chunk_size={chunk_size}, overlap={overlap}).")
    return chunks


def chunk_document(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
    """
    Convenience function to chunk a document's text.

    Args:
        text: The document text.
        chunk_size: Target number of words per chunk.
        overlap: Number of words to overlap between chunks.

    Returns:
        List of text chunks.
    """
    return chunk_text(text, chunk_size, overlap)


if __name__ == "__main__":
    # Example usage
    sample_text = "This is a sample text. " * 200  # Create a text of about 400 words
    chunks = chunk_text(sample_text, chunk_size=50, overlap=10)
    print(f"Number of chunks: {len(chunks)}")
    for i, chunk in enumerate(chunks[:3]):  # Print first 3 chunks
        print(f"Chunk {i+1}: {chunk[:100]}...")