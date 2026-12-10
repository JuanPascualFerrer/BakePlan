"""Ollama agent orchestration; forecasting belongs in Alvaro's tools.py."""

import json
import math
import os
import re

from ollama import Client

from prompts import SYSTEM_PROMPT
from context import PlanningContext, validate_values

# The fixture is imported explicitly by tests only. Missing real code is an error.
from tools import recommend_batch

USING_DEMO = False
DEFAULT_MODEL = os.environ.get("BAKEPLAN_MODEL", "qwen3:4b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")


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


def execute_tool(name: str, arguments: dict, tool_function=recommend_batch, confirmed=None) -> dict:
    """Allow only our planning tool and validate arguments before execution."""
    if name != "recommend_batch":
        return {"status": "error", "message": "Unknown tool. Only recommend_batch is allowed."}
    required = {"product", "current_stock", "current_hour"}
    if not isinstance(arguments, dict) or set(arguments) != required:
        return {"status": "error", "message": "Provide product, current_stock and current_hour only."}
    errors = validate_values(arguments)
    if errors:
        return {"status": "error", "message": " ".join(errors.values())}
    if arguments["product"] not in ("croissant", "baguette", "muffin"):
        return {"status": "error", "message": "Use the lowercase singular product identifier."}
    if confirmed is not None and arguments != confirmed:
        return {"status": "error", "message": (
            "Arguments disagree with confirmed user inputs. Retry with exactly "
            + json.dumps(confirmed) + ". Do not infer missing values."
        )}
    try:
        result = tool_function(**arguments)
        if not isinstance(result, dict) or result.get("status") not in ("ok", "error"):
            raise ValueError("Tool must return a dictionary with status ok or error.")
        if result["status"] == "error":
            if set(result) != {"status", "message"} or not isinstance(result["message"], str):
                raise ValueError("Tool errors must contain status and a text message only.")
        else:
            keys = {"status", "product", "current_stock", "expected_remaining_demand",
                    "recommended_batch", "expected_leftovers", "expected_unmet_demand", "reason"}
            if set(result) != keys:
                raise ValueError("Tool success must contain exactly the eight contract keys.")
            if result["product"] != arguments["product"] or result["current_stock"] != arguments["current_stock"]:
                raise ValueError("Tool output disagrees with the requested product or stock.")
            if type(result["current_stock"]) is not int or type(result["recommended_batch"]) is not int or result["recommended_batch"] < 0:
                raise ValueError("Tool stock and batch must be non-negative integers.")
            for key in ("expected_remaining_demand", "expected_leftovers", "expected_unmet_demand"):
                if type(result[key]) not in (int, float) or not math.isfinite(result[key]) or result[key] < 0:
                    raise ValueError(f"Invalid tool quantity: {key}.")
            if not isinstance(result["reason"], str) or not result["reason"].strip():
                raise ValueError("Tool reason must be non-empty text.")
        json.dumps(result, allow_nan=False)
        return result
    except Exception as error:
        return {"status": "error", "message": f"Planning tool failed ({type(error).__name__}): {error}"}


class BakePlanAgent:
    def __init__(self, model=None, client=None, tool_function=recommend_batch):
        self.model = model or DEFAULT_MODEL
        self.client = client if client is not None else Client(
            host=OLLAMA_HOST, timeout=90.0
        )
        self.tool_function = tool_function
        self.turns = []
        self.context = PlanningContext()

    def reset(self):
        self.turns.clear()
        self.context = PlanningContext()

    def ask(self, question: str, on_tool=None, inputs=None) -> dict:
        if not isinstance(question, str) or not question.strip():
            return {"status": "error", "answer": "Please enter a question.", "tool_calls": []}
        turn = [{"role": "user", "content": question}]
        before = self.context.snapshot()
        problem = self.context.update(question, inputs)
        if problem:
            turn.append({"role": "assistant", "content": problem})
            self.turns = (self.turns + [turn])[-6:]
            return {"status": "ok", "answer": problem, "tool_calls": [],
                    "input_required": True, "context": self.context.snapshot()}
        confirmed = dict(self.context.active)
        require_tool = (inputs is not None or before != self.context.snapshot()
                        or not re.match(r"\s*(?:why\b|explain\b|how (?:did|does|do|is|are)\b)", question, re.I)
                        or not any(m.get("role") == "tool" for t in self.turns for m in t))
        if require_tool:
            turn[0]["content"] += (
                "\n\nApplication-validated inputs for a NEW calculation: " + json.dumps(confirmed) +
                ". Request recommend_batch with these exact arguments now; previous forecasts "
                "do not replace this calculation. This is " +
                ("a hypothetical scenario; actual inventory is unchanged." if self.context.scenario is not None
                 else "the confirmed actual stock, not an earlier hypothetical scenario.")
            )
        # Respect the model's declared thinking default. The installed Qwen is
        # thinking-only: forcing think=False leaks reasoning into content.
        # The soft switch also requests brevity on models that support it.
        turn[0]["content"] += "\n/no_think"
        messages = [{"role": "system", "content": SYSTEM_PROMPT +
                     "\nValidated user context (authoritative for this turn): " +
                     json.dumps(self.context.snapshot())}]
        # A fresh calculation needs confirmed inputs, not stale forecasts from
        # another scenario. Keep complete protocol history for explanations.
        if not require_tool:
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
                    think=None,
                    stream=False,
                    options={"temperature": 0, "num_predict": 3072, "num_ctx": 8192},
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
                    "context": self.context.snapshot(),
                }

            message = response.message.model_dump(exclude_none=True)
            message["content"] = clean_answer(message.get("content", ""))
            message.pop("thinking", None)
            calls = response.message.tool_calls or []

            if response.done_reason == "length" and not calls:
                return {"status": "error", "answer": (
                    "The model reached its generation limit without a complete final answer. "
                    "Try a shorter question or use /reset."
                ), "tool_calls": trace, "context": self.context.snapshot()}

            if not calls:
                answer = message["content"]
                if require_tool and not trace:
                    # Ask the model to request the real tool; never manufacture a call.
                    messages.append({"role": "system", "content": (
                        "No recommendation is available yet. Request recommend_batch now with "
                        + json.dumps(confirmed) + ". Only tool results can support a recommendation."
                    )})
                    continue
                if not answer:
                    return {
                        "status": "error",
                        "answer": "No final answer was returned. Try a shorter question or use /reset.",
                        "tool_calls": trace,
                    }
                # Do not let an explanation replace a failed tool with made-up figures.
                if trace and trace[-1]["result"]["status"] != "ok":
                    answer = "No production recommendation is available. " + trace[-1]["result"]["message"]
                    message["content"] = answer
                elif self.context.scenario is not None:
                    answer = "Hypothetical scenario (actual inventory unchanged):\n" + answer
                    message["content"] = answer
                turn.append(message)
                self.turns = (self.turns + [turn])[-6:]
                return {"status": "error" if trace and trace[-1]["result"]["status"] == "error" else "ok",
                        "answer": answer, "tool_calls": trace, "context": self.context.snapshot()}

            if len(trace) + len(calls) > 3:
                break
            messages.append(message)
            turn.append(message)
            for call in calls:
                name = call.function.name
                arguments = call.function.arguments
                executed = []
                def tracked_tool(**kwargs):
                    executed.append(True)
                    return self.tool_function(**kwargs)
                result = execute_tool(name, arguments, tracked_tool, confirmed=confirmed)
                item = {"name": name, "arguments": arguments, "result": result, "executed": bool(executed)}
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
            "answer": "The model/tool-call limit was reached without a completed answer. Please simplify the question or use /reset.",
            "tool_calls": trace,
            "context": self.context.snapshot(),
        }
