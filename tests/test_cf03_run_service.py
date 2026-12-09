"""CF-03.1: shared execution boundary, unique run directories and storage reporting."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import run_service
from src.request_adapter import RequestValidationError, build_request
from src.run_service import PersistenceError, execute_request


class _StubEngine:
    corpus_version = "stub"

    def retrieve(self, query, k=5):
        return [
            {
                "document_id": "D0001",
                "title": "Stub document",
                "year": 2024,
                "abstract": None,
                "url": "https://example.invalid/D0001",
                "score": 0.5,
            }
        ]

    def get_document(self, document_id):
        return None

    def topic_stats(self, query):
        return {"matched_count": 1, "denominator": 1}

    def corpus_stats(self):
        return {"document_count": 1, "corpus_version": self.corpus_version}


def _semantic(result):
    """Fields that must not change between two equivalent runs."""
    return {
        "status": result["status"],
        "close_reason": result["metrics"]["close_reason"],
        "llm_calls": result["metrics"]["llm_calls"],
        "documents": [doc["document_id"] for doc in (result["evidence"] or {}).get("documents") or []],
        "limitations": result["limitations"],
    }


class RunServiceTests(unittest.TestCase):
    def execute(self, request, results_root, **kwargs):
        return execute_request(
            request,
            client=None,
            config={"data_engine": _StubEngine()},
            results_root=results_root,
            **kwargs,
        )

    def test_two_equivalent_runs_get_independent_ids_and_files(self):
        with tempfile.TemporaryDirectory() as td:
            first = self.execute(build_request("analítica de datos"), td)
            second = self.execute(build_request("analítica de datos"), td)

            self.assertNotEqual(first["request_id"], second["request_id"])
            self.assertNotEqual(first["storage"]["run_dir"], second["storage"]["run_dir"])
            self.assertEqual(_semantic(first), _semantic(second))
            for result in (first, second):
                self.assertTrue(result["storage"]["ok"], result["storage"])
                run_dir = Path(result["storage"]["run_dir"])
                for name in ("run.json", "report.md"):
                    self.assertTrue((run_dir / name).is_file(), name)
                trace = Path(result["storage"]["artifacts"]["trace"])
                self.assertTrue(trace.is_file())
                self.assertEqual(trace.parent, run_dir)
                payload = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                self.assertEqual(payload["request_id"], result["request_id"])
                self.assertIn("Estado:", (run_dir / "report.md").read_text(encoding="utf-8"))

    def test_malicious_request_id_cannot_escape_the_results_root(self):
        with tempfile.TemporaryDirectory() as td:
            for bad in ("../../escape", "..\\escape", "a/b", "C:evil", ""):
                with self.subTest(bad=bad), self.assertRaises(RequestValidationError):
                    self.execute({"request_id": bad, "query": "x"}, td)
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_existing_run_directory_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            request = build_request("analítica", request_id="SAME_RUN")
            first = self.execute(request, td)
            run_json = Path(first["storage"]["run_dir"]) / "run.json"
            before = run_json.read_bytes()
            with self.assertRaises(PersistenceError):
                self.execute(request, td)
            self.assertEqual(run_json.read_bytes(), before)

    def test_unavailable_directory_is_reported_but_engine_result_is_kept(self):
        with tempfile.TemporaryDirectory() as td:
            blocker = Path(td) / "not_a_dir"
            blocker.write_text("x", encoding="utf-8")
            result = self.execute(build_request("analítica"), blocker)
            self.assertEqual(result["status"], "PARTIAL")
            self.assertFalse(result["storage"]["ok"])
            self.assertIsNone(result["storage"]["run_dir"])
            self.assertTrue(any(e.startswith("directory_unavailable") for e in result["storage"]["errors"]))

    def test_report_write_failure_is_reported_separately_from_engine_status(self):
        real_write = run_service._atomic_write_text

        def flaky(path, text):
            if path.name == "report.md":
                raise OSError("disk full")
            return real_write(path, text)

        with tempfile.TemporaryDirectory() as td, patch.object(run_service, "_atomic_write_text", side_effect=flaky):
            result = self.execute(build_request("analítica"), td)
            self.assertEqual(result["status"], "PARTIAL")
            self.assertFalse(result["storage"]["ok"])
            self.assertIn("report_md:OSError", result["storage"]["errors"])
            run_dir = Path(result["storage"]["run_dir"])
            self.assertTrue((run_dir / "run.json").is_file())

    @unittest.skipIf(
        __import__("os").environ.get("THESISAGENT_MONOLITH_SUITE") == "1",
        "The monolith resolves its package root to the distribution directory",
    )
    def test_paths_resolve_from_the_package_not_the_working_directory(self):
        repo_root = Path(__file__).resolve().parents[1]
        self.assertEqual(run_service.PROJECT_ROOT, repo_root)
        self.assertEqual(run_service.DEFAULT_RESULTS_ROOT, repo_root / "results" / "runs")
        self.assertTrue(run_service.PROJECT_ROOT.is_absolute())

    def test_json_writer_serializes_dataclasses_and_enums_as_utf8(self):
        class Kind(str, __import__("enum").Enum):
            DONE = "done"

        @dataclasses.dataclass
        class Session:
            reason: Kind
            pairs: int

        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "artifact.json"
            run_service._atomic_write_json(target, {"sesión": Session(Kind.DONE, 2)})
            payload = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(payload, {"sesión": {"reason": "done", "pairs": 2}})


if __name__ == "__main__":
    unittest.main()
