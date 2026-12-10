"""Local web interface using Python's standard library and the Ollama agent."""

import argparse
import json
import secrets
import threading
import time
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent import BakePlanAgent, DEFAULT_MODEL, OLLAMA_HOST, USING_DEMO
from context import FIELDS, validate_values

ROOT = Path(__file__).resolve().parent


class Session:
    def __init__(self, model):
        self.agent = BakePlanAgent(model=model)
        self.lock = threading.Lock()
        self.last_used = time.monotonic()


class BakePlanServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, model):
        super().__init__(address, Handler)
        self.model = model
        self.sessions = {}
        self.sessions_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return  # Do not log prompts or conversation data.

    def send_body(self, status, body, content_type="application/json; charset=utf-8", cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if cookie:
            self.send_header("Set-Cookie", f"bakeplan_session={cookie}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload, cookie=None):
        self.send_body(status, json.dumps(payload, allow_nan=False).encode("utf-8"), cookie=cookie)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_body(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/info":
            self.send_json(200, {"model": self.server.model, "demo_mode": USING_DEMO})
        elif self.path == "/api/health":
            from ollama import Client
            try:
                names = [item.model for item in Client(host=OLLAMA_HOST, timeout=5).list().models]
                installed = self.server.model in names
                self.send_json(200, {
                    "status": "ok" if installed else "error",
                    "model": self.server.model, "installed_models": names,
                    "message": f"Ollama is ready with {self.server.model}." if installed else (
                        f"Model {self.server.model} is not installed. Installed: {', '.join(names) or 'none'}. "
                        "Restart BakePlan with --model <installed-name>, or install the selected model explicitly."
                    ),
                })
            except Exception:
                self.send_json(200, {"status": "error", "message": "Cannot reach Ollama. Open Ollama and try again."})
        else:
            self.send_json(404, {"status": "error", "message": "Not found."})

    def session(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except Exception:
            pass
        item = cookies.get("bakeplan_session")
        session_id = item.value if item else None
        now = time.monotonic()
        with self.server.sessions_lock:
            expired = [key for key, value in self.server.sessions.items()
                       if now - value.last_used > 3600 and not value.lock.locked()]
            for key in expired:
                del self.server.sessions[key]
            if session_id not in self.server.sessions:
                if len(self.server.sessions) >= 100:
                    raise ValueError("Too many open sessions. Restart the local app.")
                session_id = secrets.token_urlsafe(24)
                self.server.sessions[session_id] = Session(self.server.model)
            current = self.server.sessions[session_id]
            current.last_used = now
        return session_id, current

    def do_POST(self):
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            self.send_json(403, {"status": "error", "message": "Cross-origin request rejected."})
            return
        if self.path not in ("/api/chat", "/api/reset"):
            self.send_json(404, {"status": "error", "message": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16000:
                raise ValueError("Please send a short JSON request.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object.")
            if self.path == "/api/chat":
                message = body.get("message")
                if not isinstance(message, str) or not message.strip() or len(message) > 3000:
                    raise ValueError("Enter a message between 1 and 3000 characters.")
                inputs = body.get("inputs")
                if "inputs" in body:
                    if not isinstance(inputs, dict) or set(inputs) != set(FIELDS):
                        raise ValueError("Planner inputs require product, current_stock and current_hour only.")
                    errors = validate_values(inputs)
                    if errors:
                        raise ValueError(" ".join(errors.values()))
            session_id, current = self.session()
        except ValueError as error:
            self.send_json(400, {"status": "error", "message": str(error)})
            return
        if not current.lock.acquire(blocking=False):
            self.send_json(409, {"status": "error", "message": "A request is already running. Please wait."})
            return
        try:
            if self.path == "/api/reset":
                current.agent.reset()
                self.send_json(200, {"status": "ok"}, cookie=session_id)
                return
            started = time.monotonic()
            result = current.agent.ask(message.strip(), inputs=inputs) if inputs is not None else current.agent.ask(message.strip())
            result["elapsed_seconds"] = round(time.monotonic() - started, 2)
            result["demo_mode"] = USING_DEMO
            self.send_json(200, result, cookie=session_id)
        except Exception:
            self.send_json(500, {"status": "error", "message": "The request could not be completed. Try a new conversation."})
        finally:
            current.last_used = time.monotonic()
            current.lock.release()


def main():
    parser = argparse.ArgumentParser(description="BakePlan local web application")
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = BakePlanServer(("127.0.0.1", args.port), args.model)
    except OSError as error:
        print(f"Cannot start the app: {error}. Try --port 8502.")
        return
    url = f"http://127.0.0.1:{args.port}"
    print(f"BakePlan: {url}\nModel: {args.model}")
    print("FIXED DEMO DATA - awaiting tools.py" if USING_DEMO else "Using tools.py")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBakePlan stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
