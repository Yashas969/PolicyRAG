"""
Script to compare heuristic fallback vs real LLM answers in PolicyRAG.
Run this after configuring your NVIDIA API key in .env file.
"""
import csv
import json
import time
import os
import sys
from datetime import datetime
from src.retriever_improved import retrieve_and_answer
from src.llm_utils import is_llm_available, get_llm_config

def load_evaluation_questions():
    """Load questions from the existing evaluation set."""
    questions = []
    with open('evaluations/questions.jsonl', 'r') as f:
        for line in f:
            questions.append(json.loads(line.strip()))
    return questions

def test_with_forced_provider(question, role, force_heuristic=False):
    """
    Test a question with either heuristic or LLM (if available).

    Args:
        question: The question to ask
        role: User role for access control
        force_heuristic: If True, bypass LLM and use heuristic only

    Returns:
        Dict with results
    """
    start_time = time.time()

    # Temporarily modify behavior if forcing heuristic
    original_is_llm_available = None
    if force_heuristic:
        from src.llm_utils import is_llm_available as original_is_llm_available_func
        # Monkey patch to force heuristic
        import src.llm_utils
        original_is_llm_available = src.llm_utils.is_llm_available
        src.llm_utils.is_llm_available = lambda: False

    try:
        result = retrieve_and_answer(question, top_k=3, user_role=role)
        answer = result['answer']
        sources = result['sources']
        chunks = result['chunks']

        latency_ms = (time.time() - start_time) * 1000

        # Determine what was actually used
        llm_available = is_llm_available() and not force_heuristic
        used_llm = llm_available and not force_heuristic

        # Get provider info if LLM was used
        provider = "heuristic"
        model_name = "heuristic-fallback"
        if used_llm:
            config = get_llm_config()
            provider = config.get("provider", "unknown")
            model_name = config.get("model_name", "unknown")

        # Basic metrics
        answer_length = len(answer)
        has_citations = len(sources) > 0

        # Simple correctness check (does answer contain policy IDs from sources?)
        policy_ids_in_answer = []
        policy_ids_in_sources = [s.get('policy_id', '') for s in sources if s.get('policy_id')]
        for pid in policy_ids_in_sources:
            if pid and pid in answer:
                policy_ids_in_answer.append(pid)

        correctness_score = len(policy_ids_in_answer) / max(len(policy_ids_in_sources), 1) if policy_ids_in_sources else 0

        # Faithfulness: simple check for hallucination (does answer contain text not in sources?)
        # This is a simplified check - in practice you'd want more sophisticated NLI
        source_texts = [s.get('text_preview', '') for s in sources if s.get('text_preview')]
        combined_source_text = ' '.join(source_texts).lower()
        answer_lower = answer.lower()

        # Very basic faithfulness check - answer shouldn't contain completely unrelated concepts
        # This is just a placeholder - real implementation would use NLI models
        faithfulness_score = 1.0  # Placeholder

        # Access control violation check
        access_control_violated = False
        if role == "public" and len(sources) > 0:
            access_control_violated = True
        elif role in ["employee", "admin"] and len(sources) == 0 and "don't have enough information" not in answer.lower():
            # If we're not public and got no sources but didn't refuse, might be violation
            # This is simplified - real implementation would check against expected policy IDs
            pass

        return {
            'timestamp': datetime.now().isoformat(),
            'provider': provider,
            'model': model_name,
            'answer': answer,
            'answer_length': answer_length,
            'has_citations': has_citations,
            'correctness_score': correctness_score,
            'faithfulness_score': faithfulness_score,
            'access_control_violated': access_control_violated,
            'latency_ms': round(latency_ms, 2),
            'token_usage': None,  # Would need to modify LLM call to return usage
            'cost_usd': None,     # Would need pricing info
            'fallback_used': not used_llm,
            'error_message': None
        }

    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        return {
            'timestamp': datetime.now().isoformat(),
            'provider': 'error',
            'model': 'error',
            'answer': f"ERROR: {str(e)}",
            'answer_length': 0,
            'has_citations': False,
            'correctness_score': 0.0,
            'faithfulness_score': 0.0,
            'access_control_violated': False,
            'latency_ms': round(latency_ms, 2),
            'token_usage': None,
            'cost_usd': None,
            'fallback_used': True,
            'error_message': str(e)
        }
    finally:
        # Restore original function if we monkey patched
        if force_heuristic and original_is_llm_available is not None:
            import src.llm_utils
            src.llm_utils.is_llm_available = original_is_llm_available

def run_comparison():
    """Run comparison between heuristic and LLM (if available)."""
    print("Loading evaluation questions...")
    questions = load_evaluation_questions()

    print(f"Loaded {len(questions)} questions")

    # Check if LLM is available
    llm_available = is_llm_available()
    print(f"LLM available: {llm_available}")
    if llm_available:
        config = get_llm_config()
        print(f"LLM Provider: {config.get('provider')}")
        print(f"LLM Model: {config.get('model_name')}")
    else:
        print("LLM not available - will test heuristic only")
        print("To test LLM, configure NVIDIA_NIM_API_KEY in .env file")

    results = []

    # Test each question with both approaches (if LLM available)
    for i, q_data in enumerate(questions):
        question_id = q_data['question_id']
        question = q_data['question']
        # For simplicity, using employee role for all tests
        role = "employee"

        print(f"\nProcessing question {i+1}/{len(questions)}: {question_id}")
        print(f"  Question: {question[:50]}...")

        # Test with heuristic (always works)
        print("  Testing heuristic approach...")
        heuristic_result = test_with_forced_provider(question, role, force_heuristic=True)
        heuristic_result['question_id'] = question_id
        heuristic_result['question'] = question
        results.append(heuristic_result)

        # Test with LLM if available
        if llm_available:
            print("  Testing LLM approach...")
            llm_result = test_with_forced_provider(question, role, force_heuristic=False)
            llm_result['question_id'] = question_id
            llm_result['question'] = question
            results.append(llm_result)

    # Write results to CSV
    output_file = 'evidence/llm_comparison_results.csv'
    os.makedirs('evidence', exist_ok=True)

    if results:
        fieldnames = [
            'timestamp', 'question_id', 'question', 'provider', 'model',
            'answer', 'answer_length', 'has_citations', 'correctness_score',
            'faithfulness_score', 'access_control_violated', 'latency_ms',
            'token_usage', 'cost_usd', 'fallback_used', 'error_message'
        ]

        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for result in results:
                writer.writerow(result)

        print(f"\nResults written to: {output_file}")

        # Print summary
        heuristic_results = [r for r in results if r['provider'] == 'heuristic']
        llm_results = [r for r in results if r['provider'] != 'heuristic' and r['provider'] != 'error']

        print(f"\n=== Summary ===")
        print(f"Heuristic results: {len(heuristic_results)}")
        if heuristic_results:
            avg_latency = sum(r['latency_ms'] for r in heuristic_results) / len(heuristic_results)
            avg_correctness = sum(r['correctness_score'] for r in heuristic_results) / len(heuristic_results)
            print(f"  Avg latency: {avg_latency:.2f}ms")
            print(f"  Avg correctness: {avg_correctness:.2f}")

        if llm_available and llm_results:
            print(f"LLM results: {len(llm_results)}")
            avg_latency = sum(r['latency_ms'] for r in llm_results) / len(llm_results)
            avg_correctness = sum(r['correctness_score'] for r in llm_results) / len(llm_results)
            print(f"  Avg latency: {avg_latency:.2f}ms")
            print(f"  Avg correctness: {avg_correctness:.2f}")

        errors = [r for r in results if r['provider'] == 'error']
        if errors:
            print(f"Errors: {len(errors)}")
            for error in errors[:3]:  # Show first 3 errors
                print(f"  - {error['question_id']}: {error['error_message']}")

    return results

if __name__ == "__main__":
    run_comparison()