"""
Simple demo for the PolicyRAG improved retriever.
"""
import logging
from src.retriever_improved import retrieve_and_answer

# Suppress most logging for demo clarity
logging.basicConfig(level=logging.WARNING)

def main():
    print("=== PolicyRAG Demo ===")
    print("Ask questions about the policies. Type 'quit' to exit.")
    print("Default user role: employee (can see privacy and security policies)")
    print()

    while True:
        try:
            query = input("Enter your question: ").strip()
            if query.lower() in ['quit', 'exit', 'q']:
                print("Goodbye!")
                break
            if not query:
                continue

            # You can change the user role here if desired
            result = retrieve_and_answer(query, top_k=3, user_role="employee")

            print("\nAnswer:")
            print(result['answer'])
            print()

            if result['sources']:
                print("Sources:")
                for i, source in enumerate(result['sources'], start=1):
                    print(f"  {i}. {source['policy_id']} (v{source['version']}) - {source['access_level']}")
                    print(f"     Preview: {source['text_preview']}")
            else:
                print("No sources found.")
            print("-" * 50)

        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"An error occurred: {e}")
            print("Please try again.")

if __name__ == "__main__":
    main()