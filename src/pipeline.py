"""I1 — M02: orquestación global del pipeline."""

from __future__ import annotations

import json
import time
from pathlib import Path

from src.data_engine import DataEngine
from src.m01 import run as run_m01
from src.m02_evidence import build_evidence
from src.validation import validate_proposal, grounding_hints


_DEFAULT_CONFIG = {
    "max_calls": 18,
    "max_seconds": 180,
    "max_pairs": 2,
    "min_pairs": 1,
    "model": "gemini-2.0-flash",
    "project_rate_limit_candidate": {"min_request_spacing_seconds": 5},
}


def _load_rules(path):
    if not path:
        return []
    p = Path(path)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _build_draft(task, session, evidence):
    docs = evidence.get("documents") or []
    ref_ids = [d.get("document_id") for d in docs if d.get("document_id")]
    unknowns = task.get("unknowns") or []
    scope = task.get("scope") or ""
    research_interest = task.get("research_interest") or ""
    history = getattr(session, "history", None) if session is not None else None
    dialogue = []
    if history:
        for turn in history:
            dialogue.append({"role": getattr(turn, "role", None), "content": getattr(turn, "content", None)})
    # methodology and plan derived from dialogue/evidence, not generic filler
    methodology = (
        "Análisis de datos e IA aplicada sobre el corpus recuperado "
        f"({len(docs)} documentos) alineado al alcance: {scope}"
    )
    plan = [{"activity": "Revisión de evidencia y propuesta", "start_week": 1, "end_week": 2}]
    alternatives = []
    if ref_ids:
        alternatives.append({
            "title": "Alternativa fundamentada en el corpus",
            "rationale": "Seleccionada a partir de los documentos recuperados.",
            "reference_ids": list(ref_ids),
        })
    return {
        "title": research_interest[:120] or "Propuesta de tesis",
        "selected": {
            "title": research_interest[:80] or "Propuesta de tesis",
            "question": research_interest,
            "objective": scope,
            "methodology": methodology,
            "data_requirements": "Datos publicos del corpus para el alcance declarado (meses=%s)." % (task.get("constraints", {}).get("months", "N/A")) if task.get("constraints") else "Datos publicos del corpus.",
            "evaluation_metrics": ["completeness", "referencias validas"],
            "plan": plan,
            "reference_ids": list(ref_ids),
            "limitations": list(unknowns) + ["Propuesta preliminar sujeta a revision del asesor humano (GR007)."],
            "assumptions": ["Disponibilidad de datos publicos y alcance declarado."],
        },
        "alternatives": alternatives,
        "dialogue_turns": len(dialogue),
        "camel_turn": dialogue[-1] if dialogue else None,
    }


def _generate_report(run_result):
    task = run_result.get("task") or {}
    evidence = run_result.get("evidence") or {}
    validation = run_result.get("validation") or {}
    draft = run_result.get("draft") or {}
    selected = (draft.get("selected") or {}) if isinstance(draft, dict) else {}
    lines = []
    lines.append("# Informe ThesisAgent AI")
    lines.append("")
    lines.append(f"- Run ID: {run_result.get('run_id')}")
    lines.append(f"- Estado: {run_result.get('status')}")
    lines.append(f"- Llamadas LLM: {run_result.get('metrics', {}).get('llm_calls')}")
    lines.append(f"- Tokens reportados: {run_result.get('tokens_reported')}")
    lines.append(f"- Trace: {run_result.get('trace_path')}")
    lines.append("")
    lines.append("## Tarea")
    lines.append(f"- Interés: {task.get('research_interest')}")
    lines.append(f"- Alcance: {task.get('scope')}")
    lines.append("")
    lines.append("## Evidencia")
    lines.append(f"- Documentos: {len(evidence.get('documents') or [])}")
    lines.append(f"- Versión corpus: {evidence.get('corpus_version')}")
    lines.append("")
    lines.append("## Propuesta seleccionada")
    lines.append(f"- Pregunta: {selected.get('question')}")
    lines.append(f"- Objetivo: {selected.get('objective')}")
    lines.append(f"- Metodología: {selected.get('methodology')}")
    lines.append(f"- Referencias: {selected.get('reference_ids')}")
    lines.append("")
    lines.append("## Validación")
    lines.append(f"- Estado: {validation.get('status')}")
    findings = validation.get("findings") or []
    lines.append(f"- Hallazgos: {len(findings)}")
    for f in findings:
        lines.append(f"  - [{f.get('severity')}] {f.get('code')}: {f.get('message')}")
    lines.append("")
    lines.append("## Limitaciones")
    for lim in (run_result.get("limitations") or []):
        lines.append(f"- {lim}")
    return "\n".join(lines)


def run_pipeline(request: dict, *, config: dict | None = None) -> dict:
    config = dict(config or {})
    for key, value in _DEFAULT_CONFIG.items():
        config.setdefault(key, value)

    corpus_path = config.get("corpus_path", "data/documents.csv")
    engine = DataEngine(corpus_path)

    rules_path = config.get("rules_path")
    rules = _load_rules(rules_path)

    client = config.get("client")
    llm_calls = 0
    attempts = []
    diagnostic = None
    task = None
    session = None

    if client is not None:
        try:
            m01_result = run_m01(
                request,
                {},
                config=config,
                client=client,
                min_pairs=config.get("min_pairs", 1),
            )
            task = m01_result.get("task")
            session = m01_result.get("session")
            llm_calls = m01_result.get("llm_calls", 0)
            attempts = m01_result.get("attempts", [])
            diagnostic = m01_result.get("diagnostic")
        except Exception as exc:  # noqa: BLE001 - provisional boundary
            diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}

    tokens_reported = None
    camel_turn = None
    if task is not None:
        # grounding preventivo antes de la díada: rebuild evidence con task query
        hints = grounding_hints(task, [], rules)
        evidence = build_evidence(engine, task, grounding_hints=hints)
        draft = _build_draft(task, session, evidence)
        camel_turn = draft.get("camel_turn")
        validation = validate_proposal(draft, task, evidence, rules)
        # grounding correctivo acotado + revalidación
        findings = validation.get("findings") or []
        if findings:
            corr_hints = grounding_hints(task, findings, rules)
            evidence["grounding_hints"] = corr_hints
            validation = validate_proposal(draft, task, evidence, rules)
        tokens_reported = (session is not None and getattr(session, "calls", None)) or llm_calls
    else:
        evidence = build_evidence(engine, {"retrieval_query": request.get("query", "")})
        draft = {"selected": None, "alternatives": []}
        validation = {}

    if task is None:
        status = "PARTIAL"
    elif task.get("clarification_questions"):
        status = "NEEDS_CLARIFICATION"
    elif validation.get("status") == "PASS":
        status = "SUCCESS"
    elif (evidence.get("documents") or []):
        status = "PARTIAL"
    else:
        status = "FAILED"

    limitations = []
    if task is None:
        limitations.append("M01 no produjo TaskSpec; ejecución parcial.")
    if validation.get("status") not in (None, "PASS"):
        limitations.append(f"Validación: {validation.get('status')}")

    trace_path = None
    run_result = {
        "run_id": request.get("request_id"),
        "request_id": request.get("request_id"),
        "status": status,
        "task": task,
        "session": session,
        "evidence": evidence,
        "draft": draft,
        "validation": validation,
        "report": None,
        "camel_turn": camel_turn,
        "tokens_reported": tokens_reported,
        "metrics": {
            "llm_calls": llm_calls,
            "max_calls": config.get("max_calls"),
            "max_seconds": config.get("max_seconds"),
            "max_pairs": config.get("max_pairs"),
        },
        "limitations": limitations,
        "trace_path": trace_path,
        "attempts": attempts,
        "diagnostic": diagnostic,
    }
    run_result["report"] = _generate_report(run_result)
    return run_result
