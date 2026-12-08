"""CF-03.4: live preflight, 18/36 admission and the shared attempt ledger."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.operation import (
    Ledger,
    LedgerError,
    OperationError,
    SessionConfig,
    evaluate_admission,
    utcnow,
)
from src.request_adapter import build_request
from src.run_service import execute_request

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def make_session(**overrides):
    values = {
        "model": "gemini-3.1-flash-lite",
        "free_tier_confirmed": True,
        "consent_accepted": True,
        "now": NOW,
    }
    values.update(overrides)
    return SessionConfig.create(**values)


class SessionConfigTests(unittest.TestCase):
    def test_only_model_and_two_confirmations_are_required(self):
        session = make_session()
        self.assertEqual(session.model, "gemini-3.1-flash-lite")
        self.assertTrue(session.free_tier_confirmed)
        self.assertTrue(session.consent_accepted)
        for name, override in {
            "model": {"model": "gpt-4o"},
            "free tier": {"free_tier_confirmed": False},
            "consent": {"consent_accepted": False},
        }.items():
            with self.subTest(name=name), self.assertRaises(OperationError):
                make_session(**override)


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Ledger(Path(self.temp.name) / "ledger.json")

    def reserve(self, count, start=0, run_prefix="PREV"):
        for index in range(start, start + count):
            self.ledger.reserve(
                run_id=f"{run_prefix}{index}", attempt_index=1, phase="provider_request",
                model="gemini-3.1-flash-lite", payload_bytes=10, now=NOW - timedelta(hours=1),
            )

    def test_session_allows_a_run_without_numeric_authorization(self):
        decision = evaluate_admission(make_session(), self.ledger, NOW)
        self.assertTrue(decision.allowed)
        self.assertEqual((decision.local_window_remaining, decision.attempt_budget), (36, 18))

    def test_reduced_but_useful_budget_is_allowed(self):
        self.reserve(20)
        decision = evaluate_admission(make_session(), self.ledger, NOW)
        self.assertTrue(decision.allowed)
        self.assertEqual((decision.local_window_remaining, decision.attempt_budget), (16, 16))

    def test_local_window_exhaustion_blocks_without_reauthorization(self):
        self.reserve(34)
        decision = evaluate_admission(make_session(), self.ledger, NOW)
        self.assertFalse(decision.allowed)
        self.assertEqual((decision.local_window_remaining, decision.reason), (2, "local_budget_exhausted"))

    def test_multiple_consecutive_investigations_reuse_the_session(self):
        for used in (9, 9, 9):
            decision = evaluate_admission(make_session(), self.ledger, NOW)
            self.assertTrue(decision.allowed)
            self.assertEqual(decision.attempt_budget, min(18, 36 - used))
            self.reserve(used, start=36 - used)
        reduced = evaluate_admission(make_session(), self.ledger, NOW)
        self.assertTrue(reduced.allowed)
        self.assertEqual(reduced.attempt_budget, 9)
        self.reserve(7, start=27)
        blocked = evaluate_admission(make_session(), self.ledger, NOW)
        self.assertFalse(blocked.allowed)
        self.assertEqual(blocked.reason, "local_budget_exhausted")

    def test_unconfirmed_session_is_blocked(self):
        unconfirmed = SessionConfig(
            model="gemini-3.1-flash-lite",
            confirmed_at=NOW,
            free_tier_confirmed=False,
            consent_accepted=True,
        )
        decision = evaluate_admission(unconfirmed, self.ledger, NOW)
        self.assertEqual(decision.reason, "session_not_confirmed")


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "ledger.json"
        self.ledger = Ledger(self.path)

    def reserve(self, ledger=None, run_id="RUN1", index=1, now=NOW):
        return (ledger or self.ledger).reserve(
            run_id=run_id, attempt_index=index, phase="provider_request",
            model="gemini-3.1-flash-lite", payload_bytes=42, now=now,
        )

    def test_attempt_is_durable_before_send_and_survives_restart(self):
        attempt_id = self.reserve()
        reloaded = Ledger(self.path)
        data = reloaded.load(now=NOW)
        self.assertEqual(len(data["entries"]), 1)
        self.assertEqual(data["entries"][0]["egress"], "pending")
        reloaded.finalize(attempt_id, egress="ok", http_status=200, usage={"total_tokens": 10}, now=NOW)
        entry = Ledger(self.path).load(now=NOW)["entries"][0]
        self.assertEqual((entry["egress"], entry["http_status"]), ("ok", 200))

    def test_crash_before_http_still_counts_as_consumed(self):
        self.reserve()
        self.assertEqual(self.ledger.count_since(NOW - timedelta(hours=1), now=NOW), 1)

    def test_corrupt_ledger_fails_closed_without_reset(self):
        self.path.write_text("{not json", encoding="utf-8")
        before = self.path.read_bytes()
        for action in (lambda: self.ledger.load(now=NOW), lambda: self.reserve()):
            with self.assertRaises(LedgerError):
                action()
        self.assertEqual(self.path.read_bytes(), before)

    def test_clock_rollback_is_rejected(self):
        self.reserve(now=NOW)
        with self.assertRaises(LedgerError):
            self.ledger.load(now=NOW - timedelta(minutes=10))

    def test_invalid_entries_fail_closed_without_touching_the_file(self):
        base = {
            "attempt_id": "a" * 32,
            "timestamp": NOW.isoformat(),
            "run_id": "RUN1",
            "attempt_index": 1,
            "phase": "provider_request",
            "model": "gemini-3.1-flash-lite",
            "payload_bytes": 10,
            "egress": "pending",
            "http_status": None,
            "usage": None,
        }
        variants = {
            "not object": ["not-a-dict"],
            "missing id": [{**base, "attempt_id": None}],
            "duplicate id": [base, dict(base)],
            "bad index": [{**base, "attempt_index": "1"}],
            "negative bytes": [{**base, "payload_bytes": -1}],
            "bad egress": [{**base, "egress": "weird"}],
            "bad status": [{**base, "http_status": "200"}],
            "bad usage": [{**base, "usage": "tokens"}],
            "bad timestamp": [{**base, "timestamp": "ayer"}],
            "old timestamp": [{**base, "timestamp": "2019-01-01T00:00:00+00:00"}],
            "future timestamp": [{**base, "timestamp": (NOW + timedelta(hours=2)).isoformat()}],
        }
        for name, entries in variants.items():
            with self.subTest(name=name):
                last = entries[-1].get("timestamp") if isinstance(entries[-1], dict) else NOW.isoformat()
                self.path.write_text(
                    json.dumps({"schema_version": 1, "entries": entries, "last_timestamp": last}),
                    encoding="utf-8",
                )
                before = self.path.read_bytes()
                with self.assertRaises(LedgerError):
                    self.ledger.load(now=NOW)
                with self.assertRaises(LedgerError):
                    self.ledger.count_since(NOW - timedelta(hours=1), now=NOW)
                self.assertEqual(self.path.read_bytes(), before)

    def test_last_timestamp_must_cover_entries(self):
        entry = {
            "attempt_id": "b" * 32, "timestamp": NOW.isoformat(), "run_id": "RUN1",
            "attempt_index": 1, "phase": "provider_request", "model": "gemini-3.1-flash-lite",
            "payload_bytes": 10, "egress": "pending", "http_status": None, "usage": None,
        }
        for last in (None, (NOW - timedelta(hours=1)).isoformat()):
            with self.subTest(last=last):
                self.path.write_text(
                    json.dumps({"schema_version": 1, "entries": [entry], "last_timestamp": last}),
                    encoding="utf-8",
                )
                with self.assertRaises(LedgerError):
                    self.ledger.load(now=NOW)

    def test_window_and_run_caps(self):
        for index in range(36):
            self.reserve(run_id=f"R{index}", now=NOW - timedelta(minutes=1))
        with self.assertRaises(LedgerError) as raised:
            self.reserve(run_id="EXTRA")
        self.assertEqual(raised.exception.reason if hasattr(raised.exception, "reason") else str(raised.exception), "window_exhausted")

        fresh = Ledger(Path(self.temp.name) / "caps.json")
        for index in range(18):
            self.reserve(ledger=fresh, run_id="SAME", index=index + 1, now=NOW)
        with self.assertRaises(LedgerError) as raised:
            self.reserve(ledger=fresh, run_id="SAME")
        self.assertIn("run_cap_exhausted", str(raised.exception))

    def test_two_processes_cannot_hold_the_live_run_lock(self):
        script = (
            "import sys; from src.operation import Ledger, OperationError;"
            "ledger=Ledger(sys.argv[1]);"
            "\ntry:\n    lock=ledger.run_lock(); lock.__enter__(); print('ACQUIRED')\nexcept OperationError:\n    print('BLOCKED')\n"
        )
        with self.ledger.run_lock():
            result = subprocess.run(
                [sys.executable, "-B", "-c", script, str(self.path)],
                cwd=str(ROOT), capture_output=True, text=True, timeout=60,
            )
        self.assertIn("BLOCKED", result.stdout)


class ServiceAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = Ledger(self.root / "ledger.json")
        self.results = self.root / "runs"

    def fake_client(self):
        calls = []
        return calls

    def test_live_without_session_or_with_exhausted_local_budget_never_calls_http(self):
        request = build_request("analítica", request_id="LIVE_BLOCK")
        from src.operation import AdmissionError

        with self.assertRaises(AdmissionError):
            execute_request(request, client=object(), results_root=self.results, ledger=self.ledger)

        for index in range(34):
            self.ledger.reserve(
                run_id=f"FILL{index}", attempt_index=1, phase="provider_request",
                model="gemini-3.1-flash-lite", payload_bytes=10,
            )
        with self.assertRaises(AdmissionError):
            execute_request(
                request, client=object(), results_root=self.results,
                ledger=self.ledger, live_session=make_session(),
            )
        self.assertFalse((self.results).exists())

    def test_admitted_live_run_records_attempts_in_the_shared_ledger(self):
        import httpx
        from openai import OpenAI
        from src.m01 import BASE_URL

        replies = iter(
            (
                '{"research_interest":"traffic","scope":"public",'
                '"unknowns":[],"clarification_questions":["¿Qué corredor?"]}',
            )
        )
        calls = []

        def respond(request):
            calls.append(1)
            return httpx.Response(
                200,
                json={
                    "id": "offline", "object": "chat.completion", "created": 0,
                    "model": "gemini-3.1-flash-lite",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": next(replies)}}],
                },
            )

        with OpenAI(api_key="synthetic", base_url=BASE_URL, max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
            result = execute_request(
                build_request("analítica", request_id="LIVE_OK"),
                client=client,
                results_root=self.results,
                ledger=self.ledger,
                live_session=make_session(),
                config={"data_engine": _StubEngine()},
            )
        self.assertEqual(len(calls), 1)
        self.assertTrue(result["admission"]["allowed"])
        entries = self.ledger.load()["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["run_id"], "LIVE_OK")
        self.assertEqual(entries[0]["egress"], "ok")
        self.assertNotIn("query", {k for entry in entries for k in entry})

    def test_two_consecutive_runs_reuse_the_same_session_and_ledger(self):
        import httpx
        from openai import OpenAI
        from src.m01 import BASE_URL

        def handler(request):
            return httpx.Response(
                200,
                json={
                    "id": "offline", "object": "chat.completion", "created": 0,
                    "model": "gemini-3.1-flash-lite",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content":
                                             '{"research_interest":"traffic","scope":"public",'
                                             '"unknowns":[],"clarification_questions":["¿Qué distrito?"]}'}}],
                },
            )

        with OpenAI(api_key="synthetic", base_url=BASE_URL, max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(handler))) as client:
            first = execute_request(
                build_request("analítica", request_id="LIVE_1"),
                client=client, results_root=self.results, ledger=self.ledger,
                live_session=make_session(), config={"data_engine": _StubEngine()},
            )
            second = execute_request(
                build_request("analítica", request_id="LIVE_2"),
                client=client, results_root=self.results, ledger=self.ledger,
                live_session=make_session(), config={"data_engine": _StubEngine()},
            )
        self.assertTrue(first["admission"]["allowed"])
        self.assertTrue(second["admission"]["allowed"])
        self.assertNotEqual(first["storage"]["run_dir"], second["storage"]["run_dir"])
        self.assertEqual(len(self.ledger.load()["entries"]), 2)

    def test_canary_key_never_reaches_artifacts_or_the_ledger(self):
        import httpx
        from openai import OpenAI
        from src.m01 import BASE_URL

        canary = "CANARY_SYNTHETIC_1234567890"
        requests_seen = []

        def respond(request):
            requests_seen.append(request)
            return httpx.Response(401, json={"error": {"message": canary}})

        with OpenAI(api_key=canary, base_url=BASE_URL, max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(respond))) as client:
            result = execute_request(
                build_request("analítica", request_id="LIVE_CANARY"),
                client=client,
                results_root=self.results,
                ledger=self.ledger,
                live_session=make_session(),
                config={"data_engine": _StubEngine()},
            )
        run_dir = Path(result["storage"]["run_dir"])
        blobs = [
            json.dumps(result, ensure_ascii=False, default=str),
            (run_dir / "run.json").read_text(encoding="utf-8"),
            (run_dir / "report.md").read_text(encoding="utf-8"),
            Path(result["storage"]["artifacts"]["trace"]).read_text(encoding="utf-8"),
            (self.root / "ledger.json").read_text(encoding="utf-8"),
        ]
        for blob in blobs:
            self.assertNotIn(canary, blob)
        self.assertEqual(result["diagnostic"]["http_status"], 401)

    def test_cli_requires_explicit_live_configuration(self):
        import main as cli
        from unittest.mock import patch

        with patch.dict(os.environ, {}, clear=True), patch.object(
            cli, "execute_request", side_effect=AssertionError("no execution")
        ):
            self.assertEqual(cli.run_cli(["--query", "Idea", "--live"]), 4)

    def test_cli_local_mode_ignores_a_configured_key(self):
        import main as cli
        from unittest.mock import patch

        captured = {}

        def fake_local(request, *, results_root=None, engine=None):
            captured["request"] = request
            return {"status": "PARTIAL"}

        with patch.dict(os.environ, {"LLM_API_KEY": "synthetic"}, clear=True), patch.object(
            cli, "execute_local", side_effect=fake_local
        ), patch.object(cli, "execute_request", side_effect=AssertionError("no live run")):
            self.assertEqual(cli.run_cli(["--query", "Idea"]), 0)
        self.assertEqual(captured["request"]["query"], "Idea")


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
