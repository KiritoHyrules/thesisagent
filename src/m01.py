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
_ATTEMPT_TIMEOUT_SECONDS = 25
_BACKOFF_SECONDS = (5, 10)


class EmptyCompletionError(ValueError):
    """The response contains no usable text for the current role."""


class _Budget:
    def __init__(self, client, *, calls, seconds, spacing):
        self.client = client
        self.max_calls = calls
        self.deadline = time.monotonic() + seconds
        self.spacing = spacing
        self.next_start = time.monotonic()
        self.calls = 0
        self.attempts = []
        self.reason = None
        self.stage = "provider_request"
        self.http_status = None

    def create(self, **kwargs):
        self.stage = "provider_request"
        self.http_status = None
        response = self._request_with_backoff(kwargs)
        self.stage = "provider_response"
        self.http_status = response.status_code
        return response.parse()

    def _limit(self):
        now = time.monotonic()
        if self.calls >= self.max_calls:
            return CloseReason.CALL_LIMIT
        if max(now, self.next_start) >= self.deadline:
            return CloseReason.TIME_LIMIT
        return None

    def _attempt(self, kwargs):
        self.reason = self._limit()
        if self.reason is not None:
            raise TimeoutError(self.reason)
        now = time.monotonic()
        if now < self.next_start:
            time.sleep(self.next_start - now)
        now = time.monotonic()
        if now >= self.deadline:
            self.reason = CloseReason.TIME_LIMIT
            raise TimeoutError(self.reason)
        self.calls += 1
        self.next_start = now + self.spacing
        status = None
        error_type = None
        try:
            timeout = min(_ATTEMPT_TIMEOUT_SECONDS, self.deadline - now)
            client = self.client.with_options(timeout=timeout, max_retries=0)
            response = client.chat.completions.with_raw_response.create(**kwargs)
            status = response.status_code
            return response
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            error_type = type(exc).__name__
            raise
        finally:
            self.attempts.append({
                "duration_s": round(time.monotonic() - now, 3),
                "error_type": error_type,
                "http_status": status if type(status) is int else None,
            })

    def _request_with_backoff(self, kwargs):
        from openai import APITimeoutError, InternalServerError

        for retry_index in range(len(_BACKOFF_SECONDS) + 1):
            try:
                return self._attempt(kwargs)
            except (APITimeoutError, InternalServerError) as error:
                if isinstance(error, InternalServerError) and error.status_code != 503:
                    raise
                if time.monotonic() >= self.deadline:
                    self.reason = CloseReason.TIME_LIMIT
                    raise
                if retry_index == len(_BACKOFF_SECONDS):
                    raise
                delay = _BACKOFF_SECONDS[retry_index]
                self.next_start = max(self.next_start, time.monotonic() + delay)
                self.reason = self._limit()
                if self.reason is not None:
                    raise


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

    phase, role = "task_specification", "task_specifier"
    diagnostic = None

    def capture(exc):
        status = getattr(exc, "status_code", None)
        if type(status) is not int:
            status = budget.http_status
        return {
            "phase": phase, "role": role, "stage": budget.stage,
            "error_type": type(exc).__name__, "http_status": status if type(status) is int else None,
        }

    def complete(system, payload):
        budget.stage = "camel_backend"
        budget.http_status = None
        answer = backend.run([
            {"role": "system", "content": system},
            {"role": "user", "content": payload},
        ])
        budget.stage = "provider_response"
        choices = getattr(answer, "choices", None)
        content = getattr(getattr(choices[0], "message", None), "content", None) if choices else None
        if not isinstance(content, str) or not content.strip():
            raise EmptyCompletionError("Completion has no text")
        return content

    task_prompt = TextPrompt(TASK_SPECIFIER_PROMPT).format()
    task_keys = ("research_interest", "scope", "unknowns", "clarification_questions")
    try:
        text = complete(
            f"{task_prompt} Return JSON with these keys: {', '.join(task_keys)}.",
            json.dumps(request, ensure_ascii=False),
        )
        budget.stage = "task_specification_decode"
        result = json.loads(text)
        if (
            not isinstance(result, dict)
            or not all(isinstance(result.get(key), str) and result[key].strip() for key in task_keys[:2])
            or not all(isinstance(result.get(key), list) and all(isinstance(x, str) for x in result[key])
                       for key in task_keys[2:])
        ):
            raise ValueError("Invalid task specification")
    except Exception as exc:
        return {"task": None,
                "session": SessionResult(budget.reason or CloseReason.TURN_FAILED, 0, 0, ()),
                "llm_calls": budget.calls, "attempts": budget.attempts, "diagnostic": capture(exc)}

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
                "llm_calls": budget.calls, "attempts": budget.attempts}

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
            budget.stage = "autogen_reply_callback"
            return True, complete(config, messages[-1]["content"])

        agent.register_reply([AssistantAgent], generate, config=system)
        agents[role] = agent

    def reply(turn):
        nonlocal phase, role, diagnostic
        phase, role = "bilateral", turn.role
        budget.http_status = None
        budget.stage = "autogen_send"
        recipient = agents[turn.role]
        sender = agents["analyst" if turn.role == "coordinator" else "coordinator"]
        payload = json.dumps({
            "task": task, "evidence": evidence, "retry_format": turn.retry,
            "close_only": turn.close_only, "may_close": turn.may_close,
            "dialogue": [{"role": m.role, "content": m.content} for m in turn.history],
        }, ensure_ascii=False)
        try:
            sender.send(payload, recipient, request_reply=False, silent=True)
            budget.stage = "autogen_generate_reply"
            answer = recipient.generate_reply(sender=sender)
            if isinstance(answer, str):
                budget.stage = "autogen_return"
                recipient.send(answer, sender, request_reply=False, silent=True)
            return answer
        except Exception as exc:
            diagnostic = capture(exc)
            raise

    session = run_bilateral(
        reply, task=task, evidence=evidence, max_calls=budget.max_calls - budget.calls,
        max_seconds=remaining, max_pairs=config["max_pairs"], min_pairs=min_pairs, clock=time.monotonic,
    )
    if budget.reason:
        session = SessionResult(budget.reason, session.pairs, session.calls, session.history)
    result = {"task": task, "session": session, "llm_calls": budget.calls, "attempts": budget.attempts}
    if diagnostic is not None:
        result["diagnostic"] = diagnostic
    return result
