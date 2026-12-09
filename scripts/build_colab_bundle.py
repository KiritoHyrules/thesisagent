"""Build ThesisAgent_Colab.zip with only authorized public analytical files.

The allowlist is explicit: no .venv, .git, holdout, ledger, private results or
delivery packages. The notebook validates the archive paths before extracting.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "dist" / "ThesisAgent_Colab.zip"
PREFIX = "ThesisAgent_Colab"

ALLOWLIST = (
    "notebooks/ThesisAgent_Analitica_CRISP_MLQ.ipynb",
    "notebooks/GUIA_COLAB.md",
    "notebooks/requirements-analytic.txt",
    "config/project.json",
    "data/documents.csv",
    "data/research_lines.csv",
    "data/source_manifest.json",
    "data/document_provenance.json",
    "data/grounding_rules.json",
    "data/sample_documents.csv",
    "evaluation/cases_dev.csv",
    "results/i2/scope_exclusions.json",
    "results/i2/deduplication.json",
    "results/i2/relevance_development/judgments_farid.json",
    "results/integration/integration_evidence.json",
    "results/integration/integration_manifest.json",
    "results/qa/risks.csv",
    "results/v03/automatic_aggregate.json",
    "results/v03/freeze_public_metadata.json",
    "results/v03/README.md",
    "src/agents.py",
    "src/data_engine.py",
    "src/evaluation.py",
    "src/grounding_agent.py",
    "src/local_explore.py",
    "src/m01.py",
    "src/m02_evidence.py",
    "src/m03.py",
    "src/operation.py",
    "src/pipeline.py",
    "src/request_adapter.py",
    "src/research_lines.py",
    "src/validation.py",
    "src/__init__.py",
)


def build(out: Path = OUT) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    missing = [relative for relative in ALLOWLIST if not (ROOT / relative).is_file()]
    if missing:
        raise SystemExit(f"missing allowlisted files: {missing}")
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for relative in ALLOWLIST:
            path = ROOT / relative
            bundle.write(path, f"{PREFIX}/{relative}")
    with zipfile.ZipFile(out) as bundle:
        for member in bundle.infolist():
            parts = Path(member.filename).parts
            if Path(member.filename).is_absolute() or ".." in parts:
                raise SystemExit(f"unsafe entry: {member.filename}")
            if member.file_size > 200 * 1024 * 1024:
                raise SystemExit(f"oversized entry: {member.filename}")
            if any(part in {"holdout", ".git", ".venv", "private"} for part in parts):
                raise SystemExit(f"forbidden entry: {member.filename}")
    report = {
        "path": str(out),
        "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "bytes": out.stat().st_size,
        "files": len(ALLOWLIST),
    }
    (out.parent / "colab_bundle_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))
