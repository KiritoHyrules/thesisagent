"""CF-03.3: authorized tools, preliminary lines and deterministic control contrast."""

import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.data_engine import DataEngine
from src.m01 import _extract_embedded_tool_request, dispatch_authorized_tool
from src.research_lines import COLUMNS, ResearchLinesError, load_research_inventory
from src.validation import load_grounding_rules, validate_proposal

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "documents.csv"
LINES = ROOT / "data" / "research_lines.csv"
RULES = load_grounding_rules(ROOT / "data" / "grounding_rules.json")
_FRAMEWORKS = ("httpx", "autogen", "camel", "openai")


def _valid_draft(reference_ids):
    return {
        "alternatives": [
            {"title": "Alternativa A", "rationale": "Usa evidencia del corpus.", "reference_ids": list(reference_ids)}
        ],
        "selected": {
            "title": "Predicción temprana de deserción con aprendizaje supervisado",
            "question": "¿En qué medida un modelo supervisado sobre datos abiertos predice deserción temprana?",
            "objective": "Diseñar y validar un flujo reproducible de clasificación supervisada en CPU.",
            "methodology": "Enfoque cuantitativo con pandas y scikit-learn, validación cruzada estratificada.",
            "data_requirements": "Conjuntos públicos abiertos y anonimizados con licencia verificada.",
            "evaluation_metrics": ["F1-score macro", "ROC-AUC"],
            "plan": [
                {"activity": "Revisión documental", "start_week": 1, "end_week": 4},
                {"activity": "Modelado supervisado", "start_week": 5, "end_week": 16},
            ],
            "reference_ids": list(reference_ids),
            "limitations": ["Asistencia preliminar sujeta a revisión humana."],
            "assumptions": ["Datos públicos disponibles durante el estudio."],
        },
    }


class AuthorizedToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = DataEngine(str(CORPUS))

    def test_allowed_tool_returns_the_real_engine_calculation(self):
        result = dispatch_authorized_tool(self.engine, {"tool": "topic_stats", "query": "aprendizaje"})
        self.assertTrue(result["ok"])
        self.assertEqual(result["result"], self.engine.topic_stats("aprendizaje"))

    def test_unauthorized_and_malformed_requests_never_execute(self):
        cases = {
            "unauthorized tool": ({"tool": "read_file", "path": "x"}, "unauthorized_tool"),
            "missing engine": ({"tool": "corpus_stats"}, None),
            "non string tool": ({"tool": 7}, "invalid_tool_name"),
            "empty query": ({"tool": "retrieve", "query": "   "}, "invalid_query"),
            "long query": ({"tool": "retrieve", "query": "x" * 501}, "invalid_query"),
            "boolean k": ({"tool": "retrieve", "query": "aprendizaje", "k": True}, "invalid_k"),
            "out of range k": ({"tool": "retrieve", "query": "aprendizaje", "k": 99}, "invalid_k"),
            "non integer k": ({"tool": "retrieve", "query": "aprendizaje", "k": "3"}, "invalid_k"),
            "invalid document id": ({"tool": "get_document", "document_id": 12}, "invalid_document_id"),
        }
        for name, (request, error) in cases.items():
            with self.subTest(name=name):
                engine = None if error is None else self.engine
                result = dispatch_authorized_tool(engine, request)
                self.assertFalse(result["ok"])
                if error is not None:
                    self.assertEqual(result["error"], error)

    def test_ambiguous_or_multiple_tool_requests_are_not_dispatched(self):
        single = 'Solution: uso {"tool_request": {"tool": "corpus_stats"}}\nNext request.'
        double = (
            'Solution: {"tool_request": {"tool": "corpus_stats"}} '
            '{"tool_request": {"tool": "topic_stats", "query": "x"}}\nNext request.'
        )
        self.assertEqual(_extract_embedded_tool_request(single), {"tool": "corpus_stats"})
        self.assertIsNone(_extract_embedded_tool_request(double))


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in _FRAMEWORKS),
    "Install the common lock to exercise the frameworks",
)
class ToolTransportTests(unittest.TestCase):
    def test_normal_path_dispatches_the_tool_with_the_run_engine(self):
        import httpx
        from openai import OpenAI
        from src.m01 import BASE_URL
        from src.pipeline import run_pipeline

        task = json.dumps(
            {"research_interest": "traffic", "scope": "public records", "unknowns": [], "clarification_questions": []}
        )
        replies = iter(
            (
                task,
                "Instruction: Check the corpus statistics.\nInput: EvidencePack.",
                'Solution: {"tool_request": {"tool": "topic_stats", "query": "aprendizaje"}}\nNext request.',
                "<CAMEL_TASK_DONE>",
            )
        )
        messages = []
        now = [0.0]

        def respond(request):
            messages.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "id": "offline",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "gemini-3.1-flash-lite",
                    "choices": [
                        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": next(replies)}}
                    ],
                },
            )

        with tempfile.TemporaryDirectory() as td, OpenAI(
            api_key="offline", base_url=BASE_URL, max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(respond))
        ) as client:
            result = run_pipeline(
                {"request_id": "TOOL_NORMAL", "query": "aprendizaje", "months": 4},
                config={
                    "client": client,
                    "results_dir": td,
                    "max_calls": 6,
                    "max_sessions": 1,
                    "rate_limiter": __import__("src.evaluation", fromlist=["x"]).SharedRateLimiter(
                        clock=lambda: now[0], sleep_fn=lambda delay: now.__setitem__(0, now[0] + delay)
                    ),
                },
            )
            events = [json.loads(line) for line in Path(result["trace_path"]).read_text(encoding="utf-8").splitlines()]

        dispatched = [e for e in events if e["event_type"] == "tool.dispatch"]
        self.assertEqual(len(dispatched), 1)
        self.assertEqual((dispatched[0]["tool"], dispatched[0]["status"]), ("topic_stats", "completed"))
        next_payload = json.loads(messages[3]["messages"][-1]["content"])
        self.assertEqual(next_payload["tool_results"][0]["result"], result["evidence"]["statistics"]["topic"])
        self.assertEqual(result["metrics"]["llm_calls"], 4)


class ResearchLinesTests(unittest.TestCase):
    def test_frozen_inventory_is_valid_and_preliminary(self):
        lines = load_research_inventory(LINES)
        self.assertEqual(len(lines), 9)
        self.assertEqual(set(lines[0]), set(COLUMNS))
        self.assertEqual(len({line["line_id"] for line in lines}), 9)
        self.assertTrue(all(line["status"] == "preliminary" for line in lines))
        self.assertTrue(all(line["source_url"].startswith("https://") for line in lines))

    def test_invalid_inventory_is_rejected_with_a_reason(self):
        header = list(COLUMNS)
        good = {
            "line_id": "L0123456789ab",
            "name": "Ingeniería de software",
            "institution": "FIIS - UNI",
            "scope": "Ingeniería de Sistemas",
            "status": "preliminary",
            "source_url": "https://www.fiis.uni.edu.pe/lineas-de-investigacion",
            "retrieved_at": "2026-11-30T06:36:55+00:00",
        }
        variants = {
            "missing_file": None,
            "invalid_header": header[:-1],
            "empty_inventory": [],
            "duplicate_line_id": [good, dict(good)],
            "invalid_status": [{**good, "status": "official"}],
            "invalid_source_url": [{**good, "source_url": "ftp://example.org/x"}],
            "missing_essential_field": [{**good, "institution": ""}],
            "invalid_retrieved_at": [{**good, "retrieved_at": "ayer"}],
            "invalid_line_id": [{**good, "line_id": "linea-1"}],
        }
        with tempfile.TemporaryDirectory() as td:
            for name, rows in variants.items():
                with self.subTest(name=name):
                    path = Path(td) / f"{name}.csv"
                    if rows is None:
                        pass
                    elif name == "invalid_header":
                        path.write_text(",".join(rows) + "\n", encoding="utf-8")
                    else:
                        with path.open("w", encoding="utf-8", newline="") as stream:
                            writer = csv.DictWriter(stream, fieldnames=header)
                            writer.writeheader()
                            writer.writerows(rows)
                    with self.assertRaises(ResearchLinesError) as raised:
                        load_research_inventory(path)
                    self.assertTrue(raised.exception.reason)

    def test_pipeline_separates_lines_from_citable_documents(self):
        from src.pipeline import run_pipeline

        result = run_pipeline(
            {"request_id": "LINES", "query": "aprendizaje"},
            config={"client": None, "results_dir": None},
        )
        self.assertEqual(result["grounding"]["research_lines"], 9)
        self.assertIsNone(result["grounding"]["research_lines_error"])
        line_ids = {line["line_id"] for line in result["evidence"]["research_lines"]}
        document_ids = {doc["document_id"] for doc in result["evidence"]["documents"]}
        self.assertTrue(line_ids)
        self.assertFalse(line_ids & document_ids)

    def test_corpus_paths_resolve_from_the_package_not_the_cwd(self):
        import os
        from src.pipeline import run_pipeline

        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as td:
            os.chdir(td)
            try:
                result = run_pipeline(
                    {"request_id": "CWD", "query": "aprendizaje"},
                    config={"client": None, "results_dir": None},
                )
            finally:
                os.chdir(previous)
        self.assertTrue(result["evidence"]["documents"])
        self.assertEqual(result["grounding"]["research_lines"], 9)

    def test_line_id_is_not_an_authorized_reference(self):
        engine = DataEngine(str(CORPUS))
        evidence = {
            "documents": engine.retrieve("aprendizaje", k=5),
            "research_lines": load_research_inventory(LINES),
            "statistics": {"corpus": engine.corpus_stats(), "topic": engine.topic_stats("aprendizaje")},
            "corpus_version": engine.corpus_version,
        }
        line_id = evidence["research_lines"][0]["line_id"]
        task = {"research_interest": "deserción", "scope": "datos abiertos", "constraints": {"months": 4}}
        result = validate_proposal(_valid_draft([line_id]), task, evidence, RULES)
        codes = [f["code"] for f in result["findings"]]
        self.assertIn("LINE_ID_AS_REFERENCE", codes)
        self.assertNotIn("REF_UNKNOWN", codes)
        self.assertFalse(result["checks"]["refs_valid"])
        self.assertNotEqual(result["status"], "PASS")


class ControlContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = DataEngine(str(CORPUS))
        cls.evidence = {
            "documents": cls.engine.retrieve("aprendizaje", k=5),
            "statistics": {"corpus": cls.engine.corpus_stats(), "topic": cls.engine.topic_stats("aprendizaje")},
            "research_lines": [],
            "grounding_hints": [],
            "corpus_version": cls.engine.corpus_version,
        }
        cls.task = {"research_interest": "deserción estudiantil", "scope": "datos abiertos", "constraints": {"months": 4}}

    def test_valid_fixture_passes_and_a_single_foreign_id_is_rejected(self):
        valid_ids = [doc["document_id"] for doc in self.evidence["documents"][:2]]
        baseline = validate_proposal(_valid_draft(valid_ids), self.task, self.evidence, RULES)
        self.assertEqual(baseline["status"], "PASS")
        self.assertFalse([f for f in baseline["findings"] if f["code"] == "REF_UNKNOWN"])

        contaminated = _valid_draft(valid_ids)
        contaminated["selected"]["reference_ids"] = [valid_ids[0], "Dffffffffffffffff"]
        result = validate_proposal(contaminated, self.task, self.evidence, RULES)
        self.assertNotEqual(result["status"], "PASS")
        foreign = [f for f in result["findings"] if f["code"] == "REF_UNKNOWN"]
        self.assertEqual(len(foreign), 1)
        self.assertEqual((foreign[0]["severity"], foreign[0]["field"]), ("CRITICAL", "selected.reference_ids"))

    def test_removing_evidence_yields_insufficient_without_inventing_support(self):
        valid_ids = [doc["document_id"] for doc in self.evidence["documents"][:2]]
        empty = {**self.evidence, "documents": [], "statistics": {"corpus": self.engine.corpus_stats(), "topic": {}}}
        result = validate_proposal(_valid_draft(valid_ids), self.task, empty, RULES)
        self.assertIn(result["status"], {"INSUFFICIENT", "REVISE"})
        self.assertTrue(any(f["severity"] == "CRITICAL" for f in result["findings"]))
        self.assertNotEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
