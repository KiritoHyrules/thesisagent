"""CF-03.5: bounded transport, retry classification and verifiable telemetry."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openai import OpenAI

from src.evaluation import SharedRateLimiter
from src.m01 import BASE_URL, PayloadLimitError, _Budget, _make_budget
from src.request_adapter import RequestValidationError, build_request

MODEL = "gemini-3.1-flash-lite"


def _completion(content="ok", usage=None, finish_reason="stop"):
    body = {
        "id": "offline",
        "object": "chat.completion",
        "created": 0,
        "model": MODEL,
        "choices": [{"index": 0, "finish_reason": finish_reason,
                     "message": {"role": "assistant", "content": content}}],
    }
    if usage is not None:
        body["usage"] = usage
    return body


class TransportHarness(unittest.TestCase):
    def build(self, responses, *, calls=4, seconds=60, volume_bytes_per_minute=None):
        self.now = [0.0]
        self.requests = []
        pending = iter(responses)

        def handler(request):
            self.requests.append(json.loads(request.content))
            outcome = next(pending)
            if isinstance(outcome, Exception):
                raise outcome
            if isinstance(outcome, tuple):
                status, headers, body = outcome
                return httpx.Response(status, headers=headers, json=body)
            return httpx.Response(200, json=outcome)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(http.close)
        client = OpenAI(api_key="synthetic", base_url=BASE_URL, http_client=http, max_retries=0)
        limiter = SharedRateLimiter(
            max_rpm=12,
            min_spacing_s=5.0,
            clock=lambda: self.now[0],
            sleep_fn=lambda delay: self.now.__setitem__(0, self.now[0] + delay),
        )
        return _Budget(client, calls=calls, seconds=seconds, spacing=5, rate_limiter=limiter, volume_bytes_per_minute=volume_bytes_per_minute)

    def create(self, budget, content="hi"):
        with patch("src.m01.time.monotonic", side_effect=lambda: self.now[0]), patch(
            "src.m01.time.sleep", side_effect=lambda delay: self.now.__setitem__(0, self.now[0] + delay)
        ):
            return budget.create(model=MODEL, messages=[{"role": "user", "content": content}])


class RetryPolicyTests(TransportHarness):
    def test_429_with_trustworthy_retry_after_retries_once(self):
        budget = self.build([
            (429, {"retry-after": "5"}, {"error": {"message": "short window"}}),
            _completion("recovered"),
        ])
        parsed = self.create(budget)
        self.assertEqual(parsed.choices[0].message.content, "recovered")
        self.assertEqual(len(self.requests), 2)
        self.assertEqual((budget.attempts[0]["http_status"], budget.api_errors), (429, 1))

    def test_429_without_a_reliable_signal_stops_without_retry(self):
        from openai import RateLimitError

        budget = self.build([(429, {}, {"error": {"message": "quota unknown"}})])
        with self.assertRaises(RateLimitError):
            self.create(budget)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(budget.attempts), 1)

    def test_timeout_then_success_keeps_attempts_and_logical_request(self):
        budget = self.build([httpx.ReadTimeout("slow"), _completion("recovered")])
        parsed = self.create(budget)
        self.assertEqual(parsed.choices[0].message.content, "recovered")
        self.assertEqual(len(self.requests), 2)
        self.assertEqual((budget.calls, budget.logical_requests, budget.api_errors), (2, 1, 1))

    def test_401_is_not_retried(self):
        from openai import AuthenticationError

        budget = self.build([(401, {}, {"error": {"message": "no"}})])
        with self.assertRaises(AuthenticationError):
            self.create(budget)
        self.assertEqual(len(self.requests), 1)


class VolumeGuardTests(TransportHarness):
    def test_payload_over_64_kib_is_blocked_before_http(self):
        budget = self.build([_completion()])
        with self.assertRaises(PayloadLimitError):
            self.create(budget, content="x" * (64 * 1024 + 10))
        self.assertEqual(self.requests, [])

    def test_bytes_window_proxy_blocks_a_second_payload_without_http(self):
        budget = self.build([_completion(), _completion()], seconds=30, volume_bytes_per_minute=800)
        self.create(budget, content="a" * 500)
        with self.assertRaises(PayloadLimitError):
            self.create(budget, content="b" * 500)
        self.assertEqual(len(self.requests), 1)

    def test_query_over_16_kib_utf8_is_rejected(self):
        with self.assertRaises(RequestValidationError):
            build_request("好" * 8000)


class TelemetryTests(TransportHarness):
    def test_usage_is_summed_and_missing_usage_is_reported(self):
        budget = self.build([
            _completion(usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}),
            _completion(),
        ])
        self.create(budget)
        self.create(budget, content="second")
        self.assertEqual(budget.tokens_reported, 15)
        self.assertEqual(budget.usage["attempts_with_usage"], 1)
        self.assertEqual(budget.usage["attempts_without_usage"], 1)
        self.assertEqual(budget.attempts[0]["finish_reason"], "stop")
        self.assertEqual(budget.attempts[1]["usage_missing"], True)
        self.assertEqual(budget.attempts[0]["logical_index"], 1)
        self.assertEqual(budget.attempts[1]["logical_index"], 2)

    def test_pipeline_metrics_expose_attempts_and_usage_report(self):
        from src.pipeline import run_pipeline

        reply = json.dumps(
            {"research_interest": "traffic", "scope": "public records",
             "unknowns": [], "clarification_questions": ["¿Qué corredor?"]}
        )
        self.now = [0.0]
        requests = []

        def handler(request):
            requests.append(1)
            return httpx.Response(200, json=_completion(
                reply, usage={"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}
            ))

        http = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(http.close)
        client = OpenAI(api_key="synthetic", base_url=BASE_URL, http_client=http, max_retries=0)
        with patch("src.m01.time.monotonic", side_effect=lambda: self.now[0]), patch(
            "src.m01.time.sleep", side_effect=lambda delay: self.now.__setitem__(0, self.now[0] + delay)
        ):
            result = run_pipeline(
                {"request_id": "TELEMETRY", "query": "traffic"},
                config={"client": client, "results_dir": None, "data_engine": _StubEngine(), "max_calls": 2},
            )
        metrics = result["metrics"]
        self.assertEqual(len(requests), 1)
        self.assertEqual((metrics["provider_attempts"], metrics["logical_requests"]), (1, 1))
        self.assertEqual(metrics["retry_attempts"], 0)
        self.assertEqual((metrics["tokens_reported"], metrics["usage_report"]), (20, "complete"))
        self.assertEqual(metrics["attempts_without_usage"], 0)


class AllowlistTests(unittest.TestCase):
    def test_non_ratified_model_is_rejected_before_any_transport(self):
        with self.assertRaises(ValueError):
            _make_budget(object(), {"model": "gpt-4o", "max_calls": 1, "max_seconds": 10})

    def test_client_host_is_fixed_and_ignores_an_env_override(self):
        import main as cli

        with patch.dict("os.environ", {"LLM_API_KEY": "synthetic", "LLM_BASE_URL": "https://evil.invalid/"}, clear=True), patch(
            "openai.OpenAI"
        ) as factory:
            client = cli._build_client()
        self.assertIs(client, factory.return_value)
        self.assertEqual(factory.call_args.kwargs["base_url"], BASE_URL)
        self.assertEqual(factory.call_args.kwargs["api_key"], "synthetic")

    def test_live_rate_limiter_is_seeded_from_the_ledger(self):
        from datetime import datetime, timezone

        from src.operation import Ledger, SessionConfig
        from src.run_service import _live_rate_limiter

        with tempfile.TemporaryDirectory() as td:
            ledger = Ledger(Path(td) / "ledger.json")
            now = datetime.now(timezone.utc)
            for index in range(3):
                ledger.reserve(
                    run_id=f"R{index}", attempt_index=1, phase="provider_request",
                    model=MODEL, payload_bytes=10, now=now,
                )
            session = SessionConfig.create(
                model=MODEL, free_tier_confirmed=True, consent_accepted=True, now=now,
            )
            limiter = _live_rate_limiter(session, ledger)
        self.assertEqual(len(limiter.call_timestamps), 3)


class _StubEngine:
    corpus_version = "stub"

    def retrieve(self, query, k=5):
        return []

    def get_document(self, document_id):
        return None

    def topic_stats(self, query):
        return {"matched_count": 0, "denominator": 0}

    def corpus_stats(self):
        return {"document_count": 0, "corpus_version": self.corpus_version}


if __name__ == "__main__":
    unittest.main()
