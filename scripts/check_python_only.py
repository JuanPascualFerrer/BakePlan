"""Show that the missing-hour clarification never reaches Ollama or the tool.

The client is a sentinel that fails if it is called. Run from the repository root.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import BakePlanAgent
from tools import recommend_batch

class Sentinel:
    calls = 0
    def chat(self, *args, **kwargs):
        Sentinel.calls += 1
        raise AssertionError("model called")

tool_calls = []
def tool(**kwargs):
    tool_calls.append(kwargs)
    return recommend_batch(**kwargs)

agent = BakePlanAgent(model="sentinel", client=Sentinel(), tool_function=tool)
first = agent.ask("Should we bake more?")
second = agent.ask("Croissants, we have 4.")
result = {"first_answer": first["answer"], "second_answer": second["answer"],
          "context": second["context"], "model_calls": Sentinel.calls, "tool_calls": len(tool_calls),
          "passed": Sentinel.calls == 0 and not tool_calls and "hour" in second["answer"]
          and "stock" not in second["answer"] and second["context"]["active"] == {"product": "croissant", "current_stock": 4}}
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["passed"] else 1)
