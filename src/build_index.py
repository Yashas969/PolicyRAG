"""
Document ingestion and indexing pipeline for the PolicyRAG project.

This script loads policy documents, extracts metadata, creates chunks,
generates embeddings, builds a FAISS index, and saves the artifacts.
"""

import logging
import os
import re
from typing import List, Dict, Any, Tuple

from .chunking import chunk_text
from .vector_store import VectorStore

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_policy_file(file_path: str) -> Tuple[Dict[str, Any], str]:
    """
    Parse a policy file to extract metadata and content.

    Expects the file to start with YAML frontmatter between '---' lines.

    Example:
        ---
        id: POL001
        title: Data Privacy Policy
        version: 1.0
        date: 2026-01-15
        category: Privacy
        ---

        # Policy content...

    Args:
        file_path: Path to the policy file.

    Returns:
        Tuple of (metadata_dict, content_string).
        If frontmatter is not found, returns a metadata dict with default values and the entire file as content.
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        logger.error(f"Failed to read file {file_path}: {e}")
        # Return default metadata
        return {
            "policy_id": "UNKNOWN",
            "title": "UNKNOWN",
            "version": "0.0",
            "effective_date": "1970-01-01",
            "access_level": "UNKNOWN",
            "is_current": False
        }, ""

    # Determine if the file is in the current directory
    is_current = "policies/current" in file_path.replace("\\", "/")

    # Check for frontmatter delimiters
    if content.startswith('---'):
        # Find the end of the frontmatter
        end_match = re.search(r'\n---\n', content)
        if end_match:
            frontmatter = content[3:end_match.start()]
            policy_content = content[end_match.end():]

            # Parse frontmatter (simple key-value parsing)
            metadata = {}
            for line in frontmatter.split('\n'):
                line = line.strip()
                if not line:
                    continue
                if ':' in line:
                    key, value = line.split(':', 1)
                    key = key.strip()
                    value = value.strip()
                    metadata[key] = value

            # Map to expected fields
            raw_status = metadata.get("status", "Active" if is_current else "Superseded").strip()
            raw_access = metadata.get("access_level", metadata.get("category", "Employee")).strip()
            
            parsed_metadata = {
                "policy_id": metadata.get("id", "UNKNOWN").strip(),
                "title": metadata.get("title", "UNKNOWN").strip(),
                "department": metadata.get("department", "General").strip(),
                "version": metadata.get("version", "0.0").strip(),
                "effective_date": metadata.get("effective_date", metadata.get("date", "1970-01-01")).strip(),
                "status": raw_status,
                "access_level": raw_access,
                "category": metadata.get("category", metadata.get("department", "General")).strip(),
                "is_current": is_current and raw_status.lower() != "superseded"
            }
            return parsed_metadata, policy_content.strip()
        else:
            logger.warning(f"Frontmatter start without end in {file_path}. Treating entire file as content.")
            return {
                "policy_id": "UNKNOWN",
                "title": "UNKNOWN",
                "department": "General",
                "version": "0.0",
                "effective_date": "1970-01-01",
                "status": "Active" if is_current else "Superseded",
                "access_level": "Employee",
                "category": "General",
                "is_current": is_current
            }, content
    else:
        logger.warning(f"No frontmatter found in {file_path}. Treating entire file as content.")
        return {
            "policy_id": "UNKNOWN",
            "title": "UNKNOWN",
            "department": "General",
            "version": "0.0",
            "effective_date": "1970-01-01",
            "status": "Active" if is_current else "Superseded",
            "access_level": "Employee",
            "category": "General",
            "is_current": is_current
        }, content


def load_policy_documents(policies_dir: str = "policies") -> List[Tuple[Dict[str, Any], str]]:
    """
    Load all policy documents from the policies directory and subdirectories.

    Args:
        policies_dir: Root directory containing policy files.

    Returns:
        List of tuples (metadata, content) for each policy file.
    """
    policy_files = []
    for root, dirs, files in os.walk(policies_dir):
        for file in files:
            if file.endswith(".md"):
                policy_files.append(os.path.join(root, file))

    logger.info(f"Found {len(policy_files)} policy files in {policies_dir}.")

    documents = []
    for file_path in policy_files:
        metadata, content = parse_policy_file(file_path)
        if not content:
            logger.warning(f"No content extracted from {file_path}. Skipping.")
            continue
        documents.append((metadata, content))
        logger.debug(f"Loaded policy: {metadata.get('policy_id', 'UNKNOWN')} from {file_path}")

    logger.info(f"Successfully loaded {len(documents)} policy documents.")
    return documents


def create_chunks_from_documents(
    documents: List[Tuple[Dict[str, Any], str]],
    chunk_size: int = 500,
    overlap: int = 100
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """
    Create text chunks from policy documents and associate metadata with each chunk.

    Args:
        documents: List of (metadata, content) tuples.
        chunk_size: Target number of words per chunk.
        overlap: Number of words to overlap between chunks.

    Returns:
        Tuple of (list_of_chunks, list_of_metadata_per_chunk).
    """
    all_chunks = []
    all_metadata = []

    for metadata, content in documents:
        chunks = chunk_text(content, chunk_size=chunk_size, overlap=overlap)
        for chunk in chunks:
            # For each chunk, we store a copy of the document's metadata
            # plus the chunk text itself (or we can store the chunk separately)
            chunk_metadata = metadata.copy()
            chunk_metadata["text"] = chunk
            all_chunks.append(chunk)
            all_metadata.append(chunk_metadata)

    logger.info(f"Created {len(all_chunks)} chunks from {len(documents)} documents.")
    return all_chunks, all_metadata


def build_and_save_index(
    chunks: List[str],
    metadata: List[Dict[str, Any]],
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    index_path: str = "data/vector_store/faiss.index",
    metadata_path: str = "data/vector_store/metadata.pkl"
) -> VectorStore:
    """
    Build a FAISS index from chunks and metadata, and save it to disk.

    Args:
        chunks: List of text chunks.
        metadata: List of metadata dictionaries (one per chunk).
        model_name: Name of the sentence-transformers model to use.
        index_path: Path to save the FAISS index.
        metadata_path: Path to save the metadata.

    Returns:
        The VectorStore instance (with index built and saved).
    """
    # Initialize vector store
    vector_store = VectorStore(model_name=model_name, index_path=index_path, metadata_path=metadata_path)

    # Generate embeddings for all chunks
    logger.info(f"Generating embeddings for {len(chunks)} chunks using {model_name}...")
    embeddings = vector_store.model.encode(chunks, convert_to_numpy=True, show_progress_bar=True)
    logger.info(f"Generated embeddings shape: {embeddings.shape}")

    # Add embeddings and metadata to the vector store
    vector_store.add_embeddings(embeddings, metadata)

    # Save the index and metadata
    vector_store.save(index_path, metadata_path)

    return vector_store


def main():
    """
    Main function to run the ingestion and indexing pipeline.
    """
    logger.info("Starting PolicyRAG ingestion and indexing pipeline...")

    # Step 1: Load policy documents
    documents = load_policy_documents("policies")
    if not documents:
        logger.error("No policy documents found. Exiting.")
        return

    # Step 2: Create chunks
    chunks, metadata = create_chunks_from_documents(
        documents,
        chunk_size=500,
        overlap=100
    )
    if not chunks:
        logger.error("No chunks created. Exiting.")
        return

    # Step 3: Build and save index
    vector_store = build_and_save_index(
        chunks,
        metadata,
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        index_path="data/vector_store/faiss.index",
        metadata_path="data/vector_store/metadata.pkl"
    )

    # Step 4: Print summary
    logger.info("Indexing pipeline completed successfully.")
    print("\n" + "="*60)
    print("POLICYRAG INDEXING SUMMARY")
    print("="*60)
    print(f"Documents loaded: {len(documents)}")
    print(f"Chunks created: {len(chunks)}")
    print(f"Embedding model: sentence-transformers/all-MiniLM-L6-v2")
    print(f"Vector dimension: {vector_store.embedding_dim}")
    print(f"Index saved to: data/vector_store/faiss.index")
    print(f"Metadata saved to: data/vector_store/metadata.pkl")
    print("="*60)


if __name__ == "__main__":
    main()