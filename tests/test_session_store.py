"""Offline tests for session preference/key persistence (no network, no real key)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src import session_store
from src.operation import RATIFIED_MODEL

CANARY = "CANARY_SESSION_STORE_1234567890"


def config(model: str = RATIFIED_MODEL) -> dict:
    return {
        "model": model,
        "free_tier_confirmed": True,
        "consent_accepted": True,
        "confirmed_at": "2026-12-08T12:00:00+00:00",
    }


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "session.json"

    def test_missing_store_is_not_an_error(self):
        self.assertEqual(session_store.load(self.path), (None, None, None))

    def test_config_persists_across_reload_without_plaintext_key(self):
        session_store.save(config(), key=CANARY, remember_key=True, path=self.path)
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn(CANARY, text)
        loaded, key, error = session_store.load(self.path)
        self.assertEqual(error, None)
        self.assertEqual(loaded["model"], RATIFIED_MODEL)
        if session_store.secure_store_available():
            self.assertEqual(key, CANARY)
        else:
            self.assertIsNone(key)

    def test_remember_false_never_writes_the_key(self):
        session_store.save(config(), key=CANARY, remember_key=False, path=self.path)
        self.assertNotIn(CANARY, self.path.read_text(encoding="utf-8"))
        _loaded, key, _error = session_store.load(self.path)
        self.assertIsNone(key)

    def test_clear_key_removes_key_but_keeps_config(self):
        session_store.save(config(), key=CANARY, remember_key=True, path=self.path)
        session_store.clear_key(self.path)
        loaded, key, error = session_store.load(self.path)
        self.assertEqual(error, None)
        self.assertEqual(loaded["model"], RATIFIED_MODEL)
        self.assertIsNone(key)
        self.assertNotIn(CANARY, self.path.read_text(encoding="utf-8"))

    def test_delete_removes_the_store(self):
        session_store.save(config(), key=CANARY, remember_key=True, path=self.path)
        session_store.delete(self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(session_store.load(self.path), (None, None, None))

    def test_corrupt_store_fails_safe(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(session_store.load(self.path), (None, None, "store_corrupt"))

    def test_unknown_schema_fails_safe(self):
        self.path.write_text(json.dumps({"schema": 999, "config": config()}), encoding="utf-8")
        self.assertEqual(session_store.load(self.path), (None, None, "store_corrupt"))

    def test_tampered_config_confirmation_fails_safe(self):
        payload = {
            "schema": session_store.SCHEMA_VERSION,
            "config": {**config(), "consent_accepted": False},
            "remember_key": False,
            "protected_key": None,
        }
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        self.assertEqual(session_store.load(self.path), (None, None, "store_corrupt"))

    def test_session_is_rebuilt_from_stored_config(self):
        session_store.save(config(), remember_key=False, path=self.path)
        loaded, _key, _error = session_store.load(self.path)
        session = session_store.session_from_config(loaded)
        self.assertEqual(session.model, RATIFIED_MODEL)
        self.assertTrue(session.free_tier_confirmed)
        self.assertTrue(session.consent_accepted)

    def test_unavailable_secure_store_keeps_key_out_of_disk(self):
        if session_store.secure_store_available():
            self.skipTest("DPAPI is available; memory-only fallback is exercised elsewhere")
        with self.assertRaises(session_store.SecureStoreUnavailable):
            session_store.save(config(), key=CANARY, remember_key=True, path=self.path)

    @unittest.skipUnless(session_store.secure_store_available(), "DPAPI unavailable on this platform")
    def test_dpapi_protects_and_recovers_a_real_key(self):
        """Real Windows DPAPI roundtrip: the protected blob must not expose the key."""
        token = "SYNTHETIC_DPAPI_PROOF_123"
        protected = session_store.protect_key(token)
        self.assertNotIn(token, protected)
        self.assertEqual(session_store.unprotect_key(protected), token)


if __name__ == "__main__":
    unittest.main()
