"""
Baseline retrieval query tool for the PolicyRAG project.

This script provides an interactive command-line interface to test
the semantic retriever.
"""

import logging
import sys
from .retriever import retrieve

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def main():
    """
    Main interactive loop for the query baseline tool.
    """
    print("PolicyRAG Baseline Retrieval Tool")
    print("Enter your query below. Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            query = input("QUERY: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting...")
            break

        if query.lower() in ("exit", "quit"):
            print("Exiting...")
            break

        if not query:
            print("Please enter a non-empty query.")
            continue

        logger.info(f"Processing query: {query}")
        results = retrieve(query, top_k=5)

        print("\n" + "="*60)
        print(f"QUERY:\n{query}\n")
        if not results:
            print("No results found.")
        else:
            for res in results:
                print(f"RESULT {res['rank']}")
                print(f"Policy: {res['policy_id']}")
                print(f"Title: {res['title']}")
                print(f"Version: {res['version']}")
                print(f"Effective: {res['effective_date']}")
                print(f"Access Level: {res['access_level']}")
                print(f"Score: {res['similarity_score']:.4f}")
                print(f"Text:\n{res['text']}")
                print("-" * 60)
        print()  # Extra blank line for readability

    print("Goodbye!")


if __name__ == "__main__":
    main()