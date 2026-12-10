import json
import unittest
from unittest.mock import Mock

from ollama import ChatResponse

from agent import BakePlanAgent, execute_tool
from tools_demo import recommend_batch


def call_with(stock):
    return ChatResponse(message={
        "role": "assistant", "content": "", "tool_calls": [{"function": {
            "name": "recommend_batch",
            "arguments": {"product": "croissant", "current_stock": stock, "current_hour": 14},
        }}],
    })


class ContractTests(unittest.TestCase):
    def test_bad_integer_type_can_be_repaired_by_the_model(self):
        client = Mock()
        client.chat.side_effect = [
            call_with("10"), call_with(10),
            ChatResponse(message={"role": "assistant", "content": "Demo: bake 36."}),
        ]
        tool = Mock(side_effect=recommend_batch)
        agent = BakePlanAgent(client=client, tool_function=tool)
        result = agent.ask("It is 14:00. We have 10 croissants. Should we bake more?")
        self.assertEqual(result["status"], "ok")
        self.assertEqual([item["result"]["status"] for item in result["tool_calls"]], ["error", "ok"])
        tool.assert_called_once_with(product="croissant", current_stock=10, current_hour=14)
        second_request = client.chat.call_args_list[1].kwargs["messages"]
        error_messages = [message for message in second_request if message["role"] == "tool"]
        self.assertEqual(json.loads(error_messages[0]["content"])["status"], "error")

    def test_closing_hour_is_forwarded_to_real_tool(self):
        closed = {
            "status": "ok", "product": "croissant", "current_stock": 10,
            "expected_remaining_demand": 0.0, "recommended_batch": 0,
            "expected_leftovers": 10.0, "expected_unmet_demand": 0.0,
            "reason": "Shop is closed.",
        }
        tool = Mock(return_value=closed)
        result = execute_tool("recommend_batch", {
            "product": "croissant", "current_stock": 10, "current_hour": 18,
        }, tool)
        self.assertEqual(result, closed)
        tool.assert_called_once_with(product="croissant", current_stock=10, current_hour=18)


if __name__ == "__main__":
    unittest.main()
