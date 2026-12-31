"""
Chat with the agent in the terminal, without the web app:

    python -m backend.cli
"""

from backend.agent import run_agent
from backend.db import refresh_schema_text
from backend.facts import ProposedFact, write_fact


def main():
    history = []
    while True:
        message = input("\nYou: ").strip()
        if message in ("", "exit", "quit"):
            break

        state = run_agent(message, history[-6:])
        if state["cypher"]:
            print(f"\n[Cypher]\n{state['cypher']}\n[{len(state['rows'])} rows]")
        print(f"\nBot: {state['answer']}")
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": state["answer"]})

        new = [ProposedFact(**p) for p in state["proposed_facts"] if p["status"] == "new"]
        for proposed in new:
            print(f"  + {proposed.text}")
        if new and input("Confirm? (y/n): ").strip().lower() == "y":
            for proposed in new:
                write_fact(proposed.fact, proposed.original_text)
            refresh_schema_text()
            print("Added.")


if __name__ == "__main__":
    main()
