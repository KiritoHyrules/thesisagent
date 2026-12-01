"""Offline transport contract for the real AutoGen/CAMEL adapter."""

import importlib.util
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.agents import CloseReason, SessionResult
from src.pipeline import run_m01


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in ("httpx", "autogen", "camel", "openai")),
    "Install the common lock to exercise the frameworks",
)
class FrameworkTests(unittest.TestCase):
    def test_documented_smoke_rejects_one_pair_and_accepts_two(self):
        doc = Path(__file__).resolve().parents[1] / "results/poc/M01.md"
        code = doc.read_text(encoding="utf-8").split("    @'\n", 1)[1].split("\n'@ |", 1)[0]
        for pairs, reason, exit_code in (
            (1, CloseReason.LOCAL_CLOSE, 1),
            (2, CloseReason.PAIR_LIMIT, 1),
            (2, CloseReason.LOCAL_CLOSE, 0),
        ):
            output = io.StringIO()
            with (
                self.subTest(pairs=pairs, reason=reason),
                patch.dict("os.environ", {"LLM_API_KEY": "synthetic"}, clear=True),
                patch("httpx.Client", return_value=MagicMock()),
                patch("openai.OpenAI", return_value=object()),
                patch("logging.disable"),
                patch("src.pipeline.run_m01", return_value={
                    "task": {}, "session": SessionResult(reason, pairs, 5, ()), "llm_calls": 6,
                }) as run,
                redirect_stdout(output),
                self.assertRaises(SystemExit) as raised,
            ):
                exec(compile(code, "M01.md", "exec"), {})
            self.assertEqual(raised.exception.code, exit_code)
            self.assertIn("session", json.loads(output.getvalue()), output.getvalue())
            self.assertEqual(run.call_args.kwargs["min_pairs"], 2)
            self.assertEqual(json.loads(output.getvalue())["session"]["pairs"], pairs)

    def test_two_pairs_with_one_shared_clock_and_provider_budget(self):
        import httpx
        from openai import OpenAI

        replies = iter((
            '{"research_interest":"traffic","scope":"public records","unknowns":[],"clarification_questions":[]}',
            "Instruction: Check the records.\nInput: Use E1.",
            "Solution: E1 is present.\nNext request.",
            "Instruction: Check the constraint.\nInput: Use E1.",
            "Solution: E1 does not establish access.\nNext request.",
            "<CAMEL_TASK_DONE>",
        ))
        now = [0.]
        calls = []

        def request_handler(request):
            payload = json.loads(request.content)
            calls.append((now[0], payload))
            return httpx.Response(200, json={
                "id": f"synthetic-{len(calls)}", "object": "chat.completion", "created": 1,
                "model": "gemini-3.1-flash-lite",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": next(replies)},
                             "finish_reason": "stop"}],
            })

        base = "https://generativelanguage.googleapis.com/v1beta/openai/"
        request = {"request_id": "Q1", "query": "Traffic analysis", "months": 4}
        config = {"model": "gemini-3.1-flash-lite", "max_pairs": 2, "max_calls": 6,
                  "max_seconds": 60, "project_rate_limit_candidate": {"min_request_spacing_seconds": 5}}
        with httpx.Client(transport=httpx.MockTransport(request_handler)) as http:
            client = OpenAI(api_key="synthetic", base_url=base, http_client=http, max_retries=0)
            with patch("src.m01.time.monotonic", side_effect=lambda: now[0]), \
                    patch("src.m01.time.sleep", side_effect=lambda delay: now.__setitem__(0, now[0] + delay)):
                result = run_m01(
                    request, {"documents": [{"document_id": "E1"}]}, config=config, client=client, min_pairs=2,
                )
        self.assertEqual(result["session"].reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result["session"].pairs, result["llm_calls"]), (2, 6))
        self.assertEqual(result["task"]["retrieval_query"], request["query"])
        self.assertEqual(result["task"]["constraints"]["months"], 4)
        self.assertEqual([started for started, _ in calls], [0, 5, 10, 15, 20, 25])
        self.assertTrue(all(payload["temperature"] == 0 for _, payload in calls))
        self.assertEqual([json.loads(payload["messages"][1]["content"])["may_close"]
                          for _, payload in calls[1:]], [False, False, False, False, True])
        self.assertIn("E1 is present.", json.dumps(calls[3][1]["messages"]))
        self.assertEqual([m.role for m in result["session"].history],
                         ["coordinator", "analyst", "coordinator", "analyst", "coordinator"])
