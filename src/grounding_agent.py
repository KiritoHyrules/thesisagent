"""Deterministic AutoGen Grounding Agent (CF-03.2, 09 §10).

The agent is a real AutoGen 0.2 ``ConversableAgent`` with no LLM, no code
execution and no human input. Its registered reply invokes the same
``grounding_hints`` function the rest of the pipeline uses, so the agent
participates in the control flow instead of decorating it.
"""

from __future__ import annotations

import json

from src.validation import grounding_hints

MAX_TASK_CHARS = 20000
MAX_FINDINGS = 50


class GroundingChannelError(RuntimeError):
    """The AutoGen grounding channel returned an inadmissible payload."""


def _admit_request(payload) -> tuple[dict, list[dict]]:
    if not isinstance(payload, dict):
        raise GroundingChannelError("invalid_request")
    task = payload.get("task")
    findings = payload.get("findings", [])
    if not isinstance(task, dict) or len(json.dumps(task, ensure_ascii=False, default=str)) > MAX_TASK_CHARS:
        raise GroundingChannelError("invalid_task")
    if not isinstance(findings, list) or len(findings) > MAX_FINDINGS or not all(isinstance(f, dict) for f in findings):
        raise GroundingChannelError("invalid_findings")
    return task, findings


class GroundingChannel:
    """One conversable pair per run: a proxy sends, the grounding agent replies."""

    def __init__(self, rules: list[dict]):
        from autogen import ConversableAgent, UserProxyAgent

        self._rules = list(rules or [])
        self.agent = ConversableAgent(
            "grounding",
            llm_config=False,
            human_input_mode="NEVER",
            code_execution_config=False,
        )
        self.proxy = UserProxyAgent(
            "grounding_proxy",
            llm_config=False,
            human_input_mode="NEVER",
            code_execution_config=False,
        )
        self.agent.register_reply([ConversableAgent], self._reply)

    def _reply(self, recipient, messages=None, sender=None, config=None):
        content = messages[-1]["content"] if messages else ""
        task, findings = _admit_request(json.loads(content) if isinstance(content, str) else None)
        hints = grounding_hints(task, findings, self._rules)
        if not isinstance(hints, list) or not all(isinstance(h, dict) for h in hints):
            raise GroundingChannelError("invalid_output")
        return True, json.dumps({"grounding_hints": hints}, ensure_ascii=False, default=str)

    def hints(self, task: dict, findings: list[dict] | None = None) -> list[dict]:
        payload = json.dumps({"task": task, "findings": list(findings or [])}, ensure_ascii=False, default=str)
        self.proxy.send(payload, self.agent, request_reply=True, silent=True)
        message = self.proxy.last_message()
        content = message.get("content") if isinstance(message, dict) else None
        try:
            data = json.loads(content)
        except (TypeError, ValueError):
            raise GroundingChannelError("invalid_reply") from None
        hints = data.get("grounding_hints") if isinstance(data, dict) else None
        if not isinstance(hints, list) or not all(isinstance(h, dict) for h in hints):
            raise GroundingChannelError("invalid_hints")
        return hints
