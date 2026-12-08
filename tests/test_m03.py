import sys
import types
import unittest
from unittest.mock import patch

from src.agents import CloseReason
from src.evaluation import SharedRateLimiter
from src.m01 import BASE_URL, _Budget
from src.m03 import run_with_budget


class _FallbackRateLimitError(Exception):
    def __init__(self, message: str = "rate limited", status_code: int = 429):
        super().__init__(message)
        self.status_code = status_code
        self.response = types.SimpleNamespace(headers={"retry-after": "5"})


_FallbackRateLimitError.__name__ = "RateLimitError"


def _make_rate_limit_error(message: str = "rate limited") -> Exception:
    """Create a real openai.RateLimitError when openai+httpx are installed, else a fallback."""
    try:
        import httpx
        from openai import RateLimitError as OpenAIRateLimitError

        req = httpx.Request("POST", f"{BASE_URL}chat/completions")
        resp = httpx.Response(
            429,
            request=req,
            headers={"retry-after": "5"},
            json={"error": {"message": message}},
        )
        return OpenAIRateLimitError(message, response=resp, body={"error": {"message": message}})
    except ImportError:
        return _FallbackRateLimitError(message, status_code=429)


class _FakeRawResponse:
    def __init__(self, payload: str = "ok", status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def parse(self):
        return self._payload


class _FakeOpenAIClient:
    def __init__(self, outcomes):
        self._outcomes = iter(outcomes)
        self.calls = 0

    def with_options(self, **_kwargs):
        outer = self

        class _RawCompletions:
            def create(self, **kw):
                outer.calls += 1
                outcome = next(outer._outcomes)
                if isinstance(outcome, Exception):
                    raise outcome
                return _FakeRawResponse(outcome)

        return types.SimpleNamespace(
            chat=types.SimpleNamespace(
                completions=types.SimpleNamespace(with_raw_response=_RawCompletions())
            )
        )


class M03Tests(unittest.TestCase):
    @patch("src.m03.run_pipeline")
    def test_success_propagates_telemetry(self, mock_run):
        mock_run.return_value = {"run_id": "R1", "request_id": "R1", "status": "SUCCESS", "metrics": {"llm_calls": 1}}
        res = run_with_budget({"request_id": "R1", "query": "q"}, config={"max_seconds": 10})
        self.assertEqual(res["status"], "SUCCESS")
        self.assertIn("telemetry", res)
        self.assertEqual(res["telemetry"]["terminated_by"], "completed")

    @patch("src.m03.run_pipeline", side_effect=RuntimeError("boom"))
    def test_error_returns_failed(self, _mock):
        res = run_with_budget({"request_id": "R2", "query": "q"}, config={"max_seconds": 10})
        self.assertEqual(res["status"], "FAILED")
        self.assertEqual(res["telemetry"]["terminated_by"], "error")

    def test_m01_budget_429_uses_shared_backoff_synced_clock_and_no_double_wait(self):
        now = [1000.0]
        sleeps = []

        def fake_clock():
            return now[0]

        def fake_sleep(delay):
            sleeps.append(delay)
            now[0] += delay

        limiter = SharedRateLimiter(max_rpm=12, min_spacing_s=5.0, clock=fake_clock, sleep_fn=fake_sleep)
        rate_err = _make_rate_limit_error()
        client = _FakeOpenAIClient(["first", rate_err, "recovered", "third"])
        budget = _Budget(client, calls=6, seconds=60, spacing=5, rate_limiter=limiter)

        self.assertEqual(budget.create(messages=[]), "first")
        self.assertEqual(budget.create(messages=[]), "recovered")
        self.assertEqual(budget.create(messages=[]), "third")

        # 1st at 1000, 2nd at 1005 (429 -> backoff 5s), retry at 1010 (no double wait!), 3rd at 1015
        self.assertEqual(limiter.call_timestamps, [1000.0, 1005.0, 1010.0, 1015.0])
        self.assertEqual(sleeps, [5.0, 5.0, 5.0])
        self.assertEqual(budget.calls, 4)
        self.assertEqual(budget.attempts[1]["http_status"], 429)
        self.assertEqual(budget.attempts[1]["error_type"], "RateLimitError")
        self.assertIsNone(budget.reason)

    def test_m01_budget_429_respects_deadline_without_oversleeping(self):
        now = [500.0]
        sleeps = []

        def fake_clock():
            return now[0]

        def fake_sleep(delay):
            sleeps.append(delay)
            now[0] += delay

        limiter = SharedRateLimiter(max_rpm=12, min_spacing_s=5.0, clock=fake_clock, sleep_fn=fake_sleep)
        rate_err = _make_rate_limit_error()
        client = _FakeOpenAIClient(["first", rate_err, "never_called"])
        budget = _Budget(client, calls=6, seconds=10, spacing=5, rate_limiter=limiter)

        self.assertEqual(budget.create(messages=[]), "first")
        with self.assertRaises(type(rate_err)):
            budget.create(messages=[])

        # Deadline is 510.0; 429 at 505.0 schedules backoff to 510.0 >= deadline -> stops immediately
        self.assertEqual(budget.reason, CloseReason.TIME_LIMIT)
        self.assertEqual(limiter.call_timestamps, [500.0, 505.0])
        self.assertEqual(sleeps, [5.0])
        self.assertEqual(client.calls, 2)

    def test_m01_budget_429_works_with_openai_sdk_class_hierarchy(self):
        """Explicitly verify _is_retryable_provider_error when openai module is present."""

        class _MockAPITimeoutError(Exception):
            pass

        class _MockInternalServerError(Exception):
            def __init__(self, status_code=503):
                super().__init__("srv")
                self.status_code = status_code

        class _MockRateLimitError(Exception):
            def __init__(self):
                super().__init__("rl")
                self.status_code = 429
                self.response = types.SimpleNamespace(headers={"retry-after": "5"})

        fake_openai = types.SimpleNamespace(
            APITimeoutError=_MockAPITimeoutError,
            InternalServerError=_MockInternalServerError,
            RateLimitError=_MockRateLimitError,
        )
        now = [100.0]
        sleeps = []
        limiter = SharedRateLimiter(
            max_rpm=12,
            min_spacing_s=5.0,
            clock=lambda: now[0],
            sleep_fn=lambda d: (sleeps.append(d), now.__setitem__(0, now[0] + d)),
        )
        client = _FakeOpenAIClient([_MockRateLimitError(), "ok_after_429"])
        budget = _Budget(client, calls=4, seconds=60, spacing=5, rate_limiter=limiter)

        with patch.dict(sys.modules, {"openai": fake_openai}):
            self.assertEqual(budget.create(messages=[]), "ok_after_429")
        self.assertEqual(limiter.call_timestamps, [100.0, 105.0])
        self.assertEqual(sleeps, [5.0])


if __name__ == "__main__":
    unittest.main()
