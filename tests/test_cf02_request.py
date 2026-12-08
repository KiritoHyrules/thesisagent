"""CF-02.2: shared request contract, strict TaskSpec admission and structured output."""

import importlib.util
import json
import math
import unittest
from unittest.mock import patch

from src.m01 import parse_task_spec
from src.request_adapter import RequestValidationError, build_request

_FRAMEWORKS = ("httpx", "autogen", "camel", "openai")
VALID_TASK = (
    '{"research_interest":"traffic","scope":"public records",'
    '"unknowns":[],"clarification_questions":[]}'
)


class _StubEngine:
    corpus_version = "synthetic"

    def retrieve(self, query, k=5):
        return []

    def get_document(self, document_id):
        return None

    def topic_stats(self, query):
        return {"matched_count": 0, "denominator": 0}

    def corpus_stats(self):
        return {"document_count": 0, "corpus_version": self.corpus_version}


class RequestAdapterTests(unittest.TestCase):
    def test_declared_fields_are_copied_exactly_including_zero_budget(self):
        request = build_request(
            "Quiero investigar IA aplicada al tráfico",
            career="Ingeniería de Sistemas",
            skills=["Python básico", "pandas"],
            months=4,
            budget=0,
            hardware="Laptop sin GPU dedicada",
            data_constraints=["Solo datos de acceso público"],
            data_access="Dataset aún no identificado",
            request_id="DEMO_PUBLICO_UNICO",
        )
        self.assertEqual(
            request,
            {
                "request_id": "DEMO_PUBLICO_UNICO",
                "query": "Quiero investigar IA aplicada al tráfico",
                "career": "Ingeniería de Sistemas",
                "skills": ["Python básico", "pandas"],
                "months": 4,
                "budget": 0,
                "hardware": "Laptop sin GPU dedicada",
                "data_constraints": ["Solo datos de acceso público"],
                "data_access": "Dataset aún no identificado",
            },
        )
        self.assertIsNotNone(request["budget"])

    def test_omitted_fields_become_null_or_empty_without_inventing_values(self):
        request = build_request("Idea general sobre analítica de datos")
        self.assertIsNone(request["career"])
        self.assertEqual(request["skills"], [])
        self.assertIsNone(request["months"])
        self.assertIsNone(request["budget"])
        self.assertIsNone(request["hardware"])
        self.assertEqual(request["data_constraints"], [])
        self.assertIsNone(request["data_access"])

    def test_request_id_is_generated_and_unique_per_attempt(self):
        first = build_request("a")["request_id"]
        second = build_request("a")["request_id"]
        self.assertNotEqual(first, second)
        self.assertRegex(first, r"^[A-Za-z0-9]{32}$")

    def test_invalid_values_are_rejected_before_any_transport(self):
        cases = (
            {"query": ""},
            {"query": "   "},
            {"query": 12},
            {"query": "x", "months": 0},
            {"query": "x", "months": -3},
            {"query": "x", "months": True},
            {"query": "x", "months": 1.5},
            {"query": "x", "months": "cuatro"},
            {"query": "x", "budget": -1},
            {"query": "x", "budget": float("nan")},
            {"query": "x", "budget": float("inf")},
            {"query": "x", "budget": True},
            {"query": "x", "budget": "0"},
            {"query": "x", "skills": "Python"},
            {"query": "x", "skills": [1]},
            {"query": "x", "skills": ["a"] * 21},
            {"query": "x", "data_constraints": ["restricción"] * 21},
            {"query": "x", "request_id": "../escape"},
            {"query": "x", "request_id": "with space"},
            {"query": "x", "request_id": ""},
        )
        for case in cases:
            with self.subTest(case=case):
                with self.assertRaises(RequestValidationError):
                    build_request(**case)

    def test_digit_string_and_zero_are_accepted(self):
        request = build_request("x", months="4", budget=0.0)
        self.assertEqual((request["months"], request["budget"]), (4, 0.0))

    def test_cli_rejects_invalid_input_without_calling_the_provider(self):
        import main as cli

        with patch.object(cli, "_build_client", side_effect=AssertionError("no client allowed")):
            self.assertEqual(cli.run(["--query", "Idea", "--months", "0"]), 2)

    def test_cli_forwards_structured_fields_to_the_pipeline(self):
        import main as cli

        captured = {}

        def fake_pipeline(request, *, config=None):
            captured["request"] = request
            captured["config"] = config
            return {"status": "PARTIAL"}

        with patch.object(cli, "run_pipeline", side_effect=fake_pipeline), patch.object(
            cli, "_build_client", return_value=None
        ):
            code = cli.run(
                [
                    "--query", "Idea",
                    "--career", "Ingeniería de Sistemas",
                    "--skills", "Python, pandas",
                    "--months", "4",
                    "--budget", "0",
                    "--hardware", "Laptop sin GPU",
                    "--data-constraints", "Solo datos públicos",
                    "--data-access", "Dataset no identificado",
                    "--request-id", "CLI_TEST",
                ]
            )
        self.assertEqual(code, 0)
        request = captured["request"]
        self.assertEqual((request["months"], request["budget"]), (4, 0))
        self.assertEqual(request["skills"], ["Python", "pandas"])
        self.assertEqual(request["data_constraints"], ["Solo datos públicos"])
        self.assertEqual(request["request_id"], "CLI_TEST")
        self.assertEqual(captured["config"]["run_id"], "CLI_TEST")


class TaskSpecParserTests(unittest.TestCase):
    def test_valid_object_is_admitted_with_exact_keys(self):
        parsed = parse_task_spec(VALID_TASK)
        self.assertEqual(
            parsed,
            {"research_interest": "traffic", "scope": "public records", "unknowns": [], "clarification_questions": []},
        )

    def test_invalid_outputs_are_rejected(self):
        cases = {
            "empty": "",
            "blank": "   ",
            "not object": "[]",
            "duplicate keys": (
                '{"research_interest":"a","research_interest":"b","scope":"c",'
                '"unknowns":[],"clarification_questions":[]}'
            ),
            "nan constant": (
                '{"research_interest":NaN,"scope":"c","unknowns":[],"clarification_questions":[]}'
            ),
            "multiple objects": f"{VALID_TASK}{VALID_TASK}",
            "prose around object": f"Aquí está: {VALID_TASK}",
            "wrong unknowns type": (
                '{"research_interest":"a","scope":"c","unknowns":"none","clarification_questions":[]}'
            ),
            "empty string in list": (
                '{"research_interest":"a","scope":"c","unknowns":[""],"clarification_questions":[]}'
            ),
            "missing key": '{"research_interest":"a","scope":"c","unknowns":[]}',
            "extra key": (
                '{"research_interest":"a","scope":"c","unknowns":[],"clarification_questions":[],"extra":1}'
            ),
            "boolean text": (
                '{"research_interest":true,"scope":"c","unknowns":[],"clarification_questions":[]}'
            ),
            "oversized": json.dumps(
                {"research_interest": "a" * 5000, "scope": "c", "unknowns": [], "clarification_questions": []}
            ),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    parse_task_spec(text)


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in _FRAMEWORKS),
    "Install the common lock to exercise the frameworks",
)
class StructuredTaskSpecTests(unittest.TestCase):
    def make_client(self, replies):
        import httpx
        from openai import OpenAI

        replies = iter(replies)
        calls = []
        now = [0.0]

        def handler(request):
            calls.append(json.loads(request.content))
            content = next(replies)
            return httpx.Response(
                200,
                json={
                    "id": f"synthetic-{len(calls)}",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "gemini-3.1-flash-lite",
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
                    ],
                },
            )

        base = "https://generativelanguage.googleapis.com/v1beta/openai/"
        self.now = now
        http = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(http.close)
        return OpenAI(api_key="synthetic", base_url=base, http_client=http, max_retries=0), calls

    def config(self):
        return {
            "model": "gemini-3.1-flash-lite",
            "max_pairs": 3,
            "max_calls": 2,
            "max_seconds": 60,
            "project_rate_limit_candidate": {"min_request_spacing_seconds": 5},
            "data_engine": _StubEngine(),
            "results_dir": None,
        }

    def test_schema_and_declared_constraints_reach_the_backend_boundary(self):
        from src.pipeline import run_pipeline

        request = build_request(
            "IA aplicada al tráfico",
            career="Ingeniería de Sistemas",
            skills=["Python"],
            months=4,
            budget=0,
            hardware="Laptop sin GPU",
            data_constraints=["Solo datos públicos"],
            data_access="Dataset no identificado",
            request_id="CF022",
        )
        client, calls = self.make_client((
            '{"research_interest":"traffic","scope":"public records",'
            '"unknowns":[],"clarification_questions":["¿Qué corredor vial?"]}',
        ))
        with patch("src.m01.time.monotonic", side_effect=lambda: self.now[0]), patch(
            "src.m01.time.sleep", side_effect=lambda delay: self.now.__setitem__(0, self.now[0] + delay)
        ):
            result = run_pipeline(request, config={**self.config(), "client": client})

        self.assertEqual(len(calls), 1)
        response_format = calls[0]["response_format"]
        self.assertEqual(response_format["type"], "json_schema")
        self.assertEqual(
            response_format["json_schema"]["schema"]["required"],
            ["research_interest", "scope", "unknowns", "clarification_questions"],
        )
        self.assertFalse(response_format["json_schema"]["schema"]["additionalProperties"])
        sent = json.loads(calls[0]["messages"][1]["content"])
        self.assertEqual(sent["career"], "Ingeniería de Sistemas")
        self.assertEqual(sent["skills"], ["Python"])
        self.assertEqual((sent["months"], sent["budget"]), (4, 0))
        self.assertEqual(
            result["task"]["constraints"],
            {
                "months": 4,
                "data_constraints": ["Solo datos públicos"],
                "budget": 0,
                "hardware": "Laptop sin GPU",
                "data_access": "Dataset no identificado",
            },
        )
        self.assertEqual(result["task"]["retrieval_query"], request["query"])

    def test_clarification_stops_before_dialogue_with_zero_sessions(self):
        from src.pipeline import run_pipeline

        request = build_request("Quiero investigar algo", request_id="CF022_CLARIFY")
        clarify = json.dumps(
            {
                "research_interest": "artificial intelligence",
                "scope": "not yet specified",
                "unknowns": ["problem"],
                "clarification_questions": ["¿Qué problema deseas resolver?"],
            }
        )
        client, calls = self.make_client((clarify,))
        with patch("src.m01.time.monotonic", side_effect=lambda: self.now[0]), patch(
            "src.m01.time.sleep", side_effect=lambda delay: self.now.__setitem__(0, self.now[0] + delay)
        ):
            result = run_pipeline(request, config={**self.config(), "client": client})

        self.assertEqual(len(calls), 1)
        self.assertEqual(result["status"], "NEEDS_CLARIFICATION")
        self.assertEqual(result["metrics"]["sessions"], 0)
        self.assertEqual(result["metrics"]["llm_calls"], 1)
        self.assertIsNone(result["session"])
        self.assertEqual(result["task"]["clarification_questions"], ["¿Qué problema deseas resolver?"])


if __name__ == "__main__":
    unittest.main()
