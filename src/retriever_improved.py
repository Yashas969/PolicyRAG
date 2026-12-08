"""
Improved retrieval with access control, version awareness, grounded answer generation,
and transparent fallback for the PolicyRAG enterprise compliance assistant.
"""

import logging
import os
import re
from typing import List, Dict, Any, Tuple, Optional
from .vector_store import VectorStore
from .llm_utils import is_llm_available, call_llm_api_with_fallback

logger = logging.getLogger(__name__)

# Enterprise Role-Based Access Control (RBAC) Hierarchy
# Every role can only view policies whose access_level is permitted for that role.
ACCESS_RULES = {
    "public": ["public"],
    "employee": ["public", "employee"],
    "manager": ["public", "employee", "manager"],
    "engineering": ["public", "employee", "engineering"],
    "security": ["public", "employee", "security"],
    "admin": ["public", "employee", "manager", "engineering", "security", "admin"]
}

# Default user role
DEFAULT_USER_ROLE = "employee"

# Similarity threshold for out-of-scope detection (cosine similarity)
# Since IndexFlatIP with L2-normalized vectors is cosine similarity,
# scores below 0.45 indicate low topical relevance to the indexed policies.
SIMILARITY_THRESHOLD = 0.45

# Paths to the saved index and metadata
INDEX_PATH = "data/vector_store/faiss.index"
METADATA_PATH = "data/vector_store/metadata.pkl"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# In-memory singleton vector store cache to avoid reloading models on every query
_CACHED_VECTOR_STORE: Optional[VectorStore] = None


def get_vector_store() -> VectorStore:
    """Get or initialize the in-memory cached VectorStore instance."""
    global _CACHED_VECTOR_STORE
    if _CACHED_VECTOR_STORE is None:
        logger.info(f"Initializing cached VectorStore from {INDEX_PATH}")
        vs = VectorStore(model_name=MODEL_NAME, index_path=INDEX_PATH, metadata_path=METADATA_PATH)
        vs.load()
        _CACHED_VECTOR_STORE = vs
    return _CACHED_VECTOR_STORE


def reset_vector_store_cache():
    """Reset the cached VectorStore instance (useful after index rebuilds)."""
    global _CACHED_VECTOR_STORE
    _CACHED_VECTOR_STORE = None
    logger.info("VectorStore cache cleared.")


def filter_by_access(chunks: List[Dict[str, Any]], user_role: str = DEFAULT_USER_ROLE) -> List[Dict[str, Any]]:
    """
    Enforce Role-Based Access Control (RBAC) on retrieved chunks.
    CRITICAL: This is strictly executed BEFORE any document content reaches the LLM context.

    Args:
        chunks: List of chunk dictionaries with metadata including 'access_level'.
        user_role: The role of the user (public, employee, manager, engineering, security, admin).

    Returns:
        List of chunks that the user role is authorized to view.
    """
    role_key = (user_role or DEFAULT_USER_ROLE).strip().lower()
    allowed_levels = ACCESS_RULES.get(role_key, [])

    if not allowed_levels:
        logger.warning(f"Unknown user role '{user_role}'. Denying access to all chunks.")
        return []

    filtered = []
    for chunk in chunks:
        chunk_access = chunk.get("access_level", "employee").strip().lower()
        if chunk_access in allowed_levels:
            filtered.append(chunk)
        else:
            logger.debug(
                f"RBAC filtered out chunk from policy {chunk.get('policy_id')} "
                f"(access_level '{chunk_access}' not in allowed {allowed_levels} for role '{role_key}')"
            )
    return filtered


def resolve_policy_versions(chunks: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """
    Resolve policy versions to avoid combining contradictory historical and current rules.
    - If the user explicitly asks about historical versions (e.g., 'v1', 'version 1', 'historical', 'old'),
      prioritize the historical version chunks.
    - For all standard queries, prioritize the authoritative Active version and discard superseded versions
      of the same policy to prevent contradictory hallucination.

    Args:
        chunks: List of accessible chunk metadata dictionaries.
        query: The user's query.

    Returns:
        Version-resolved list of chunks.
    """
    if not chunks:
        return []

    # Detect if user specifically queried historical versions
    historical_keywords = r'\b(v1|v2|version\s*1|version\s*2|historical|previous|earlier|old|past|prior|originally)\b'
    is_historical_query = bool(re.search(historical_keywords, query, re.IGNORECASE))

    if is_historical_query:
        logger.info("Historical query detected; retaining and prioritizing historical versions.")
        # Sort so that non-current or superseded versions matching requested keywords come first
        def historical_sort_key(chunk):
            is_curr = chunk.get("is_current", False)
            status = chunk.get("status", "").lower()
            return (0 if (not is_curr or status == "superseded") else 1)
        return sorted(chunks, key=historical_sort_key)

    # Standard query: prefer Active/Current authoritative version
    # Deduplicate by policy_id: if active exists, discard superseded chunks for that policy
    policy_groups: Dict[str, List[Dict[str, Any]]] = {}
    for chunk in chunks:
        pid = chunk.get("policy_id", "UNKNOWN")
        policy_groups.setdefault(pid, []).append(chunk)

    resolved_chunks: List[Dict[str, Any]] = []
    for pid, group in policy_groups.items():
        # Check if an active/current chunk exists in this group
        active_chunks = [c for c in group if c.get("is_current", False) or c.get("status", "").lower() == "active"]
        if active_chunks:
            resolved_chunks.extend(active_chunks)
        else:
            resolved_chunks.extend(group)

    # Maintain relevance sorting (score/original order preserved)
    return resolved_chunks


def retrieve_improved(query: str, top_k: int = 3, user_role: str = DEFAULT_USER_ROLE) -> List[Dict[str, Any]]:
    """
    Retrieve document chunks with access control, version preference, and relevance filtering.

    Args:
        query: The user's question.
        top_k: Maximum number of relevant chunks to return.
        user_role: The role of the user for access control.

    Returns:
        List of chunk dictionaries that are accessible, relevant, and version-resolved.
    """
    try:
        vector_store = get_vector_store()
        if vector_store.index.ntotal == 0:
            logger.warning("Vector store index is empty.")
            return []

        # Retrieve a broader pool of candidates to allow for access and version filtering
        search_top_k = max(top_k * 4, 15)
        scores, metadata_list = vector_store.search(query, top_k=search_top_k)

        if not scores or not metadata_list:
            logger.warning("Vector store search returned no results.")
            return []

        # Filter by similarity threshold
        scored_chunks = []
        for score, metadata in zip(scores, metadata_list):
            if score >= SIMILARITY_THRESHOLD:
                if 'text' in metadata:
                    meta_with_score = metadata.copy()
                    meta_with_score["similarity_score"] = float(score)
                    scored_chunks.append((score, meta_with_score))

        if not scored_chunks:
            logger.info(f"No chunks met similarity threshold {SIMILARITY_THRESHOLD} for query: '{query}'")
            return []

        # Sort descending by similarity score
        scored_chunks.sort(key=lambda x: x[0], reverse=True)
        chunks = [metadata for score, metadata in scored_chunks]
        logger.info(f"Chunks passing similarity threshold ({SIMILARITY_THRESHOLD}): {len(chunks)}")

    except Exception as e:
        logger.error(f"Error during vector store search: {e}", exc_info=True)
        return []

    # Step 2: Strictly enforce RBAC BEFORE chunks can reach the LLM
    accessible_chunks = filter_by_access(chunks, user_role)
    if not accessible_chunks:
        logger.warning(f"No accessible chunks for user role '{user_role}'. Access denied.")
        return []

    # Step 3: Resolve policy versions (prefer authoritative active versions)
    version_resolved_chunks = resolve_policy_versions(accessible_chunks, query)

    # Step 4: Return top_k most relevant chunks
    result = version_resolved_chunks[:top_k]
    logger.info(f"Final retrieved chunks for role '{user_role}': {len(result)}")
    return result


def generate_answer(query: str, chunks: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]], str, Dict[str, Any]]:
    """
    Generate a grounded compliance answer based strictly on retrieved chunks.
    Uses real LLM when configured; transparently falls back to heuristic extraction if needed.

    Args:
        query: The user's question.
        chunks: List of accessible, relevant chunk metadata dictionaries.

    Returns:
        Tuple of (answer_text, sources_list, generation_method, provider_info)
    """
    if not chunks:
        return (
            "I don't have sufficient evidence in the company policies to answer that question.",
            [],
            "abstention",
            {"reason": "No relevant or accessible policy chunks found."}
        )

    # Format sources for citations and display
    sources = []
    formatted_excerpts = []
    for i, chunk in enumerate(chunks, start=1):
        text = chunk.get("text", "").strip()
        policy_id = chunk.get("policy_id", "UNKNOWN")
        title = chunk.get("title", "UNKNOWN")
        version = chunk.get("version", "0.0")
        department = chunk.get("department", "General")
        status = chunk.get("status", "Active")
        access_level = chunk.get("access_level", "Employee")
        score = chunk.get("similarity_score", 0.0)

        sources.append({
            "policy_id": policy_id,
            "title": title,
            "department": department,
            "version": version,
            "status": status,
            "access_level": access_level,
            "similarity_score": round(score, 4),
            "text_preview": text[:150] + "..." if len(text) > 150 else text
        })

        # Excerpt for LLM prompt
        excerpt_header = f"--- POLICY EXCERPT {i}: [{policy_id}] {title} (v{version}, Department: {department}, Status: {status}) ---"
        formatted_excerpts.append(f"{excerpt_header}\n{text}")

    context_str = "\n\n".join(formatted_excerpts)

    # Attempt Real LLM Generation
    if is_llm_available():
        prompt = f"""You are the PolicyRAG Enterprise Policy Intelligence & Compliance Assistant.
Answer the user's question accurately, concisely, and conversationally based ONLY on the following authorized policy excerpts.

STRICT COMPLIANCE RULES:
1. Ground every statement in the excerpts below. Do NOT invent, assume, or extrapolate policy rules.
2. If the excerpts do not contain enough facts to answer the question, clearly state: "I don't have sufficient evidence in the company policies to answer that question."
3. Distinguish active policies from historical/superseded versions.
4. Reference the supporting Policy ID and version for each key fact (e.g. [{sources[0]['policy_id']} v{sources[0]['version']}]).
5. Do not output raw markdown headings or dump the document text verbatim.

AUTHORIZED POLICY EXCERPTS:
{context_str}

USER QUESTION:
{query}

ANSWER:"""

        try:
            logger.info("Submitting prompt to configured LLM provider...")
            llm_response, provider_info = call_llm_api_with_fallback(prompt, max_tokens=600, temperature=0.1)

            if llm_response and len(llm_response.strip()) > 0:
                answer = llm_response.strip()

                # Basic validation: ensure LLM didn't just regurgitate raw frontmatter or headings
                if not answer.startswith("---") and not answer.startswith("# "):
                    logger.info(f"Successfully generated answer using LLM ({provider_info.get('used_provider')})")
                    return answer, sources, "llm", provider_info
                else:
                    logger.warning("LLM response started with raw formatting, falling back to heuristic")
            else:
                logger.warning("LLM returned empty response, falling back to heuristic")
        except Exception as e:
            logger.error(f"Error calling LLM API during answer generation: {e}")
            provider_info = {"error": str(e)}
    else:
        logger.info("LLM not available; proceeding with heuristic answer generation.")
        provider_info = {"reason": "LLM_NOT_CONFIGURED"}

    # Heuristic Fallback Answer Generation
    logger.info("Generating answer using heuristic sentence extraction fallback.")
    heuristic_answer = _generate_heuristic_answer(query, chunks)
    return heuristic_answer, sources, "heuristic_fallback", provider_info


def _generate_heuristic_answer(query: str, chunks: List[Dict[str, Any]]) -> str:
    """Heuristic sentence extraction fallback based on query keyword overlap."""
    cleaned_texts = []
    for chunk in chunks:
        text = chunk.get("text", "")
        # Remove markdown headers and collapse extra whitespace
        lines = [line.strip() for line in text.split("\n") if not line.strip().startswith("#")]
        cleaned = " ".join(" ".join(lines).split())
        if cleaned:
            cleaned_texts.append(cleaned)

    if not cleaned_texts:
        return "I don't have sufficient evidence in the company policies to answer that question."

    combined_text = " ".join(cleaned_texts)

    query_words = set([w.lower().strip(".,?;:") for w in query.split() if len(w) > 2])
    stopwords = set([
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
        "by", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
        "do", "does", "did", "will", "would", "should", "can", "could", "may", "might",
        "must", "shall", "what", "which", "how", "who", "when", "where", "why", "company"
    ])
    key_query_words = [w for w in query_words if w not in stopwords]

    sentences = [s.strip() for s in re.split(r'[.!?]+', combined_text) if s.strip()]

    scored = []
    for sent in sentences:
        sent_words = set([w.lower().strip(".,?;:") for w in sent.split()])
        score = len([w for w in key_query_words if w in sent_words])
        scored.append((score, sent))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_sentences = [sent for score, sent in scored if score > 0][:3]
    if not top_sentences and scored:
        top_sentences = [scored[0][1]]

    answer = " ".join(top_sentences).strip()
    if answer and answer[-1] not in ".!?":
        answer += "."

    # Append citation notice
    primary_policy = chunks[0].get("policy_id", "Policy")
    version = chunks[0].get("version", "")
    answer += f" (Extracted from {primary_policy} v{version})"
    return answer


def retrieve_and_answer(query: str, top_k: int = 3, user_role: str = DEFAULT_USER_ROLE) -> Dict[str, Any]:
    """
    Main entry point: Retrieve relevant authorized chunks and generate answer.

    Args:
        query: User question.
        top_k: Number of policy chunks to retrieve.
        user_role: Access role (public, employee, manager, engineering, security, admin).

    Returns:
        Dictionary containing:
        - answer (str)
        - sources (list of dicts)
        - chunks (retrieved chunks)
        - generation_method ("llm" | "heuristic_fallback" | "abstention")
        - provider_info (dict with provider, model, latency, or errors)
    """
    chunks = retrieve_improved(query, top_k=top_k, user_role=user_role)
    answer, sources, gen_method, provider_info = generate_answer(query, chunks)

    return {
        "answer": answer,
        "sources": sources,
        "chunks": chunks,
        "generation_method": gen_method,
        "provider_info": provider_info
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    test_query = "What is the maximum number of remote working days allowed per week?"
    res = retrieve_and_answer(test_query, top_k=2, user_role="employee")
    print("\n--- TEST QUERY ---")
    print(f"Query: {test_query}")
    print(f"Method: {res['generation_method']}")
    print(f"Provider: {res['provider_info'].get('used_provider')} ({res['provider_info'].get('used_model')})")
    print(f"Answer: {res['answer']}")
    print(f"Sources: {len(res['sources'])}")
    for s in res['sources']:
        print(f"  - [{s['policy_id']} v{s['version']}] {s['title']} ({s['access_level']})")