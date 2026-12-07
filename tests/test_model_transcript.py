"""Correlate the synthetic model's pending call with the host's replay of that call."""

import json
import unittest
from urllib.request import Request, urlopen

from model_endpoint import Model, replayed_call_id


class ReplayTests(unittest.TestCase):
    def test_only_exact_pending_call_in_latest_assistant_batch(self):
        args = {"code": "print('retained', marker)"}
        name = "openjiuwen-computer-use_computer_use"

        def batch(*calls):
            return {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": key,
                        "function": {"name": tool, "arguments": json.dumps(arguments)},
                    }
                    for key, tool, arguments in calls
                ],
            }

        older = batch(("old", name, args))
        other = ("elsewhere", "other_tool", args)
        different = ("otheroperation", name, {"code": "print(0)"})
        pending = (name, args)
        matched = ("rewritten", name, args)
        self.assertEqual(
            replayed_call_id([older, batch(other, different, matched)], pending),
            "rewritten",
        )
        self.assertIsNone(replayed_call_id([older, batch(other, different)], pending))
        self.assertIsNone(
            replayed_call_id([batch(matched, ("ambiguous", name, args))], pending)
        )

    def test_model_receives_only_the_result_of_its_rekeyed_call(self):
        model = Model()
        self.addCleanup(model.close)
        name = "openjiuwen-computer-use_computer_use"

        def post(messages):
            body = {
                "tools": [{"type": "function", "function": {"name": name}}],
                "messages": messages,
            }
            with urlopen(
                Request(
                    model.url + "/v1/chat/completions", data=json.dumps(body).encode()
                ),
                timeout=5,
            ) as response:
                return json.load(response)["choices"][0]["message"]

        user = {"role": "user", "content": "Use the test window"}
        model.steps.put("print(42)")
        assistant = post([user])
        call = assistant["tool_calls"][0]
        self.assertEqual(call["id"], model.waiting)
        call["id"] = "hostrekey1"
        assistant["tool_calls"].append(
            {"id": "different", "function": {"name": name, "arguments": "{}"}}
        )
        model.finish()
        post(
            [
                user,
                assistant,
                {"role": "tool", "tool_call_id": "hostrekey1", "content": "42"},
                {"role": "tool", "tool_call_id": "different", "content": "unrelated"},
            ]
        )
        self.assertEqual(model.results.get_nowait(), [{"type": "text", "text": "42"}])
        self.assertTrue(model.results.empty())


if __name__ == "__main__":
    unittest.main()
