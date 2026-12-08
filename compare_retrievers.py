"""
Compare baseline and improved retrievers on the evaluation questions.
"""
import json
import logging
import os
from src.retriever import retrieve
from src.retriever_improved import retrieve_improved

logging.basicConfig(level=logging.WARNING)  # Reduce logging for clarity

def load_questions(filepath):
    """Load questions from JSONL file."""
    questions = []
    with open(filepath, 'r') as f:
        for line in f:
            questions.append(json.loads(line.strip()))
    return questions

def evaluate_retriever(retriever_fn, questions, top_k_list=[1, 3], **kwargs):
    """
    Evaluate a retriever function.

    Args:
        retriever_fn: Function that takes (query, top_k, **kwargs) and returns list of chunks
        questions: List of dicts with keys: question_id, question, expected_policy_ids
        top_k_list: List of K values to compute Recall@K
        **kwargs: Additional arguments to pass to retriever_fn

    Returns:
        dict: Recall@K for each K, and per-question results
    """
    # Initialize counters
    hits = {k: 0 for k in top_k_list}
    total = len(questions)
    per_question_results = []

    for q in questions:
        query = q['question']
        expected_ids = set(q['policy_ids'])  # Convert to set for efficient lookup
        qid = q['question_id']

        # Retrieve chunks
        chunks = retriever_fn(query, top_k=max(top_k_list), **kwargs)

        # Extract policy IDs from retrieved chunks
        retrieved_ids = []
        for chunk in chunks:
            pid = chunk.get('policy_id')
            if pid and pid != "UNKNOWN":
                retrieved_ids.append(pid)

        # For each K, check if any expected ID is in the top K retrieved IDs
        hit_at_k = {}
        for k in top_k_list:
            top_k_retrieved = set(retrieved_ids[:k])
            hit = bool(expected_ids & top_k_retrieved)  # Intersection is non-empty
            hit_at_k[k] = hit
            if hit:
                hits[k] += 1

        per_question_results.append({
            'question_id': qid,
            'query': query,
            'expected_policy_ids': '|'.join(sorted(expected_ids)),
            'retrieved_policy_ids': '|'.join(retrieved_ids[:max(top_k_list)]),  # Store top K retrieved IDs
            'hit_at_1': hit_at_k.get(1, False),
            'hit_at_3': hit_at_k.get(3, False)
        })

    # Compute recall
    recall = {k: hits[k] / total for k in top_k_list}
    return recall, hits, per_question_results

def main():
    questions_file = "evaluations/questions.jsonl"
    questions = load_questions(questions_file)

    print(f"Loaded {len(questions)} questions.")

    # Evaluate baseline retriever
    print("\n=== Evaluating Baseline Retriever ===")
    baseline_recall, baseline_hits, baseline_per_question = evaluate_retriever(
        retrieve,
        questions,
        top_k_list=[1, 3],
        index_path="data/vector_store/faiss.index",
        metadata_path="data/vector_store/metadata.pkl"
    )

    # Evaluate improved retriever
    print("\n=== Evaluating Improved Retriever ===")
    improved_recall, improved_hits, improved_per_question = evaluate_retriever(
        retrieve_improved,
        questions,
        top_k_list=[1, 3],
        user_role="employee"
    )

    # Print comparison
    print("\n=== Comparison of Recall@K ===")
    print(f"{'Metric':<15} {'Baseline':<10} {'Improved':<10} {'Change':<10}")
    print("-" * 45)
    for k in [1, 3]:
        base = baseline_recall[k]
        impr = improved_recall[k]
        change = impr - base
        print(f"Recall@{k:<2} {base:<10.4f} {impr:<10.4f} {change:<+10.4f}")

    # Save detailed results
    os.makedirs("evidence/baseline", exist_ok=True)
    os.makedirs("evidence/improved", exist_ok=True)

    # Save baseline detailed results
    with open("evidence/baseline/baseline_retrieval_details.csv", "w") as f:
        f.write("question_id,query,expected_policy_ids,retrieved_policy_ids,hit_at_1,hit_at_3\n")
        for row in baseline_per_question:
            f.write(f"{row['question_id']},{row['query']},{row['expected_policy_ids']},{row['retrieved_policy_ids']},{row['hit_at_1']},{row['hit_at_3']}\n")

    # Save improved detailed results
    with open("evidence/improved/improved_retrieval_details.csv", "w") as f:
        f.write("question_id,query,expected_policy_ids,retrieved_policy_ids,hit_at_1,hit_at_3\n")
        for row in improved_per_question:
            f.write(f"{row['question_id']},{row['query']},{row['expected_policy_ids']},{row['retrieved_policy_ids']},{row['hit_at_1']},{row['hit_at_3']}\n")

    print("\nDetailed results saved to:")
    print("  evidence/baseline/baseline_retrieval_details.csv")
    print("  evidence/improved/improved_retrieval_details.csv")

    # Also, let's compute and print the number of questions where improved changed the outcome
    # (i.e., where baseline and improved disagree on hit_at_1 or hit_at_3)
    changed_1 = 0
    changed_3 = 0
    for base_row, impr_row in zip(baseline_per_question, improved_per_question):
        if base_row['hit_at_1'] != impr_row['hit_at_1']:
            changed_1 += 1
        if base_row['hit_at_3'] != impr_row['hit_at_3']:
            changed_3 += 1
    print(f"\nNumber of questions with changed outcome:")
    print(f"  Recall@1: {changed_1}/{len(questions)}")
    print(f"  Recall@3: {changed_3}/{len(questions)}")

if __name__ == "__main__":
    main()