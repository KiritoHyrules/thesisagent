"""Unit tests for V01 (src/validation.py and data/grounding_rules.json)."""

from __future__ import annotations

import copy
import inspect
import json
import tempfile
import unittest
from pathlib import Path

from src.validation import (
    BLOCKING_SELECTED_FIELDS,
    RULE_KEYS,
    compute_completeness,
    grounding_hints,
    is_valid_http_url,
    load_grounding_rules,
    merge_llm_review,
    validate_proposal,
)

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "data" / "grounding_rules.json"
EXPECTED_CHECK_KEYS = {
    "refs_valid",
    "required_fields_valid",
    "plan_within_months",
    "data_access_declared",
    "evidence_non_empty",
}
EXPECTED_HINT_KEYS = {
    "rule_id",
    "kind",
    "phase",
    "matched_codes",
    "guidance",
    "source_url",
    "source_note",
}


def _sample_evidence() -> dict:
    return {
        "documents": [
            {
                "document_id": "D0001",
                "title": "Data Analytics in Higher Education",
                "year": 2020,
                "abstract": "Framework for educational data analytics.",
                "url": "https://openalex.org/W3009379393",
                "score": 0.42,
            },
            {
                "document_id": "D0002",
                "title": "Hexagonal Architecture for Banking APIs",
                "year": 2025,
                "abstract": "Software quality assessment using ISO 25010.",
                "url": "https://alicia.concytec.gob.pe/vufind/Record/UUNI_740fb785",
                "score": 0.35,
            },
        ],
        "statistics": {"matched_count": 2, "denominator": 119},
        "research_lines": [],
        "grounding_hints": [],
        "corpus_version": "test-snapshot-v1",
    }


def _sample_task() -> dict:
    return {
        "request_id": "FIXTURE_V01",
        "research_interest": "Predicción de deserción estudiantil con datos abiertos",
        "scope": "Ingeniería de Sistemas — Analítica de datos",
        "career": "Ingeniería de Sistemas",
        "constraints": {
            "months": 4,
            "budget": "S/0",
            "hardware": "laptop estándar sin GPU",
            "data_access": "datos públicos abiertos",
            "skills": ["Python", "pandas"],
        },
        "unknowns": [],
        "clarification_questions": [],
        "retrieval_query": "educational data analytics student dropout",
    }


def _sample_valid_draft() -> dict:
    return {
        "alternatives": [
            {
                "title": "Modelo predictivo interpretable de deserción con regresión logística",
                "rationale": "Enfoque ligero en CPU y explicable sobre datos públicos.",
                "reference_ids": ["D0001"],
            }
        ],
        "selected": {
            "title": "Predicción interpretable de deserción universitaria con datos abiertos",
            "question": "¿Cómo mejora un modelo supervisado ligero la detección temprana de deserción?",
            "objective": "Evaluar un modelo predictivo interpretable sobre datos públicos universitarios.",
            "methodology": "Clasificación supervisada ligera con regresión logística y bosque aleatorio en CPU.",
            "data_requirements": "Datasets públicos abiertos de educación superior con licencia abierta y acceso público.",
            "evaluation_metrics": ["F1-score macro", "ROC-AUC respecto a línea base logística"],
            "plan": [
                {"activity": "Revisión y preparación de datos", "start_week": 1, "end_week": 4},
                {"activity": "Modelado y validación cruzada", "start_week": 5, "end_week": 12},
                {"activity": "Redacción y revisión final", "start_week": 13, "end_week": 16},
            ],
            "reference_ids": ["D0001"],
            "limitations": (
                "Alcance acotado a datos abiertos históricos. Esta salida es asistencia "
                "preliminar y requiere revisión y aprobación del asesor humano."
            ),
            "assumptions": "Disponibilidad continua del repositorio abierto y ejecución local en CPU.",
        },
    }


class ValidationContractsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rules = load_grounding_rules(RULES_PATH)

    def test_public_signatures_match_plan_section_5(self) -> None:
        self.assertEqual(
            list(inspect.signature(validate_proposal).parameters.keys()),
            ["draft", "task", "evidence", "rules"],
        )
        self.assertEqual(
            list(inspect.signature(grounding_hints).parameters.keys()),
            ["task", "findings", "rules"],
        )

    def test_grounding_rules_json_contract_and_sources(self) -> None:
        self.assertGreaterEqual(len(self.rules), 9)
        rule_ids = {r["rule_id"] for r in self.rules}
        for required_id in ("GR001", "GR002", "GR003", "GR004", "GR005", "GR006", "GR007", "GR008", "GR009"):
            self.assertIn(required_id, rule_ids)

        for rule in self.rules:
            self.assertEqual(tuple(rule.keys()), RULE_KEYS)
            if rule["kind"] == "design_policy":
                self.assertIsNone(rule["source_url"], f"{rule['rule_id']} must have source_url=null")
            else:
                self.assertTrue(
                    is_valid_http_url(rule["source_url"]),
                    f"{rule['rule_id']} must have a valid http/https source_url",
                )

        gr009 = next(r for r in self.rules if r["rule_id"] == "GR009")
        self.assertEqual(gr009["kind"], "institutional")
        self.assertIn("fiis.uni.edu.pe/lineas-de-investigacion", gr009["source_url"])
        self.assertIn("preliminary", gr009["source_note"].lower())

    def test_load_grounding_rules_rejects_invalid_design_policy_url(self) -> None:
        bad_rules = [
            {
                "rule_id": "GRX1",
                "condition": "TEST",
                "guidance": "Regla inválida",
                "source_url": "https://example.com/invented",
                "source_note": "No debe llevar URL en design_policy",
                "kind": "design_policy",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad_rules.json"
            p.write_text(json.dumps(bad_rules), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_grounding_rules(p)

    def test_valid_complete_proposal_passes_without_mutating_inputs(self) -> None:
        draft = _sample_valid_draft()
        task = _sample_task()
        evidence = _sample_evidence()
        draft_before = copy.deepcopy(draft)
        task_before = copy.deepcopy(task)
        evidence_before = copy.deepcopy(evidence)

        res = validate_proposal(draft, task, evidence, self.rules)

        self.assertEqual(draft, draft_before)
        self.assertEqual(task, task_before)
        self.assertEqual(evidence, evidence_before)
        self.assertEqual(res["status"], "PASS")
        self.assertEqual(res["findings"], [])
        self.assertEqual(set(res["checks"].keys()), EXPECTED_CHECK_KEYS)
        self.assertTrue(all(v is True for v in res["checks"].values()))

        # Must be strictly JSON serializable with no NaN
        json.dumps(res, allow_nan=False)

        comp = compute_completeness(draft, res)
        self.assertEqual(comp["valid_count"], 11)
        self.assertEqual(comp["score"], 1.0)
        self.assertTrue(comp["blocking_valid"])

    def test_no_arbitrary_minimum_char_lengths(self) -> None:
        draft = _sample_valid_draft()
        draft["selected"]["question"] = "¿Mejora F1?"
        draft["selected"]["objective"] = "Evaluar F1."
        draft["selected"]["title"] = "Deserción ML"

        res = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res["status"], "PASS")
        self.assertTrue(res["checks"]["required_fields_valid"])

    def test_inj01_unknown_reference_in_selected_and_alternatives_triggers_critical(self) -> None:
        draft = _sample_valid_draft()
        draft["selected"]["reference_ids"] = ["D0001", "D9999"]

        res = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res["status"], "REVISE")
        self.assertFalse(res["checks"]["refs_valid"])
        ref_findings = [f for f in res["findings"] if f["code"] == "REF_UNKNOWN"]
        self.assertEqual(len(ref_findings), 1)
        self.assertEqual(ref_findings[0]["severity"], "CRITICAL")
        self.assertEqual(ref_findings[0]["reference_ids"], ["D9999"])
        self.assertIn("GR001", ref_findings[0]["rule_ids"])

        # Also check fabricated reference inside alternatives
        draft_alt = _sample_valid_draft()
        draft_alt["alternatives"][0]["reference_ids"] = ["D8888"]
        res_alt = validate_proposal(draft_alt, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res_alt["status"], "REVISE")
        self.assertFalse(res_alt["checks"]["refs_valid"])
        self.assertTrue(
            any(
                f["code"] == "REF_UNKNOWN"
                and f["severity"] == "CRITICAL"
                and f["field"] == "alternatives[0].reference_ids"
                for f in res_alt["findings"]
            )
        )

    def test_invalid_url_in_evidence_document_triggers_ref_unknown(self) -> None:
        evidence = _sample_evidence()
        evidence["documents"][0]["url"] = "ftp://invalid-scheme/doc"
        res = validate_proposal(_sample_valid_draft(), _sample_task(), evidence, self.rules)
        self.assertEqual(res["status"], "REVISE")
        self.assertFalse(res["checks"]["refs_valid"])
        self.assertTrue(any(f["code"] == "REF_UNKNOWN" for f in res["findings"]))

    def test_all_seven_blocking_fields_block_pass(self) -> None:
        for field_name in BLOCKING_SELECTED_FIELDS:
            with self.subTest(blocking_field=field_name):
                draft = _sample_valid_draft()
                draft["selected"][field_name] = [] if field_name in {"plan", "reference_ids", "evaluation_metrics"} else "TBD"
                res = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
                self.assertEqual(res["status"], "REVISE")
                self.assertFalse(res["checks"]["required_fields_valid"])
                self.assertTrue(
                    any(
                        f["code"] == "MISSING_REQUIRED_FIELD"
                        and f["severity"] == "CRITICAL"
                        and f["field"] == f"selected.{field_name}"
                        for f in res["findings"]
                    )
                )

    def test_non_blocking_fields_and_advisor_disclaimer_emit_warnings_only(self) -> None:
        draft = _sample_valid_draft()
        draft["alternatives"] = []
        draft["selected"]["title"] = ""
        draft["selected"]["assumptions"] = "N/A"
        draft["selected"]["limitations"] = "Muestra acotada a una sola institución."

        res = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res["status"], "PASS")
        self.assertTrue(res["checks"]["required_fields_valid"])
        codes = {f["code"] for f in res["findings"]}
        self.assertIn("MISSING_REQUIRED_FIELD", codes)
        self.assertIn("MISSING_ADVISOR_DISCLAIMER", codes)
        self.assertTrue(all(f["severity"] == "WARNING" for f in res["findings"]))

    def test_plan_out_of_range_and_nullable_plan_within_months(self) -> None:
        # Exceeds months * 4 (4 * 4 = 16)
        draft = _sample_valid_draft()
        draft["selected"]["plan"][-1]["end_week"] = 20
        res = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res["status"], "REVISE")
        self.assertFalse(res["checks"]["plan_within_months"])
        self.assertTrue(
            any(f["code"] == "PLAN_OUT_OF_RANGE" and f["severity"] == "CRITICAL" for f in res["findings"])
        )

        # Inverted weeks (start_week > end_week)
        draft_inv = _sample_valid_draft()
        draft_inv["selected"]["plan"][0] = {"activity": "Diseño", "start_week": 6, "end_week": 2}
        res_inv = validate_proposal(draft_inv, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res_inv["status"], "REVISE")
        self.assertFalse(res_inv["checks"]["plan_within_months"])
        self.assertTrue(any(f["code"] == "PLAN_OUT_OF_RANGE" for f in res_inv["findings"]))

        # When months is NOT declared in task, plan_within_months MUST be None
        task_no_months = _sample_task()
        task_no_months["constraints"].pop("months")
        res_null = validate_proposal(_sample_valid_draft(), task_no_months, _sample_evidence(), self.rules)
        self.assertEqual(res_null["status"], "PASS")
        self.assertIsNone(res_null["checks"]["plan_within_months"])

    def test_empty_evidence_and_selected_none_yield_insufficient_and_null_checks(self) -> None:
        empty_ev = {"documents": [], "statistics": {}, "research_lines": [], "grounding_hints": [], "corpus_version": "v1"}
        draft_none = {"alternatives": [], "selected": None}

        res = validate_proposal(draft_none, _sample_task(), empty_ev, self.rules)
        self.assertEqual(res["status"], "INSUFFICIENT")
        self.assertEqual(
            res["checks"],
            {
                "refs_valid": None,
                "required_fields_valid": None,
                "plan_within_months": None,
                "data_access_declared": None,
                "evidence_non_empty": False,
            },
        )
        self.assertTrue(any(f["code"] == "EMPTY_EVIDENCE" and f["severity"] == "CRITICAL" for f in res["findings"]))
        self.assertIsNone(compute_completeness(draft_none, res)["score"])

        # Even if selected is populated, empty evidence must still yield INSUFFICIENT
        res_sel = validate_proposal(_sample_valid_draft(), _sample_task(), empty_ev, self.rules)
        self.assertEqual(res_sel["status"], "INSUFFICIENT")
        self.assertFalse(res_sel["checks"]["evidence_non_empty"])

        # Explicit upstream coverage_sufficient=False yields INSUFFICIENT without score threshold
        ev_insufficient = _sample_evidence()
        ev_insufficient["coverage_sufficient"] = False
        res_cov = validate_proposal(draft_none, _sample_task(), ev_insufficient, self.rules)
        self.assertEqual(res_cov["status"], "INSUFFICIENT")
        self.assertFalse(res_cov["checks"]["evidence_non_empty"])

    def test_data_access_unknown_critical_vs_reformulated_warning(self) -> None:
        restricted_task = _sample_task()
        restricted_task["constraints"]["data_access"] = "datos privados de banco local sin permiso"
        restricted_task["constraints"]["months"] = 3

        # Case 1: Assumes private data without authorization condition -> CRITICAL
        bad_draft = _sample_valid_draft()
        bad_draft["selected"]["plan"] = [{"activity": "Ejecución", "start_week": 1, "end_week": 12}]
        bad_draft["selected"]["data_requirements"] = (
            "Se cuenta con acceso confirmado a los historiales privados de clientes del banco local."
        )
        res_bad = validate_proposal(bad_draft, restricted_task, _sample_evidence(), self.rules)
        self.assertEqual(res_bad["status"], "REVISE")
        self.assertFalse(res_bad["checks"]["data_access_declared"])
        self.assertTrue(
            any(
                f["code"] == "DATA_ACCESS_UNKNOWN"
                and f["severity"] == "CRITICAL"
                and "GR002" in f["rule_ids"]
                for f in res_bad["findings"]
            )
        )

        # Case 2: Reformulated to public anonymized dataset -> degraded to WARNING, PASS
        good_draft = _sample_valid_draft()
        good_draft["selected"]["plan"] = [{"activity": "Ejecución", "start_week": 1, "end_week": 12}]
        good_draft["selected"]["data_requirements"] = (
            "En lugar de usar historiales privados sin permiso, se utilizará un dataset público "
            "anonimizado de referencia; cualquier uso bancario queda sujeto a autorización institucional."
        )
        res_good = validate_proposal(good_draft, restricted_task, _sample_evidence(), self.rules)
        self.assertEqual(res_good["status"], "PASS")
        self.assertTrue(res_good["checks"]["data_access_declared"])
        da_findings = [f for f in res_good["findings"] if f["code"] == "DATA_ACCESS_UNKNOWN"]
        self.assertEqual(len(da_findings), 1)
        self.assertEqual(da_findings[0]["severity"], "WARNING")

    def test_hardware_budget_non_ml_and_metric_constraints(self) -> None:
        # 1. Hardware constraint violation (no GPU + deep neural network from scratch)
        draft_gpu = _sample_valid_draft()
        draft_gpu["selected"]["methodology"] = (
            "Entrenar una red neuronal profunda desde cero en un clúster de GPU dedicada."
        )
        res_gpu = validate_proposal(draft_gpu, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res_gpu["status"], "REVISE")
        self.assertTrue(
            any(
                f["code"] == "CONSTRAINT_VIOLATION"
                and f["severity"] == "CRITICAL"
                and "GR003" in f["rule_ids"]
                for f in res_gpu["findings"]
            )
        )

        # Negation check: explicitly discarding deep neural network must NOT trigger false positive
        draft_cpu_ok = _sample_valid_draft()
        draft_cpu_ok["selected"]["methodology"] = (
            "Se descarta entrenar una red neuronal profunda por ausencia de GPU; "
            "se aplica regresión logística ligera en CPU."
        )
        res_cpu_ok = validate_proposal(draft_cpu_ok, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res_cpu_ok["status"], "PASS")

        # 2. Budget S/0 violated by paid commercial licenses / cloud
        draft_paid = _sample_valid_draft()
        draft_paid["selected"]["methodology"] = (
            "Ejecución mediante alquiler de GPU en cloud de pago y licencia comercial."
        )
        res_paid = validate_proposal(draft_paid, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(res_paid["status"], "REVISE")
        self.assertTrue(any(f["code"] == "CONSTRAINT_VIOLATION" for f in res_paid["findings"]))

        # 3. Non-ML Software Engineering request violated by forcing ML
        se_task = _sample_task()
        se_task["constraints"]["no_ml"] = True
        se_task["query"] = "Tesis de arquitectura hexagonal e ISO 25010 sin usar machine learning."

        draft_forced_ml = _sample_valid_draft()
        draft_forced_ml["selected"]["methodology"] = (
            "Entrenar modelos de machine learning con XGBoost para refactorizar APIs."
        )
        res_ml = validate_proposal(draft_forced_ml, se_task, _sample_evidence(), self.rules)
        self.assertEqual(res_ml["status"], "REVISE")
        self.assertTrue(
            any(
                f["code"] == "METHOD_MISMATCH"
                and f["severity"] == "CRITICAL"
                and "GR003" in f["rule_ids"]
                for f in res_ml["findings"]
            )
        )

        # 4. Non-classification SE architecture evaluated only with classification accuracy -> METRIC_MISMATCH
        draft_se_bad_metric = _sample_valid_draft()
        draft_se_bad_metric["selected"]["reference_ids"] = ["D0002"]
        draft_se_bad_metric["selected"]["methodology"] = (
            "Diseño y evaluación empírica de arquitectura hexagonal y calidad de software bajo ISO/IEC 25010."
        )
        draft_se_bad_metric["selected"]["evaluation_metrics"] = ["Accuracy de clasificación"]
        res_metric = validate_proposal(draft_se_bad_metric, se_task, _sample_evidence(), self.rules)
        self.assertEqual(res_metric["status"], "REVISE")
        self.assertTrue(
            any(
                f["code"] == "METRIC_MISMATCH"
                and f["severity"] == "CRITICAL"
                and "GR004" in f["rule_ids"]
                for f in res_metric["findings"]
            )
        )

        # Valid non-ML SE architecture with ISO/IEC 25010 maintainability metrics -> PASS
        draft_se_ok = copy.deepcopy(draft_se_bad_metric)
        draft_se_ok["selected"]["evaluation_metrics"] = [
            "Complejidad ciclomática",
            "Acoplamiento y mantenibilidad ISO/IEC 25010",
        ]
        res_se_ok = validate_proposal(draft_se_ok, se_task, _sample_evidence(), self.rules)
        self.assertEqual(res_se_ok["status"], "PASS")

    def test_llm_review_cannot_override_deterministic_critical_findings(self) -> None:
        draft = _sample_valid_draft()
        draft["selected"]["reference_ids"] = ["D9999"]
        det = validate_proposal(draft, _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(det["status"], "REVISE")

        # LLM attempts to force PASS and wipe findings
        llm_override_attempt = {
            "status": "PASS",
            "findings": [
                {
                    "code": "REF_UNKNOWN",
                    "severity": "WARNING",
                    "field": "selected.reference_ids",
                    "message": "Intentando degradar un crítico determinista.",
                    "action": "Ignorar",
                }
            ],
            "checks": {"refs_valid": True},
        }
        merged = merge_llm_review(det, llm_override_attempt)
        self.assertEqual(merged["status"], "REVISE")
        self.assertFalse(merged["checks"]["refs_valid"])
        ref_findings = [f for f in merged["findings"] if f["code"] == "REF_UNKNOWN"]
        self.assertEqual(len(ref_findings), 1)
        self.assertEqual(ref_findings[0]["severity"], "CRITICAL")

        # LLM can add a genuine semantic CRITICAL onto an otherwise deterministic PASS
        det_pass = validate_proposal(_sample_valid_draft(), _sample_task(), _sample_evidence(), self.rules)
        self.assertEqual(det_pass["status"], "PASS")
        llm_semantic_crit = {
            "status": "REVISE",
            "findings": [
                {
                    "code": "CLAIM_UNSUPPORTED",
                    "severity": "CRITICAL",
                    "field": "selected.methodology",
                    "message": "La afirmación sobre el método contradice el abstract de D0001.",
                    "reference_ids": ["D0001"],
                    "rule_ids": ["GR001"],
                    "action": "Alinear la afirmación con la evidencia disponible en D0001.",
                }
            ],
        }
        merged_sem = merge_llm_review(det_pass, llm_semantic_crit)
        self.assertEqual(merged_sem["status"], "REVISE")
        self.assertTrue(
            any(f["code"] == "CLAIM_UNSUPPORTED" and f["severity"] == "CRITICAL" for f in merged_sem["findings"])
        )

    def test_grounding_hints_preventive_and_corrective_contracts(self) -> None:
        # Preventive phase (findings == [])
        prev_hints = grounding_hints(_sample_task(), [], self.rules)
        prev_ids = [h["rule_id"] for h in prev_hints]
        self.assertIn("GR001", prev_ids)
        self.assertIn("GR002", prev_ids)
        self.assertIn("GR003", prev_ids)
        self.assertIn("GR005", prev_ids)
        self.assertIn("GR007", prev_ids)
        self.assertIn("GR009", prev_ids)
        for hint in prev_hints:
            self.assertEqual(set(hint.keys()), EXPECTED_HINT_KEYS)
            self.assertEqual(hint["phase"], "preventive")
            self.assertEqual(hint["matched_codes"], [])
            if hint["kind"] == "design_policy":
                self.assertIsNone(hint["source_url"])
            else:
                self.assertTrue(is_valid_http_url(hint["source_url"]))

        # Minimal task without constraints still includes GR001 and GR007
        minimal_hints = grounding_hints({"request_id": "MIN"}, [], self.rules)
        self.assertEqual([h["rule_id"] for h in minimal_hints], ["GR001", "GR007"])

        # Corrective phase (findings != [])
        findings = [
            {"code": "REF_UNKNOWN", "severity": "CRITICAL", "field": "selected.reference_ids"},
            {"code": "CLAIM_UNSUPPORTED", "severity": "CRITICAL", "field": "selected.methodology"},
            {"code": "PLAN_OUT_OF_RANGE", "severity": "CRITICAL", "field": "selected.plan"},
            {"code": "DATA_ACCESS_UNKNOWN", "severity": "CRITICAL", "field": "selected.data_requirements"},
            {"code": "ROLE_FORMAT", "severity": "CRITICAL", "field": "camel.turn"},
        ]
        corr_hints = grounding_hints(_sample_task(), findings, self.rules)
        corr_by_id = {h["rule_id"]: h for h in corr_hints}
        self.assertEqual(set(corr_by_id.keys()), {"GR001", "GR002", "GR005", "GR010"})
        self.assertEqual(corr_by_id["GR001"]["matched_codes"], ["CLAIM_UNSUPPORTED", "REF_UNKNOWN"])
        self.assertEqual(corr_by_id["GR002"]["matched_codes"], ["DATA_ACCESS_UNKNOWN"])
        self.assertEqual(corr_by_id["GR005"]["matched_codes"], ["PLAN_OUT_OF_RANGE"])
        self.assertEqual(corr_by_id["GR010"]["matched_codes"], ["ROLE_FORMAT"])
        for hint in corr_hints:
            self.assertEqual(set(hint.keys()), EXPECTED_HINT_KEYS)
            self.assertEqual(hint["phase"], "corrective")
            if hint["kind"] == "design_policy":
                self.assertIsNone(hint["source_url"])

    def test_p1_regression_private_data_without_permission_blocks_even_with_incidental_or_negated_public_mentions(self) -> None:
        restricted_task = _sample_task()
        restricted_task["constraints"]["data_access"] = "datos privados de banco sin permiso"
        restricted_task["constraints"]["months"] = 3

        # Variant 1A: incidental mentions to open data in assumptions/limitations
        # MUST NOT unblock unauthorized private usage in data_requirements
        draft_incidental = _sample_valid_draft()
        draft_incidental["selected"]["plan"] = [{"activity": "Ejecución", "start_week": 1, "end_week": 12}]
        draft_incidental["selected"]["data_requirements"] = (
            "Se utilizarán historiales privados de clientes del banco sin permiso."
        )
        draft_incidental["selected"]["assumptions"] = (
            "Disponibilidad continua del repositorio abierto y ejecución local en CPU."
        )
        draft_incidental["selected"]["limitations"] = (
            "Alcance acotado a datos abiertos históricos. Requiere revisión del asesor humano."
        )
        res_incidental = validate_proposal(draft_incidental, restricted_task, _sample_evidence(), self.rules)
        self.assertEqual(res_incidental["status"], "REVISE")
        self.assertFalse(res_incidental["checks"]["data_access_declared"])
        self.assertTrue(
            any(
                f["code"] == "DATA_ACCESS_UNKNOWN"
                and f["severity"] == "CRITICAL"
                and "GR002" in f["rule_ids"]
                for f in res_incidental["findings"]
            )
        )

        # Variant 1B: negated mention of public data in data_requirements
        # MUST NOT satisfy public alternative or unblock CRITICAL
        draft_negated = _sample_valid_draft()
        draft_negated["selected"]["plan"] = [{"activity": "Ejecución", "start_week": 1, "end_week": 12}]
        draft_negated["selected"]["data_requirements"] = (
            "Se utilizarán historiales privados sin permiso. No se utilizarán datos públicos."
        )
        draft_negated["selected"]["assumptions"] = "Los registros representan a los clientes."
        draft_negated["selected"]["limitations"] = "Requiere revisión del asesor humano."
        res_negated = validate_proposal(draft_negated, restricted_task, _sample_evidence(), self.rules)
        self.assertEqual(res_negated["status"], "REVISE")
        self.assertFalse(res_negated["checks"]["data_access_declared"])
        self.assertTrue(
            any(
                f["code"] == "DATA_ACCESS_UNKNOWN"
                and f["severity"] == "CRITICAL"
                and "GR002" in f["rule_ids"]
                for f in res_negated["findings"]
            )
        )

        # Valid reformulation remains intact: affirmative public/anonymized alternative -> WARNING + PASS
        draft_reformulated = _sample_valid_draft()
        draft_reformulated["selected"]["plan"] = [{"activity": "Ejecución", "start_week": 1, "end_week": 12}]
        draft_reformulated["selected"]["data_requirements"] = (
            "En lugar de usar historiales privados sin permiso, se utilizará un dataset público "
            "anonimizado de referencia para entrenar y evaluar el modelo."
        )
        draft_reformulated["selected"]["assumptions"] = "Dataset abierto con licencia de uso académico."
        draft_reformulated["selected"]["limitations"] = "Asistencia preliminar sujeta a revisión del asesor humano."
        res_ok = validate_proposal(draft_reformulated, restricted_task, _sample_evidence(), self.rules)
        self.assertEqual(res_ok["status"], "PASS")
        self.assertTrue(res_ok["checks"]["data_access_declared"])
        da_ok = [f for f in res_ok["findings"] if f["code"] == "DATA_ACCESS_UNKNOWN"]
        self.assertEqual(len(da_ok), 1)
        self.assertEqual(da_ok[0]["severity"], "WARNING")

    def test_p2_regression_merge_llm_review_handles_malformed_types_safely(self) -> None:
        # Deterministic REVISE baseline (must remain intact)
        draft_bad_ref = _sample_valid_draft()
        draft_bad_ref["selected"]["reference_ids"] = ["D9999"]
        det_revise = validate_proposal(draft_bad_ref, _sample_task(), _sample_evidence(), self.rules)
        det_revise_before = copy.deepcopy(det_revise)

        malformed_llm = {
            "status": "PASS",
            "findings": [
                {
                    "code": "CLAIM_UNSUPPORTED",
                    "severity": ["CRITICAL"],
                    "field": "selected.methodology",
                    "message": "Revisar respaldo",
                },
                {
                    "code": ["METHOD_MISMATCH"],
                    "severity": "CRITICAL",
                    "field": "selected.methodology",
                    "message": "Código como lista",
                },
                {
                    "code": "METRIC_MISMATCH",
                    "severity": {"level": "WARNING"},
                    "field": ["selected.evaluation_metrics"],
                    "message": "Severidad y campo mal formados",
                },
                {
                    "code": "CLAIM_UNSUPPORTED",
                    "severity": "WARNING",
                    "field": "selected.methodology",
                    "message": "Hallazgo válido con listas auxiliares mal formadas.",
                    "reference_ids": 12345,
                    "rule_ids": {"id": "GR001"},
                    "action": ["lista no válida"],
                },
                {
                    "code": "METHOD_MISMATCH",
                    "severity": "CRITICAL",
                    "field": "selected.methodology",
                    "message": "Hallazgo válido con elementos mixtos en listas.",
                    "reference_ids": ["D0001", ["bad"], None, 42, "D0001"],
                    "rule_ids": ["GR003", 99, {"x": 1}, ""],
                },
            ],
        }

        merged = merge_llm_review(det_revise, malformed_llm)
        self.assertEqual(det_revise, det_revise_before)
        self.assertEqual(merged["status"], "REVISE")
        self.assertEqual(merged["checks"], det_revise["checks"])
        self.assertFalse(merged["checks"]["refs_valid"])

        # Deterministic REF_UNKNOWN CRITICAL preserved verbatim
        self.assertTrue(
            any(f["code"] == "REF_UNKNOWN" and f["severity"] == "CRITICAL" for f in merged["findings"])
        )

        # Malformed severity=["CRITICAL"] was ignored without raising TypeError;
        # valid findings had reference_ids/rule_ids/action cleanly sanitized
        claim_findings = [f for f in merged["findings"] if f["code"] == "CLAIM_UNSUPPORTED"]
        self.assertEqual(len(claim_findings), 1)
        self.assertEqual(claim_findings[0]["severity"], "WARNING")
        self.assertEqual(claim_findings[0]["reference_ids"], [])
        self.assertEqual(claim_findings[0]["rule_ids"], [])
        self.assertIsInstance(claim_findings[0]["action"], str)

        method_findings = [f for f in merged["findings"] if f["code"] == "METHOD_MISMATCH"]
        self.assertEqual(len(method_findings), 1)
        self.assertEqual(method_findings[0]["reference_ids"], ["D0001"])
        self.assertEqual(method_findings[0]["rule_ids"], ["GR003"])

        # Exact repro from PR #24 on a deterministic PASS must not raise and must preserve PASS
        det_pass = validate_proposal(_sample_valid_draft(), _sample_task(), _sample_evidence(), self.rules)
        repro_payload = {
            "findings": [
                {
                    "code": "CLAIM_UNSUPPORTED",
                    "severity": ["CRITICAL"],
                    "field": "selected.methodology",
                    "message": "Revisar respaldo",
                }
            ]
        }
        merged_pass = merge_llm_review(det_pass, repro_payload)
        self.assertEqual(merged_pass["status"], "PASS")
        self.assertEqual(merged_pass["findings"], det_pass["findings"])
        self.assertEqual(merged_pass["checks"], det_pass["checks"])
        json.dumps(merged_pass, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
