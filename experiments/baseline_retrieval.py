"""
Baseline retrieval evaluation for the PolicyRAG project.

This script evaluates the baseline semantic retriever using a set of
evaluation questions. It computes Recall@1 and Recall@3 overall and
per category.
"""

import csv
import json
import logging
import os
import sys
from typing import List, Dict, Any, Set

# Ensure the src module can be found when running the script directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.retriever import retrieve

# Paths
EVAL_QUESTIONS_PATH = "data/evaluation/test_questions.json"
RESULTS_DIR = "evidence/baseline"
RESULTS_CSV = os.path.join(RESULTS_DIR, "baseline_retrieval_results.csv")
SUMMARY_TXT = os.path.join(RESULTS_DIR, "baseline_summary.txt")

# Ensure results directory exists
os.makedirs(RESULTS_DIR, exist_ok=True)


def load_evaluation_questions() -> List[Dict[str, Any]]:
    """
    Load evaluation questions from the JSON file.

    Returns:
        List of question dictionaries.
    """
    with open(EVAL_QUESTIONS_PATH, 'r') as f:
        return json.load(f)


def evaluate_question(
    question: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Evaluate a single question.

    Args:
        question: Dictionary containing at least:
            - question_id
            - question
            - policy_ids: list of expected policy IDs
            - categories: list of category strings

    Returns:
        A dictionary with the evaluation results for this question.
    """
    qid = question["question_id"]
    query = question["question"]
    expected_policy_ids: Set[str] = set(question["policy_ids"])
    categories = question.get("categories", [])

    # Retrieve top 3 chunks
    results = retrieve(query, top_k=3)

    # Extract policy IDs from the retrieved results
    retrieved_policy_ids = [res["policy_id"] for res in results]

    # Check for success at rank 1 and rank 3
    hit_at_1 = False
    hit_at_3 = False

    if results:
        # Check rank 1
        if results[0]["policy_id"] in expected_policy_ids:
            hit_at_1 = True
        # Check rank 3 (any of the top 3)
        for pid in retrieved_policy_ids:
            if pid in expected_policy_ids:
                hit_at_3 = True
                break

    # Prepare result record
    record = {
        "question_id": qid,
        "query": query,
        "expected_policy_ids": "|".join(sorted(expected_policy_ids)),
        "retrieved_policy_ids": "|".join(retrieved_policy_ids),
        "hit_at_1": hit_at_1,
        "hit_at_3": hit_at_3,
        "categories": "|".join(categories)
    }
    return record


def main():
    """
    Main evaluation function.
    """
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

    logger.info("Loading evaluation questions...")
    questions = load_evaluation_questions()
    logger.info(f"Loaded {len(questions)} evaluation questions.")

    # Evaluate each question
    records = []
    for i, question in enumerate(questions, start=1):
        logger.info(f"Evaluating question {i}/{len(questions)}: {question['question_id']}")
        record = evaluate_question(question)
        records.append(record)

    # Write detailed results to CSV
    logger.info(f"Writing detailed results to {RESULTS_CSV}")
    fieldnames = [
        "question_id", "query", "expected_policy_ids", "retrieved_policy_ids",
        "hit_at_1", "hit_at_3", "categories"
    ]
    with open(RESULTS_CSV, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(record)

    # Compute overall metrics
    total_questions = len(records)
    recall_at_1 = sum(1 for r in records if r["hit_at_1"]) / total_questions if total_questions > 0 else 0
    recall_at_3 = sum(1 for r in records if r["hit_at_3"]) / total_questions if total_questions > 0 else 0

    # Compute per-category metrics
    # We'll consider a question belongs to a category if its categories list contains that category.
    categories_of_interest = ["answerable", "version_sensitive", "cross_document", "out_of_scope", "access_control"]
    category_metrics = {}
    for cat in categories_of_interest:
        # Filter questions that have this category
        cat_records = [r for r in records if cat in r["categories"].split("|")]
        if cat_records:
            cat_recall_at_1 = sum(1 for r in cat_records if r["hit_at_1"]) / len(cat_records)
            cat_recall_at_3 = sum(1 for r in cat_records if r["hit_at_3"]) / len(cat_records)
        else:
            cat_recall_at_1 = 0.0
            cat_recall_at_3 = 0.0
        category_metrics[cat] = {
            "recall_at_1": cat_recall_at_1,
            "recall_at_3": cat_recall_at_3,
            "count": len(cat_records)
        }

    # Write summary to text file
    logger.info(f"Writing summary to {SUMMARY_TXT}")
    with open(SUMMARY_TXT, 'w', encoding='utf-8') as f:
        f.write("BASELINE RETRIEVAL EVALUATION SUMMARY\n")
        f.write("="*50 + "\n")
        f.write(f"Total questions: {total_questions}\n")
        f.write(f"Overall Recall@1: {recall_at_1:.4f}\n")
        f.write(f"Overall Recall@3: {recall_at_3:.4f}\n")
        f.write("\n")
        f.write("Per-category results:\n")
        f.write("-"*50 + "\n")
        for cat in categories_of_interest:
            metrics = category_metrics[cat]
            f.write(f"{cat:20} | Count: {metrics['count']:2} | Recall@1: {metrics['recall_at_1']:.4f} | Recall@3: {metrics['recall_at_3']:.4f}\n")
        f.write("\n")
        f.write("Note: Recall@K is the proportion of questions for which at least one expected policy ID appears in the top K retrieved chunks.\n")

    # Also print summary to console
    print("\n" + "="*50)
    print("BASELINE RETRIEVAL EVALUATION SUMMARY")
    print("="*50)
    print(f"Total questions: {total_questions}")
    print(f"Overall Recall@1: {recall_at_1:.4f}")
    print(f"Overall Recall@3: {recall_at_3:.4f}")
    print("\nPer-category results:")
    print("-"*50)
    for cat in categories_of_interest:
        metrics = category_metrics[cat]
        print(f"{cat:20} | Count: {metrics['count']:2} | Recall@1: {metrics['recall_at_1']:.4f} | Recall@3: {metrics['recall_at_3']:.4f}")
    print()


if __name__ == "__main__":
    main()