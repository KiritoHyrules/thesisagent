"""Run the A01 synthetic Gemini probe against a confirmed Free Tier project."""

import argparse
import json
import logging
import os
import re
import time
from contextlib import redirect_stderr, redirect_stdout
from urllib.parse import urlsplit

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODEL = "gemini-3.1-flash-lite"
MAX_CALLS = 6
DONE = "A01_DONE"


def read_count(text):
    value = json.loads(text or "")
    if not isinstance(value, dict) or value.keys() != {"count"} or type(value["count"]) is not int:
        raise ValueError("Expected an object with one integer count")
    return value["count"]


def probe(key, model, *, transport=None, attempts=None):
    import httpx
    from autogen import AssistantAgent, UserProxyAgent, register_function
    from camel.models import ModelFactory
    from camel.societies import RolePlaying
    from camel.types import ModelPlatformType
    from openai import OpenAI

    if attempts is None:
        attempts = []
    phase = "structured"

    def before(request):
        url = urlsplit(str(request.url))
        if (url.scheme, url.netloc, url.path, request.method) != (
            "https", "generativelanguage.googleapis.com", "/v1beta/openai/chat/completions", "POST"
        ) or len(attempts) >= MAX_CALLS:
            raise RuntimeError("Unexpected destination or request budget exceeded")
        attempts.append({"phase": phase, "start": time.monotonic(), "http_status": None, "tokens": None})

    def after(response):
        entry = attempts[-1]
        entry["http_status"] = response.status_code
        response.read()
        entry["seconds"] = round(time.monotonic() - entry.pop("start"), 3)
        if response.is_success:
            usage = response.json().get("usage") or {}
            entry["tokens"] = {
                k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                if type(usage.get(k)) is int
            } or None
            detail = usage.get("prompt_tokens_details") or {}
            if type(detail.get("cached_tokens")) is int:
                entry["provider_cached_tokens"] = detail["cached_tokens"]

    class SharedClient(httpx.Client):
        def __deepcopy__(self, memo):
            # AutoGen copies its configuration; this short-lived probe owns one transport.
            return self

    with SharedClient(
        trust_env=False, follow_redirects=False, timeout=25,
        event_hooks={"request": [before], "response": [after]}, transport=transport,
    ) as http:
        client = OpenAI(api_key=key, base_url=BASE_URL, http_client=http, max_retries=0, timeout=25)
        schema = {"type": "object", "properties": {"count": {"type": "integer"}}, "required": ["count"]}
        result = client.chat.completions.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": "Count the synthetic records A, B, C."}],
            response_format={"type": "json_schema", "json_schema": {"name": "count", "schema": schema}},
        )
        if read_count(result.choices[0].message.content) != 3:
            raise ValueError("Wrong structured count")

        phase = "autogen"
        counts = []

        def count_records(records: list[str]) -> int:
            if records != ["A", "B", "C"]:
                raise ValueError("Only the synthetic fixture is accepted")
            counts.append(len(records))
            return counts[-1]

        proxy = UserProxyAgent(
            "executor", human_input_mode="NEVER", code_execution_config=False, llm_config=False,
            is_termination_msg=lambda msg: (msg.get("content") or "").strip() == DONE,
        )
        assistant = AssistantAgent(
            "assistant", code_execution_config=False,
            system_message="Call count_records once on A, B, C. After the tool result, reply only A01_DONE.",
            llm_config={"config_list": [{
                "model": model, "api_key": key, "base_url": BASE_URL, "http_client": http,
                "max_retries": 0, "timeout": 25,
            }], "cache_seed": None, "temperature": 0, "max_tokens": 1024},
        )
        register_function(count_records, caller=assistant, executor=proxy, description="Count the synthetic records.")
        chat = proxy.initiate_chat(assistant, message="Count A, B, C using the tool.", max_turns=2, silent=True)
        if counts != [3] or (chat.chat_history[-1].get("content") or "").strip() != DONE:
            raise ValueError("Tool or termination was not observed")

        phase = "camel"
        backend = ModelFactory.create(
            model_platform=ModelPlatformType.OPENAI_COMPATIBLE_MODEL, model_type=model,
            api_key=key, url=BASE_URL, timeout=25, max_retries=0, client=client,
            model_config_dict={"max_tokens": 1024, "temperature": 0},
        )
        roles = RolePlaying(
            assistant_role_name="Data Analyst", user_role_name="Coordinator",
            task_prompt="Specify a small synthetic record-counting task with no external inputs.",
            model=backend, with_task_specify=True,
        )
        solution, instruction = roles.step(roles.init_chat())
        if (
            len([a for a in attempts if a["phase"] == "camel"]) != 3
            or not roles.task_prompt
            or not all(r.msgs and r.msgs[0].content for r in (solution, instruction))
        ):
            raise ValueError("Task specification and both CAMEL roles were not observed")

    return {"model": model, "requests": len(attempts), "measurements": attempts, "autogen": DONE, "camel_pairs": 1}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-free-tier", action="store_true", help="Confirm the key's project has no billing.")
    args = parser.parse_args(argv)
    key = os.environ.get("LLM_API_KEY", "").strip()
    if not args.confirm_free_tier or not key:
        print("Set LLM_API_KEY locally and confirm the Google project is Free Tier without billing.")
        return 2
    model = os.environ.get("LLM_MODEL", MODEL)
    if not re.fullmatch(r"gemini-[a-z0-9.-]+", model) or model == key:
        print("Set LLM_MODEL to a Gemini model ID.")
        return 2
    previous = logging.root.manager.disable
    attempts = []
    try:
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w", encoding="utf-8") as discard:
            with redirect_stdout(discard), redirect_stderr(discard):
                result = probe(key, model, attempts=attempts)
    except Exception as exc:
        if attempts and "start" in attempts[-1]:
            attempts[-1]["seconds"] = round(time.monotonic() - attempts[-1].pop("start"), 3)
        status = getattr(exc, "status_code", None)
        print(json.dumps({
            "model": model, "requests": len(attempts), "measurements": attempts,
            "error_type": type(exc).__name__, "http_status": status if type(status) is int else None,
        }))
        return 1
    finally:
        logging.disable(previous)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
