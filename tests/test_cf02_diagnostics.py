"""CF-02.1 diagnostics: reproduce the observed TaskSpec failure and run isolation offline."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.m01 import CloseReason
from src.pipeline import run_pipeline

_FRAMEWORKS = ("httpx", "autogen", "camel", "openai")


class _EmptyEngine:
    """Minimal offline DataEngine double for pipeline runs without a provider."""

    corpus_version = "synthetic"

    def retrieve(self, query, k=5):
        return []

    def get_document(self, document_id):
        return None

    def topic_stats(self, query):
        return {"matched_count": 0, "denominator": 0}

    def corpus_stats(self):
        return {"document_count": 0, "corpus_version": self.corpus_version}


class RunIsolationTests(unittest.TestCase):
    def test_two_runs_with_same_request_id_keep_separate_traces(self):
        """The two historical demos shared request_id=CLI and overwrote one trace file."""
        with tempfile.TemporaryDirectory() as td:
            paths = []
            for run_id in ("DEMO_194638", "DEMO_195055"):
                result = run_pipeline(
                    {"request_id": "CLI", "query": "synthetic"},
                    config={
                        "client": None,
                        "data_engine": _EmptyEngine(),
                        "results_dir": td,
                        "run_id": run_id,
                    },
                )
                paths.append(Path(result["trace_path"]))
            self.assertEqual(len(set(paths)), 2, f"traces collided: {paths}")
            for run_id, path in zip(("DEMO_194638", "DEMO_195055"), paths):
                self.assertTrue(path.is_file())
                events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
                self.assertTrue(events)
                self.assertEqual({event["run_id"] for event in events}, {run_id})


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in _FRAMEWORKS),
    "Install the common lock to exercise the frameworks",
)
class TaskSpecDiagnosticTests(unittest.TestCase):
    """Reproduce demo 195055's decode failure with a mock transport, never a live call."""

    def run_spec(self, replies):
        import httpx
        from openai import OpenAI

        from src.m01 import run

        replies = iter(replies)
        calls = []
        now = [0.0]

        def handler(request):
            calls.append(json.loads(request.content))
            content = next(replies)
            return httpx.Response(
                200,
                json={
                    "id": f"synthetic-{len(calls)}",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "gemini-3.1-flash-lite",
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
                    ],
                },
            )

        base = "https://generativelanguage.googleapis.com/v1beta/openai/"
        config = {
            "model": "gemini-3.1-flash-lite",
            "max_pairs": 3,
            "max_calls": 4,
            "max_seconds": 60,
            "project_rate_limit_candidate": {"min_request_spacing_seconds": 5},
        }
        with httpx.Client(transport=httpx.MockTransport(handler)) as http:
            client = OpenAI(api_key="synthetic", base_url=base, http_client=http, max_retries=0)
            with patch("src.m01.time.monotonic", side_effect=lambda: now[0]), patch(
                "src.m01.time.sleep", side_effect=lambda delay: now.__setitem__(0, now[0] + delay)
            ):
                return run({"request_id": "CLI", "query": "synthetic"}, {}, config=config, client=client), calls

    def test_invalid_taskspec_schema_is_rejected_with_documented_diagnostic(self):
        invalid_schema = (
            '{"research_interest":"traffic","scope":"public data",'
            '"unknowns":"data access","clarification_questions":[]}'
        )
        result, calls = self.run_spec((invalid_schema,))
        self.assertIsNone(result["task"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["session"].reason, CloseReason.TURN_FAILED)
        self.assertEqual(
            result["diagnostic"],
            {
                "phase": "task_specification",
                "role": "task_specifier",
                "stage": "task_specification_decode",
                "error_type": "ValueError",
                "http_status": 200,
            },
        )
        self.assertNotIn("public data", repr(result))
