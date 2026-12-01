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

    def test_dry_run_checkpoints_cannot_be_reused_in_live_mode(self) -> None:
        freeze_file = self.tmp_path / "freeze.json"
        run_dir = self.tmp_path / "mode_guard_run"
        manifest = run_v03.build_freeze_manifest(CASES_DEV)
        run_v03._write_json_atomic(freeze_file, manifest)

        dry_summary = run_v03.run_v03_batch(
            CASES_DEV,
            run_dir=run_dir,
            freeze_path=freeze_file,
            execute_live=False,
        )
        self.assertEqual(dry_summary["mode"], "dry_run")
        batch_meta = json.loads((run_dir / "batch_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(batch_meta["mode"], "dry_run")
        ckpt_sample = json.loads((run_dir / "checkpoints" / "DEV01__A__r1.json").read_text(encoding="utf-8"))
        self.assertEqual(ckpt_sample["mode"], "dry_run")

        # 1. Attempting live run against a dry_run batch_summary must fail immediately
        with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_MODE_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                freeze_path=freeze_file,
                execute_live=True,
                verify_git_sha=False,
            )

        # 2. Even if batch_summary.json is removed, individual dry_run checkpoints must be rejected in live mode
        (run_dir / "batch_summary.json").unlink()
        with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_MODE_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                freeze_path=freeze_file,
                execute_live=True,
                verify_git_sha=False,
                baseline_runner=lambda req, config=None: self.fail("should fail on checkpoint mode mismatch before running"),
                multiagent_runner=lambda req, config=None: self.fail("should fail on checkpoint mode mismatch before running"),
            )

        # 3. Untagged legacy checkpoint (no mode / no dry_run field) must also be refused in live mode
        ckpt_path = run_dir / "checkpoints" / "DEV01__A__r1.json"
        legacy = json.loads(ckpt_path.read_text(encoding="utf-8"))
        legacy.pop("mode", None)
        legacy.pop("dry_run", None)
        legacy["metrics"]["close_reason"] = "completed"
        run_v03._write_json_atomic(ckpt_path, legacy)
        with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_MODE_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                freeze_path=freeze_file,
                execute_live=True,
                verify_git_sha=False,
            )

    def test_freeze_immutability_rejects_config_and_repetition_changes(self) -> None:
        freeze_file = self.tmp_path / "frozen_dev.json"
        manifest = run_v03.build_freeze_manifest(
            CASES_DEV,
            repeat_case_ids=["DEV01"],
            repetitions=2,
        )
        run_v03._write_json_atomic(freeze_file, manifest)

        # Config parameter drift (temperature, max_calls, model) must fail explicitly
        for bad_override in (
            {"temperature": 0.5},
            {"max_calls": 10},
            {"model": "gemini-2.0-flash"},
        ):
            with self.subTest(bad_override=bad_override):
                with self.assertRaisesRegex(RuntimeError, "FREEZE_MISMATCH"):
                    run_v03.run_v03_batch(
                        CASES_DEV,
                        run_dir=self.tmp_path / "cfg_drift",
                        freeze_path=freeze_file,
                        config_override=bad_override,
                        execute_live=False,
                    )

        # Changing repetitions count after freeze must fail explicitly
        with self.assertRaisesRegex(RuntimeError, "FREEZE_MISMATCH.*repetitions mismatch"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=self.tmp_path / "rep_count_drift",
                freeze_path=freeze_file,
                repetitions=3,
                execute_live=False,
            )

        # Changing repeat_case_ids after freeze must fail explicitly
        with self.assertRaisesRegex(RuntimeError, "FREEZE_MISMATCH.*repeat_case_ids mismatch"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=self.tmp_path / "rep_ids_drift",
                freeze_path=freeze_file,
                repeat_case_ids=["DEV02"],
                execute_live=False,
            )

    def test_resume_preserves_existing_i2_i3_ratings_and_blind_ids(self) -> None:
        run_dir = self.tmp_path / "resume_preserve"
        run_v03.run_v03_batch(CASES_DEV, run_dir=run_dir, blind_seed=777, execute_live=False)

        key_map_before = json.loads((run_dir / "private" / "blind_key_map.json").read_text(encoding="utf-8"))

        # Simulate I2 and I3 partially filling blind_ratings, relevance and grounding CSVs
        for evaluator, score_val, note in (("I2", "2", "I2 note preserved"), ("I3", "1", "I3 note preserved")):
            rpath = run_dir / "blind" / f"blind_ratings_{evaluator}.csv"
            rows = run_v03._read_csv_dicts(rpath)
            rows[0]["question_objective"] = score_val
            rows[0]["method_data"] = score_val
            rows[0]["notes"] = note
            run_v03._write_csv_atomic(rpath, run_v03.BLIND_RATINGS_COLUMNS, rows)

        rel_i2_path = run_dir / "blind" / "relevance_I2.csv"
        rel_rows = run_v03._read_csv_dicts(rel_i2_path)
        rel_rows[0]["relevant_0_or_1"] = "1"
        rel_rows[0]["reason"] = "direct match preserved"
        run_v03._write_csv_atomic(rel_i2_path, run_v03.RELEVANCE_JUDGMENT_COLUMNS, rel_rows)

        g_i3_path = run_dir / "blind" / "grounding_I3.csv"
        g_rows = run_v03._read_csv_dicts(g_i3_path)
        g_rows[0]["supported_claims"] = "3"
        g_rows[0]["evaluable_claims"] = "3"
        g_rows[0]["reason"] = "grounding preserved"
        run_v03._write_csv_atomic(g_i3_path, run_v03.GROUNDING_JUDGMENT_COLUMNS, g_rows)

        # Delete one checkpoint and resume
        (run_dir / "checkpoints" / "DEV03__B__r1.json").unlink()
        resumed = run_v03.run_v03_batch(CASES_DEV, run_dir=run_dir, blind_seed=777, execute_live=False)
        self.assertEqual(resumed["checkpoints_executed"], 1)
        self.assertEqual(resumed["checkpoints_reused"], 7)

        key_map_after = json.loads((run_dir / "private" / "blind_key_map.json").read_text(encoding="utf-8"))
        self.assertEqual(key_map_before, key_map_after)

        # Confirm every reviewer-entered value survived resume intact
        r_i2_after = run_v03._read_csv_dicts(run_dir / "blind" / "blind_ratings_I2.csv")
        self.assertEqual(r_i2_after[0]["question_objective"], "2")
        self.assertEqual(r_i2_after[0]["notes"], "I2 note preserved")
        r_i3_after = run_v03._read_csv_dicts(run_dir / "blind" / "blind_ratings_I3.csv")
        self.assertEqual(r_i3_after[0]["question_objective"], "1")
        self.assertEqual(r_i3_after[0]["notes"], "I3 note preserved")
        rel_i2_after = run_v03._read_csv_dicts(rel_i2_path)
        self.assertEqual(rel_i2_after[0]["relevant_0_or_1"], "1")
        self.assertEqual(rel_i2_after[0]["reason"], "direct match preserved")
        g_i3_after = run_v03._read_csv_dicts(g_i3_path)
        self.assertEqual(g_i3_after[0]["supported_claims"], "3")
        self.assertEqual(g_i3_after[0]["reason"], "grounding preserved")

    def test_report_and_figures_mark_dry_run_and_omit_banner_for_live(self) -> None:
        run_dir = self.tmp_path / "dry_banner_run"
        run_v03.run_v03_batch(CASES_DEV, run_dir=run_dir, execute_live=False)

        # 1. Dry-run report must visibly stamp SIMULATION_BANNER on report.md, summary.json and all 3 figures
        rep_dry = run_v03.generate_v03_report(
            run_dir / "auto_scores.csv",
            output_dir=self.tmp_path / "rep_dry",
            figures_dir=self.tmp_path / "figs_dry",
            run_dir=run_dir,
        )
        self.assertTrue(rep_dry["dry_run"])
        self.assertEqual(rep_dry["mode"], "dry_run")
        md_dry = Path(rep_dry["report_md"]).read_text(encoding="utf-8")
        self.assertIn(run_v03.SIMULATION_BANNER, md_dry)
        summary_dry = json.loads(Path(rep_dry["summary_json"]).read_text(encoding="utf-8"))
        self.assertEqual(summary_dry["simulation_warning"], run_v03.SIMULATION_BANNER)
        self.assertEqual(len(summary_dry["figure_metadata"]), 3)
        for fmeta in summary_dry["figure_metadata"]:
            self.assertIn(run_v03.SIMULATION_BANNER, fmeta["title"])
            self.assertEqual(Path(fmeta["path"]).read_bytes()[:8], PNG_MAGIC)

        # 2. Live scores (no dry_run markers) must NOT stamp the simulation banner
        live_scores_path = self.tmp_path / "live_scores.csv"
        live_rows = [
            ev.format_score_row(
                case_id="DEV01", system=sys_label, repeat_id=1, category="normal",
                evaluator="auto", metric="task_success", value=1, reason="criteria satisfied",
            )
            for sys_label in ("A", "B")
        ] + [
            ev.format_score_row(
                case_id="DEV01", system=sys_label, repeat_id=1, category="normal",
                evaluator="auto", metric="elapsed_s", value=2.5, reason="measured wall-clock seconds",
            )
            for sys_label in ("A", "B")
        ] + [
            ev.format_score_row(
                case_id="DEV01", system=sys_label, repeat_id=1, category="normal",
                evaluator="auto", metric="llm_calls", value=2 if sys_label == "A" else 6,
                reason="total LLM calls (close_reason=completed)",
            )
            for sys_label in ("A", "B")
        ]
        ev.write_scores_csv(live_scores_path, live_rows)

        rep_live = run_v03.generate_v03_report(
            live_scores_path,
            output_dir=self.tmp_path / "rep_live",
            figures_dir=self.tmp_path / "figs_live",
        )
        self.assertFalse(rep_live["dry_run"])
        self.assertEqual(rep_live["mode"], "live")
        self.assertNotIn(run_v03.SIMULATION_BANNER, Path(rep_live["report_md"]).read_text(encoding="utf-8"))
        for fmeta in rep_live["figure_metadata"]:
            self.assertNotIn(run_v03.SIMULATION_BANNER, fmeta["title"])
            self.assertEqual(Path(fmeta["path"]).read_bytes()[:8], PNG_MAGIC)

    def test_resume_rejects_checkpoint_reuse_when_cases_config_or_freeze_change(self) -> None:
        run_dir = self.tmp_path / "identity_guard_run"
        first = run_v03.run_v03_batch(CASES_DEV, run_dir=run_dir, execute_live=False)
        self.assertEqual(first["checkpoints_executed"], 8)
        self.assertEqual(first["checkpoints_reused"], 0)

        batch_meta = json.loads((run_dir / "batch_summary.json").read_text(encoding="utf-8"))
        self.assertIn("execution_identity", batch_meta)
        ckpt_meta = json.loads((run_dir / "checkpoints" / "DEV01__A__r1.json").read_text(encoding="utf-8"))
        self.assertIn("checkpoint_identity", ckpt_meta)
        for key in ("mode", "cases_sha256", "cases_file_sha256", "config_sha256", "freeze_sha256"):
            self.assertIn(key, ckpt_meta["checkpoint_identity"])
        self.assertIn("case_sha256", ckpt_meta["checkpoint_identity"])

        # Prepare mutated DEV01 query preserving exact case_ids (Farid's exact scenario)
        dev_rows = ev.load_cases(CASES_DEV)
        mutated_all_cases = self.tmp_path / "cases_dev_mutated_query.csv"
        with mutated_all_cases.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(ev.CASES_COLUMNS))
            writer.writeheader()
            for row in dev_rows:
                updated = dict(row)
                if updated["case_id"] == "DEV01":
                    updated["query"] = updated["query"] + " — variante de consulta modificada"
                writer.writerow(updated)

        mutated_single_dev01 = self.tmp_path / "cases_dev01_only_mutated.csv"
        with mutated_single_dev01.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(ev.CASES_COLUMNS))
            writer.writeheader()
            d01 = dict(next(r for r in dev_rows if r["case_id"] == "DEV01"))
            d01["query"] = d01["query"] + " — otra consulta distinta"
            writer.writerow(d01)

        freeze_file = self.tmp_path / "freeze_v1.json"
        run_v03._write_json_atomic(freeze_file, run_v03.build_freeze_manifest(CASES_DEV))

        def never_run(req, *, config=None):
            self.fail("Stale run_dir mismatch must be rejected before invoking any arm runner")

        # 1. With batch_summary.json present: changing query/cases, effective config, or freeze must fail
        for label, kwargs in (
            ("mutated_dev01_query", {"cases_path": mutated_all_cases}),
            ("single_dev01_subset", {"cases_path": mutated_single_dev01}),
            ("temperature_override", {"cases_path": CASES_DEV, "config_override": {"temperature": 0.4}}),
            ("max_pairs_override", {"cases_path": CASES_DEV, "config_override": {"max_pairs": 1}}),
            ("repetitions_changed", {"cases_path": CASES_DEV, "repeat_case_ids": ["DEV01"], "repetitions": 2}),
            ("arms_changed", {"cases_path": CASES_DEV, "arms": "A"}),
            ("freeze_added", {"cases_path": CASES_DEV, "freeze_path": freeze_file}),
        ):
            with self.subTest(phase="with_batch_summary", case=label):
                with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
                    run_v03.run_v03_batch(
                        kwargs["cases_path"],
                        run_dir=run_dir,
                        freeze_path=kwargs.get("freeze_path"),
                        config_override=kwargs.get("config_override"),
                        repeat_case_ids=kwargs.get("repeat_case_ids"),
                        repetitions=kwargs.get("repetitions"),
                        arms=kwargs.get("arms", "AB"),
                        execute_live=False,
                        baseline_runner=never_run,
                        multiagent_runner=never_run,
                    )

        # 2. Even if batch_summary.json is absent (interrupted mid-run), per-checkpoint identity rejects reuse
        (run_dir / "batch_summary.json").unlink()
        for label, kwargs in (
            ("mutated_dev01_query", {"cases_path": mutated_all_cases}),
            ("single_dev01_subset", {"cases_path": mutated_single_dev01}),
            ("temperature_override", {"cases_path": CASES_DEV, "config_override": {"temperature": 0.4}}),
            ("freeze_added", {"cases_path": CASES_DEV, "freeze_path": freeze_file}),
        ):
            with self.subTest(phase="checkpoints_only", case=label):
                with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
                    run_v03.run_v03_batch(
                        kwargs["cases_path"],
                        run_dir=run_dir,
                        freeze_path=kwargs.get("freeze_path"),
                        config_override=kwargs.get("config_override"),
                        execute_live=False,
                        baseline_runner=never_run,
                        multiagent_runner=never_run,
                    )

        # 3. Different freeze.json against a freeze-bound run_dir must also be rejected
        frozen_run_dir = self.tmp_path / "frozen_identity_run"
        run_v03.run_v03_batch(CASES_DEV, run_dir=frozen_run_dir, freeze_path=freeze_file, execute_live=False)
        freeze_file_v2 = self.tmp_path / "freeze_v2.json"
        manifest_v2 = run_v03.build_freeze_manifest(CASES_DEV, notes="different freeze instance")
        run_v03._write_json_atomic(freeze_file_v2, manifest_v2)
        with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=frozen_run_dir,
                freeze_path=freeze_file_v2,
                execute_live=False,
                baseline_runner=never_run,
                multiagent_runner=never_run,
            )

        # 4. Legacy checkpoint without checkpoint_identity must not be silently reused
        legacy_ckpt = run_dir / "checkpoints" / "DEV01__A__r1.json"
        legacy_payload = json.loads(legacy_ckpt.read_text(encoding="utf-8"))
        legacy_payload.pop("checkpoint_identity", None)
        run_v03._write_json_atomic(legacy_ckpt, legacy_payload)
        with self.assertRaisesRegex(RuntimeError, "CHECKPOINT_IDENTITY_MISMATCH"):
            run_v03.run_v03_batch(
                CASES_DEV,
                run_dir=run_dir,
                execute_live=False,
                baseline_runner=never_run,
                multiagent_runner=never_run,
            )


if __name__ == "__main__":
    unittest.main()
