"""Safety regressions with simulated Ollama replies and the real planning tool."""

import copy
import unittest
from unittest.mock import Mock

from ollama import ChatResponse

from agent import BakePlanAgent, execute_tool
from tools import recommend_batch
from test_agent import FakeClient, reply

ARGS = {"product": "croissant", "current_stock": 10, "current_hour": 14}
QUESTION = "It is 14:00 and we have 10 croissants left. Should we bake more?"


def call(**changes):
    return ChatResponse(message={"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "recommend_batch", "arguments": dict(ARGS, **changes)}}
    ]})


class ContextTests(unittest.TestCase):
    def make_agent(self, responses):
        client = FakeClient(responses)
        tool = Mock(side_effect=recommend_batch)
        return BakePlanAgent(client=client, tool_function=tool), client, tool

    def test_reported_sequence_never_executes_an_invented_hour(self):
        agent, client, tool = self.make_agent([call(current_stock=4, current_hour=10)])
        agent.ask("Should we bake more?")
        result = agent.ask("Croissants, we have 4.")
        self.assertIn("current hour", result["answer"])
        self.assertNotIn("current_hour", agent.context.active)
        self.assertEqual(agent.context.active["current_stock"], 4)
        self.assertEqual(result["tool_calls"], [])
        self.assertEqual(client.requests, [])
        tool.assert_not_called()

    def test_stock_ten_is_not_hour_ten(self):
        agent, _, tool = self.make_agent([])
        result = agent.ask("Croissants, we have 10.")
        self.assertTrue(result["input_required"])
        self.assertNotIn("current_hour", agent.context.active)
        tool.assert_not_called()

    def test_requested_production_and_past_sales_are_not_current_stock(self):
        for question in ("At 14:00, should we bake 10 croissants?", "At 14:00, we sold 10 croissants."):
            with self.subTest(question=question):
                agent, _, tool = self.make_agent([])
                result = agent.ask(question)
                self.assertTrue(result["input_required"])
                self.assertNotIn("current_stock", agent.context.active)
                tool.assert_not_called()

    def test_unparsed_stock_or_hour_update_cannot_reuse_old_value(self):
        for question, field in (("We have four croissants", "current_stock"), ("At two", "current_hour")):
            with self.subTest(question=question):
                agent, _, tool = self.make_agent([call(), reply("Result")])
                agent.ask(QUESTION)
                result = agent.ask(question)
                self.assertTrue(result["input_required"])
                self.assertNotIn(field, agent.context.active)
                tool.assert_called_once()

    def test_missing_hour_can_be_supplied_in_a_later_turn(self):
        agent, _, tool = self.make_agent([call(current_stock=4), reply("Bake 12 croissants.")])
        agent.ask("Should we bake more?")
        agent.ask("Croissants, we have 4.")
        result = agent.ask("14")
        self.assertEqual(result["status"], "ok")
        tool.assert_called_once_with(**dict(ARGS, current_stock=4))

    def test_model_contradictions_are_rejected_then_repaired(self):
        for changes in ({"current_hour": 10}, {"current_stock": 4}, {"product": "muffin"}):
            with self.subTest(changes=changes):
                agent, _, tool = self.make_agent([call(**changes), call(), reply("Bake 12 croissants.")])
                result = agent.ask(QUESTION)
                self.assertEqual([x["executed"] for x in result["tool_calls"]], [False, True])
                tool.assert_called_once_with(**ARGS)

    def test_invalid_or_partial_hour_cannot_reuse_previous_hour(self):
        for text in ("At 14:30", "At 14:00:30", "Hour 14.5", "At 19", "At 7", "Why at 14:30?"):
            with self.subTest(text=text):
                agent, _, tool = self.make_agent([call(), reply("Result")])
                agent.ask(QUESTION)
                result = agent.ask(text)
                self.assertTrue(result["input_required"])
                self.assertNotIn("current_hour", agent.context.active)
                tool.assert_called_once()

    def test_invalid_chat_stock_is_not_coerced(self):
        for stock in ("-1", "10.5", '"10"', "true"):
            with self.subTest(stock=stock):
                agent, _, tool = self.make_agent([])
                result = agent.ask(f"At 14:00, croissants, we have {stock}.")
                self.assertTrue(result["input_required"])
                tool.assert_not_called()

    def test_structured_inputs_require_strict_integer_types(self):
        for field in ("current_stock", "current_hour"):
            for value in (True, 14.0, "14", None):
                with self.subTest(field=field, value=value):
                    agent, _, tool = self.make_agent([])
                    result = agent.ask("Plan production", inputs=dict(ARGS, **{field: value}))
                    self.assertTrue(result["input_required"])
                    tool.assert_not_called()

    def test_structured_inputs_drive_model_and_tool(self):
        agent, client, tool = self.make_agent([call(), reply("Bake 12 croissants.")])
        result = agent.ask("Plan production", inputs=ARGS)
        self.assertEqual(result["tool_calls"][0]["result"]["recommended_batch"], 12)
        self.assertIn('"current_hour": 14', client.requests[0]["messages"][0]["content"])
        tool.assert_called_once_with(**ARGS)

    def test_conflicting_form_and_text_is_not_executed(self):
        agent, _, tool = self.make_agent([])
        result = agent.ask(QUESTION, inputs=dict(ARGS, current_hour=10))
        self.assertIn("conflicts", result["answer"])
        tool.assert_not_called()

    def test_unknown_and_multiple_products_do_not_reuse_prior_stock(self):
        for question in ("We have 10 donuts", "What about donuts?", "Croissants and muffins",
                         "Donuts", "Donuts, we have 4", "For donuts, stock 4"):
            with self.subTest(question=question):
                agent, _, tool = self.make_agent([call(), reply("Result")])
                agent.ask(QUESTION)
                self.assertTrue(agent.ask(question)["input_required"])
                tool.assert_called_once()

    def test_new_product_requires_its_own_stock(self):
        agent, _, tool = self.make_agent([call(), reply("Result")])
        agent.ask(QUESTION)
        result = agent.ask("What about muffins?")
        self.assertIn("current stock", result["answer"])
        self.assertNotIn("current_stock", agent.context.active)
        tool.assert_called_once()

    def test_ambiguous_numbers_and_alternatives_require_clarification(self):
        for question in ("What if 2?", "We have 4 or 10", "At 14:00 or 15:00"):
            with self.subTest(question=question):
                agent, _, tool = self.make_agent([call(), reply("Result")])
                agent.ask(QUESTION)
                result = agent.ask(question)
                self.assertTrue(result["input_required"])
                tool.assert_called_once()

    def test_hypothetical_does_not_change_real_inventory(self):
        agent, client, tool = self.make_agent([call(), reply("Result"), call(current_stock=2),
                                        reply("Hypothetical result"), reply("Explanation"), call(), reply("Actual result")])
        agent.ask(QUESTION)
        result = agent.ask("What if we have 2 croissants?")
        self.assertTrue(result["context"]["hypothetical"])
        self.assertEqual(agent.context.actual, ARGS)
        agent.ask("Why are there 4 leftovers?")
        result = agent.ask("Back to actual stock. Should we bake more?")
        self.assertFalse(result["context"]["hypothetical"])
        self.assertEqual([c.kwargs["current_stock"] for c in tool.call_args_list], [10, 2, 10])
        self.assertEqual(agent.context.actual, ARGS)
        actual_request = client.requests[-2]["messages"]
        self.assertFalse(any(message["role"] == "tool" for message in actual_request))
        self.assertIn('"current_stock": 10', actual_request[-1]["content"])

    def test_reset_clears_validated_facts_and_scenarios(self):
        agent, _, _ = self.make_agent([call(), reply("Result")])
        agent.ask(QUESTION)
        agent.reset()
        self.assertEqual(agent.context.actual, {})
        self.assertIsNone(agent.context.scenario)
        self.assertTrue(agent.ask("Should we bake more?")["input_required"])

    def test_limit_recovery_keeps_confirmed_inputs_without_storing_broken_protocol(self):
        agent, _, tool = self.make_agent([call()] * 4 + [call(), reply("Recovered")])
        self.assertEqual(agent.ask(QUESTION)["status"], "error")
        self.assertEqual(agent.turns, [])
        self.assertEqual(agent.ask("Try again")["answer"], "Recovered")
        self.assertEqual(tool.call_count, 4)

    def test_no_tool_request_never_becomes_a_fake_forecast(self):
        agent, _, tool = self.make_agent([reply("Bake 999 units.")] * 4)
        result = agent.ask(QUESTION)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("999", result["answer"])
        self.assertEqual(result["tool_calls"], [])
        tool.assert_not_called()

    def test_truncated_generation_is_not_displayed_as_a_finished_explanation(self):
        truncated = ChatResponse(done_reason="length", message={
            "role": "assistant", "content": "An incomplete answer", "thinking": "Private model reasoning"})
        agent, _, _ = self.make_agent([call(), truncated])
        result = agent.ask(QUESTION)
        self.assertEqual(result["status"], "error")
        self.assertNotIn("An incomplete answer", result["answer"])
        self.assertNotIn("Private model reasoning", result["answer"])
        self.assertEqual(agent.turns, [])

    def test_wrong_output_contract_or_quantities_are_visible_errors(self):
        good = recommend_batch(**ARGS)
        bad_results = [dict(good, extra=1), dict(good, recommended_batch=True),
                       dict(good, expected_leftovers=float("nan")), dict(good, product="muffin"),
                       {"status": "error"}, dict(good, reason=None)]
        for bad in bad_results:
            with self.subTest(bad=bad):
                result = execute_tool("recommend_batch", ARGS, Mock(return_value=copy.deepcopy(bad)))
                self.assertEqual(result["status"], "error")
                self.assertIn("Planning tool failed", result["message"])

    def test_real_tool_data_error_cannot_be_explained_as_success(self):
        agent, _, _ = self.make_agent([call(), reply("Bake 999")])
        agent.tool_function = Mock(side_effect=FileNotFoundError("Missing sales.csv"))
        result = agent.ask(QUESTION)
        self.assertEqual(result["status"], "error")
        self.assertIn("Missing sales.csv", result["answer"])
        self.assertNotIn("999", result["answer"])


if __name__ == "__main__":
    unittest.main()
