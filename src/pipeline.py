"""I1 — M02/M03: orquestación global del pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from src.m01 import run_dialogue, specify_task
from src.m02_evidence import build_evidence
from src.validation import grounding_hints, validate_proposal


def _load_project_config():
    try:
        return json.loads(Path("config/project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


_PROJECT = _load_project_config()

_DEFAULT_CONFIG = {
    "max_calls": _PROJECT.get("max_calls", 18),
    "max_seconds": _PROJECT.get("max_seconds", 180),
    "max_pairs": _PROJECT.get("max_pairs", 3),
    "min_pairs": 1,
    "model": _PROJECT.get("model", "gemini-3.1-flash-lite"),
    "project_rate_limit_candidate": _PROJECT.get(
        "project_rate_limit_candidate", {"min_request_spacing_seconds": 5}
    ),
    "corpus_path": _PROJECT.get("corpus_path", "data/documents.csv"),
    "rules_path": _PROJECT.get("rules_path", "data/grounding_rules.json"),
    "results_dir": _PROJECT.get("results_dir", "results/runs"),
}


def run_m01(request: dict, evidence: dict, *, config: dict, client, min_pairs: int = 1) -> dict:
    """Run the walking skeleton without claiming an M02 RunResult."""
    from src.m01 import run

    return run(request, evidence, config=config, client=client, min_pairs=min_pairs)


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


def _get_engine(config: dict):
    injected = config.get("data_engine")
    if injected is not None:
        return injected
    from src.data_engine import DataEngine

    corpus_path = config.get("corpus_path", "data/documents.csv")
    return DataEngine(corpus_path)


def _build_draft(task, session, evidence, turn_records=None):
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
    camel_turns = []
    if turn_records:
        for idx, tr in enumerate(turn_records):
            camel_turns.append({
                "valid": bool(tr.get("valid", False)),
                "role": tr.get("role"),
                "sequence": tr.get("sequence", idx + 1),
                "status": tr.get("status", "attempted"),
            })
    elif history:
        for idx, turn in enumerate(history):
            camel_turns.append({
                "valid": True,
                "role": getattr(turn, "role", None),
                "sequence": idx + 1,
                "status": "completed",
            })
    dialogue_text = " ".join(str(t.get("content") or "") for t in dialogue)
    methodology = (
        "Análisis de datos e IA aplicada sobre el corpus recuperado "
        f"({len(docs)} documentos) alineado al alcance: {scope}. "
        f"Evidencia del diálogo: {dialogue_text[:200]}"
    )
    plan = [{"activity": "Revisión de evidencia y propuesta", "start_week": 1, "end_week": 2}]
    alternatives = []
    if ref_ids:
        alternatives.append({
            "title": "Alternativa fundamentada en el corpus",
            "rationale": "Seleccionada a partir de los documentos recuperados.",
            "reference_ids": list(ref_ids),
        })
    camel_turn = dialogue[-1] if dialogue else None
    constraints = task.get("constraints") or {}
    return {
        "title": research_interest[:80] or "Propuesta de tesis",
        "selected": {
            "title": research_interest[:80] or "Propuesta de tesis",
            "question": research_interest,
            "objective": scope,
            "methodology": methodology,
            "data_requirements": (
                f"Datos publicos del corpus para el alcance declarado (meses={constraints.get('months', 'N/A')})."
                if constraints
                else "Datos publicos del corpus."
            ),
            "evaluation_metrics": ["completeness", "referencias validas"],
            "plan": plan,
            "reference_ids": list(ref_ids),
            "limitations": list(unknowns) + ["Propuesta preliminar sujeta a revision del asesor humano (GR007)."],
            "assumptions": ["Disponibilidad de datos publicos y alcance declarado."],
        },
        "alternatives": alternatives,
        "dialogue_turns": len(dialogue),
        "camel_turn": camel_turn,
        "camel_turns": camel_turns,
    }


def _generate_report(run_result):
    task = run_result.get("task") or {}
    evidence = run_result.get("evidence") or {}
    validation = run_result.get("validation") or {}
    draft = run_result.get("draft") or {}
    selected = (draft.get("selected") or {}) if isinstance(draft, dict) else {}
    lines = [
        "# Informe ThesisAgent AI",
        "",
        f"- Run ID: {run_result.get('run_id')}",
        f"- Estado: {run_result.get('status')}",
        f"- Llamadas LLM: {run_result.get('metrics', {}).get('llm_calls')}",
        f"- Tokens reportados: {run_result.get('tokens_reported')}",
        f"- Trace: {run_result.get('trace_path')}",
        "",
        "## Tarea",
        f"- Interés: {task.get('research_interest')}",
        f"- Alcance: {task.get('scope')}",
        "",
        "## Evidencia",
        f"- Documentos: {len(evidence.get('documents') or [])}",
        f"- Versión corpus: {evidence.get('corpus_version')}",
        "",
        "## Propuesta seleccionada",
        f"- Pregunta: {selected.get('question')}",
        f"- Objetivo: {selected.get('objective')}",
        f"- Metodología: {selected.get('methodology')}",
        f"- Referencias: {selected.get('reference_ids')}",
        "",
        "## Validación",
        f"- Estado: {validation.get('status')}",
    ]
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

    engine = _get_engine(config)
    rules = _load_rules(config.get("rules_path"))

    client = config.get("client")
    llm_calls = 0
    attempts = []
    diagnostic = None
    task = None
    session = None
    budget = None
    turn_records = []
    evidence = None

    if client is not None:
        try:
            task, budget = specify_task(request, config=config, client=client)
            if budget is not None:
                llm_calls = budget.calls
                attempts = list(budget.attempts)
                if getattr(budget, "diagnostic", None) is not None:
                    diagnostic = budget.diagnostic
            if task is not None and not task.get("clarification_questions"):
                hints = grounding_hints(task, [], rules)
                evidence = build_evidence(engine, task, grounding_hints=hints)
                result = run_dialogue(
                    request,
                    task,
                    evidence,
                    config=config,
                    client=client,
                    min_pairs=config.get("min_pairs", 1),
                    budget=budget,
                )
                task = result.get("task", task)
                session = result.get("session")
                llm_calls = result.get("llm_calls", llm_calls)
                attempts = result.get("attempts", attempts)
                diagnostic = result.get("diagnostic", diagnostic)
                turn_records = list(result.get("turn_records", []))
            elif task is not None:
                hints = grounding_hints(task, [], rules)
                evidence = build_evidence(engine, task, grounding_hints=hints)
        except Exception as exc:  # noqa: BLE001
            diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}

    validation_initial = {}
    validation_final = {}
    if task is not None:
        if evidence is None:
            hints = grounding_hints(task, [], rules)
            evidence = build_evidence(engine, task, grounding_hints=hints)
        draft = _build_draft(task, session, evidence, turn_records)
        validation_initial = validate_proposal(draft, task, evidence, rules)
        findings = validation_initial.get("findings") or []
        validation = validation_initial
        if findings:
            corr_hints = grounding_hints(task, findings, rules)
            evidence["grounding_hints"] = corr_hints
            if client is not None and session is not None:
                try:
                    corr_result = run_dialogue(
                        request,
                        task,
                        evidence,
                        config=config,
                        client=client,
                        min_pairs=config.get("min_pairs", 1),
                        budget=budget,
                    )
                    session = corr_result.get("session", session)
                    llm_calls = corr_result.get("llm_calls", llm_calls)
                    attempts = corr_result.get("attempts", attempts)
                    turn_records = turn_records + list(corr_result.get("turn_records", []))
                    draft = _build_draft(task, session, evidence, turn_records)
                except Exception as exc:  # noqa: BLE001
                    diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}
            validation_final = validate_proposal(draft, task, evidence, rules)
            validation = validation_final
        else:
            validation_final = validation_initial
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
    elif evidence.get("documents") or []:
        status = "PARTIAL"
    else:
        status = "FAILED"

    limitations = []
    if task is None:
        limitations.append("M01 no produjo TaskSpec; ejecución parcial.")
    if validation.get("status") not in (None, "PASS"):
        limitations.append(f"Validación: {validation.get('status')}")

    camel_turn = draft.get("camel_turn") if isinstance(draft, dict) else None

    trace_path = None
    results_dir = config.get("results_dir")
    if results_dir:
        try:
            rdir = Path(results_dir)
            rdir.mkdir(parents=True, exist_ok=True)
            trace_path = str(rdir / f"trace_{request.get('request_id')}.jsonl")
            turns = draft.get("camel_turns", []) if isinstance(draft, dict) else []
            with open(trace_path, "w", encoding="utf-8") as f:
                f.write(json.dumps({"event_type": "task_spec", "status": "completed"}, ensure_ascii=False) + "\n")
                f.write(
                    json.dumps(
                        {"event_type": "evidence", "documents": len(evidence.get("documents") or [])},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                f.write(
                    json.dumps(
                        {
                            "event_type": "validation.initial",
                            "status": validation_initial.get("status"),
                            "findings": validation_initial.get("findings", []),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                for t in turns:
                    f.write(
                        json.dumps(
                            {
                                "event_type": "camel.turn",
                                "valid": t["valid"],
                                "role": t["role"],
                                "sequence": t["sequence"],
                                "status": t["status"],
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                f.write(
                    json.dumps(
                        {
                            "event_type": "validation.final",
                            "status": validation_final.get("status"),
                            "findings": validation_final.get("findings", []),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                f.write(
                    json.dumps(
                        {"event_type": "run.end", "status": status, "run_id": request.get("request_id")},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        except OSError:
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
        "validation_initial": validation_initial,
        "validation_final": validation_final,
        "report": None,
        "camel_turn": camel_turn,
        "camel_turns": draft.get("camel_turns", []) if isinstance(draft, dict) else [],
        "tokens_reported": None,
        "metrics": {
            "llm_calls": llm_calls,
            "tokens_reported": None,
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
