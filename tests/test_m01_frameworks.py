"""Offline transport contract for the real AutoGen/CAMEL adapter."""

import csv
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
            self.assertEqual(run.call_args.args[0]["request_id"], "M01_SYNTHETIC_TWO_PAIRS")
            self.assertEqual(json.loads(output.getvalue())["session"]["pairs"], pairs)

    def run_mock(self, request, replies, *, max_calls=6, max_seconds=60, timeouts=None):
        import httpx
        from openai import OpenAI

        replies = iter(replies)
        now = [0.]
        calls = []

        def request_handler(request):
            payload = json.loads(request.content)
            calls.append((now[0], payload))
            reply = next(replies)
            if timeouts is not None:
                timeouts.append(set(request.extensions["timeout"].values()))
            if isinstance(reply, tuple):
                elapsed, reply = reply
                now[0] += elapsed
            if reply is None:
                raise httpx.ReadTimeout("private timeout detail", request=request)
            if isinstance(reply, int):
                return httpx.Response(reply, json={"error": {"message": "private test detail"}})
            return httpx.Response(200, json={
                "id": f"synthetic-{len(calls)}", "object": "chat.completion", "created": 1,
                "model": "gemini-3.1-flash-lite",
                "choices": reply if isinstance(reply, list) else [
                    {"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"},
                ],
            })

        base = "https://generativelanguage.googleapis.com/v1beta/openai/"
        config = {"model": "gemini-3.1-flash-lite", "max_pairs": 2, "max_calls": max_calls,
                  "max_seconds": max_seconds, "project_rate_limit_candidate": {"min_request_spacing_seconds": 5}}
        with httpx.Client(transport=httpx.MockTransport(request_handler)) as http:
            client = OpenAI(api_key="synthetic", base_url=base, http_client=http, max_retries=0)
            with patch("src.m01.time.monotonic", side_effect=lambda: now[0]), \
                    patch("src.m01.time.sleep", side_effect=lambda delay: now.__setitem__(0, now[0] + delay)):
                result = run_m01(
                    request, {"documents": [{"document_id": "E1"}]}, config=config, client=client, min_pairs=2,
                )
        return result, calls

    def test_two_pairs_with_one_shared_clock_and_provider_budget(self):
        fixture = Path(__file__).resolve().parent / "fixtures/m01_request.json"
        request = json.loads(fixture.read_text(encoding="utf-8"))
        result, calls = self.run_mock(request, (
            '{"research_interest":"traffic","scope":"public records",'
            '"unknowns":["Optional: presentation format"],"clarification_questions":[]}',
            "Instruction: Check the records.\nInput: Use E1.",
            "Solution: E1 is present.\nNext request.",
            "Instruction: Check the constraint.\nInput: Use E1.",
            "Solution: E1 does not establish access.\nNext request.",
            "<CAMEL_TASK_DONE>",
        ))
        self.assertEqual(result["session"].reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result["session"].pairs, result["llm_calls"]), (2, 6))
        self.assertEqual(result["task"]["retrieval_query"], request["query"])
        self.assertEqual(result["task"]["constraints"]["months"], 4)
        self.assertEqual(result["task"]["unknowns"], ["Optional: presentation format"])
        self.assertIn("Only ask blocking clarification questions", calls[0][1]["messages"][0]["content"])
        self.assertEqual([started for started, _ in calls], [0, 5, 10, 15, 20, 25])
        self.assertTrue(all(payload["temperature"] == 0 for _, payload in calls))
        self.assertEqual([json.loads(payload["messages"][1]["content"])["may_close"]
                          for _, payload in calls[1:]], [False, False, False, False, True])
        self.assertIn("E1 is present.", json.dumps(calls[3][1]["messages"]))
        self.assertEqual([m.role for m in result["session"].history],
                         ["coordinator", "analyst", "coordinator", "analyst", "coordinator"])

    def test_dev02_stops_before_dialogue_for_essential_gaps(self):
        cases = Path(__file__).resolve().parents[1] / "evaluation/cases_dev.csv"
        with cases.open(encoding="utf-8", newline="") as stream:
            query = next(row["query"] for row in csv.DictReader(stream) if row["case_id"] == "DEV02")
        result, calls = self.run_mock({"request_id": "DEV02", "query": query}, (json.dumps({
            "research_interest": "artificial intelligence",
            "scope": "not yet specified",
            "unknowns": ["problem", "data", "skills", "timeline"],
            "clarification_questions": ["What problem do you want to solve?"],
        }),))
        self.assertIsNone(result["session"])
        self.assertEqual((result["llm_calls"], len(calls)), (1, 1))
        self.assertEqual(result["task"]["unknowns"], ["problem", "data", "skills", "timeline"])
        self.assertEqual(result["task"]["clarification_questions"], ["What problem do you want to solve?"])

    def test_provider_failure_distinguishes_http_from_empty_completion(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage", "months": 4}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        for prefix, phase, role in (
            ((), "task_specification", "task_specifier"),
            ((task,), "bilateral", "coordinator"),
            ((task, "Instruction: Inspect E1.\nInput: E1."), "bilateral", "analyst"),
        ):
            for response, stage, error, status in (
                (400, "provider_request", "BadRequestError", 400),
                ([], "provider_response", "EmptyCompletionError", 200),
            ):
                with self.subTest(role=role, response=response):
                    result, calls = self.run_mock(request, (*prefix, response))
                    expected_calls = len(prefix) + 1
                    self.assertEqual((result["llm_calls"], len(calls)), (expected_calls, expected_calls))
                    self.assertEqual(result["session"].reason, CloseReason.TURN_FAILED)
                    self.assertEqual(len(result["session"].history), max(0, len(prefix) - 1))
                    self.assertEqual(result["diagnostic"], {
                        "phase": phase, "role": role, "stage": stage,
                        "error_type": error, "http_status": status,
                    })
                    self.assertNotIn("private test detail", repr(result))
                    self.assertNotIn("api_key", repr(result))

    def test_autogen_callback_failure_does_not_reuse_task_specifier_http_status(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage", "months": 4}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        with patch("autogen.AssistantAgent.generate_reply", side_effect=RuntimeError("private callback detail")):
            result, calls = self.run_mock(request, (task,))
        self.assertEqual(result["session"].reason, CloseReason.TURN_FAILED)
        self.assertEqual((result["llm_calls"], len(calls)), (1, 1))
        self.assertEqual(result["diagnostic"], {
            "phase": "bilateral", "role": "coordinator", "stage": "autogen_generate_reply",
            "error_type": "RuntimeError", "http_status": None,
        })
        self.assertNotIn("private callback detail", repr(result))

    def test_first_coordinator_503_recovers_within_one_turn(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage", "months": 4}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        result, calls = self.run_mock(request, (
            task, 503, "Instruction: Check the records.\nInput: Use E1.",
            "Solution: E1 is present.\nNext request.",
            "Instruction: Check access.\nInput: Use E1.",
            "Solution: No access decision is implied.\nNext request.",
            "<CAMEL_TASK_DONE>",
        ), max_calls=8)
        self.assertEqual(result["session"].reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result["session"].pairs, result["session"].calls, result["llm_calls"]), (2, 5, 7))
        self.assertEqual([t for t, _ in calls], [0, 5, 10, 15, 20, 25, 30])
        self.assertEqual(calls[1][1], calls[2][1])

    def test_503_retries_stop_after_one_transport_retry(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        for limits, expected_starts, reason in (
            ({}, [0, 5, 10], CloseReason.TURN_FAILED),
            ({"max_calls": 2}, [0, 5], CloseReason.CALL_LIMIT),
            ({"max_seconds": 10}, [0, 5], CloseReason.TIME_LIMIT),
        ):
            with self.subTest(limits=limits):
                result, calls = self.run_mock(request, (task, 503, 503, 503), **limits)
                self.assertEqual([t for t, _ in calls], expected_starts)
                self.assertEqual((result["llm_calls"], len(calls)), (len(expected_starts), len(expected_starts)))
                self.assertEqual((result["session"].reason, result["session"].pairs), (reason, 0))
                self.assertEqual(result["diagnostic"]["http_status"], 503)
                self.assertNotIn("private test detail", repr(result))

    def test_timeout_and_503_share_retry_policy(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        flight_timeouts = []
        result, calls = self.run_mock(request, (
            task, (25, None), "Instruction: Inspect E1.\nInput: E1.",
            "Solution: E1 is present.\nNext request.",
            (1, 503), "Instruction: Check access.\nInput: E1.",
            "Solution: E1 does not establish access.\nNext request.",
            "<CAMEL_TASK_DONE>",
        ), max_calls=8, max_seconds=180, timeouts=flight_timeouts)
        self.assertEqual(result["session"].reason, CloseReason.LOCAL_CLOSE)
        self.assertEqual((result["session"].pairs, result["session"].calls, result["llm_calls"]), (2, 5, 8))
        self.assertEqual([t for t, _ in calls], [0, 5, 35, 40, 45, 56, 61, 66])
        self.assertEqual(flight_timeouts, [{25}] * 8)
        self.assertEqual(len(result["attempts"]), 8)
        self.assertEqual(
            [(a["duration_s"], a["error_type"], a["http_status"]) for a in (result["attempts"][1], result["attempts"][4])],
            [(25, "APITimeoutError", None), (1, "InternalServerError", 503)],
        )
        self.assertNotIn("diagnostic", result)

    def test_run_wide_retry_cap_is_shared_across_logical_requests(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        result, calls = self.run_mock(request, (
            task, 503, "Instruction: Inspect E1.\nInput: E1.",
            "Solution: E1 is present.\nNext request.",
            503, "Instruction: Check access.\nInput: E1.",
            "Solution: E1 does not establish access.\nNext request.",
            503, "Unexpected extra retry",
        ), max_calls=9)
        self.assertEqual([t for t, _ in calls], [0, 5, 10, 15, 20, 30, 35, 40])
        self.assertEqual(result["llm_calls"], 8)
        self.assertEqual((result["session"].reason, result["session"].pairs), (CloseReason.TURN_FAILED, 2))
        self.assertEqual(result["diagnostic"]["http_status"], 503)

    def test_timeout_distinguishes_retry_exhaustion_from_global_deadline(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        for seconds, responses, starts, caps, reason in (
            (180, ((25, None), (25, None), (25, None)), [0, 5, 35], [25] * 3, CloseReason.TURN_FAILED),
            (9, ((4, None),), [0, 5], [9, 4], CloseReason.TIME_LIMIT),
            (12, ((2, None),), [0, 5], [12, 7], CloseReason.TIME_LIMIT),
        ):
            with self.subTest(seconds=seconds):
                timeouts = []
                result, calls = self.run_mock(request, (task, *responses), max_seconds=seconds, timeouts=timeouts)
                self.assertEqual([t for t, _ in calls], starts)
                self.assertEqual(timeouts, [{cap} for cap in caps])
                self.assertEqual(result["llm_calls"], len(starts))
                self.assertEqual((result["session"].reason, result["session"].pairs), (reason, 0))
                self.assertEqual(result["diagnostic"]["error_type"], "APITimeoutError")
                self.assertIsNone(result["diagnostic"]["http_status"])
                self.assertEqual(result["attempts"][-1]["duration_s"], responses[-1][0])
                self.assertNotIn("private timeout detail", repr(result))

    def test_mixed_timeout_exhaustion_and_call_cap_do_not_send_an_extra_request(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        for cap, statuses, starts, reason in (
            (8, [200, 503, None], [0, 5, 12], CloseReason.TURN_FAILED),
            (3, [200, 503, None], [0, 5, 12], CloseReason.TURN_FAILED),
        ):
            with self.subTest(cap=cap):
                result, calls = self.run_mock(request, (
                    task, (2, 503), (3, None), (4, 503), "Unexpected extra request",
                ), max_calls=cap)
                self.assertEqual([t for t, _ in calls], starts)
                self.assertEqual([a["http_status"] for a in result["attempts"]], statuses)
                self.assertEqual(result["llm_calls"], len(starts))
                self.assertEqual(result["session"].reason, reason)

    def test_late_coordinator_response_does_not_enter_dialogue(self):
        request = {"request_id": "synthetic", "query": "Assess fixture coverage"}
        task = '{"research_interest":"traffic","scope":"fixture","unknowns":[],"clarification_questions":[]}'
        result, calls = self.run_mock(request, (
            task, (181, "Instruction: Inspect E1.\nInput: E1."),
        ), max_seconds=180)
        self.assertEqual([t for t, _ in calls], [0, 5])
        self.assertEqual(result["llm_calls"], 2)
        self.assertEqual(result["attempts"][-1]["duration_s"], 181)
        self.assertEqual(result["session"].reason, CloseReason.TIME_LIMIT)
        self.assertEqual(result["session"].history, ())
