import http.client
import json
import threading
import unittest
from unittest.mock import Mock, patch

from app import BakePlanServer
from tools import recommend_batch
from test_agent import FakeClient, reply, tool_reply


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = BakePlanServer(("127.0.0.1", 0), "qwen3:4b")
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        status, response_headers, data = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return status, response_headers, data

    def test_home_and_info_load_without_calling_ollama(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Talk to BakePlan", body)
        self.assertIn("text/html", headers["Content-Type"])
        status, _, body = self.request("GET", "/api/info")
        self.assertEqual(json.loads(body)["model"], "qwen3:4b")

    def test_bad_json_and_empty_message_are_rejected(self):
        for body in ["not-json", '[]', '{}', '{"message":""}']:
            status, _, _ = self.request("POST", "/api/chat", body)
            self.assertEqual(status, 400)

    def test_cross_origin_request_is_rejected(self):
        status, _, _ = self.request("POST", "/api/reset", "{}", {"Origin": "https://example.com"})
        self.assertEqual(status, 403)

    def test_chat_uses_cookie_session_and_reset_clears_its_memory(self):
        def fake_ask(agent, message):
            agent.turns.append([{"role": "user", "content": message}])
            return {"status": "ok", "answer": "Test response", "tool_calls": []}
        with patch("app.BakePlanAgent.ask", fake_ask):
            status, headers, body = self.request("POST", "/api/chat", '{"message":"Hello"}')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["answer"], "Test response")
        cookie = headers["Set-Cookie"].split(";")[0]
        key = cookie.split("=", 1)[1]
        self.assertTrue(self.server.sessions[key].agent.turns)
        status, _, _ = self.request("POST", "/api/reset", "{}", {"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(self.server.sessions[key].agent.turns, [])

    def test_planner_inputs_are_forwarded_as_structured_facts(self):
        inputs = {"product": "croissant", "current_stock": 10, "current_hour": 14}
        with patch("app.BakePlanAgent.ask", return_value={"status": "ok", "answer": "test", "tool_calls": []}) as ask:
            status, _, _ = self.request("POST", "/api/chat", json.dumps({"message": "Plan production", "inputs": inputs}))
        self.assertEqual(status, 200)
        ask.assert_called_once_with("Plan production", inputs=inputs)

    def test_invalid_structured_inputs_are_rejected_before_agent_runs(self):
        inputs = {"product": "croissant", "current_stock": 10, "current_hour": 14}
        bad = [None, {}, dict(inputs, extra=1), dict(inputs, product="donut"),
               dict(inputs, current_stock=-1), dict(inputs, current_stock=True),
               dict(inputs, current_stock="10"), dict(inputs, current_hour=14.5)]
        with patch("app.BakePlanAgent.ask") as ask:
            for value in bad:
                with self.subTest(value=value):
                    status, _, _ = self.request("POST", "/api/chat", json.dumps({"message": "Plan production", "inputs": value}))
                    self.assertEqual(status, 400)
        ask.assert_not_called()

    def test_reported_hour_bug_is_blocked_through_http_session(self):
        with patch("agent.Client") as client:
            cookie = None
            for text in ("Should we bake more?", "Croissants, we have 4."):
                status, headers, body = self.request("POST", "/api/chat", json.dumps({"message": text}),
                                                   {"Cookie": cookie} if cookie else {})
                cookie = headers["Set-Cookie"].split(";")[0]
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["tool_calls"], [])
            self.assertIn("current hour", json.loads(body)["answer"])
            client.return_value.chat.assert_not_called()

    def test_health_reports_offline_and_missing_model_without_changing_model(self):
        with patch("ollama.Client", side_effect=ConnectionError("offline")):
            _, _, body = self.request("GET", "/api/health")
            self.assertIn("Cannot reach Ollama", json.loads(body)["message"])
        with patch("ollama.Client") as client:
            client.return_value.list.return_value.models = [Mock(model="other:small")]
            _, _, body = self.request("GET", "/api/health")
            result = json.loads(body)
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["model"], "qwen3:4b")
            self.assertIn("--model", result["message"])
        self.assertEqual(self.server.model, "qwen3:4b")

    def test_busy_request_is_rejected_and_server_recovers_after_call_limit(self):
        _, headers, _ = self.request("POST", "/api/reset", "{}")
        cookie = headers["Set-Cookie"].split(";")[0]
        current = self.server.sessions[cookie.split("=", 1)[1]]
        current.lock.acquire()
        try:
            status, _, _ = self.request("POST", "/api/chat", '{"message":"Hello"}', {"Cookie": cookie})
            self.assertEqual(status, 409)
        finally:
            current.lock.release()
        current.agent.client = FakeClient([tool_reply()] * 4 + [tool_reply(), reply("Recovered")])
        current.agent.tool_function = recommend_batch
        for expected in ("error", "ok"):
            status, _, body = self.request("POST", "/api/chat", json.dumps({"message": "14:00, stock 10 croissants"}), {"Cookie": cookie})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["status"], expected)


if __name__ == "__main__":
    unittest.main()
