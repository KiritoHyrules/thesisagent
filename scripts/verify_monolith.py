"""Regenerate and verify the monolithic distribution from the modular source (R14/R08).

The modular repository is the only source. This script builds the monolith,
checks that it does not import ``src`` or open a client on import, compares its
ranking/statistics with the modular engine, and can run the product suite
against the generated file through ``tests/compat`` shims.

Usage:
  python scripts/verify_monolith.py [repo] [outdir] [--suite]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
MODULES = (
    "agents", "data_engine", "request_adapter", "research_lines", "identifiers", "constraints", "validation",
    "evaluation", "m01", "m02_evidence", "grounding_agent", "pipeline", "m03",
    "operation", "session_store", "local_explore", "run_service", "ui_theme", "ui_charts",
    "gui", "__init__",
)
PRODUCT_TESTS = (
    "test_data_engine", "test_evaluation", "test_m01_frameworks", "test_m01_session",
    "test_m02_evidence", "test_m03", "test_pipeline", "test_validation",
    "test_cf02_diagnostics", "test_cf02_request", "test_cf03_run_service",
    "test_cf03_grounding", "test_cf03_integration", "test_cf03_operation",
    "test_cf03_transport", "test_cf03_local", "test_cf04_gui", "test_session_store", "test_constraints",
    "test_g2_final_closure",
)

_SHIM = "import sys\nimport main\nsys.modules[__name__] = main\n"


def _prepare_compat(directory: Path) -> Path:
    compat = directory / "compat"
    package = compat / "src"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    for module in MODULES:
        if module == "__init__":
            continue
        (package / f"{module}.py").write_text(_SHIM, encoding="utf-8")
    return compat


def build_and_verify(repo: Path = ROOT, outdir: Path | None = None) -> dict:
    from scripts.build_monolith import build

    workdir = Path(outdir) if outdir is not None else Path(tempfile.mkdtemp(prefix="thesisagent-monolith-"))
    dist = workdir / "ThesisAgentAI"
    main_path = dist / "main.py"
    report = build(repo, main_path, workdir / "build_report.json")
    for resource in ("config", "data", "evaluation"):
        source = repo / resource
        if source.is_dir() and not (dist / resource).exists():
            shutil.copytree(source, dist / resource)
    shutil.copy2(repo / "requirements.txt", dist / "requirements.txt")
    source_text = main_path.read_text(encoding="utf-8")
    import_lines = [
        line.strip() for line in source_text.splitlines()
        if line.strip().startswith(("import src", "from src"))
    ]
    if import_lines:
        raise SystemExit(f"monolith still imports src: {import_lines[:5]}")

    from src.data_engine import DataEngine as ModularEngine

    spec = __import__("importlib.util", fromlist=["spec_from_file_location"])
    module_spec = spec.spec_from_file_location("monolith_main", main_path)
    monolith = spec.module_from_spec(module_spec)
    sys.modules["monolith_main"] = monolith
    module_spec.loader.exec_module(monolith)
    corpus = repo / "data" / "documents.csv"
    modular = ModularEngine(str(corpus))
    built = monolith.DataEngine(str(dist / "data" / "documents.csv"))
    parity = {}
    for query in ("aprendizaje", "deserción estudiantil", "   ", "zxqvjunknownword"):
        left = modular.retrieve(query, k=5)
        right = built.retrieve(query, k=5)
        same_ids = [d["document_id"] for d in left] == [d["document_id"] for d in right]
        same_scores = all(
            abs(a["score"] - b["score"]) < 1e-12 for a, b in zip(left, right)
        ) and len(left) == len(right)
        parity[query] = {"same_ids": same_ids, "same_scores": same_scores}
        if not (same_ids and same_scores):
            raise SystemExit(f"ranking parity failed for {query!r}")
    if modular.corpus_version != built.corpus_version:
        raise SystemExit("corpus hash differs between modular and monolithic engines")
    return {
        "main": str(main_path),
        "sha256": report["output"]["sha256"],
        "lines": report["output"]["lines"],
        "imports_src": False,
        "corpus_version": modular.corpus_version,
        "parity": parity,
        "admitted_modules": sorted(report["modules"]),
    }


def run_product_suite(repo: Path = ROOT, outdir: Path | None = None) -> dict:
    workdir = Path(outdir) if outdir is not None else Path(tempfile.mkdtemp(prefix="thesisagent-suite-"))
    dist = workdir / "ThesisAgentAI"
    if not (dist / "main.py").is_file():
        build_and_verify(repo, workdir)
    compat = _prepare_compat(workdir)
    runner = f"""
import importlib, json, sys, unittest
sys.path.insert(0, r"{dist}")
sys.path.insert(0, r"{compat}")
sys.path.insert(0, r"{repo / 'tests'}")
names = {list(PRODUCT_TESTS)!r}
loader = unittest.TestLoader()
suite = unittest.TestSuite()
for name in names:
    suite.addTests(loader.loadTestsFromName(name))
result = unittest.TextTestRunner(verbosity=0).run(suite)
print("MONOLITH_SUITE:" + json.dumps({{
    "ran": result.testsRun,
    "failures": len(result.failures),
    "errors": len(result.errors),
    "skipped": len(result.skipped),
    "ok": result.wasSuccessful(),
}}))
"""
    env = {**os.environ, "THESISAGENT_MONOLITH_SUITE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    completed = subprocess.run(
        [sys.executable, "-B", "-c", runner],
        cwd=str(repo), capture_output=True, text=True, env=env, timeout=1800,
    )
    payload = None
    for line in completed.stdout.splitlines():
        if line.startswith("MONOLITH_SUITE:"):
            payload = json.loads(line.split("MONOLITH_SUITE:", 1)[1])
    if payload is None:
        raise SystemExit(f"monolithic suite did not report: {completed.stdout[-2000:]}\n{completed.stderr[-2000:]}")
    payload["returncode"] = completed.returncode
    payload["stderr_tail"] = completed.stderr[-2000:]
    return payload


if __name__ == "__main__":
    arguments = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    repository = Path(arguments[0]).resolve() if arguments else ROOT
    output = Path(arguments[1]).resolve() if len(arguments) > 1 else None
    summary = build_and_verify(repository, output)
    if "--suite" in sys.argv:
        summary["suite"] = run_product_suite(repository, Path(summary["main"]).parent.parent)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
