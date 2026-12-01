"""I1 — M02/M03: orquestación global del pipeline."""

from __future__ import annotations

import json
from pathlib import Path
import time

from src.agents import CloseReason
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
    "max_sessions": _PROJECT.get("max_sessions", 2),
    "max_pairs": _PROJECT.get("max_pairs", 3),
    "corrective_max_pairs": 1,
    "min_pairs": 1,
    "model": _PROJECT.get("model", "gemini-3.1-flash-lite"),
    "project_rate_limit_candidate": _PROJECT.get(
        "project_rate_limit_candidate", {"min_request_spacing_seconds": 5}
    ),
    "corpus_path": _PROJECT.get("corpus_path", "data/documents.csv"),
    "rules_path": _PROJECT.get("rules_path", "data/grounding_rules.json"),
    "results_dir": _PROJECT.get("results_dir", "results/runs"),
}

_VALID_DIALOGUE_CLOSE_REASONS = frozenset(
    {
        CloseReason.LOCAL_CLOSE,
        CloseReason.PAIR_LIMIT,
        str(CloseReason.LOCAL_CLOSE),
        str(CloseReason.PAIR_LIMIT),
    }
)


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


def _dialogue_succeeded(session, diagnostic) -> bool:
    """Return True only when a bilateral session completed at least one pair cleanly."""
    if session is None or diagnostic is not None:
        return False
    reason = getattr(session, "reason", None)
    pairs = getattr(session, "pairs", 0)
    history = getattr(session, "history", ()) or ()
    return reason in _VALID_DIALOGUE_CLOSE_REASONS and pairs >= 1 and len(history) > 0


def _needs_correction(validation: dict) -> bool:
    if not isinstance(validation, dict):
        return False
    if validation.get("status") == "REVISE":
        return True
    findings = validation.get("findings") or []
    return any(isinstance(f, dict) and f.get("severity") == "CRITICAL" for f in findings)


def _format_camel_turns(turn_records, history, default_session_id: str) -> list[dict]:
    camel_turns: list[dict] = []
    if turn_records:
        for idx, tr in enumerate(turn_records):
            camel_turns.append(
                {
                    "valid": bool(tr.get("valid", False)),
                    "role": tr.get("role"),
                    "sequence": tr.get("sequence", idx + 1),
                    "status": tr.get("status", "attempted"),
                    "session_id": tr.get("session_id") or default_session_id,
                }
            )
    elif history:
        for idx, turn in enumerate(history):
            camel_turns.append(
                {
                    "valid": True,
                    "role": getattr(turn, "role", None),
                    "sequence": idx + 1,
                    "status": "completed",
                    "session_id": default_session_id,
                }
            )
    return camel_turns


def _empty_draft(camel_turns: list[dict] | None = None) -> dict:
    return {
        "alternatives": [],
        "selected": None,
        "dialogue_turns": 0,
        "camel_turn": None,
        "camel_turns": list(camel_turns or []),
    }


def _build_draft(task, session, evidence, turn_records=None, session_id: str = "S1"):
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
    camel_turns = _format_camel_turns(turn_records, history, session_id)
    if not dialogue:
        return _empty_draft(camel_turns)

    dialogue_text = " ".join(str(t.get("content") or "") for t in dialogue)
    methodology = (
        "Análisis de datos e IA aplicada sobre el corpus recuperado "
        f"({len(docs)} documentos) alineado al alcance: {scope}. "
        f"Evidencia del diálogo: {dialogue_text[:200]}"
    )
    plan = [{"activity": "Revisión de evidencia y propuesta", "start_week": 1, "end_week": 2}]
    alternatives = []
    if ref_ids:
        alternatives.append(
            {
                "title": "Alternativa fundamentada en el corpus",
                "rationale": "Seleccionada a partir de los documentos recuperados.",
                "reference_ids": list(ref_ids),
            }
        )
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
        f"- Sesiones: {run_result.get('metrics', {}).get('sessions')}",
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


def _sanitized_draft_snapshot(draft: dict | None) -> dict:
    """Return a JSON-serializable view of the previous draft for the corrective session."""
    if not isinstance(draft, dict):
        return {"alternatives": [], "selected": None}
    return {
        "alternatives": list(draft.get("alternatives") or []),
        "selected": dict(draft["selected"]) if isinstance(draft.get("selected"), dict) else None,
    }


def run_pipeline(request: dict, *, config: dict | None = None) -> dict:
    started_at = time.monotonic()
    config = dict(config or {})
    for key, value in _DEFAULT_CONFIG.items():
        config.setdefault(key, value)

    run_id = str(config.get("run_id") or request.get("request_id") or "RUN_UNKNOWN")
    engine = _get_engine(config)
    rules = _load_rules(config.get("rules_path"))

    trace_events: list[dict] = []

    def _emit_trace(
        *,
        stage: str,
        session_id: str | None,
        sender: str,
        receiver: str,
        event_type: str,
        summary: str,
        status: str | None,
        extra: dict | None = None,
    ) -> None:
        event = {
            "run_id": run_id,
            "seq": len(trace_events) + 1,
            "stage": stage,
            "session_id": session_id,
            "sender": sender,
            "receiver": receiver,
            "event_type": event_type,
            "summary": summary,
            "status": status,
            "elapsed_ms": int(max(0.0, (time.monotonic() - started_at) * 1000.0)),
        }
        if extra:
            event.update(extra)
        trace_events.append(event)

    def _emit_turn_records(records: list[dict], session_id: str) -> None:
        for idx, rec in enumerate(records, 1):
            role = rec.get("role") or "coordinator"
            sender = "coordinator" if role == "coordinator" else "data_analyst"
            receiver = "data_analyst" if role == "coordinator" else "coordinator"
            t_status = str(rec.get("status") or "attempted")
            valid = bool(rec.get("valid", False))
            seq_in_session = int(rec.get("sequence", idx))
            _emit_trace(
                stage="camel_dialogue",
                session_id=session_id,
                sender=sender,
                receiver=receiver,
                event_type="camel.turn",
                summary=f"Turn {seq_in_session} ({role}): status={t_status}, valid={valid}",
                status=t_status,
                extra={
                    "valid": valid,
                    "role": role,
                    "sequence": seq_in_session,
                },
            )

    client = config.get("client")
    llm_calls = 0
    attempts: list[dict] = []
    diagnostic = None
    task = None
    session = None
    budget = None
    turn_records: list[dict] = []
    evidence = None
    sessions_executed = 0
    initial_dialogue_ok = False
    final_dialogue_ok = False
    active_session_id: str | None = None

    if client is not None:
        try:
            task, budget = specify_task(request, config=config, client=client)
            if budget is not None:
                llm_calls = budget.calls
                attempts = list(budget.attempts)
                if getattr(budget, "diagnostic", None) is not None:
                    diagnostic = budget.diagnostic
            _emit_trace(
                stage="task_specification",
                session_id=None,
                sender="user_proxy",
                receiver="task_specifier",
                event_type="task_spec",
                summary=(
                    "TaskSpec generated"
                    if task is not None
                    else f"TaskSpec failed ({(diagnostic or {}).get('error_type', 'unknown')})"
                ),
                status="completed" if task is not None else "FAILED",
            )
            if task is not None:
                hints = grounding_hints(task, [], rules)
                _emit_trace(
                    stage="grounding_preventive",
                    session_id=None,
                    sender="grounding",
                    receiver="orchestrator",
                    event_type="grounding.preventive",
                    summary=f"Preventive grounding produced {len(hints)} hint(s)",
                    status="completed",
                    extra={"rule_ids": [h.get("rule_id") for h in hints if isinstance(h, dict)]},
                )
                evidence = build_evidence(engine, task, grounding_hints=hints)
                _emit_trace(
                    stage="evidence_retrieval",
                    session_id=None,
                    sender="data_engine",
                    receiver="orchestrator",
                    event_type="evidence",
                    summary=f"Retrieved {len(evidence.get('documents') or [])} document(s)",
                    status="completed",
                    extra={
                        "documents": len(evidence.get("documents") or []),
                        "corpus_version": evidence.get("corpus_version"),
                    },
                )
                if not task.get("clarification_questions"):
                    active_session_id = "S1"
                    sessions_executed = 1
                    init_config = {**config, "max_pairs": min(3, int(config.get("max_pairs", 3)))}
                    result = run_dialogue(
                        request,
                        task,
                        evidence,
                        config=init_config,
                        client=client,
                        min_pairs=config.get("min_pairs", 1),
                        budget=budget,
                        session_id="S1",
                    )
                    task = result.get("task", task)
                    session = result.get("session")
                    llm_calls = result.get("llm_calls", llm_calls)
                    attempts = result.get("attempts", attempts)
                    if result.get("diagnostic") is not None:
                        diagnostic = result.get("diagnostic")
                    s1_records = [
                        {**rec, "session_id": rec.get("session_id") or "S1"}
                        for rec in (result.get("turn_records") or [])
                    ]
                    if not s1_records and session is not None and getattr(session, "history", None):
                        s1_records = _format_camel_turns([], session.history, "S1")
                    turn_records.extend(s1_records)
                    _emit_turn_records(s1_records, "S1")
                    initial_dialogue_ok = _dialogue_succeeded(session, diagnostic)
                    final_dialogue_ok = initial_dialogue_ok
        except Exception as exc:  # noqa: BLE001
            diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}
            _emit_trace(
                stage="camel_dialogue" if active_session_id else "task_specification",
                session_id=active_session_id,
                sender="orchestrator",
                receiver="orchestrator",
                event_type="dialogue.error",
                summary=f"Pipeline stage exception: {type(exc).__name__}",
                status="FAILED",
            )
            initial_dialogue_ok = False
            final_dialogue_ok = False
    else:
        _emit_trace(
            stage="task_specification",
            session_id=None,
            sender="user_proxy",
            receiver="orchestrator",
            event_type="task_spec",
            summary="Skipped TaskSpec: no LLM client configured",
            status="skipped",
        )

    validation_initial: dict = {}
    validation_final: dict = {}
    if task is not None:
        if evidence is None:
            hints = grounding_hints(task, [], rules)
            evidence = build_evidence(engine, task, grounding_hints=hints)
            _emit_trace(
                stage="evidence_retrieval",
                session_id=None,
                sender="data_engine",
                receiver="orchestrator",
                event_type="evidence",
                summary=f"Retrieved {len(evidence.get('documents') or [])} document(s)",
                status="completed",
                extra={
                    "documents": len(evidence.get("documents") or []),
                    "corpus_version": evidence.get("corpus_version"),
                },
            )
        if task.get("clarification_questions"):
            draft = _empty_draft()
            validation = {}
            validation_initial = {}
            validation_final = {}
            _emit_trace(
                stage="validation_initial",
                session_id=None,
                sender="validation",
                receiver="orchestrator",
                event_type="validation.initial",
                summary="Clarification required; skipped proposal validation",
                status=None,
                extra={"findings": []},
            )
            _emit_trace(
                stage="validation_final",
                session_id=None,
                sender="validation",
                receiver="orchestrator",
                event_type="validation.final",
                summary="Clarification required; skipped final validation",
                status=None,
                extra={"findings": []},
            )
        else:
            if initial_dialogue_ok:
                draft = _build_draft(task, session, evidence, turn_records, session_id="S1")
            else:
                # Never fabricate a complete proposal from a failed or empty dialogue
                draft = _empty_draft(_format_camel_turns(turn_records, None, "S1"))
            validation_initial = validate_proposal(draft, task, evidence, rules)
            findings = validation_initial.get("findings") or []
            validation = validation_initial
            _emit_trace(
                stage="validation_initial",
                session_id=active_session_id or "S1",
                sender="validation",
                receiver="orchestrator",
                event_type="validation.initial",
                summary=f"Initial validation: {validation_initial.get('status')} ({len(findings)} findings)",
                status=validation_initial.get("status"),
                extra={"findings": findings},
            )

            max_sessions = int(config.get("max_sessions", 2))
            if (
                initial_dialogue_ok
                and _needs_correction(validation_initial)
                and client is not None
                and session is not None
                and sessions_executed < max_sessions
            ):
                active_session_id = "S2"
                sessions_executed += 1
                previous_draft = _sanitized_draft_snapshot(draft)
                corr_hints = grounding_hints(task, findings, rules)
                corr_evidence = {
                    **evidence,
                    "grounding_hints": corr_hints,
                    "previous_draft": previous_draft,
                    "previous_findings": list(findings),
                }
                evidence["grounding_hints"] = corr_hints
                _emit_trace(
                    stage="grounding_corrective",
                    session_id="S2",
                    sender="grounding",
                    receiver="coordinator",
                    event_type="grounding.corrective",
                    summary=f"Corrective grounding: {len(corr_hints)} hint(s) for {len(findings)} finding(s)",
                    status="completed",
                    extra={
                        "rule_ids": [h.get("rule_id") for h in corr_hints if isinstance(h, dict)],
                        "finding_codes": [f.get("code") for f in findings if isinstance(f, dict)],
                    },
                )
                corr_max_pairs = min(1, int(config.get("corrective_max_pairs", 1)))
                corr_config = {**config, "max_pairs": corr_max_pairs, "min_pairs": 1}
                corr_diagnostic = None
                try:
                    corr_result = run_dialogue(
                        request,
                        task,
                        corr_evidence,
                        config=corr_config,
                        client=client,
                        min_pairs=1,
                        budget=budget,
                        previous_draft=previous_draft,
                        previous_findings=list(findings),
                        session_id="S2",
                    )
                    corr_session = corr_result.get("session")
                    llm_calls = corr_result.get("llm_calls", llm_calls)
                    attempts = corr_result.get("attempts", attempts)
                    corr_diagnostic = corr_result.get("diagnostic")
                    if corr_diagnostic is not None:
                        diagnostic = corr_diagnostic
                    s2_records = [
                        {**rec, "session_id": rec.get("session_id") or "S2"}
                        for rec in (corr_result.get("turn_records") or [])
                    ]
                    if not s2_records and corr_session is not None and getattr(corr_session, "history", None):
                        s2_records = _format_camel_turns([], corr_session.history, "S2")
                    turn_records.extend(s2_records)
                    _emit_turn_records(s2_records, "S2")
                    final_dialogue_ok = _dialogue_succeeded(corr_session, corr_diagnostic)
                    if corr_session is not None:
                        session = corr_session
                    if final_dialogue_ok:
                        draft = _build_draft(task, session, evidence, turn_records, session_id="S2")
                    else:
                        draft["camel_turns"] = _format_camel_turns(turn_records, None, "S2")
                except Exception as exc:  # noqa: BLE001
                    diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}
                    final_dialogue_ok = False
                    _emit_trace(
                        stage="camel_dialogue",
                        session_id="S2",
                        sender="orchestrator",
                        receiver="orchestrator",
                        event_type="dialogue.error",
                        summary=f"Corrective dialogue exception: {type(exc).__name__}",
                        status="FAILED",
                    )
                validation_final = validate_proposal(draft, task, evidence, rules)
                validation = validation_final
            else:
                validation_final = validation_initial

            _emit_trace(
                stage="validation_final",
                session_id=active_session_id or "S1",
                sender="validation",
                receiver="orchestrator",
                event_type="validation.final",
                summary=f"Final validation: {validation_final.get('status')} ({len(validation_final.get('findings') or [])} findings)",
                status=validation_final.get("status"),
                extra={"findings": validation_final.get("findings", [])},
            )
    else:
        evidence = build_evidence(engine, {"retrieval_query": request.get("query", "")})
        _emit_trace(
            stage="evidence_retrieval",
            session_id=None,
            sender="data_engine",
            receiver="orchestrator",
            event_type="evidence",
            summary=f"Retrieved {len(evidence.get('documents') or [])} document(s) without TaskSpec",
            status="completed",
            extra={
                "documents": len(evidence.get("documents") or []),
                "corpus_version": evidence.get("corpus_version"),
            },
        )
        draft = _empty_draft()
        validation = {}
        _emit_trace(
            stage="validation_initial",
            session_id=None,
            sender="validation",
            receiver="orchestrator",
            event_type="validation.initial",
            summary="Skipped validation: TaskSpec missing",
            status=None,
            extra={"findings": []},
        )
        _emit_trace(
            stage="validation_final",
            session_id=None,
            sender="validation",
            receiver="orchestrator",
            event_type="validation.final",
            summary="Skipped final validation: TaskSpec missing",
            status=None,
            extra={"findings": []},
        )

    has_useful_evidence = bool(evidence.get("documents") or [])
    has_draft_selected = isinstance(draft, dict) and isinstance(draft.get("selected"), dict)
    if task is None:
        status = "PARTIAL"
        close_reason = "task_spec_missing"
    elif task.get("clarification_questions"):
        status = "NEEDS_CLARIFICATION"
        close_reason = "needs_clarification"
    elif not final_dialogue_ok:
        status = "PARTIAL" if (has_useful_evidence or has_draft_selected) else "FAILED"
        sess_reason = getattr(session, "reason", None)
        close_reason = str(sess_reason) if sess_reason is not None else (
            f"dialogue_error:{(diagnostic or {}).get('error_type', 'unknown')}"
        )
    elif validation.get("status") == "PASS" and has_draft_selected:
        status = "SUCCESS"
        close_reason = "completed"
    elif has_useful_evidence or has_draft_selected:
        status = "PARTIAL"
        close_reason = f"validation_{str(validation.get('status') or 'incomplete').lower()}"
    else:
        status = "FAILED"
        close_reason = "insufficient_evidence_and_no_draft"

    limitations = []
    if task is None:
        limitations.append("M01 no produjo TaskSpec; ejecución parcial.")
    if task is not None and not task.get("clarification_questions") and not final_dialogue_ok:
        limitations.append(
            f"El diálogo bilateral no concluyó una propuesta válida (close_reason={close_reason}); estado limitado a {status}."
        )
    if validation.get("status") not in (None, "PASS"):
        limitations.append(f"Validación: {validation.get('status')}")

    elapsed_s = round(max(0.0, time.monotonic() - started_at), 4)
    api_errors = sum(1 for a in attempts if isinstance(a, dict) and a.get("error_type") is not None)
    retries = max(0, len(attempts) - llm_calls) if attempts else 0

    _emit_trace(
        stage="pipeline",
        session_id=active_session_id,
        sender="orchestrator",
        receiver="user_proxy",
        event_type="run.end",
        summary=f"Pipeline finished with status={status} (sessions={sessions_executed}, close_reason={close_reason})",
        status=status,
        extra={
            "sessions": sessions_executed,
            "llm_calls": llm_calls,
            "close_reason": close_reason,
        },
    )

    trace_path = None
    results_dir = config.get("results_dir")
    if results_dir:
        try:
            rdir = Path(results_dir)
            rdir.mkdir(parents=True, exist_ok=True)
            trace_path = str(rdir / f"trace_{request.get('request_id')}.jsonl")
            with open(trace_path, "w", encoding="utf-8") as f:
                for evt in trace_events:
                    f.write(json.dumps(evt, ensure_ascii=False, allow_nan=False) + "\n")
        except OSError:
            trace_path = None

    camel_turn = draft.get("camel_turn") if isinstance(draft, dict) else None
    run_result = {
        "run_id": run_id,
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
            "elapsed_s": elapsed_s,
            "llm_calls": llm_calls,
            "tokens_reported": None,
            "sessions": sessions_executed,
            "retries": retries,
            "api_errors": api_errors,
            "close_reason": close_reason,
            "max_calls": config.get("max_calls"),
            "max_seconds": config.get("max_seconds"),
            "max_sessions": config.get("max_sessions"),
            "max_pairs": config.get("max_pairs"),
            "corrective_max_pairs": min(1, int(config.get("corrective_max_pairs", 1))),
        },
        "limitations": limitations,
        "trace_path": trace_path,
        "attempts": attempts,
        "diagnostic": diagnostic,
    }
    run_result["report"] = _generate_report(run_result)
    return run_result
