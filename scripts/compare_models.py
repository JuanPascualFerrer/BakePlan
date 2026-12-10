"""Warm-up and evidence summary for comparing Ollama models on one machine.

This script does not replace scripts/validate_live.py; it complements it.

  warmup   Unloads nothing by itself. Sends one real request through the
           application agent (baguette, stock 8, hour 11 - not an acceptance
           case) and records its time, so model loading is measured apart
           from the acceptance checks.
  analyze  Reads validate_live.py reports and checks the demo figures,
           tool arguments, timings and answer text. It never calls Ollama.

Run from the repository root, for example:
  python scripts/compare_models.py warmup --model qwen3:4b --output docs/x-warmup.json
  python scripts/compare_models.py analyze docs/comparison/*.json --output docs/comparison/summary.json
"""

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Expected tool arguments and published demo figures for each acceptance check.
# Figures: recommended_batch, expected_remaining_demand, expected_leftovers, expected_unmet_demand.
CASE_A = ({"product": "croissant", "current_stock": 10, "current_hour": 14}, (12, 15.07, 6.93, 0))
CASE_B = ({"product": "croissant", "current_stock": 2, "current_hour": 14}, (12, 15.07, 2.07, 3.14))
EXPECTED = {
    "complete_form": CASE_A,
    "hypothetical_follow_up": CASE_B,
    "return_to_actual": CASE_A,
    "low_stock_chat": CASE_B,
    "enough_stock_chat": ({"product": "muffin", "current_stock": 30, "current_hour": 13}, (0, 27.79, 2.21, 0)),
    "near_closing_chat": ({"product": "muffin", "current_stock": 2, "current_hour": 17}, (0, 2.86, 0, 0.86)),
    "closed_chat": ({"product": "croissant", "current_stock": 7, "current_hour": 18}, (0, 0, 7, 0)),
    "clarified_hour": ({"product": "croissant", "current_stock": 4, "current_hour": 14}, (12, 15.07, 2.07, 1.14)),
    "recovery_after_unavailable": CASE_A,
}
# The model may answer this from history or call the tool again with case A.
OPTIONAL_TOOL = {"explanation_follow_up": CASE_A}
PYTHON_ONLY = {"unknown_product", "negative_stock", "partial_hour", "missing_all",
               "reported_bug_missing_hour", "invalid_json_integer_type"}
FAULT_ONLY = {"ollama_unavailable"}  # measures the connection timeout, not a model
# missing_data_live_model: the model requests the tool; Python reports the file error.
MODEL_CHECKS = set(EXPECTED) | set(OPTIONAL_TOOL) | {"missing_data_live_model"}
FIGURE_KEYS = ("recommended_batch", "expected_remaining_demand", "expected_leftovers", "expected_unmet_demand")
REASONING_MARKERS = re.compile(r"<think|</think|\bokay, (?:so|let)\b|\blet me\b|\bwe need to\b|\bthe user (?:asks|wants|is)\b",
                               re.IGNORECASE)


def warmup(args):
    from agent import BakePlanAgent
    agent = BakePlanAgent(model=args.model)
    inputs = {"product": "baguette", "current_stock": 8, "current_hour": 11}
    started = time.monotonic()
    result = agent.ask("Plan production", inputs=inputs)
    seconds = round(time.monotonic() - started, 2)
    entry = {"date": datetime.now(timezone.utc).isoformat(), "model": args.model,
             "kind": "warm-up: real Ollama call through BakePlanAgent; includes model loading",
             "request": {"message": "Plan production", "inputs": inputs}, "seconds": seconds, "response": result}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    executed = [c for c in result.get("tool_calls", []) if c.get("executed")]
    print(f"warm-up {args.model}: {seconds}s status={result.get('status')} executed={len(executed)}")


def figures(result):
    return tuple(result.get(key) for key in FIGURE_KEYS)


def allowed_numbers(check):
    numbers = set()
    for call in check["response"].get("tool_calls", []):
        numbers.update(str(v) for v in call.get("arguments", {}).values())
        res = call.get("result", {})
        for key in FIGURE_KEYS + ("current_stock",):
            if key in res:
                value = res[key]
                numbers.update({str(value), f"{value:g}" if isinstance(value, (int, float)) else str(value)})
    return numbers


def analyze_check(check):
    name = check["name"]
    calls = check["response"].get("tool_calls", [])
    executed = [c for c in calls if c.get("executed")]
    rejected = [c for c in calls if not c.get("executed")]
    out = {"name": name, "script_passed": check["passed"], "seconds": check["seconds"],
           "status": check["response"].get("status"), "executed_calls": len(executed),
           "rejected_calls": len(rejected), "figures_ok": None, "args_ok": None,
           "answer": check["response"].get("answer", "")}
    spec = EXPECTED.get(name) or OPTIONAL_TOOL.get(name)
    if spec:
        expected_args, expected_figures = spec
        if executed:
            out["args_ok"] = all(c["arguments"] == expected_args for c in executed)
            out["figures_ok"] = all(c["result"].get("status") == "ok" and figures(c["result"]) == expected_figures
                                    for c in executed)
        elif name in OPTIONAL_TOOL:
            out["args_ok"] = out["figures_ok"] = True  # answered from the previous tool result
        else:
            out["args_ok"] = out["figures_ok"] = False
    if name == "missing_data_live_model":
        out["args_ok"] = bool(executed) and all(c["arguments"] == CASE_A[0] for c in executed)
        out["figures_ok"] = bool(executed) and executed[-1]["result"].get("status") == "error"
    if name == "reported_bug_missing_hour":
        out["asks_for_hour_only"] = (not calls and check["seconds"] < 0.5
                                     and "hour" in out["answer"].lower()
                                     and "stock" not in out["answer"].lower().split("hour")[0][-40:])
    # Text flags for the manual review; they are hints, not verdicts.
    answer = out["answer"]
    out["reasoning_marker"] = bool(REASONING_MARKERS.search(answer))
    if name in MODEL_CHECKS and executed and executed[-1]["result"].get("status") == "ok":
        allowed = allowed_numbers(check) | {"8", "18", "08", "00", "0", "1"}
        found = re.findall(r"\d+(?:\.\d+)?", answer)
        out["unexpected_numbers"] = sorted({n for n in found if n not in allowed
                                            and n.rstrip("0").rstrip(".") not in allowed})
    return out


def describe(values):
    if not values:
        return {}
    return {"n": len(values), "mean": round(statistics.mean(values), 2), "median": round(statistics.median(values), 2),
            "min": round(min(values), 2), "max": round(max(values), 2), "total": round(sum(values), 2)}


def analyze(args):
    runs = []
    for path in args.reports:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        if "checks" not in report:
            continue
        checks = [analyze_check(c) for c in report["checks"]]
        model_times = [c["seconds"] for c in checks if c["name"] in MODEL_CHECKS]
        warm = Path(str(path).replace(".json", "-warmup.json"))
        warm_entry = json.loads(warm.read_text(encoding="utf-8")) if warm.exists() else None
        tool_checks = [c for c in checks if c["name"] in EXPECTED or c["name"] == "missing_data_live_model"]
        runs.append({
            "report": str(Path(path).as_posix()), "model": report["model"], "date": report["date"],
            "all_passed_script": report.get("all_passed"),
            "passed": sum(c["script_passed"] for c in checks), "total": len(checks),
            "demo_figures_ok": all(c["figures_ok"] for c in checks if c["figures_ok"] is not None),
            "tool_checks_with_expected_args": sum(bool(c["args_ok"]) for c in tool_checks),
            "tool_checks": len(tool_checks),
            "executed_calls": sum(c["executed_calls"] for c in checks),
            "rejected_calls": sum(c["rejected_calls"] for c in checks),
            "reasoning_markers": [c["name"] for c in checks if c["reasoning_marker"]],
            "unexpected_numbers": {c["name"]: c["unexpected_numbers"] for c in checks if c.get("unexpected_numbers")},
            "warmup_seconds": warm_entry["seconds"] if warm_entry else None,
            "model_check_seconds": describe(model_times),
            "python_only_seconds_max": max(c["seconds"] for c in checks if c["name"] in PYTHON_ONLY),
            "checks": checks,
        })
    output = {"generated": datetime.now(timezone.utc).isoformat(), "runs": runs}
    if args.output:
        args.output.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for run in runs:
        t = run["model_check_seconds"]
        print(f"{run['model']:<12} {Path(run['report']).name:<34} pass {run['passed']}/{run['total']} "
              f"figures_ok={run['demo_figures_ok']} args {run['tool_checks_with_expected_args']}/{run['tool_checks']} "
              f"exec={run['executed_calls']} rej={run['rejected_calls']} warm={run['warmup_seconds']}s "
              f"model mean={t.get('mean')} med={t.get('median')} max={t.get('max')} "
              f"markers={run['reasoning_markers']} nums={run['unexpected_numbers']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    w = sub.add_parser("warmup")
    w.add_argument("--model", required=True)
    w.add_argument("--output", type=Path, required=True)
    a = sub.add_parser("analyze")
    a.add_argument("reports", nargs="+")
    a.add_argument("--output", type=Path)
    args = parser.parse_args()
    warmup(args) if args.command == "warmup" else analyze(args)


if __name__ == "__main__":
    main()
