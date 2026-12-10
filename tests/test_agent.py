import unittest

from ollama import ChatResponse

from agent import BakePlanAgent, clean_answer, execute_tool
from tools_demo import recommend_batch


ARGS = {"product": "croissant", "current_stock": 10, "current_hour": 14}


def reply(content="", calls=None):
    return ChatResponse(message={"role": "assistant", "content": content, "tool_calls": calls})


def tool_reply():
    return reply(calls=[{"function": {"name": "recommend_batch", "arguments": ARGS}}])


class FakeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def chat(self, **kwargs):
        import copy
        self.requests.append(copy.deepcopy(kwargs))
        item = next(self.responses)
        if isinstance(item, Exception):
            raise item
        return item


class AgentTests(unittest.TestCase):
    def test_observed_reasoning_prefix_is_not_displayed(self):
        self.assertEqual(clean_answer("Internal text\n</think>\nFinal answer."), "Final answer.")
        self.assertEqual(clean_answer("<think>unfinished reasoning"), "")
        self.assertEqual(clean_answer("Normal answer."), "Normal answer.")

    def test_model_tool_request_is_executed_and_returned_to_model(self):
        client = FakeClient([tool_reply(), reply("Demo data: bake 36 croissants.")])
        events = []
        agent = BakePlanAgent(client=client, tool_function=recommend_batch)
        result = agent.ask("14:00, stock 10 croissants. Bake more?", events.append)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(events[0]["arguments"], ARGS)
        self.assertEqual(events[0]["result"]["recommended_batch"], 36)
        messages = client.requests[1]["messages"]
        self.assertEqual(messages[-1]["role"], "tool")
        self.assertEqual(messages[-1]["tool_name"], "recommend_batch")
        self.assertTrue(messages[-2]["tool_calls"])

    def test_follow_up_keeps_complete_turn_and_reset_clears_it(self):
        client = FakeClient([tool_reply(), reply("Demo result."), reply("Demo explanation.")])
        agent = BakePlanAgent(client=client, tool_function=recommend_batch)
        agent.ask("14:00, stock 10 croissants. Bake more?")
        agent.ask("Why?")
        roles = [message["role"] for message in client.requests[-1]["messages"]]
        self.assertEqual(roles, ["system", "user", "assistant", "tool", "assistant", "user"])
        agent.reset()
        self.assertEqual(agent.turns, [])

    def test_invalid_arguments_and_unknown_tools_are_not_executed(self):
        def must_not_run(**kwargs):
            self.fail("Invalid input must not run a tool")
        for arguments in [dict(ARGS, current_stock=-1), dict(ARGS, current_stock=True),
                          dict(ARGS, current_hour=19), dict(ARGS, current_stock="10"), {}]:
            self.assertEqual(execute_tool("recommend_batch", arguments, must_not_run)["status"], "error")
        self.assertEqual(execute_tool("delete_file", ARGS, must_not_run)["status"], "error")

    def test_network_failure_does_not_store_an_incomplete_turn(self):
        agent = BakePlanAgent(client=FakeClient([TimeoutError("test")]))
        result = agent.ask("14:00, stock 10 croissants. Bake more?")
        self.assertEqual(result["status"], "error")
        self.assertEqual(agent.turns, [])

    def test_repeated_model_calls_are_bounded(self):
        client = FakeClient([tool_reply() for _ in range(4)])
        agent = BakePlanAgent(client=client, tool_function=recommend_batch)
        result = agent.ask("14:00, stock 10 croissants")
        self.assertEqual(result["status"], "error")
        self.assertEqual(len(result["tool_calls"]), 3)
        self.assertEqual(len(client.requests), 4)
        self.assertEqual(agent.turns, [])

    def test_tool_error_cannot_be_replaced_with_an_invented_forecast(self):
        def broken_tool(**kwargs):
            raise FileNotFoundError("Missing sales.csv")
        client = FakeClient([tool_reply(), reply("Bake 999 units.")])
        agent = BakePlanAgent(client=client, tool_function=broken_tool)
        result = agent.ask("14:00, stock 10 croissants")
        self.assertIn("Missing sales.csv", result["answer"])
        self.assertNotIn("999", result["answer"])


if __name__ == "__main__":
    unittest.main()
