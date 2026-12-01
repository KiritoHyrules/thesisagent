"""Deterministic checks: no Google credentials or network required."""

import io
import logging
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from scripts import a01_gemini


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

        def noisy_provider(*args):
            print("not-a-real-key")
            print("not-a-real-key", file=sys.stderr)
            raise ValueError("not-a-real-key")

        with patch.dict(os.environ, {"LLM_API_KEY": "not-a-real-key"}, clear=True):
            with patch.object(a01_gemini, "probe", side_effect=noisy_provider):
                with redirect_stdout(output), redirect_stderr(errors):
                    self.assertEqual(a01_gemini.main(["--confirm-free-tier"]), 1)
        self.assertEqual(output.getvalue(), '{"error_type": "ValueError", "http_status": null}\n')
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
