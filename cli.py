"""First integration milestone: an interactive terminal demo."""

import json

from agent import BakePlanAgent, USING_DEMO


def show_tool(item):
    print(f"\n[TOOL CALL] {item['name']}")
    print("Arguments:", json.dumps(item["arguments"], ensure_ascii=False))
    print("Result:", json.dumps(item["result"], ensure_ascii=False, indent=2))


def main():
    agent = BakePlanAgent()
    print("BakePlan - Daily Bakery Production Planning")
    print(f"Model: {agent.model}")
    print("Commands: /reset to clear conversation, /bye to exit.")
    if USING_DEMO:
        print("\nDEMO MODE: fixed integration fixture; no sales dataset is connected.")
        print("Try: It is 14:00 and we have 10 croissants left. Should we bake another batch?")
    else:
        print("\nUsing tools.py. Make sure Alvaro's data files are also present.")
    while True:
        try:
            question = input("\nYou: ").strip()
            if question.lower() in ("/bye", "/exit"):
                break
            if question.lower() == "/reset":
                agent.reset()
                print("Conversation cleared.")
                continue
            if not question:
                continue
            print("BakePlan is working...", flush=True)
            result = agent.ask(question, on_tool=show_tool)
            print(f"\nBakePlan: {result['answer']}")
            print(f"[Status: {result['status']}; tool calls this turn: {len(result['tool_calls'])}]")
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye.")
            break
        except Exception as error:
            print(f"The request could not be completed ({type(error).__name__}): {error}")
            print("Try again or use /reset.")


if __name__ == "__main__":
    main()
