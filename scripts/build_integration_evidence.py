"""Run the focused integration tests and write sanitized evidence for the notebook.

Only test names, modes, field names and pass/fail are recorded; no payloads,
prompts or private data. This is offline_test evidence, never a live G2 claim.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "integration"
TESTS = (
    {
        "id": "R15-transport",
        "criterion": "R15",
        "module": "tests.test_pipeline",
        "test": "PipelineTests.test_real_roles_consume_semantic_findings_and_correct_the_proposal",
        "fields": ["task", "evidence.documents", "evidence.statistics", "evidence.research_lines",
                   "evidence.grounding_hints", "audit.draft", "audit.task", "audit.evidence"],
        "limitation": "Transporte AutoGen/CAMEL simulado; no prueba uso causal por el modelo real.",
    },
    {
        "id": "R15-grounding",
        "criterion": "R15",
        "module": "tests.test_cf03_grounding",
        "test": "GroundingChannelTests.test_hints_arrive_through_the_real_channel_and_match_the_function",
        "fields": ["grounding.input_message", "grounding.rules", "grounding.output_hints"],
        "limitation": "Agente determinista sin LLM; no es un diálogo generativo.",
    },
    {
        "id": "R16-tools",
        "criterion": "R16",
        "module": "tests.test_cf03_integration",
        "test": "AuthorizedToolTests.test_allowed_tool_returns_the_real_engine_calculation",
        "fields": ["tool.allowlist", "tool.arguments", "tool.result"],
        "limitation": "Cálculo real del motor; no exige que el analista pida la herramienta en vivo.",
    },
    {
        "id": "R18-control",
        "criterion": "R18",
        "module": "tests.test_cf03_integration",
        "test": "ControlContrastTests.test_valid_fixture_passes_and_a_single_foreign_id_is_rejected",
        "fields": ["validation.draft", "validation.task", "validation.evidence", "validation.findings"],
        "limitation": "Fixture declarado; demuestra lógica y transmisión, no calidad de propuesta.",
    },
)


def _run(module: str, test: str) -> dict:
    command = [sys.executable, "-B", "-m", "unittest", f"{module}.{test}"]
    completed = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, timeout=600)
    return {
        "command": "python -B -m unittest " + f"{module}.{test}",
        "result": "PASS" if completed.returncode == 0 else "FAIL",
        "stderr_tail": completed.stderr[-600:] if completed.returncode else "",
    }


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    tests = []
    for spec in TESTS:
        outcome = _run(spec["module"], spec["test"])
        tests.append({**spec, **outcome, "mode": "offline_test"})
    failures = [item for item in tests if item["result"] != "PASS"]
    evidence = {
        "schema": "thesisagent_integration_evidence_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "offline_test",
        "code_sha": _git("rev-parse", "HEAD"),
        "corpus_sha256": hashlib.sha256((ROOT / "data" / "documents.csv").read_bytes()).hexdigest(),
        "tests": tests,
        "payload_contract": {
            "coordinator": ["task", "evidence.documents", "evidence.statistics", "evidence.research_lines",
                            "evidence.grounding_hints", "dialogue"],
            "analyst": ["task", "evidence.documents", "evidence.statistics", "evidence.research_lines",
                        "evidence.grounding_hints", "tool_results", "dialogue"],
            "auditor": ["draft", "task", "evidence.documents", "evidence.statistics", "evidence.grounding_hints"],
            "validator": ["draft", "task", "evidence.documents", "task.constraints"],
        },
        "g2": {"status": "pending", "note": "No live run authorized; this evidence is not a G2 proof."},
        "limitations": [
            "Transporte simulado en entorno ratificado; no es diálogo vivo.",
            "La recuperación offline y la validación de fixtures no demuestran calidad de propuesta.",
            "G2 y G3 Colab remoto siguen pendientes de Alex.",
        ],
    }
    manifest = {
        "schema": "thesisagent_integration_manifest_v1",
        "spec_version": "v1.6",
        "generated_at_utc": evidence["generated_at_utc"],
        "mode": "offline_test",
        "snapshot_commit": "30a0c915c80aba1d8f6b3fb1b07655c5a4215e7b",
        "release_commit": evidence["code_sha"],
        "corpus_sha256": evidence["corpus_sha256"],
        "notebook_sha256": hashlib.sha256(
            (ROOT / "notebooks" / "ThesisAgent_Analitica_CRISP_MLQ.ipynb").read_bytes()
        ).hexdigest(),
        "criteria": {item["criterion"]: item["result"] for item in tests},
        "test_modules": sorted({item["module"] for item in tests}),
        "bundle_sha256": "recorded in the package manifest (not embedded to avoid self-reference)",
        "limitations": evidence["limitations"],
    }
    (OUT / "integration_evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "integration_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    if failures:
        raise SystemExit(f"integration tests failed: {[f['id'] for f in failures]}")
    return {"tests": len(tests), "failures": 0, "mode": "offline_test"}


def _git(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip())
    return result.stdout.strip()


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
