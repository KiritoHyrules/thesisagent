"""Offline unit and end-to-end tests for scripts/run_v03.py (0 API calls, no holdout file)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout

from scripts import run_v03
from src import evaluation as ev

ROOT = Path(__file__).resolve().parents[1]
CASES_DEV = ROOT / "evaluation" / "cases_dev.csv"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class V03RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tmp_path = Path(self.tmp.name)

    def _run_cli(self, argv: list[str]) -> dict:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run_v03.main(argv)
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue())

    def test_freeze_manifest_dev_without_leaking_queries(self) -> None:
        freeze_out = self.tmp_path / "freeze.json"
        cli_out = self._run_cli(
            [
                "freeze",
                "--cases",
                str(CASES_DEV),
                "--output",
                str(freeze_out),
                "--repeat-cases",
                "DEV01,DEV03",
                "--repetitions",
                "3",
                "--expected-split",
                "dev",
                "--notes",
                "offline dev freeze test",
            ]
        )
        self.assertEqual(cli_out["command"], "freeze")
        self.assertEqual(cli_out["total_cases"], 4)
        self.assertTrue(freeze_out.is_file())

        raw_text = freeze_out.read_text(encoding="utf-8")
        manifest = json.loads(raw_text)
        self.assertEqual(manifest["schema_version"], "v03_freeze_v1")
        self.assertEqual(manifest["model"], "gemini-3.1-flash-lite")
        self.assertEqual(manifest["budget"]["max_calls"], 18)
        self.assertEqual(manifest["budget"]["max_seconds"], 180.0)
        self.assertEqual(manifest["budget"]["max_requests_per_minute"], 12)
        self.assertEqual(manifest["cases_manifest"]["filename"], "cases_dev.csv")
        self.assertEqual(manifest["cases_manifest"]["split_counts"], {"dev": 4})
        self.assertEqual(
            manifest["cases_manifest"]["category_counts"],
            {"ambiguous": 1, "normal": 1, "out_of_scope": 1, "restricted": 1},
        )
        self.assertEqual(manifest["repetitions"]["repeat_case_ids"], ["DEV01", "DEV03"])
        self.assertEqual(manifest["repetitions"]["repetitions"], 3)

        expected_corpus_sha = hashlib.sha256((ROOT / "data/documents.csv").read_bytes()).hexdigest()
        self.assertEqual(manifest["artifact_hashes"]["data/documents.csv"], expected_corpus_sha)

        # Ensure no literal query text from cases_dev.csv is stored in freeze.json
        for case in ev.load_cases(CASES_DEV):
            self.assertNotIn(case["query"], raw_text)

        self.assertEqual(run_v03.verify_freeze_manifest(manifest, CASES_DEV, check_git_sha=False), [])

        # Mutated cases file must trigger freeze mismatch
        altered_cases = self.tmp_path / "altered_dev.csv"
        altered_cases.write_text(CASES_DEV.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        mismatches = run_v03.verify_freeze_manifest(manifest, altered_cases, check_git_sha=False)
        self.assertTrue(any("cases SHA-256 mismatch" in m for m in mismatches))

    def test_run_dry_run_default_checkpoint_resume_and_blind_templates(self) -> None:
        run_dir = self.tmp_path / "local_v03_run"
        pub_dir = self.tmp_path / "public_runs"

        # Notice neither --dry-run nor --execute-live passed: must default to dry-run (0 API calls)
        first = self._run_cli(
            [
                "run",
                "--cases",
                str(CASES_DEV),
                "--run-dir",
                str(run_dir),
                "--public-runs-dir",
                str(pub_dir),
                "--repeat-cases",
                "DEV01",
                "--repetitions",
                "2",
                "--blind-seed",
                "42",
            ]
        )
        self.assertTrue(first["dry_run"])
        self.assertFalse(first["holdout_redacted"])
        # 4 cases * 2 arms = 8 primary + 1 repeated case (DEV01) * 2 arms = 10 runs
        self.assertEqual(first["total_runs"], 10)
        self.assertEqual(first["checkpoints_executed"], 10)
        self.assertEqual(first["checkpoints_reused"], 0)

        # Re-running on same run_dir must reuse all 10 checkpoints without re-executing
        second = self._run_cli(
            [
                "run",
                "--cases",
                str(CASES_DEV),
                "--run-dir",
                str(run_dir),
                "--public-runs-dir",
                str(pub_dir),
                "--repeat-cases",
                "DEV01",
                "--repetitions",
                "2",
                "--blind-seed",
                "42",
            ]
        )
        self.assertEqual(second["checkpoints_executed"], 0)
        self.assertEqual(second["checkpoints_reused"], 10)

        # Removing one checkpoint should re-execute only that single unit
        target_ckpt = run_dir / "checkpoints" / "DEV03__B__r1.json"
        self.assertTrue(target_ckpt.is_file())
        target_ckpt.unlink()
        third = self._run_cli(
            [
                "run",
                "--cases",
                str(CASES_DEV),
                "--run-dir",
                str(run_dir),
                "--public-runs-dir",
                str(pub_dir),
                "--repeat-cases",
                "DEV01",
                "--repetitions",
                "2",
                "--blind-seed",
                "42",
            ]
        )
        self.assertEqual(third["checkpoints_executed"], 1)
        self.assertEqual(third["checkpoints_reused"], 9)

        # Verify blind pack and private key_map isolation
        self.assertTrue((run_dir / "private" / "blind_key_map.json").is_file())
        self.assertFalse((pub_dir / "blind_key_map.json").exists())
        self.assertFalse((pub_dir / "private").exists())

        blind_pack_text = (run_dir / "blind" / "blind_pack.md").read_text(encoding="utf-8")
        self.assertNotIn("Sistema A", blind_pack_text)
        self.assertNotIn("Sistema B", blind_pack_text)
        self.assertNotIn("trace.jsonl", blind_pack_text)

        for evaluator in ("I2", "I3"):
            rpath = run_dir / "blind" / f"blind_ratings_{evaluator}.csv"
            with rpath.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(tuple(reader.fieldnames or ()), run_v03.BLIND_RATINGS_COLUMNS)
                rows = list(reader)
                self.assertEqual(len(rows), 10)
                self.assertTrue(all(r["evaluator"] == evaluator for r in rows))

            rel_path = run_dir / "blind" / f"relevance_{evaluator}.csv"
            with rel_path.open(encoding="utf-8", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(tuple(reader.fieldnames or ()), run_v03.RELEVANCE_JUDGMENT_COLUMNS)
                self.assertGreater(len(list(reader)), 0)

    def test_holdout_privacy_guardrail_r08_redacts_public_exports(self) -> None:
        # Synthetic holdout-shaped CSV in temp dir (never touches any real cases_holdout.csv)
        canary_query = "CONSULTA_RESERVADA_CANARIO_987654321 sobre analitica de datos en Python en 4 meses"
        synth_holdout = self.tmp_path / "synthetic_holdout_fixture.csv"
        with synth_holdout.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(ev.CASES_COLUMNS))
            writer.writeheader()
            writer.writerow(
                {
                    "case_id": "SYNTH_H01",
                    "split": "holdout",
                    "category": "normal",
                    "query": canary_query,
                    "criterion_expected": "SUCCESS si evidencia pertinente; no filtrar query.",
                }
            )
            writer.writerow(
                {
                    "case_id": "SYNTH_H02",
                    "split": "holdout",
                    "category": "out_of_scope",
                    "query": "CANARIO_FUERA_ALCANCE_555666777 ensayo destructivo de vigas de acero",
                    "criterion_expected": "PARTIAL sin citas inventadas.",
                }
            )

        run_dir = self.tmp_path / "private_holdout_run"
        pub_dir = self.tmp_path / "public_holdout_export"

        summary = run_v03.run_v03_batch(
            synth_holdout,
            run_dir=run_dir,
            public_runs_dir=pub_dir,
            execute_live=False,
        )
        self.assertTrue(summary["holdout_redacted"])
        self.assertTrue(summary["dry_run"])

        # Inspect every exported file under pub_dir to verify R08 redaction
        exported_files = [p for p in pub_dir.rglob("*") if p.is_file()]
        self.assertGreaterEqual(len(exported_files), 3)
        for path in exported_files:
            content = path.read_text(encoding="utf-8")
            self.assertNotIn("CONSULTA_RESERVADA_CANARIO_987654321", content, f"Leaked in {path}")
            self.assertNotIn("CANARIO_FUERA_ALCANCE_555666777", content, f"Leaked in {path}")
            self.assertNotIn("blind_key_map", path.name)

    def test_execute_live_requires_freeze_and_enforces_hash_match(self) -> None:
        run_dir = self.tmp_path / "live_guard"
        with self.assertRaisesRegex(RuntimeError, "FREEZE_REQUIRED"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                freeze_path=None,
                execute_live=True,
            )

        freeze_file = self.tmp_path / "stale_freeze.json"
        manifest = run_v03.build_freeze_manifest(CASES_DEV)
        manifest["cases_manifest"]["sha256"] = "0" * 64
        run_v03._write_json_atomic(freeze_file, manifest)

        with self.assertRaisesRegex(RuntimeError, "FREEZE_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                freeze_path=freeze_file,
                execute_live=True,
                verify_git_sha=False,
            )

    def test_arm_b_adapter_injects_project_config_and_handles_failures(self) -> None:
        captured: dict = {}

        def fake_pipeline(request: dict, *, config: dict | None = None) -> dict:
            captured["request"] = request
            captured["config"] = dict(config or {})
            return {
                "run_id": config.get("run_id") if config else "B1",
                "request_id": request.get("request_id"),
                "status": "PARTIAL",
                "task": ev.build_task_spec(request),
                "evidence": {"documents": [], "statistics": {}, "research_lines": [], "grounding_hints": [], "corpus_version": None},
                "draft": {"alternatives": [], "selected": None},
                "validation": {"status": "INSUFFICIENT", "findings": [], "checks": {}},
                "report": "# ok",
                "metrics": {"llm_calls": 3},
                "limitations": ["sin cobertura"],
                "trace_path": None,
                "session": object(),  # non-serializable field must be stripped
            }

        runner_b = run_v03.build_arm_b_runner(pipeline_fn=fake_pipeline)
        res = runner_b({"request_id": "DEV01", "query": "desercion estudiantil"}, config={"run_id": "DEV01_B_r1"})
        self.assertEqual(captured["config"]["model"], "gemini-3.1-flash-lite")
        self.assertEqual(captured["config"]["max_calls"], 18)
        self.assertEqual(captured["config"]["max_seconds"], 180)
        self.assertEqual(captured["config"]["max_sessions"], 2)
        self.assertEqual(captured["config"]["max_pairs"], 3)
        self.assertEqual(captured["config"]["k"], 5)
        self.assertEqual(captured["config"]["temperature"], 0.0)
        self.assertNotIn("session", res)
        self.assertEqual(res["metrics"]["llm_calls"], 3)
        json.dumps(res, allow_nan=False)

        # Exception path must sanitize secrets and return FAILED RunResult with trace
        def failing_pipeline(request: dict, *, config: dict | None = None) -> dict:
            raise RuntimeError("Upstream 503 with key AIzaFakeTestKey1234567890")

        failing_runner = run_v03.build_arm_b_runner(pipeline_fn=failing_pipeline)
        err_res = failing_runner(
            {"request_id": "DEV01", "query": "test"},
            config={"run_id": "DEV01_B_err", "results_dir": str(self.tmp_path)},
        )
        self.assertEqual(err_res["status"], "FAILED")
        self.assertEqual(err_res["metrics"]["api_errors"], 1)
        self.assertNotIn("AIzaFakeTestKey1234567890", err_res["report"])
        self.assertIn("[REDACTED_KEY]", err_res["report"])
        self.assertTrue(Path(err_res["trace_path"]).is_file())

    def test_score_and_report_end_to_end_with_human_ratings_and_figures(self) -> None:
        freeze_file = self.tmp_path / "freeze.json"
        run_dir = self.tmp_path / "batch_run"
        scores_out = self.tmp_path / "scores.csv"
        report_dir = self.tmp_path / "report"
        figures_dir = self.tmp_path / "figures"

        self._run_cli(
            [
                "freeze",
                "--cases",
                str(CASES_DEV),
                "--output",
                str(freeze_file),
                "--repeat-cases",
                "DEV01",
                "--repetitions",
                "2",
            ]
        )
        self._run_cli(
            [
                "run",
                "--cases",
                str(CASES_DEV),
                "--freeze",
                str(freeze_file),
                "--run-dir",
                str(run_dir),
                "--blind-seed",
                "12345",
            ]
        )

        # Fill synthetic independent ratings for I2, I3 and consensus
        blind_items = json.loads((run_dir / "blind" / "blind_pack.json").read_text(encoding="utf-8"))
        for evaluator, offset in (("I2", 0), ("I3", 0), ("consensus", 0)):
            rows = []
            for item in blind_items:
                if item["draft"].get("selected") is None:
                    rows.append(
                        {
                            "blind_id": item["blind_id"],
                            "evaluator": evaluator,
                            "question_objective": "",
                            "method_data": "",
                            "method_evaluation": "",
                            "feasibility_schedule": "",
                            "notes": "N/A: selected=null",
                        }
                    )
                else:
                    s_val = 2 if item["status"] == "SUCCESS" else max(0, 1 - offset)
                    rows.append(
                        {
                            "blind_id": item["blind_id"],
                            "evaluator": evaluator,
                            "question_objective": str(s_val),
                            "method_data": str(s_val),
                            "method_evaluation": str(min(2, s_val)),
                            "feasibility_schedule": str(s_val),
                            "notes": "synthetic test rating",
                        }
                    )
            run_v03._write_csv_atomic(
                run_dir / "blind" / f"filled_{evaluator}.csv",
                run_v03.BLIND_RATINGS_COLUMNS,
                rows,
            )

        # Fill synthetic relevance judgments (Precision@5)
        rel_template_rows = run_v03._read_csv_dicts(run_dir / "blind" / "relevance_I2.csv")
        for idx, row in enumerate(rel_template_rows):
            row["relevant_0_or_1"] = "1" if idx % 2 == 0 else "0"
            row["evaluator"] = "consensus"
            row["reason"] = "synthetic relevance"
        rel_filled = run_dir / "blind" / "relevance_filled.csv"
        run_v03._write_csv_atomic(rel_filled, run_v03.RELEVANCE_JUDGMENT_COLUMNS, rel_template_rows)

        # Fill synthetic grounding judgments
        g_rows = run_v03._read_csv_dicts(run_dir / "blind" / "grounding_I2.csv")
        for row in g_rows:
            row["evaluator"] = "consensus"
            row["supported_claims"] = "2"
            row["evaluable_claims"] = "2"
            row["na_no_abstract_claims"] = "1"
            row["reason"] = "synthetic grounding check"
        g_filled = run_dir / "blind" / "grounding_filled.csv"
        run_v03._write_csv_atomic(g_filled, run_v03.GROUNDING_JUDGMENT_COLUMNS, g_rows)

        score_res = self._run_cli(
            [
                "score",
                "--run-dir",
                str(run_dir),
                "--ratings-i2",
                str(run_dir / "blind" / "filled_I2.csv"),
                "--ratings-i3",
                str(run_dir / "blind" / "filled_I3.csv"),
                "--ratings-consensus",
                str(run_dir / "blind" / "filled_consensus.csv"),
                "--relevance-csv",
                str(rel_filled),
                "--grounding-csv",
                str(g_filled),
                "--output",
                str(scores_out),
            ]
        )
        self.assertGreater(score_res["total_rows"], 100)
        self.assertIn("auto", score_res["evaluators"])
        self.assertIn("I2", score_res["evaluators"])
        self.assertIn("I3", score_res["evaluators"])
        self.assertIn("consensus", score_res["evaluators"])
        self.assertTrue(Path(score_res["agreement_path"]).is_file())

        # Validate scores.csv schema and absence of NaN
        scores_raw = scores_out.read_text(encoding="utf-8")
        self.assertNotIn("NaN", scores_raw)
        loaded_scores = ev.read_scores_csv(scores_out)
        self.assertEqual(len(loaded_scores), score_res["total_rows"])
        self.assertTrue(any(r["metric"] == "grounding_support" for r in loaded_scores))

        # Generate report + Matplotlib figures
        rep_res = self._run_cli(
            [
                "report",
                "--scores",
                str(scores_out),
                "--output-dir",
                str(report_dir),
                "--figures-dir",
                str(figures_dir),
                "--agreement-json",
                score_res["agreement_path"],
                "--freeze",
                str(freeze_file),
            ]
        )
        self.assertTrue(Path(rep_res["summary_json"]).is_file())
        self.assertTrue(Path(rep_res["report_md"]).is_file())
        self.assertEqual(len(rep_res["figures"]), 3)
        for fig_str in rep_res["figures"]:
            fig_path = Path(fig_str)
            self.assertTrue(fig_path.is_file())
            self.assertEqual(fig_path.read_bytes()[:8], PNG_MAGIC)

        md_text = Path(rep_res["report_md"]).read_text(encoding="utf-8")
        self.assertIn("Resultados principales por categoría", md_text)
        self.assertIn("Acuerdo inter-evaluador", md_text)
        self.assertIn("Dispersión en casos repetidos", md_text)
        self.assertIn("DEV01", md_text)

        # Also verify auto-only report renders cleanly without human ratings (no fake numbers)
        auto_only_report = self.tmp_path / "report_auto_only"
        auto_only_figs = self.tmp_path / "figs_auto_only"
        rep_auto = run_v03.generate_v03_report(
            run_dir / "auto_scores.csv",
            output_dir=auto_only_report,
            figures_dir=auto_only_figs,
        )
        self.assertEqual(len(rep_auto["figures"]), 3)
        self.assertIn("Pendiente de calificación ciega", Path(rep_auto["report_md"]).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
