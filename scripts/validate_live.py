"""Opt-in HTTP + real Ollama acceptance run. No simulated model replies.

Run from the repository root: python scripts/validate_live.py --model qwen3:4b
Writes a reviewable report including actual arguments, results and model answers.
"""

import argparse
import http.client
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ollama import Client
from agent import DEFAULT_MODEL, OLLAMA_HOST
from app import BakePlanServer
from tools import recommend_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "live-validation.json")
    args = parser.parse_args()
    installed = [item.model for item in Client(host=OLLAMA_HOST, timeout=5).list().models]
    if args.model not in installed:
        raise SystemExit(f"Model {args.model} is not installed. Available: {', '.join(installed)}")
    server = BakePlanServer(("127.0.0.1", 0), args.model)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    report = {"date": datetime.now(timezone.utc).isoformat(), "model": args.model,
              "installed_models": installed, "dataset": "14 synthetic days; not real customer data",
              "kind": "real Ollama and Python tool over local HTTP; no simulated model replies", "checks": []}
    cookie = None

    def request(path, payload):
        nonlocal cookie
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=400)
        connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})})
        response = connection.getresponse()
        if response.getheader("Set-Cookie"):
            cookie = response.getheader("Set-Cookie").split(";")[0]
        status, result = response.status, json.loads(response.read())
        connection.close()
        return status, result

    def check(name, message, inputs=None, reset=True, expect_tool=True, expected_status="ok"):
        if reset:
            request("/api/reset", {})
        started = time.monotonic()
        payload = {"message": message, **({"inputs": inputs} if inputs is not None else {})}
        status, result = request("/api/chat", payload)
        executed = [item for item in result.get("tool_calls", []) if item.get("executed")]
        passed = status == 200 and result.get("status") == expected_status and bool(executed) == expect_tool
        for item in executed:
            passed = passed and item["result"] == recommend_batch(**item["arguments"])
        entry = {"name": name, "request": payload, "http_status": status, "seconds": round(time.monotonic() - started, 2),
                 "passed": passed, "response": result}
        report["checks"].append(entry)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{'PASS' if passed else 'FAIL'} {name}: {entry['seconds']}s; executed={len(executed)}", flush=True)
        if not passed:
            print(json.dumps(result, ensure_ascii=True), flush=True)
        return result

    try:
        check("complete_form", "Plan production", {"product": "croissant", "current_stock": 10, "current_hour": 14})
        check("explanation_follow_up", "Why are there 6.93 leftovers?", reset=False, expect_tool=False)
        check("hypothetical_follow_up", "What if we have 2 croissants?", reset=False)
        check("return_to_actual", "Back to actual stock. Should we bake more?", reset=False)
        check("low_stock_chat", "It is 14:00 and we have 2 croissants. Should we bake more?")
        check("enough_stock_chat", "It is 13:00 and we still have 30 muffins. Do we need another batch?")
        check("near_closing_chat", "It is 17:00 and we have 2 muffins. Should we bake more?")
        check("closed_chat", "It is 18:00 and we have 7 croissants. Should we bake more?")
        check("unknown_product", "At 14:00, we have 10 donuts. Should we bake more?", expect_tool=False)
        check("negative_stock", "At 14:00, we have -1 croissants. Should we bake more?", expect_tool=False)
        check("partial_hour", "At 14:30, we have 10 croissants. Should we bake more?", expect_tool=False)
        check("missing_all", "Should we bake more?", expect_tool=False)
        check("reported_bug_missing_hour", "Croissants, we have 4.", reset=False, expect_tool=False)
        check("clarified_hour", "It is 14:00.", reset=False)
        report["all_passed"] = all(item["passed"] for item in report["checks"])
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    raise SystemExit(0 if report.get("all_passed") else 1)


if __name__ == "__main__":
    main()
