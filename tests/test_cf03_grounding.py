"""CF-03.2: the deterministic Grounding Agent participates through AutoGen's channel."""

import importlib.util
import json
import unittest
from pathlib import Path

from src.validation import grounding_hints

_FRAMEWORKS = ("autogen", "camel")
RULES = json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "grounding_rules.json").read_text(encoding="utf-8")
)
TASK = {
    "research_interest": "Predicción de deserción estudiantil",
    "scope": "Datos públicos abiertos",
    "constraints": {"months": 4, "budget": 0, "data_access": "Dataset aún no identificado"},
}


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in _FRAMEWORKS),
    "Install the common lock to exercise AutoGen",
)
class GroundingChannelTests(unittest.TestCase):
    def test_agent_is_a_real_non_llm_autogen_conversable_agent(self):
        from autogen import ConversableAgent

        from src.grounding_agent import GroundingChannel

        channel = GroundingChannel(RULES)
        self.assertIsInstance(channel.agent, ConversableAgent)
        self.assertFalse(channel.agent.llm_config)
        self.assertFalse(channel.agent._code_execution_config)
        self.assertEqual(channel.agent.human_input_mode, "NEVER")

    def test_hints_arrive_through_the_real_channel_and_match_the_function(self):
        from src.grounding_agent import GroundingChannel

        channel = GroundingChannel(RULES)
        hints = channel.hints(TASK, [])
        self.assertEqual(hints, grounding_hints(TASK, [], RULES))
        self.assertTrue(hints)
        self.assertIn("GR001", {hint["rule_id"] for hint in hints})

        message = channel.proxy.last_message()
        payload = json.loads(message["content"])
        self.assertEqual(payload["grounding_hints"], hints)
        history = channel.agent.chat_messages[channel.proxy]
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["name"], "grounding_proxy")
        self.assertEqual(history[1]["name"], "grounding")

    def test_corrective_findings_produce_matching_hints(self):
        from src.grounding_agent import GroundingChannel

        channel = GroundingChannel(RULES)
        findings = [{"code": "CLAIM_UNSUPPORTED", "severity": "CRITICAL", "field": "selected.objective"}]
        hints = channel.hints(TASK, findings)
        self.assertEqual(hints, grounding_hints(TASK, findings, RULES))
        corrective = [hint for hint in hints if hint.get("phase") == "corrective"]
        self.assertTrue(corrective)
        self.assertIn("CLAIM_UNSUPPORTED", corrective[0]["matched_codes"])

    def test_inadmissible_request_is_rejected_without_a_decorative_answer(self):
        from src.grounding_agent import GroundingChannel, GroundingChannelError

        channel = GroundingChannel(RULES)
        with self.assertRaises(GroundingChannelError):
            channel.hints(TASK, ["not-a-finding"])


if __name__ == "__main__":
    unittest.main()
