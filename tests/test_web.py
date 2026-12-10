import http.client
import json
import threading
import unittest
from unittest.mock import patch

from app import BakePlanServer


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


if __name__ == "__main__":
    unittest.main()
