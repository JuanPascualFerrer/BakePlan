"""Record Ollama token counts per model round for case A (croissant, 10, 14).

Wraps the agent's real client to read eval_count, eval_duration and the length
of the separate (never displayed) thinking field. Run from the repository root:
  python scripts/token_usage.py qwen3:4b qwen3:8b llama3.1:8b --output docs/x.json
"""
import argparse, json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import BakePlanAgent

parser = argparse.ArgumentParser()
parser.add_argument("models", nargs="+")
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
out = []
for model in args.models:
    subprocess.run(["ollama", "stop", model], capture_output=True)
    agent = BakePlanAgent(model=model)
    rounds, real_chat = [], agent.client.chat
    def chat(*a, **k):
        r = real_chat(*a, **k)
        rounds.append({"eval_count": r.eval_count, "prompt_eval_count": r.prompt_eval_count,
                       "eval_seconds": round((r.eval_duration or 0) / 1e9, 2),
                       "load_seconds": round((r.load_duration or 0) / 1e9, 2),
                       "thinking_chars": len(r.message.thinking or ""), "content_chars": len(r.message.content or ""),
                       "tool_calls": len(r.message.tool_calls or [])})
        return r
    agent.client.chat = chat
    for label in ("cold", "warm"):
        rounds.clear(); agent.reset()
        t = time.monotonic()
        res = agent.ask("Plan production", inputs={"product": "croissant", "current_stock": 10, "current_hour": 14})
        out.append({"model": model, "run": label, "seconds": round(time.monotonic() - t, 2),
                    "status": res["status"], "model_rounds": list(rounds)})
        print(json.dumps(out[-1]))
    subprocess.run(["ollama", "stop", model], capture_output=True)
args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
