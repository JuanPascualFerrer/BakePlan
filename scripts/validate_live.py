"""Opt-in HTTP + real Ollama acceptance run. No simulated model replies.

Run from the repository root: python scripts/validate_live.py --model qwen3:4b
Writes a reviewable report including actual arguments, results and model answers.
"""

import argparse
import functools
import http.client
import json
import sys
import socket
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ollama import Client
from agent import DEFAULT_MODEL, OLLAMA_HOST
from app import BakePlanServer
from tools import _recommend, recommend_batch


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

    def check(name, message, inputs=None, reset=True, expect_tool=True, expected_status="ok",
              expected_http=200, tool_override=None, client_override=None, fault=None):
        if reset:
            request("/api/reset", {})
        started = time.monotonic()
        payload = {"message": message, **({"inputs": inputs} if inputs is not None else {})}
        session = server.sessions[cookie.split("=", 1)[1]]
        original_tool, original_client = session.agent.tool_function, session.agent.client
        if tool_override is not None:
            session.agent.tool_function = tool_override
        if client_override is not None:
            session.agent.client = client_override
        try:
            status, result = request("/api/chat", payload)
        finally:
            session.agent.tool_function, session.agent.client = original_tool, original_client
        executed = [item for item in result.get("tool_calls", []) if item.get("executed")]
        passed = status == expected_http and result.get("status") == expected_status and (expect_tool is None or bool(executed) == expect_tool)
        for item in executed:
            passed = passed and item["result"] == (tool_override or recommend_batch)(**item["arguments"])
        entry = {"name": name, "request": payload, "http_status": status, "seconds": round(time.monotonic() - started, 2),
                 "passed": passed, "response": result, **({"fault_injection": fault} if fault else {})}
        report["checks"].append(entry)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{'PASS' if passed else 'FAIL'} {name}: {entry['seconds']}s; executed={len(executed)}", flush=True)
        if not passed:
            print(json.dumps(result, ensure_ascii=True), flush=True)
        return result

    try:
        check("complete_form", "Plan production", {"product": "croissant", "current_stock": 10, "current_hour": 14})
        check("explanation_follow_up", "Why are there 6.93 leftovers?", reset=False, expect_tool=None)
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
        check("invalid_json_integer_type", "Plan production", {"product": "croissant", "current_stock": True, "current_hour": 14},
              expect_tool=False, expected_status="error", expected_http=400)
        with tempfile.TemporaryDirectory() as temporary:
            missing_tool = functools.partial(_recommend, sales_path=Path(temporary) / "missing-sales.csv")
            check("missing_data_live_model", "It is 14:00 and we have 10 croissants. Should we bake more?",
                  expected_status="error", tool_override=missing_tool,
                  fault="Actual tool reads a missing temporary sales path; real Ollama response, no dataset changes.")
        with socket.socket() as unavailable:
            unavailable.bind(("127.0.0.1", 0))  # bound, not listening: real connection refusal
            offline = Client(host=f"http://127.0.0.1:{unavailable.getsockname()[1]}", timeout=1)
            check("ollama_unavailable", "It is 14:00 and we have 10 croissants. Should we bake more?",
                  expect_tool=False, expected_status="error", client_override=offline,
                  fault="Client targets a bound, non-listening loopback port; actual connection error, not a simulated model reply.")
        check("recovery_after_unavailable", "Try again", reset=False)
        report["all_passed"] = all(item["passed"] for item in report["checks"])
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    raise SystemExit(0 if report.get("all_passed") else 1)


if __name__ == "__main__":
    main()
