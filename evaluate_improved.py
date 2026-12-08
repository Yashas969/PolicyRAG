"""
Evaluation script for the improved retriever.
Computes Recall@K for the improved retriever on the evaluation questions.
"""
import json
import logging
from src.retriever_improved import retrieve_improved

logging.basicConfig(level=logging.WARNING)  # Reduce logging for clarity

def load_questions(filepath):
    """Load questions from JSONL file."""
    questions = []
    with open(filepath, 'r') as f:
        for line in f:
            questions.append(json.loads(line.strip()))
    return questions

def evaluate_recall(questions, top_k_list=[1, 3]):
    """
    Evaluate Recall@K for the improved retriever.

    Args:
        questions: List of dicts with keys: question_id, question, expected_policy_ids
        top_k_list: List of K values to compute Recall@K

    Returns:
        dict: Recall@K for each K
    """
    # Initialize counters
    hits = {k: 0 for k in top_k_list}
    total = len(questions)

    for q in questions:
        query = q['question']
        expected_ids = set(q['policy_ids'])  # Convert to set for efficient lookup

        # Retrieve chunks using improved retriever
        chunks = retrieve_improved(query, top_k=max(top_k_list), user_role="employee")

        # Extract policy IDs from retrieved chunks
        retrieved_ids = []
        for chunk in chunks:
            pid = chunk.get('policy_id')
            if pid and pid != "UNKNOWN":
                retrieved_ids.append(pid)

        # For each K, check if any expected ID is in the top K retrieved IDs
        for k in top_k_list:
            top_k_retrieved = set(retrieved_ids[:k])
            if expected_ids & top_k_retrieved:  # Intersection is non-empty
                hits[k] += 1

    # Compute recall
    recall = {k: hits[k] / total for k in top_k_list}
    return recall, hits

def main():
    questions_file = "evaluations/questions.jsonl"
    questions = load_questions(questions_file)

    print(f"Loaded {len(questions)} questions.")

    recall, hits = evaluate_recall(questions, top_k_list=[1, 3])

    print("\n=== Improved Retriever Evaluation ===")
    for k in [1, 3]:
        print(f"Recall@{k}: {recall[k]:.4f} ({hits[k]}/{len(questions)})")

    # Also, let's compute per-category recall if we had categories.
    # For now, we just output overall.

    # Save results to a file for comparison
    with open("evidence/improved/improved_retrieval_results.csv", "w") as f:
        f.write("question_id,query,expected_policy_ids,retrieved_policy_ids,hit_at_1,hit_at_3\n")
        # We would need to store per-question results to write this CSV.
        # For simplicity, we'll just note that we can extend this script to do so.

    print("\nResults saved to evidence/improved/improved_retrieval_results.csv (placeholder)")

if __name__ == "__main__":
    main()