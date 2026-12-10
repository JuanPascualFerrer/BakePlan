"""Ollama agent orchestration; forecasting belongs in Alvaro's tools.py."""

import json
import re
from pathlib import Path

from ollama import Client

from prompts import SYSTEM_PROMPT

# Once Alvaro's tools.py is placed here, it replaces the fixed fixture.
# An error inside the real tools.py must remain visible, not trigger demo mode.
USING_DEMO = not Path(__file__).with_name("tools.py").is_file()
if USING_DEMO:
    from tools_demo import recommend_batch
else:
    from tools import recommend_batch


TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "recommend_batch",
        "description": (
            "Get a bakery production recommendation from sales data and stock. "
            "Use for every production recommendation; do not guess missing inputs."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product": {"type": "string", "enum": ["croissant", "baguette", "muffin"]},
                "current_stock": {"type": "integer", "minimum": 0},
                "current_hour": {"type": "integer", "minimum": 8, "maximum": 18},
            },
            "required": ["product", "current_stock", "current_hour"],
            "additionalProperties": False,
        },
    },
}


def clean_answer(content: str) -> str:
    """Remove marked reasoning, including a prefix ending with </think>."""
    text = content or ""
    if re.search(r"</think>", text, flags=re.IGNORECASE):
        text = re.split(r"</think>", text, flags=re.IGNORECASE)[-1]
    # Do not display an unfinished reasoning block if generation was truncated.
    text = re.split(r"<think>", text, flags=re.IGNORECASE)[0]
    return text.strip()


def execute_tool(name: str, arguments: dict, tool_function=recommend_batch) -> dict:
    """Allow only our planning tool and validate arguments before execution."""
    if name != "recommend_batch":
        return {"status": "error", "message": "Unknown tool. Only recommend_batch is allowed."}
    required = {"product", "current_stock", "current_hour"}
    if not isinstance(arguments, dict) or set(arguments) != required:
        return {"status": "error", "message": "Provide product, current_stock and current_hour only."}
    if arguments["product"] not in ("croissant", "baguette", "muffin"):
        return {"status": "error", "message": "Unknown product. Use croissant, baguette or muffin."}
    if type(arguments["current_stock"]) is not int or arguments["current_stock"] < 0:
        return {"status": "error", "message": "Stock must be a non-negative integer."}
    if type(arguments["current_hour"]) is not int or not 8 <= arguments["current_hour"] <= 18:
        return {"status": "error", "message": "Hour must be an integer from 8 to 18."}
    try:
        result = tool_function(**arguments)
        if not isinstance(result, dict) or result.get("status") not in ("ok", "error"):
            raise ValueError("Tool must return a dictionary with status ok or error.")
        json.dumps(result, allow_nan=False)
        return result
    except Exception as error:
        return {"status": "error", "message": f"Planning tool failed ({type(error).__name__}): {error}"}


class BakePlanAgent:
    def __init__(self, model="qwen3:4b", client=None, tool_function=recommend_batch):
        self.model = model
        self.client = client if client is not None else Client(
            host="http://127.0.0.1:11434", timeout=90.0
        )
        self.tool_function = tool_function
        self.turns = []

    def reset(self):
        self.turns.clear()

    def ask(self, question: str, on_tool=None) -> dict:
        if not question.strip():
            return {"status": "error", "answer": "Please enter a question.", "tool_calls": []}
        turn = [{"role": "user", "content": question}]
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for previous_turn in self.turns[-6:]:
            messages.extend(previous_turn)
        messages.extend(turn)
        trace = []

        # Bound both model rounds and tool calls to avoid an endless agent loop.
        for _ in range(4):
            try:
                response = self.client.chat(
                    model=self.model,
                    messages=messages,
                    tools=[TOOL_SCHEMA],
                    think=False,
                    stream=False,
                    options={"temperature": 0, "num_predict": 1536, "num_ctx": 8192},
                )
            except Exception as error:
                return {
                    "status": "error",
                    "answer": (
                        f"Ollama request failed ({type(error).__name__}). "
                        f"Check that Ollama is running and {self.model} is installed. "
                        "No forecast has been invented. Try again or use /reset."
                    ),
                    "tool_calls": trace,
                }

            message = response.message.model_dump(exclude_none=True)
            message["content"] = clean_answer(message.get("content", ""))
            message.pop("thinking", None)
            calls = response.message.tool_calls or []

            if not calls:
                answer = message["content"]
                if not answer:
                    return {
                        "status": "error",
                        "answer": "No final answer was returned. Try a shorter question or use /reset.",
                        "tool_calls": trace,
                    }
                # Do not let an explanation replace a failed tool with made-up figures.
                if trace and not any(item["result"]["status"] == "ok" for item in trace):
                    answer = "No production recommendation is available. " + trace[-1]["result"]["message"]
                    message["content"] = answer
                turn.append(message)
                self.turns = (self.turns + [turn])[-6:]
                return {"status": "ok", "answer": answer, "tool_calls": trace}

            if len(trace) + len(calls) > 3:
                break
            messages.append(message)
            turn.append(message)
            for call in calls:
                name = call.function.name
                arguments = call.function.arguments
                result = execute_tool(name, arguments, self.tool_function)
                item = {"name": name, "arguments": arguments, "result": result}
                trace.append(item)
                if on_tool is not None:
                    on_tool(item)
                tool_message = {
                    "role": "tool", "tool_name": name,
                    "content": json.dumps(result, ensure_ascii=False, allow_nan=False),
                }
                messages.append(tool_message)
                turn.append(tool_message)

        return {
            "status": "error",
            "answer": "The tool-call limit was reached. Please simplify the question or use /reset.",
            "tool_calls": trace,
        }
