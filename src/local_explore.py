"""Deterministic local exploration without any LLM (CF-03.6, O08).

Reuses the same ``DataEngine``/``build_evidence`` as the pipeline, never creates
a client, TaskSpec, proposal or verdict. The notebook imports this same function.
"""

from __future__ import annotations

from pathlib import Path

from src.m02_evidence import build_evidence
from src.request_adapter import RequestValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = PROJECT_ROOT / "data" / "documents.csv"
DEFAULT_LINES = PROJECT_ROOT / "data" / "research_lines.csv"
MAX_QUERY_BYTES = 16 * 1024

LOCAL_LABEL = "Solo recuperación documental · sin llamadas al LLM · no genera propuesta ni dictamen"


def _default_engine():
    from src.data_engine import DataEngine

    return DataEngine(str(DEFAULT_CORPUS))


def _default_lines():
    from src.research_lines import ResearchLinesError, load_research_inventory

    try:
        return load_research_inventory(DEFAULT_LINES), None
    except (OSError, ResearchLinesError) as exc:
        return [], getattr(exc, "reason", type(exc).__name__)


def explore(query, *, engine=None, k: int = 5, research_lines=None, lines_path=None) -> dict:
    """Return real documents, statistics and labeled limitations for one query."""
    if not isinstance(query, str) or not query.strip():
        raise RequestValidationError("query", "describe el interés de investigación")
    if len(query.encode("utf-8")) > MAX_QUERY_BYTES:
        raise RequestValidationError("query", "no debe superar 16 KiB en UTF-8")
    engine = engine if engine is not None else _default_engine()
    if research_lines is None:
        if lines_path is not None:
            from src.research_lines import ResearchLinesError, load_research_inventory

            try:
                research_lines, lines_error = load_research_inventory(lines_path), None
            except (OSError, ResearchLinesError) as exc:
                research_lines, lines_error = [], getattr(exc, "reason", type(exc).__name__)
        else:
            research_lines, lines_error = _default_lines()
    else:
        lines_error = None
    task = {"retrieval_query": query}
    pack = build_evidence(engine, task, research_lines=research_lines)
    if k != 5:
        pack["documents"] = engine.retrieve(query, k=max(1, min(5, int(k))))
    documents = pack.get("documents") or []
    limitations = [
        "Solo recuperación documental local: no hay diálogo, propuesta, validación ni dictamen.",
        "La similitud léxica no mide pertinencia ni calidad científica.",
        "Los enlaces no se verifican en tiempo real; se abren solo por acción del usuario.",
    ]
    if not documents:
        limitations.append("Sin coincidencias léxicas para esta consulta; no se inventaron antecedentes.")
    if not research_lines:
        limitations.append(
            "Líneas de investigación preliminares no disponibles"
            + (f" (motivo: {lines_error})." if lines_error else ".")
        )
    return {
        "mode": "local_retrieval",
        "label": LOCAL_LABEL,
        "status": "PARTIAL",
        "close_reason": "local_exploration",
        "query": query,
        "task": None,
        "evidence": pack,
        "documents": documents,
        "statistics": pack.get("statistics") or {},
        "research_lines": list(research_lines),
        "draft": {"alternatives": [], "selected": None},
        "validation": None,
        "sessions": 0,
        "llm_calls": 0,
        "corpus_version": pack.get("corpus_version"),
        "limitations": limitations,
    }


def export_markdown(result: dict) -> str:
    """Exportable antecedents report, clearly not a validated proposal."""
    evidence = result.get("evidence") or {}
    statistics = result.get("statistics") or {}
    documents = result.get("documents") or []
    lines = [
        "# Antecedentes documentales (sin IA generativa)",
        "",
        f"- Consulta: {result.get('query')}",
        f"- Estado: {result.get('label')}",
        f"- Versión del corpus: {result.get('corpus_version')}",
        f"- Documentos recuperados: {len(documents)}",
        "",
        "## Documentos recuperados",
    ]
    if documents:
        for index, doc in enumerate(documents, 1):
            lines.append(
                f"{index}. [{doc.get('document_id')}] {doc.get('title')} "
                f"({doc.get('year')}) — score {doc.get('score')} — {doc.get('url')}"
            )
    else:
        lines.append("- Sin coincidencias léxicas; no se inventaron antecedentes.")
    lines.extend(
        [
            "",
            "## Estadísticas del corpus y de la consulta",
            f"- Corpus: {statistics.get('corpus')}",
            f"- Consulta: {statistics.get('topic')}",
            "",
            "## Limitaciones",
        ]
    )
    lines.extend(f"- {item}" for item in (result.get("limitations") or []))
    lines.extend(
        [
            "",
            "> Este informe contiene antecedentes recuperados del corpus autorizado. "
            "No es una propuesta de tesis, no incluye dictamen y no sustituye la revisión humana.",
        ]
    )
    return "\n".join(lines)


def evidence_pack_for_notebook(query, *, engine=None):
    """Notebook entry point: same ranking and statistics, no LLM, no ledger."""
    return explore(query, engine=engine)
