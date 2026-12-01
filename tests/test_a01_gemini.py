"""Deterministic checks: no Google credentials or network required."""

import io
import importlib.util
import json
import logging
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from scripts import a01_gemini

try:
    import httpx
except ImportError:
    httpx = None


class GeminiProbeTests(unittest.TestCase):
    def test_no_consent_or_key_never_starts_provider(self):
        confirm = ["--confirm-free-tier"]
        cases = (
            ([], {}),
            ([], {"LLM_API_KEY": "dummy"}),
            (confirm, {}),
            (confirm, {"LLM_API_KEY": "   "}),
            (confirm, {"LLM_API_KEY": "dummy", "LLM_MODEL": ""}),
            (confirm, {"LLM_API_KEY": "dummy", "LLM_MODEL": "https://other.test"}),
            (confirm, {"LLM_API_KEY": "gemini-dummy", "LLM_MODEL": "gemini-dummy"}),
        )
        for argv, env in cases:
            with self.subTest(argv=argv), patch.dict(os.environ, env, clear=True):
                with patch.object(a01_gemini, "probe") as probe, redirect_stdout(io.StringIO()):
                    self.assertEqual(a01_gemini.main(argv), 2)
                probe.assert_not_called()

    def test_errors_do_not_echo_provider_message_or_key(self):
        previous = logging.root.manager.disable
        output, errors = io.StringIO(), io.StringIO()

        def noisy_provider(*args, **kwargs):
            print("not-a-real-key")
            print("not-a-real-key", file=sys.stderr)
            raise ValueError("not-a-real-key")

        with patch.dict(os.environ, {"LLM_API_KEY": "not-a-real-key"}, clear=True):
            with patch.object(a01_gemini, "probe", side_effect=noisy_provider):
                with redirect_stdout(output), redirect_stderr(errors):
                    self.assertEqual(a01_gemini.main(["--confirm-free-tier"]), 1)
        self.assertEqual(json.loads(output.getvalue()), {
            "model": a01_gemini.MODEL, "requests": 0, "measurements": [],
            "error_type": "ValueError", "http_status": None,
        })
        self.assertEqual(errors.getvalue(), "")
        self.assertEqual(logging.root.manager.disable, previous)

    def test_no_endpoint_override_argument(self):
        with patch.object(a01_gemini, "probe") as probe, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                a01_gemini.main(["--base-url", "https://other.test"])
        self.assertEqual(error.exception.code, 2)
        probe.assert_not_called()

    def test_structured_result_is_typed_and_not_just_parseable(self):
        self.assertEqual(a01_gemini.read_count('{"count":3}'), 3)
        self.assertEqual(a01_gemini.read_count('{"count":0}'), 0)
        for bad in ('{"count":true}', '{"count":"3"}', '{"count":3.0}', '{"count":null}',
                    '{"count":3,"extra":0}', '[]', '{}', '', 'null'):
            with self.subTest(payload=bad), self.assertRaises(ValueError):
                a01_gemini.read_count(bad)


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in ("httpx", "autogen", "camel", "openai")),
    "Install A01 requirements for the transport tests",
)
class GeminiTransportTests(unittest.TestCase):
    def run_probe(self, *, failure=None, limit=6, base_url=a01_gemini.BASE_URL):
        sent = []
        content = {
            1: '{"count":3}', 3: a01_gemini.DONE, 4: "Count the three synthetic records.",
            5: "Instruction: Count the records.\nInput: A, B, C",
            6: "Solution: There are three records. Next request.",
        }

        def respond(request):
            self.assertEqual(str(request.url), a01_gemini.BASE_URL + "chat/completions")
            self.assertEqual(request.method, "POST")
            sent.append(json.loads(request.content))
            ordinal = len(sent)
            if ordinal == 2 and failure == "quota":
                return httpx.Response(429, json={"error": {"message": "synthetic-secret"}})
            if ordinal == 2 and failure == "timeout":
                raise httpx.ReadTimeout("synthetic-secret", request=request)
            message = {"role": "assistant", "content": content.get(ordinal)}
            if ordinal == 2:
                message["tool_calls"] = [{
                    "id": "count-test", "type": "function",
                    "function": {"name": "count_records", "arguments": '{"records":["A","B","C"]}'},
                }]
            return httpx.Response(200, json={
                "id": f"synthetic-{ordinal}", "model": a01_gemini.MODEL, "object": "chat.completion",
                "created": 1, "choices": [{
                    "index": 0, "message": message, "finish_reason": "tool_calls" if ordinal == 2 else "stop",
                }],
                "usage": {"prompt_tokens": 9, "completion_tokens": 2, "total_tokens": 11},
            })

        real_probe = a01_gemini.probe

        def simulated(*args, **kwargs):
            return real_probe(*args, **kwargs, transport=httpx.MockTransport(respond))

        encoding = Mock(
            encode=lambda text, **_: list(text.encode("utf-8")),
            decode=lambda ids, **_: bytes(ids).decode("utf-8", errors="replace"),
        )
        output = io.StringIO()
        with (
            patch.dict(os.environ, {"LLM_API_KEY": "synthetic-secret"}, clear=True),
            patch("camel.utils.token_counting.get_model_encoding", return_value=encoding),
            patch("camel.agents.chat_agent.get_model_encoding", return_value=encoding),
            patch("camel.models.openai_compatible_model.AsyncOpenAI",
                  return_value=Mock(spec=[])),  # The probe never uses CAMEL's async client.
            patch.object(a01_gemini, "probe", side_effect=simulated),
            patch.object(a01_gemini, "MAX_CALLS", limit),
            patch.object(a01_gemini, "BASE_URL", base_url),
            redirect_stdout(output),
        ):
            status = a01_gemini.main(["--confirm-free-tier"])
        self.assertNotIn("synthetic-secret", output.getvalue())
        return status, json.loads(output.getvalue()), sent

    def test_structured_tool_and_camel_round_trip(self):
        status, result, sent = self.run_probe()
        self.assertEqual(status, 0, result)
        self.assertEqual((result["requests"], len(sent)), (6, 6))
        self.assertEqual(result["autogen"], a01_gemini.DONE)
        self.assertEqual(result["camel_pairs"], 1)
        self.assertEqual(sent[0]["response_format"]["type"], "json_schema")
        self.assertEqual(sent[2]["messages"][-1]["role"], "tool")
        self.assertEqual(sent[2]["messages"][-1]["content"], "3")
        self.assertEqual([m["phase"] for m in result["measurements"]],
                         ["structured", "autogen", "autogen", "camel", "camel", "camel"])
        self.assertTrue(all(m["tokens"]["total_tokens"] == 11 for m in result["measurements"]))

    def test_later_failure_preserves_metrics_without_retrying(self):
        for failure, http_status in (("quota", 429), ("timeout", None)):
            with self.subTest(failure=failure):
                status, result, sent = self.run_probe(failure=failure)
                self.assertEqual((status, result["requests"], len(sent)), (1, 2, 2))
                first, second = result["measurements"]
                self.assertEqual(first["tokens"]["total_tokens"], 11)
                self.assertEqual((second["phase"], second["http_status"]), ("autogen", http_status))
                self.assertGreaterEqual(second["seconds"], 0)
                self.assertNotIn("start", second)

    def test_denied_request_does_not_reach_transport(self):
        for kwargs, expected in (({"limit": 1}, 1), ({"base_url": "https://example.invalid/"}, 0)):
            with self.subTest(kwargs=kwargs):
                status, result, sent = self.run_probe(**kwargs)
                self.assertEqual((status, result["requests"], len(sent)), (1, expected, expected))
