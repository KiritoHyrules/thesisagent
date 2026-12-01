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
    def __init__(self, client, *, calls, seconds, spacing, rate_limiter=None):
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
        self.rate_limiter = rate_limiter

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
        if self.rate_limiter is not None:
            wait = self.rate_limiter.compute_wait_seconds(now)
            if now + wait >= self.deadline:
                self.reason = CloseReason.TIME_LIMIT
                raise TimeoutError(self.reason)
            if wait > 0:
                self.rate_limiter.sleep_fn(wait)
                now = time.monotonic()
            self.rate_limiter.record_call(now)
        else:
            if now < self.next_start:
                time.sleep(self.next_start - now)
                now = time.monotonic()
            if now >= self.deadline:
                self.reason = CloseReason.TIME_LIMIT
                raise TimeoutError(self.reason)
        self.calls += 1
        if self.rate_limiter is None:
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
                if self.rate_limiter is not None:
                    delay = self.rate_limiter.schedule_backoff(delay)
                    sleep_fn = getattr(self.rate_limiter, "sleep_fn", time.sleep)
                    clock = getattr(self.rate_limiter, "clock", time.monotonic)
                else:
                    sleep_fn = time.sleep
                    clock = time.monotonic
                sleep_fn(delay)
                now = clock()
                if now >= self.deadline:
                    self.reason = CloseReason.TIME_LIMIT
                    raise TimeoutError(self.reason)
                self.next_start = max(self.next_start, now + delay)
                self.reason = self._limit()
                if self.reason is not None:
                    raise


def specify_task(request, *, config, client):
    """Run only task specification and return the TaskSpec dict (or None)."""
    budget = _Budget(
        client, calls=min(18, config["max_calls"]), seconds=min(180, config["max_seconds"]),
        spacing=max(5, config["project_rate_limit_candidate"]["min_request_spacing_seconds"]),
        rate_limiter=config.get("rate_limiter"),
    )
    facade = SimpleNamespace(chat=SimpleNamespace(completions=budget))
    from camel.models import ModelFactory
    from camel.types import ModelPlatformType
    backend = ModelFactory.create(
        model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
        model_type=config["model"], model_config_dict={"temperature": 0, "max_tokens": 1024},
        api_key="unused-by-injected-client", url=BASE_URL, max_retries=0,
        client=facade, async_client=object(),
    )
    task_keys = ("research_interest", "scope", "unknowns", "clarification_questions")
    task_prompt = None
    from camel.prompts import TextPrompt
    from src.agents import TASK_SPECIFIER_PROMPT
    task_prompt = TextPrompt(TASK_SPECIFIER_PROMPT).format()
    try:
        text = backend.run([
            {"role": "system", "content": f"{task_prompt} Return JSON with these keys: {', '.join(task_keys)}."},
            {"role": "user", "content": json.dumps(request, ensure_ascii=False)},
        ])
        choices = getattr(text, "choices", None)
        content = getattr(getattr(choices[0], "message", None), "content", None) if choices else None
        if not isinstance(content, str) or not content.strip():
            raise EmptyCompletionError("Completion has no text")
        result = json.loads(content)
        if (
            not isinstance(result, dict)
            or not all(isinstance(result.get(key), str) and result[key].strip() for key in task_keys[:2])
            or not all(isinstance(result.get(key), list) and all(isinstance(x, str) for x in result[key])
                       for key in task_keys[2:])
        ):
            raise ValueError("Invalid task specification")
    except Exception:
        return None, budget
    task = {key: result[key] for key in task_keys}
    task.update(
        request_id=request["request_id"], retrieval_query=request["query"],
        constraints={key: request.get(key) for key in ("months", "data_constraints", "budget", "hardware", "data_access")},
    )
    return task, budget


def run_dialogue(request, task, evidence, *, config, client, min_pairs=1, budget=None):
    """Run bilateral dialogue given a precomputed task and evidence."""
    if budget is None:
        budget = _Budget(
            client, calls=min(18, config["max_calls"]), seconds=min(180, config["max_seconds"]),
            spacing=max(5, config["project_rate_limit_candidate"]["min_request_spacing_seconds"]),
            rate_limiter=config.get("rate_limiter"),
        )
    facade = SimpleNamespace(chat=SimpleNamespace(completions=budget))
    from camel.models import ModelFactory
    from camel.types import ModelPlatformType
    backend = ModelFactory.create(
        model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL,
        model_type=config["model"], model_config_dict={"temperature": 0, "max_tokens": 1024},
        api_key="unused-by-injected-client", url=BASE_URL, max_retries=0,
        client=facade, async_client=object(),
    )
    from camel.generators import SystemMessageGenerator
    from camel.prompts import TextPrompt
    from camel.types import RoleType
    from autogen import AssistantAgent

    remaining = budget.deadline - time.monotonic()
    if budget.calls >= budget.max_calls or remaining <= 0 or task["clarification_questions"]:
        reason = None
        if remaining <= 0:
            reason = CloseReason.TIME_LIMIT
        elif not task["clarification_questions"]:
            reason = CloseReason.CALL_LIMIT
        session = SessionResult(reason, 0, 0, ()) if reason else None
        return {"task": task, "session": session, "llm_calls": budget.calls, "attempts": budget.attempts}

    prompts = SystemMessageGenerator(
        sys_prompts={RoleType.USER: COORDINATOR_PROMPT, RoleType.ASSISTANT: ANALYST_PROMPT},
        sys_msg_meta_dict_keys={"task"},
    )
    agents = {}
    for role, role_type in (("coordinator", RoleType.USER), ("analyst", RoleType.ASSISTANT)):
        system = prompts.from_dict({"task": task["research_interest"]}, (role, role_type)).content

        def make_generate(sys_prompt):
            def generate(_recipient, messages=None, sender=None, config=None):
                budget.stage = "autogen_reply_callback"
                return True, backend.run([
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": messages[-1]["content"] if messages else ""},
                ]).choices[0].message.content
            return generate

        agent = AssistantAgent(role, system_message=system, llm_config=False,
                               code_execution_config=False, human_input_mode="NEVER")
        agent.register_reply([AssistantAgent], make_generate(system), config=system)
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
            diagnostic = {"error_type": type(exc).__name__}
            raise

    phase = "bilateral"
    role = "coordinator"
    diagnostic = None
    turn_records = []
    session = run_bilateral(
        reply, task=task, evidence=evidence, max_calls=budget.max_calls - budget.calls,
        max_seconds=remaining, max_pairs=config["max_pairs"], min_pairs=min_pairs, clock=time.monotonic,
        turn_records=turn_records,
    )
    if budget.reason:
        session = SessionResult(budget.reason, session.pairs, session.calls, session.history)
    result = {"task": task, "session": session, "llm_calls": budget.calls, "attempts": budget.attempts, "turn_records": turn_records}
    if diagnostic is not None:
        result["diagnostic"] = diagnostic
    return result


def run(request, evidence, *, config, client, min_pairs=1):
    """Backward-compatible wrapper."""
    task, budget = specify_task(request, config=config, client=client)
    if task is None:
        return {"task": None, "session": None, "llm_calls": budget.calls, "attempts": budget.attempts, "diagnostic": {"error_type": "TaskSpecFailed"}}
    if task.get("clarification_questions"):
        return {"task": task, "session": None, "llm_calls": budget.calls, "attempts": budget.attempts}
    return run_dialogue(request, task, evidence, config=config, client=client, min_pairs=min_pairs, budget=budget)
