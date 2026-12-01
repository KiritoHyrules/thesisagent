"""M01 walking skeleton: CAMEL prompts/backend, AutoGen delivery, shared budget."""

import json
import time
from types import SimpleNamespace

from src.agents import (
    ANALYST_PROMPT,
    COORDINATOR_PROMPT,
    TASK_SPECIFIER_PROMPT,
    CloseReason,
    SessionResult,
    run_bilateral,
)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


class _Budget:
    def __init__(self, client, *, calls, seconds, spacing):
        self.client = client
        self.max_calls = calls
        self.deadline = time.monotonic() + seconds
        self.spacing = spacing
        self.next_start = time.monotonic()
        self.calls = 0
        self.reason = None

    def create(self, **kwargs):
        now = time.monotonic()
        if self.calls >= self.max_calls:
            self.reason = CloseReason.CALL_LIMIT
        elif max(now, self.next_start) >= self.deadline:
            self.reason = CloseReason.TIME_LIMIT
        if self.reason:
            raise TimeoutError(self.reason)
        if now < self.next_start:
            time.sleep(self.next_start - now)
        now = time.monotonic()
        if now >= self.deadline:
            self.reason = CloseReason.TIME_LIMIT
            raise TimeoutError(self.reason)
        self.calls += 1
        self.next_start = now + self.spacing
        return self.client.with_options(timeout=self.deadline - now, max_retries=0).chat.completions.create(**kwargs)


def run(request, evidence, *, config, client, min_pairs=1):
    """Run one dialogue with a caller-owned synchronous client; no global RunResult."""
    from autogen import AssistantAgent
    from camel.generators import SystemMessageGenerator
    from camel.models import ModelFactory
    from camel.prompts import TextPrompt
    from camel.types import ModelPlatformType, RoleType

    if str(client.base_url) != BASE_URL:
        raise ValueError("M01 requires the ratified Gemini endpoint")
    query = request["query"]
    budget = _Budget(
        client, calls=min(18, config["max_calls"]), seconds=min(180, config["max_seconds"]),
        spacing=max(5, config["project_rate_limit_candidate"]["min_request_spacing_seconds"]),
    )
    facade = SimpleNamespace(chat=SimpleNamespace(completions=budget))
    backend = ModelFactory.create(
        model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
        model_type=config["model"], model_config_dict={"temperature": 0, "max_tokens": 1024},
        api_key="unused-by-injected-client", url=BASE_URL, max_retries=0,
        client=facade, async_client=object(),
    )

    def complete(system, payload):
        answer = backend.run([
            {"role": "system", "content": system},
            {"role": "user", "content": payload},
        ])
        return answer.choices[0].message.content

    task_prompt = TextPrompt(TASK_SPECIFIER_PROMPT).format()
    task_keys = ("research_interest", "scope", "unknowns", "clarification_questions")
    try:
        result = json.loads(complete(
            f"{task_prompt} Return JSON with these keys: {', '.join(task_keys)}.",
            json.dumps(request, ensure_ascii=False),
        ))
        if (
            not isinstance(result, dict)
            or not all(isinstance(result.get(key), str) and result[key].strip() for key in task_keys[:2])
            or not all(isinstance(result.get(key), list) and all(isinstance(x, str) for x in result[key])
                       for key in task_keys[2:])
        ):
            raise ValueError("Invalid task specification")
    except Exception:
        return {"task": None,
                "session": SessionResult(budget.reason or CloseReason.TURN_FAILED, 0, 0, ()),
                "llm_calls": budget.calls}

    task = {key: result[key] for key in task_keys}
    task.update(
        request_id=request["request_id"], retrieval_query=query,
        constraints={key: request.get(key) for key in ("months", "data_constraints", "budget", "hardware", "data_access")},
    )

    remaining = budget.deadline - time.monotonic()
    if budget.calls >= budget.max_calls or remaining <= 0 or task["clarification_questions"]:
        reason = None
        if remaining <= 0:
            reason = CloseReason.TIME_LIMIT
        elif not task["clarification_questions"]:
            reason = CloseReason.CALL_LIMIT
        return {"task": task, "session": SessionResult(reason, 0, 0, ()) if reason else None,
                "llm_calls": budget.calls}

    prompts = SystemMessageGenerator(
        sys_prompts={RoleType.USER: COORDINATOR_PROMPT, RoleType.ASSISTANT: ANALYST_PROMPT},
        sys_msg_meta_dict_keys={"task"},
    )
    agents = {}
    for role, role_type in (("coordinator", RoleType.USER), ("analyst", RoleType.ASSISTANT)):
        system = prompts.from_dict({"task": task["research_interest"]}, (role, role_type)).content
        agent = AssistantAgent(role, system_message=system, llm_config=False,
                               code_execution_config=False, human_input_mode="NEVER")

        def generate(_recipient, messages=None, sender=None, config=None):
            return True, complete(config, messages[-1]["content"])

        agent.register_reply([AssistantAgent], generate, config=system)
        agents[role] = agent

    def reply(turn):
        recipient = agents[turn.role]
        sender = agents["analyst" if turn.role == "coordinator" else "coordinator"]
        payload = json.dumps({
            "task": task, "evidence": evidence, "retry_format": turn.retry,
            "close_only": turn.close_only, "may_close": turn.may_close,
            "dialogue": [{"role": m.role, "content": m.content} for m in turn.history],
        }, ensure_ascii=False)
        sender.send(payload, recipient, request_reply=False, silent=True)
        answer = recipient.generate_reply(sender=sender)
        if isinstance(answer, str):
            recipient.send(answer, sender, request_reply=False, silent=True)
        return answer

    session = run_bilateral(
        reply, task=task, evidence=evidence, max_calls=budget.max_calls - budget.calls,
        max_seconds=remaining, max_pairs=config["max_pairs"], min_pairs=min_pairs, clock=time.monotonic,
    )
    if budget.reason:
        session = SessionResult(budget.reason, session.pairs, session.calls, session.history)
    return {"task": task, "session": session, "llm_calls": budget.calls}
