"""I1 — M02/M03: orquestación global del pipeline multiagente con seis roles observables."""

from __future__ import annotations

import json
from pathlib import Path
import re
import time
import unicodedata
from typing import Any

from src.agents import CloseReason
from src.m01 import audit_proposal, run_dialogue, semantic_audit_diagnostic, specify_task
from src.m02_evidence import build_evidence
from src.validation import grounding_hints, merge_llm_review, validate_proposal
from src.identifiers import split_reference_ids


M02_FUNCTIONAL_ROLES = (
    "task_specifier",
    "grounding",
    "coordinator",
    "data_analyst",
    "validation",
    "report_generator",
)
M02_ALL_ROLES = ("user_proxy", *M02_FUNCTIONAL_ROLES)

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_project_config():
    try:
        return json.loads((_PROJECT_ROOT / "config" / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {}


def _safe_trace_stem(run_id: object) -> str:
    """Return a filename-safe stem so a request id can never escape the results directory."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", str(run_id or "RUN_UNKNOWN")).strip("._-")
    return (stem or "RUN_UNKNOWN")[:120]


def _write_trace_atomically(trace_path: str, events: list[dict]) -> None:
    """Write every event to a sibling temp file and replace the target in one step."""
    target = Path(trace_path)
    tmp = target.with_name(f".{target.name}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            for event in events:
                handle.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
        tmp.replace(target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


_PROJECT = _load_project_config()


def _resolve_config_path(value):
    path = Path(value)
    return path if path.is_absolute() else _PROJECT_ROOT / path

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
    "lines_path": _PROJECT.get("lines_path", "data/research_lines.csv"),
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

_NON_PROPOSAL_PATTERNS = (
    r"\bno\s+(?:se\s+)?elabor[eóo]\b",
    r"\bno\s+elaboramos\b",
    r"\bsin\s+elaborar\b",
    r"\bsin\s+propuesta\b",
    r"\bni\s+(?:una\s+)?propuesta\b",
    r"\bno\s+(?:se\s+)?formul[eóo]\b",
    r"\bno\s+(?:es\s+posible|puedo|podemos)\s+(?:elaborar|formular|proponer)\b",
    r"\bno\s+incluye\s+propuesta\b",
    r"\bno\s+hay\s+propuesta\b",
)

_NO_SCHEDULE_PATTERNS = (
    r"\bsin\s+cronograma\b",
    r"\bni\s+(?:un\s+)?cronograma\b",
    r"\bno\s+(?:se\s+)?elabor[eóo]\s+(?:un\s+)?cronograma\b",
    r"\bno\s+incluye\s+cronograma\b",
    r"\bcronograma\s+no\s+elaborado\b",
)

_INSUFFICIENT_COVERAGE_PATTERNS = (
    r"\bevidencia\s+insuficiente\b",
    r"\bcobertura\s+insuficiente\b",
    r"\bfuera\s+del?\s+alcance\s+del?\s+corpus\b",
    r"\bno\s+(?:existe|hay)\s+evidencia\s+pertinente\b",
    r"\bning[uú]n\s+documento\s+pertinente\b",
)

_PROPOSAL_TOP_KEYS = frozenset(
    {
        "question",
        "objective",
        "methodology",
        "data_requirements",
        "evaluation_metrics",
        "plan",
    }
)

_DOC_ID_RE = re.compile(r"\bD(?:[0-9]{4,}|[0-9a-fA-F]{8,})\b")
_LINE_ID_RE = re.compile(r"\bL[0-9a-fA-F]{6,}\b")


class _M02Roles:
    """Dispatch role work and record activity separately from trace notifications."""

    def __init__(self) -> None:
        self.exchanges: list[dict[str, Any]] = []
        self._active: set[str] = set()
        self._backends: dict[str, str] = {}
        self._counts: dict[str, dict[str, int]] = {
            role: {"sent": 0, "received": 0} for role in M02_ALL_ROLES
        }

    def set_backend(self, role: str, backend: str) -> None:
        """Record the backend actually exercised for a role in this run."""
        if role in M02_ALL_ROLES:
            self._backends[role] = backend

    def execute(self, role, handler, *args, **kwargs):
        output = handler(*args, **kwargs)
        self._active.add(role)
        return output

    def observe_turn(self, turn):
        if turn.get("valid") is True:
            self._active.add("data_analyst" if turn.get("role") == "analyst" else "coordinator")

    def record_exchange(
        self,
        *,
        sender: str,
        receiver: str,
        stage: str,
        event_type: str,
        summary: str,
        status: str | None,
        session_id: str | None = None,
    ) -> None:
        if sender in self._counts:
            self._counts[sender]["sent"] += 1
        if receiver in self._counts:
            self._counts[receiver]["received"] += 1
        self.exchanges.append(
            {
                "seq": len(self.exchanges) + 1,
                "stage": stage,
                "session_id": session_id,
                "sender": sender,
                "receiver": receiver,
                "event_type": event_type,
                "summary": summary,
                "status": status,
            }
        )

    def dispatch_evidence(
        self,
        engine: Any,
        task: dict,
        *,
        research_lines: list[dict] | None = None,
        grounding_hints_list: list[dict] | None = None,
    ) -> dict:
        """Execute authorized DataEngine retrieval via user_proxy (code_execution_config=False)."""
        return self.execute(
            "user_proxy",
            build_evidence,
            engine,
            task,
            research_lines=research_lines or (),
            grounding_hints=grounding_hints_list or (),
        )

    def snapshot(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for role in M02_ALL_ROLES:
            counts = self._counts[role]
            out[role] = {
                "role": role,
                "kind": "proxy" if role == "user_proxy" else "functional",
                "backend": self._backends.get(role) or (
                    "autogen" if role in {"coordinator", "data_analyst"}
                    else "camel" if role in {"task_specifier", "validation"}
                    else "local_protocol"
                ),
                "code_execution_config": False,
                "sent": counts["sent"],
                "received": counts["received"],
                "active": role in self._active,
            }
        return out


def run_m01(request: dict, evidence: dict, *, config: dict, client, min_pairs: int = 1) -> dict:
    """Run the walking skeleton without claiming an M02 RunResult."""
    from src.m01 import run

    return run(request, evidence, config=config, client=client, min_pairs=min_pairs)


def _load_rules(path):
    if not path:
        return []
    p = _resolve_config_path(path)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _load_research_lines(path):
    """Load the preliminary FIIS inventory without inventing entries when unavailable."""
    if not path:
        return [], None
    try:
        from src.research_lines import load_research_inventory

        return load_research_inventory(_resolve_config_path(path)), None
    except Exception as exc:  # noqa: BLE001
        reason = getattr(exc, "reason", type(exc).__name__)
        return [], str(reason)


def _get_engine(config: dict):
    injected = config.get("data_engine")
    if injected is not None:
        return injected
    from src.data_engine import DataEngine

    corpus_path = _resolve_config_path(config.get("corpus_path", "data/documents.csv"))
    return DataEngine(str(corpus_path))


def _corrective_brief(findings) -> str:
    """Deterministic, human-readable transfer of every finding (code + action)."""
    lines = []
    for finding in findings or []:
        if not isinstance(finding, dict):
            continue
        lines.append(
            "- [{severity}] {code} ({field}): {message} Acción: {action}".format(
                severity=finding.get("severity") or "INFO",
                code=finding.get("code") or "UNKNOWN",
                field=finding.get("field") or "general",
                message=(finding.get("message") or "").strip(),
                action=(finding.get("action") or "").strip() or "sin acción declarada",
            )
        )
    return "\n".join(lines)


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


def _semantic_pending_findings(initial: dict, final: dict) -> list[dict]:
    """Preserve initial semantic findings when S2 or its final audit did not conclude."""
    initial_findings = [
        f for f in (initial.get("findings") or [])
        if isinstance(f, dict) and f.get("source") == "semantic"
    ]
    final_findings = [f for f in (final.get("findings") or []) if isinstance(f, dict)]
    final_keys = {(f.get("code"), f.get("field")) for f in final_findings}
    pending: list[dict] = []
    for finding in initial_findings:
        if (finding.get("code"), finding.get("field")) in final_keys:
            continue
        item = dict(finding)
        item["pending"] = True
        item["resolution"] = "pending"
        pending.append(item)
    if pending:
        pending.append(
            {
                "code": "SEMANTIC_REVIEW_PENDING",
                "severity": "WARNING",
                "field": "validation",
                "message": (
                    "La sesión correctiva S2 no concluyó o no produjo una auditoría semántica final; "
                    "los hallazgos semánticos iniciales quedan pendientes de verificación, no resueltos."
                ),
                "reference_ids": [],
                "rule_ids": [],
                "action": (
                    "Revisar y resolver cada hallazgo pendiente en una nueva ejecución autorizada; "
                    "no interpretar su ausencia como resolución."
                ),
                "source": "deterministic",
                "pending": True,
                "resolution": "pending",
            }
        )
    return pending


def _status_from_findings(findings: list[dict], checks: dict) -> str:
    if checks.get("evidence_non_empty") is False or any(
        isinstance(f, dict) and f.get("code") == "EMPTY_EVIDENCE" for f in findings
    ):
        return "INSUFFICIENT"
    if any(
        isinstance(f, dict)
        and (f.get("severity") == "CRITICAL" or f.get("pending") is True
             or f.get("code") == "SEMANTIC_REVIEW_PENDING")
        for f in findings
    ):
        return "REVISE"
    return "PASS"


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


def _empty_draft(
    camel_turns: list[dict] | None = None,
    *,
    dialogue_turns: int = 0,
    camel_turn: dict | None = None,
    alternatives: list[dict] | None = None,
    status_hint: str | None = None,
) -> dict:
    draft = {
        "alternatives": list(alternatives or []),
        "selected": None,
        "dialogue_turns": dialogue_turns,
        "camel_turn": camel_turn,
        "camel_turns": list(camel_turns or []),
    }
    if status_hint:
        draft["status_hint"] = status_hint
    return draft


def _normalize_plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.split())


def _strip_analyst_wrapper(content: str) -> str:
    text = content.strip()
    if re.match(r"^[ \t]*Solution:\s*", text):
        text = re.sub(r"^[ \t]*Solution:\s*", "", text, count=1)
    if re.search(r"\n[ \t]*Next request\.\s*$", text):
        text = re.sub(r"\n[ \t]*Next request\.\s*$", "", text, count=1)
    elif text.endswith("Next request."):
        text = text[: -len("Next request.")].rstrip()
    return text.strip()


def _extract_json_dicts(text: str) -> list[dict[str, Any]]:
    cleaned = re.sub(r"```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    cleaned = cleaned.replace("```", "")
    decoder = json.JSONDecoder()
    found: list[dict[str, Any]] = []
    idx = 0
    while True:
        brace = cleaned.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(cleaned, brace)
            if isinstance(obj, dict):
                found.append(obj)
            idx = max(brace + 1, end)
        except ValueError:
            idx = brace + 1
    return found


def _coerce_str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if isinstance(x, (str, int, float)) and not isinstance(x, bool) and str(x).strip()]
    if isinstance(value, str) and value.strip():
        parts = [p.strip() for p in re.split(r"[;,]\s*|\n+", value) if p.strip()]
        return parts
    return []


def _sanitize_alternatives(raw_alternatives: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_alternatives, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_alternatives:
        if isinstance(item, dict):
            doc_refs, line_refs = split_reference_ids(_coerce_str_list(item.get("reference_ids")))
            out.append(
                {
                    "title": item.get("title"),
                    "rationale": item.get("rationale"),
                    "reference_ids": doc_refs,
                    "research_line_ids": line_refs,
                }
            )
    return out


def _has_substantive_value(val: Any) -> bool:
    if isinstance(val, str):
        norm = _normalize_plain(val)
        return bool(norm) and norm not in {"null", "none", "n/a", "na", "tbd", "todo", "pendiente", "-", "..."}
    if isinstance(val, list):
        return any(_has_substantive_value(x) for x in val)
    if isinstance(val, dict):
        return any(_has_substantive_value(v) for v in val.values())
    return False


def _parse_plan_from_text(plan_text: str) -> list[dict[str, Any]]:
    """Extract explicit weekly milestones written by the analyst (never invent weeks)."""
    if not plan_text.strip():
        return []
    items: list[dict[str, Any]] = []
    pattern = re.compile(
        r"(?:semanas?|weeks?)\s*(\d+)\s*(?:[-–—a]|to)\s*(\d+)\s*[:\-–]\s*([^\n;]+)",
        flags=re.IGNORECASE,
    )
    for match in pattern.finditer(plan_text):
        start_w = int(match.group(1))
        end_w = int(match.group(2))
        activity = match.group(3).strip()
        if activity:
            items.append({"activity": activity, "start_week": start_w, "end_week": end_w})
    if items:
        return items
    single_pat = re.compile(
        r"(?:semana|week)\s*(\d+)\s*[:\-–]\s*([^\n;]+)",
        flags=re.IGNORECASE,
    )
    for match in single_pat.finditer(plan_text):
        wk = int(match.group(1))
        activity = match.group(2).strip()
        if activity:
            items.append({"activity": activity, "start_week": wk, "end_week": wk})
    return items


def _extract_labeled_sections_proposal(analyst_bodies: list[str]) -> tuple[dict[str, Any] | None, str | None]:
    """Extract a proposal ONLY when the analyst explicitly wrote structured labeled fields."""
    combined = "\n".join(analyst_bodies).strip()
    if not combined:
        return None, "NO_PROPOSAL"

    if any(re.search(p, combined, flags=re.IGNORECASE) for p in _INSUFFICIENT_COVERAGE_PATTERNS):
        if any(re.search(p, combined, flags=re.IGNORECASE) for p in _NON_PROPOSAL_PATTERNS):
            return None, "INSUFFICIENT"

    if any(re.search(p, combined, flags=re.IGNORECASE) for p in _NON_PROPOSAL_PATTERNS):
        return None, "NO_PROPOSAL"

    header_Specs = (
        ("title", r"(?:t[ií]tulo|title)"),
        ("question", r"(?:pregunta(?:\s+de\s+investigaci[oó]n)?|research\s+question|question)"),
        ("objective", r"(?:objetivo(?:\s+general)?|objective)"),
        ("methodology", r"(?:metodolog[ií]a|m[eé]todo|methodology)"),
        ("data_requirements", r"(?:requisitos?\s+de\s+datos|datos(?:\s+requeridos)?|data[_\s]+requirements)"),
        ("evaluation_metrics", r"(?:m[eé]tricas?(?:\s+de\s+evaluaci[oó]n)?|evaluation[_\s]+metrics)"),
        ("plan", r"(?:cronograma|plan(?:\s+semanal|\s+de\s+trabajo)?)"),
        ("reference_ids", r"(?:referencias?|citas?|reference[_\s]+ids)"),
        ("limitations", r"(?:limitaciones?|limitations?)"),
        ("assumptions", r"(?:supuestos?|assumptions?)"),
    )
    label_union = "|".join(f"(?P<{name}>{pat})" for name, pat in header_Specs)
    heading_re = re.compile(
        rf"^[ \t]*(?:[-*•]|\d+\.)?[ \t]*\**({label_union})\**[ \t]*:[ \t]*",
        flags=re.IGNORECASE | re.MULTILINE,
    )
    matches = list(heading_re.finditer(combined))
    if not matches:
        if any(re.search(p, combined, flags=re.IGNORECASE) for p in _INSUFFICIENT_COVERAGE_PATTERNS):
            return None, "INSUFFICIENT"
        return None, "NO_PROPOSAL"

    extracted_raw: dict[str, str] = {}
    for i, match in enumerate(matches):
        field_name = next((name for name, _ in header_Specs if match.group(name) is not None), None)
        if field_name is None:
            continue
        start = match.end()
        end = matches[i + 1].start() if (i + 1) < len(matches) else len(combined)
        val = combined[start:end].strip()
        if val:
            extracted_raw[field_name] = val

    core_count = sum(
        1
        for key in ("question", "objective", "methodology", "data_requirements", "evaluation_metrics", "plan")
        if _has_substantive_value(extracted_raw.get(key))
    )
    if core_count < 2:
        if any(re.search(p, combined, flags=re.IGNORECASE) for p in _INSUFFICIENT_COVERAGE_PATTERNS):
            return None, "INSUFFICIENT"
        return None, "NO_PROPOSAL"

    no_schedule = any(re.search(p, combined, flags=re.IGNORECASE) for p in _NO_SCHEDULE_PATTERNS)
    plan_items = [] if no_schedule else _parse_plan_from_text(extracted_raw.get("plan", ""))
    ref_source = extracted_raw.get("reference_ids", "")
    ref_ids = sorted(set(_DOC_ID_RE.findall(ref_source))) if ref_source else sorted(set(_DOC_ID_RE.findall(combined)))
    line_ids = sorted(set(_LINE_ID_RE.findall(ref_source if ref_source else combined)))

    selected = {
        "title": extracted_raw.get("title"),
        "question": extracted_raw.get("question"),
        "objective": extracted_raw.get("objective"),
        "methodology": extracted_raw.get("methodology"),
        "data_requirements": extracted_raw.get("data_requirements"),
        "evaluation_metrics": _coerce_str_list(extracted_raw.get("evaluation_metrics")),
        "plan": plan_items,
        "reference_ids": ref_ids,
        "research_line_ids": line_ids,
        "limitations": _coerce_str_list(extracted_raw.get("limitations")),
        "assumptions": _coerce_str_list(extracted_raw.get("assumptions")),
    }
    return {"alternatives": [], "selected": selected}, "PROPOSAL"


def _extract_json_proposal(analyst_bodies: list[str]) -> tuple[dict[str, Any] | None, str | None, bool]:
    """Extract structured JSON DraftProposal from analyst turns without inventing missing fields.

    Returns `(proposal_dict_or_none, status_hint, matched_json_envelope)`.
    """
    for body in reversed(analyst_bodies):
        json_dicts = _extract_json_dicts(body)
        for parsed in reversed(json_dicts):
            if set(parsed.keys()) <= {"tool_request"}:
                continue
            envelope = parsed.get("draft") if isinstance(parsed.get("draft"), dict) else parsed
            has_envelope_keys = (
                "selected" in envelope
                or "alternatives" in envelope
                or "status_hint" in parsed
                or "status_hint" in envelope
                or bool(_PROPOSAL_TOP_KEYS & set(envelope.keys()))
            )
            if not has_envelope_keys:
                continue

            hint_raw = str(parsed.get("status_hint") or envelope.get("status_hint") or "").strip().upper()
            alternatives = _sanitize_alternatives(envelope.get("alternatives"))
            top_limitations = _coerce_str_list(parsed.get("limitations"))

            if hint_raw == "INSUFFICIENT":
                return {"alternatives": alternatives, "selected": None}, "INSUFFICIENT", True

            if "selected" in envelope and envelope["selected"] is None:
                return {"alternatives": alternatives, "selected": None}, (hint_raw or "NO_PROPOSAL"), True

            raw_sel = envelope.get("selected") if "selected" in envelope else envelope
            if not isinstance(raw_sel, dict):
                return {"alternatives": alternatives, "selected": None}, "NO_PROPOSAL", True

            substantive_any = any(
                _has_substantive_value(raw_sel.get(k))
                for k in (
                    "title",
                    "question",
                    "objective",
                    "methodology",
                    "data_requirements",
                    "evaluation_metrics",
                    "plan",
                    "reference_ids",
                )
            )
            if not substantive_any:
                return {"alternatives": alternatives, "selected": None}, "NO_PROPOSAL", True

            raw_metrics = raw_sel.get("evaluation_metrics")
            metrics_list = (
                [str(m).strip() for m in raw_metrics if _has_substantive_value(m)]
                if isinstance(raw_metrics, list)
                else (_coerce_str_list(raw_metrics) if isinstance(raw_metrics, str) else [])
            )
            raw_plan = raw_sel.get("plan")
            plan_list = list(raw_plan) if isinstance(raw_plan, list) else []
            raw_refs = raw_sel.get("reference_ids")
            refs_list = _coerce_str_list(raw_refs) if isinstance(raw_refs, (list, str)) else []
            doc_refs, line_refs = split_reference_ids(refs_list)
            sel_limitations = _coerce_str_list(raw_sel.get("limitations")) or top_limitations
            sel_assumptions = _coerce_str_list(raw_sel.get("assumptions"))

            selected = {
                "title": raw_sel.get("title"),
                "question": raw_sel.get("question"),
                "objective": raw_sel.get("objective"),
                "methodology": raw_sel.get("methodology"),
                "data_requirements": raw_sel.get("data_requirements"),
                "evaluation_metrics": metrics_list,
                "plan": plan_list,
                "reference_ids": doc_refs,
                "research_line_ids": line_refs,
                "limitations": sel_limitations,
                "assumptions": sel_assumptions,
            }
            return {"alternatives": alternatives, "selected": selected}, (hint_raw or "PROPOSAL"), True

    return None, None, False


def _build_draft(task, session, evidence, turn_records=None, session_id: str = "S1"):
    """Extract and validate a DraftProposal strictly from real Data Analyst turns.

    Never fabricates boilerplate methodology, schedule (`plan`), metrics, or `reference_ids`
    when the agents closed the dialogue without elaborating a substantive proposal.
    """
    _ = (task, evidence)
    history = getattr(session, "history", None) if session is not None else None
    dialogue = []
    analyst_bodies: list[str] = []
    if history:
        for turn in history:
            role = getattr(turn, "role", None)
            content = getattr(turn, "content", None)
            dialogue.append({"role": role, "content": content})
            if role in {"analyst", "data_analyst", "assistant"} and isinstance(content, str):
                stripped = _strip_analyst_wrapper(content)
                if stripped:
                    analyst_bodies.append(stripped)

    camel_turns = _format_camel_turns(turn_records, history, session_id)
    camel_turn = dialogue[-1] if dialogue else None
    if not dialogue or not analyst_bodies:
        return _empty_draft(
            camel_turns,
            dialogue_turns=len(dialogue),
            camel_turn=camel_turn,
            status_hint="NO_PROPOSAL",
        )

    proposal, status_hint, matched_json = _extract_json_proposal(analyst_bodies)
    if not matched_json:
        proposal, status_hint = _extract_labeled_sections_proposal(analyst_bodies)

    if proposal is None or proposal.get("selected") is None:
        alts = proposal.get("alternatives") if isinstance(proposal, dict) else []
        return _empty_draft(
            camel_turns,
            dialogue_turns=len(dialogue),
            camel_turn=camel_turn,
            alternatives=alts,
            status_hint=status_hint or "NO_PROPOSAL",
        )

    selected = proposal["selected"]
    draft = {
        "title": selected.get("title"),
        "alternatives": proposal.get("alternatives") or [],
        "selected": selected,
        "dialogue_turns": len(dialogue),
        "camel_turn": camel_turn,
        "camel_turns": camel_turns,
        "status_hint": status_hint or "PROPOSAL",
    }
    return draft


def _validate_extracted_draft(
    draft: dict,
    task: dict,
    evidence: dict,
    rules: list[dict],
) -> dict:
    """Run V01 deterministic validation and reject empty/missing agent proposals when evidence exists."""
    status_hint = str(draft.get("status_hint") or "").upper() if isinstance(draft, dict) else ""
    evidence_for_val = (
        {**evidence, "coverage_sufficient": False}
        if status_hint == "INSUFFICIENT" and (not isinstance(draft, dict) or draft.get("selected") is None)
        else evidence
    )
    val_result = validate_proposal(draft, task, evidence_for_val, rules)
    if not isinstance(val_result, dict):
        return {"status": "REVISE", "findings": []}

    selected = draft.get("selected") if isinstance(draft, dict) else None
    if selected is None and val_result.get("status") == "PASS":
        has_gr008 = any(isinstance(r, dict) and r.get("rule_id") == "GR008" for r in (rules or []))
        merged = merge_llm_review(
            val_result,
            {
                "findings": [
                    {
                        "code": "MISSING_REQUIRED_FIELD",
                        "severity": "CRITICAL",
                        "field": "selected",
                        "message": (
                            "El diálogo cerró sin que se elaborara una propuesta estructurada "
                            "(DraftProposal.selected es null)."
                        ),
                        "reference_ids": [],
                        "rule_ids": ["GR008"] if has_gr008 else [],
                        "action": (
                            "Elaborar una propuesta sustantiva con pregunta, objetivo, metodología, "
                            "datos, métricas, cronograma semanal y reference_ids válidos del EvidencePack."
                        ),
                    }
                ]
            },
        )
        if isinstance(merged.get("checks"), dict):
            merged["checks"]["required_fields_valid"] = False
        return merged

    return val_result


def _verify_final_report_integrity(report: str, draft: dict, evidence: dict) -> dict[str, Any]:
    """Final Python control K: ensure Report Generator introduced no unauthorized citations.

    A failure of the primary verifier is reported as ``integrity_unavailable`` and never
    becomes a permissive PASS: only an explicit check can approve the document.
    """
    try:
        from src.evaluation import verify_report_integrity

        result = verify_report_integrity(report, draft, evidence)
    except Exception as exc:  # noqa: BLE001
        return {
            "valid": False,
            "status": "integrity_unavailable",
            "error_type": type(exc).__name__,
            "cited_ids": [],
            "unauthorized_ids": [],
        }
    valid = bool(result.get("valid"))
    return {**result, "valid": valid, "status": "PASS" if valid else "unauthorized_reference"}


def _minimal_report(status: str, close_reason: str, limitations: list[str]) -> str:
    """Safe report when the generated document cannot be published as validated."""
    lines = [
        "# Informe ThesisAgent AI (versión mínima)",
        "",
        f"- Estado: {status}",
        f"- Motivo: {close_reason}",
        "",
        "## Dictamen",
        "- No se publica la propuesta: el control final de integridad no aprobó el documento generado.",
        "- Se conservan los límites y la evidencia disponibles en el resultado de la ejecución.",
        "",
        "## Limitaciones",
    ]
    lines.extend(f"- {lim}" for lim in limitations)
    return "\n".join(lines)


def _generate_report(run_result):
    task = run_result.get("task") or {}
    evidence = run_result.get("evidence") or {}
    validation = run_result.get("validation") or {}
    draft = run_result.get("draft") or {}
    selected = (draft.get("selected") or {}) if isinstance(draft, dict) and isinstance(draft.get("selected"), dict) else {}
    docs = [d for d in (evidence.get("documents") or []) if isinstance(d, dict)]
    docs_by_id = {
        d["document_id"].strip(): d
        for d in docs
        if isinstance(d.get("document_id"), str) and d["document_id"].strip()
    }
    content = (evidence.get("statistics") or {}).get("content") or {}
    total_docs = content.get("documents", len(docs))
    with_abstract = content.get("with_abstract")
    if with_abstract is None:
        with_abstract = sum(
            1 for d in docs
            if (isinstance(d.get("abstract"), str) and d["abstract"].strip())
            or d.get("abstract_available") is True
        )
    reference_ids = [
        ref_id for ref_id in (selected.get("reference_ids") or []) if isinstance(ref_id, str) and ref_id.strip()
    ]
    doc_refs, line_refs = split_reference_ids(
        reference_ids + list(selected.get("research_line_ids") or [])
    )
    reference_ids = doc_refs
    research_lines_by_id = {
        line.get("line_id"): line
        for line in (evidence.get("research_lines") or [])
        if isinstance(line, dict) and line.get("line_id")
    }

    lines = [
        "# Informe ThesisAgent AI",
        "",
        f"- Estado: {run_result.get('status')}",
        f"- Llamadas LLM: {run_result.get('metrics', {}).get('llm_calls')}",
        f"- Sesiones: {run_result.get('metrics', {}).get('sessions')}",
        f"- Tokens reportados: {run_result.get('tokens_reported')}",
        "",
        "## Tarea",
        f"- Interés: {task.get('research_interest')}",
        f"- Alcance: {task.get('scope')}",
        f"- Restricciones: meses={((task.get('constraints') or {}).get('months'))}, "
        f"presupuesto={((task.get('constraints') or {}).get('budget'))}, "
        f"acceso={((task.get('constraints') or {}).get('data_access'))}",
        "",
        "## Evidencia",
        f"- Documentos recuperados: {total_docs}",
        f"- Con resumen inspeccionable: {with_abstract} de {total_docs}",
        f"- Versión corpus: {evidence.get('corpus_version')}",
    ]
    if total_docs and with_abstract == 0:
        lines.append(
            "- Aviso: ningún documento recuperado tiene resumen disponible; la propuesta se apoya "
            "en coincidencia léxica de título/palabras clave, no en contenido inspeccionado."
        )
    lines.append("")

    if selected:
        lines.extend(
            [
                "## Propuesta seleccionada",
                "",
                "### Título",
                str(selected.get("title") or "—"),
                "",
                "### Pregunta",
                str(selected.get("question") or "—"),
                "",
                "### Objetivo",
                str(selected.get("objective") or "—"),
                "",
                "### Metodología",
                str(selected.get("methodology") or "—"),
                "",
                "### Datos requeridos",
                str(selected.get("data_requirements") or "—"),
                "",
                "### Métricas de evaluación",
            ]
        )
        metrics = selected.get("evaluation_metrics") or []
        if isinstance(metrics, (list, tuple)):
            lines.extend(f"- {metric}" for metric in metrics)
        else:
            lines.append(f"- {metrics}")
        lines.extend(["", "### Cronograma"])
        plan = selected.get("plan")
        if isinstance(plan, list) and plan:
            lines.extend(["| Actividad | Inicio (sem) | Fin (sem) |", "|---|---|---|"])
            for item in plan:
                if isinstance(item, dict):
                    lines.append(
                        f"| {item.get('activity') or '—'} | {item.get('start_week') if item.get('start_week') is not None else '—'} "
                        f"| {item.get('end_week') if item.get('end_week') is not None else '—'} |"
                    )
        else:
            lines.append("- Sin cronograma declarado.")
        lines.extend(["", "### Referencias del corpus (sin verificación científica)"])
        if reference_ids:
            lines.extend(["| ID | Título | Autores | Año | Enlace | Contenido |", "|---|---|---|---|---|---|"])
            for ref_id in reference_ids:
                doc = docs_by_id.get(ref_id)
                if not doc:
                    lines.append(f"| {ref_id} | no encontrado en el EvidencePack | — | — | — | — |")
                    continue
                has_content = bool(
                    (isinstance(doc.get("abstract"), str) and doc.get("abstract").strip())
                    or doc.get("abstract_available") is True
                )
                lines.append(
                    f"| {ref_id} | {doc.get('title') or '—'} | {doc.get('authors') or '—'} | "
                    f"{doc.get('year') if doc.get('year') is not None else '—'} | {doc.get('url') or '—'} | "
                    f"{'sí' if has_content else 'no'} |"
                )
        else:
            lines.append("- Sin referencias declaradas.")
        lines.extend(["", "### Líneas de investigación citadas (contexto, no bibliografía)"])
        if line_refs:
            for line_id in line_refs:
                line = research_lines_by_id.get(line_id) or {}
                lines.append(f"- {line_id}: {line.get('name') or 'no encontrada en EvidencePack'}")
        else:
            lines.append("- Sin líneas citadas.")
        lines.extend(["", "### Alternativas"])
        alternatives = draft.get("alternatives") or []
        if alternatives:
            for alt in alternatives:
                if not isinstance(alt, dict):
                    continue
                lines.append(f"- {alt.get('title') or 'Alternativa sin título'}")
                lines.append(f"  - Razón: {alt.get('rationale') or '—'}")
                lines.append(f"  - Supuestos: {alt.get('assumptions') or 'no declarados'}")
                lines.append(f"  - Limitaciones: {alt.get('limitations') or 'no declaradas'}")
        else:
            lines.append("- Sin alternativas declaradas.")
        lines.extend(["", "### Supuestos y limitaciones de la propuesta"])
        assumptions = selected.get("assumptions")
        if assumptions:
            if isinstance(assumptions, (list, tuple)):
                lines.extend(f"- Supuesto: {item}" for item in assumptions)
            else:
                lines.append(f"- Supuesto: {assumptions}")
        proposal_limits = selected.get("limitations")
        if proposal_limits:
            if isinstance(proposal_limits, (list, tuple)):
                lines.extend(f"- Limitación: {item}" for item in proposal_limits)
            else:
                lines.append(f"- Limitación: {proposal_limits}")
        if not assumptions and not proposal_limits:
            lines.append("- No declarados.")
        lines.append("")
    else:
        lines.extend(
            [
                "## Propuesta seleccionada",
                "- No se seleccionó una propuesta completa (selected=null).",
                "",
            ]
        )

    lines.extend(["## Validación", f"- Estado: {validation.get('status')}"])
    findings = validation.get("findings") or []
    lines.append(f"- Hallazgos: {len(findings)}")
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        lines.append(
            f"- [{finding.get('severity')}] {finding.get('code')} ({finding.get('field')}): "
            f"{finding.get('message') or '—'}"
        )
        if finding.get("pending"):
            lines.append("  - Pendiente: S2 no concluyó; no se verificó su resolución.")
        if finding.get("action"):
            lines.append(f"  - Acción: {finding.get('action')}")
    lines.append("")
    integrity = run_result.get("integrity") or {}
    if integrity:
        lines.extend(["## Control de integridad final", f"- Estado: {integrity.get('status')}"])
        if integrity.get("unauthorized_ids"):
            lines.append(f"- Citas documentales no autorizadas detectadas: {integrity.get('unauthorized_ids')}")
        if integrity.get("unauthorized_line_ids"):
            lines.append(f"- IDs de línea no autorizados detectados: {integrity.get('unauthorized_line_ids')}")
        lines.append(
            "- Alcance del control: IDs documentales y de líneas de investigación; "
            "no valida contenido, pertinencia ni calidad científica."
        )
        if integrity.get("status") == "integrity_unavailable":
            lines.append("- La verificación principal no pudo completarse; el estado no puede ser SUCCESS.")
        elif integrity.get("status") != "PASS":
            lines.append("- El documento generado no fue aprobado; no se publica como propuesta validada.")
        lines.append("")
    lines.append("## Limitaciones")
    for limitation in (run_result.get("limitations") or []):
        lines.append(f"- {limitation}")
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
    research_lines, research_lines_error = _load_research_lines(config.get("lines_path"))
    roles = _M02Roles()
    grounding_state: dict[str, Any] = {"backend": None, "errors": []}
    grounding_channel = None

    def _grounding(task_dict: dict, findings: list[dict] | None = None) -> list[dict]:
        """Route grounding through the AutoGen conversable agent; same deterministic rules."""
        nonlocal grounding_channel
        findings = list(findings or [])
        try:
            if grounding_channel is None:
                from src.grounding_agent import GroundingChannel

                grounding_channel = GroundingChannel(rules)
            hints = roles.execute("grounding", grounding_channel.hints, task_dict, findings)
            grounding_state["backend"] = "autogen"
            roles.set_backend("grounding", "autogen")
            return hints
        except Exception as exc:  # noqa: BLE001
            grounding_state["errors"].append(type(exc).__name__)
            grounding_state["backend"] = "local_fallback"
            roles.set_backend("grounding", "local_protocol")
            return roles.execute("grounding", grounding_hints, task_dict, findings, rules)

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
        record_role_exchange: bool = True,
    ) -> None:
        if record_role_exchange and (sender in M02_ALL_ROLES or receiver in M02_ALL_ROLES):
            roles.record_exchange(
                sender=sender,
                receiver=receiver,
                stage=stage,
                event_type=event_type,
                summary=summary,
                status=status,
                session_id=session_id,
            )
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
        observer = config.get("trace_observer")
        if callable(observer):
            try:
                observer(dict(event))
            except Exception:  # noqa: BLE001
                pass

    def _emit_turn_records(records: list[dict], session_id: str) -> None:
        for idx, rec in enumerate(records, 1):
            roles.observe_turn(rec)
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

    def _emit_tool_dispatches(dispatches: list[dict] | None, session_id: str) -> None:
        for idx, disp in enumerate(dispatches or [], 1):
            if not isinstance(disp, dict):
                continue
            tool_name = str(disp.get("tool") or "unknown")
            ok = bool(disp.get("ok", False))
            _emit_trace(
                stage="tool_dispatch",
                session_id=session_id,
                sender="user_proxy",
                receiver="data_analyst",
                event_type="tool.dispatch",
                summary=f"Authorized tool dispatch #{idx} ({tool_name}): ok={ok}",
                status="completed" if ok else "FAILED",
                extra={"tool": tool_name, "ok": ok},
            )

    client = config.get("client")
    llm_calls = 0
    tokens_reported: int | None = None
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
            task, budget = roles.execute("task_specifier", specify_task, request, config=config, client=client)
            if budget is not None:
                llm_calls = budget.calls
                tokens_reported = getattr(budget, "tokens_reported", None)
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
                hints = _grounding(task, [])
                _emit_trace(
                    stage="grounding_preventive",
                    session_id=None,
                    sender="grounding",
                    receiver="coordinator",
                    event_type="grounding.preventive",
                    summary=f"Preventive grounding produced {len(hints)} hint(s)",
                    status="completed",
                    extra={"rule_ids": [h.get("rule_id") for h in hints if isinstance(h, dict)]},
                )
                evidence = roles.dispatch_evidence(engine, task, research_lines=research_lines, grounding_hints_list=hints)
                _emit_trace(
                    stage="evidence_retrieval",
                    session_id=None,
                    sender="user_proxy",
                    receiver="coordinator",
                    event_type="evidence",
                    summary=f"Retrieved {len(evidence.get('documents') or [])} document(s)",
                    status="completed",
                    extra={
                        "tool": "DataEngine.retrieve",
                        "documents": len(evidence.get("documents") or []),
                        "corpus_version": evidence.get("corpus_version"),
                    },
                )
                if not task.get("clarification_questions"):
                    active_session_id = "S1"
                    sessions_executed = 1
                    init_config = {**config, "data_engine": engine, "max_pairs": min(3, int(config.get("max_pairs", 3)))}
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
                    if result.get("tokens_reported") is not None:
                        tokens_reported = result.get("tokens_reported")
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
                    _emit_tool_dispatches(result.get("tool_dispatches"), "S1")
                    initial_dialogue_ok = _dialogue_succeeded(session, diagnostic)
                    final_dialogue_ok = initial_dialogue_ok
        except Exception as exc:  # noqa: BLE001
            diagnostic = {"error_type": type(exc).__name__, "message": str(exc)}
            _emit_trace(
                stage="camel_dialogue" if active_session_id else "task_specification",
                session_id=active_session_id,
                sender="coordinator" if active_session_id else "task_specifier",
                receiver="user_proxy",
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
            receiver="task_specifier",
            event_type="task_spec",
            summary="Skipped TaskSpec: no LLM client configured",
            status="skipped",
        )

    def validate_current(draft, *, dialogue_ok):
        nonlocal llm_calls, tokens_reported, attempts, diagnostic
        deterministic = roles.execute("validation", _validate_extracted_draft, draft, task, evidence, rules)
        if budget is None or not dialogue_ok or not draft.get("selected"):
            return deterministic
        audit_status = "completed"
        audit_failure = None
        try:
            review = roles.execute(
                "validation", audit_proposal, _sanitized_draft_snapshot(draft), task, evidence,
                config=config, budget=budget,
            )
        except Exception as exc:
            audit_status = "FAILED"
            audit_failure = semantic_audit_diagnostic(budget, exc)
            diagnostic = audit_failure
            review = {"findings": [{
                "code": "SEMANTIC_AUDIT_UNAVAILABLE", "severity": "CRITICAL", "field": "selected",
                "message": "The independent semantic audit did not return a valid result.",
                "action": "Repeat the run with an available reviewer and sufficient budget.",
            }]}
        finally:
            llm_calls = budget.calls
            tokens_reported = budget.tokens_reported
            attempts = list(budget.attempts)
        merged = merge_llm_review(deterministic, review)
        _emit_trace(
            stage="validation", session_id=active_session_id,
            sender="validation", receiver="user_proxy", event_type="validation.semantic",
            summary=(
                "Independent review failed; no audit verdict admitted"
                if audit_failure else f"Independent review returned {len(review['findings'])} finding(s)"
            ),
            status=audit_status,
            extra={"diagnostic": audit_failure} if audit_failure else None,
        )
        return merged

    validation_initial: dict = {}
    validation_final: dict = {}
    if task is not None:
        if evidence is None:
            hints = _grounding(task, [])
            evidence = roles.dispatch_evidence(engine, task, research_lines=research_lines, grounding_hints_list=hints)
            _emit_trace(
                stage="evidence_retrieval",
                session_id=None,
                sender="user_proxy",
                receiver="coordinator",
                event_type="evidence",
                summary=f"Retrieved {len(evidence.get('documents') or [])} document(s)",
                status="completed",
                extra={
                    "tool": "DataEngine.retrieve",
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
                receiver="user_proxy",
                event_type="validation.initial",
                summary="Clarification required; skipped proposal validation",
                status=None,
                extra={"findings": []},
            )
            _emit_trace(
                stage="validation_final",
                session_id=None,
                sender="validation",
                receiver="report_generator",
                event_type="validation.final",
                summary="Clarification required; skipped final validation",
                status=None,
                extra={"findings": []},
            )
        else:
            if initial_dialogue_ok:
                draft = _build_draft(task, session, evidence, turn_records, session_id="S1")
            else:
                draft = _empty_draft(_format_camel_turns(turn_records, None, "S1"))
            validation_initial = validate_current(draft, dialogue_ok=initial_dialogue_ok)
            findings = validation_initial.get("findings") or []
            validation = validation_initial

            max_sessions = int(config.get("max_sessions", 2))
            will_correct = (
                initial_dialogue_ok
                and _needs_correction(validation_initial)
                and any(f.get("severity") == "CRITICAL" and f.get("code") != "SEMANTIC_AUDIT_UNAVAILABLE"
                        for f in findings)
                and client is not None
                and session is not None
                and sessions_executed < max_sessions
            )
            _emit_trace(
                stage="validation_initial",
                session_id=active_session_id or "S1",
                sender="validation",
                receiver="grounding" if will_correct else "report_generator",
                event_type="validation.initial",
                summary=f"Initial validation: {validation_initial.get('status')} ({len(findings)} findings)",
                status=validation_initial.get("status"),
                extra={"findings": findings},
            )

            if will_correct:
                active_session_id = "S2"
                sessions_executed += 1
                previous_draft = _sanitized_draft_snapshot(draft)
                corr_hints = _grounding(task, findings)
                corr_brief = _corrective_brief(findings)
                corr_evidence = {
                    **evidence,
                    "grounding_hints": corr_hints,
                    "previous_draft": previous_draft,
                    "previous_findings": list(findings),
                    "corrective_brief": corr_brief,
                }
                evidence["grounding_hints"] = corr_hints
                _emit_trace(
                    stage="grounding_corrective",
                    session_id="S2",
                    sender="grounding",
                    receiver="coordinator",
                    event_type="grounding.corrective",
                    summary=(
                        f"Corrective grounding: {len(corr_hints)} hint(s); "
                        f"{len(findings)} finding(s) transferred to S2 with actions"
                    ),
                    status="completed",
                    extra={
                        "rule_ids": [h.get("rule_id") for h in corr_hints if isinstance(h, dict)],
                        "finding_codes": [f.get("code") for f in findings if isinstance(f, dict)],
                        "transferred_actions": [
                            f.get("action") for f in findings if isinstance(f, dict)
                        ],
                        "corrective_brief": corr_brief,
                    },
                )
                corr_max_pairs = min(1, int(config.get("corrective_max_pairs", 1)))
                corr_config = {**config, "data_engine": engine, "max_pairs": corr_max_pairs, "min_pairs": 1}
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
                    if corr_result.get("tokens_reported") is not None:
                        tokens_reported = corr_result.get("tokens_reported")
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
                    _emit_tool_dispatches(corr_result.get("tool_dispatches"), "S2")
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
                        sender="coordinator",
                        receiver="user_proxy",
                        event_type="dialogue.error",
                        summary=f"Corrective dialogue exception: {type(exc).__name__}",
                        status="FAILED",
                    )
                validation_final = validate_current(draft, dialogue_ok=final_dialogue_ok)
                if not final_dialogue_ok or any(
                    isinstance(f, dict) and f.get("code") == "SEMANTIC_AUDIT_UNAVAILABLE"
                    for f in (validation_final.get("findings") or [])
                ):
                    pending = _semantic_pending_findings(validation_initial, validation_final)
                    if pending:
                        combined = list(validation_final.get("findings") or []) + pending
                        validation_final = {
                            **validation_final,
                            "findings": combined,
                            "status": _status_from_findings(
                                combined, validation_final.get("checks") or {}
                            ),
                        }
                validation = validation_final
            else:
                validation_final = validation_initial

            _emit_trace(
                stage="validation_final",
                session_id=active_session_id or "S1",
                sender="validation",
                receiver="report_generator",
                event_type="validation.final",
                summary=(
                    f"Final validation: {validation_final.get('status')} "
                    f"({len(validation_final.get('findings') or [])} findings)"
                ),
                status=validation_final.get("status"),
                extra={"findings": validation_final.get("findings", [])},
            )
    else:
        evidence = roles.dispatch_evidence(engine, {"retrieval_query": request.get("query", "")}, research_lines=research_lines)
        _emit_trace(
            stage="evidence_retrieval",
            session_id=None,
            sender="user_proxy",
            receiver="data_analyst",
            event_type="evidence",
            summary=f"Retrieved {len(evidence.get('documents') or [])} document(s) without TaskSpec",
            status="completed",
            extra={
                "tool": "DataEngine.retrieve",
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
            receiver="user_proxy",
            event_type="validation.initial",
            summary="Skipped validation: TaskSpec missing",
            status=None,
            extra={"findings": []},
        )
        _emit_trace(
            stage="validation_final",
            session_id=None,
            sender="validation",
            receiver="report_generator",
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
        close_reason = (
            str(sess_reason)
            if sess_reason is not None
            else f"dialogue_error:{(diagnostic or {}).get('error_type', 'unknown')}"
        )
    elif validation.get("status") == "INSUFFICIENT":
        if isinstance(draft, dict):
            draft["selected"] = None
        has_draft_selected = False
        status = "PARTIAL"
        close_reason = "insufficient_evidence"
    elif not has_draft_selected:
        status = "PARTIAL" if has_useful_evidence else "FAILED"
        close_reason = "missing_proposal"
    elif validation.get("status") == "PASS":
        status = "SUCCESS"
        close_reason = "completed"
    elif has_useful_evidence or has_draft_selected:
        status = "PARTIAL"
        close_reason = f"validation_{str(validation.get('status') or 'incomplete').lower()}"
    else:
        status = "FAILED"
        close_reason = "insufficient_evidence_and_no_draft"

    limitations: list[str] = []
    if task is None:
        limitations.append("No se produjo TaskSpec; ejecución parcial con evidencia recuperada.")
    if task is not None and not task.get("clarification_questions"):
        if not final_dialogue_ok:
            limitations.append(
                f"La sesión de diálogo no concluyó de forma válida (close_reason={close_reason}); estado limitado a {status}."
            )
        elif validation.get("status") == "INSUFFICIENT":
            limitations.append(
                "Cobertura insuficiente del corpus para sustentar una propuesta verificable; se cierra con selected=null sin inventar citas."
            )
        elif not has_draft_selected:
            limitations.append(
                "La ejecución cerró sin una propuesta estructurada ni cronograma elaborados; no se rellenaron campos con plantilla."
            )
    if validation.get("status") not in (None, "PASS"):
        limitations.append(f"Validación: {validation.get('status')}")
    content_stats = (evidence.get("statistics") or {}).get("content") or {}
    if isinstance(content_stats.get("documents"), int) and content_stats["documents"]:
        total = content_stats["documents"]
        with_abstract = content_stats.get("with_abstract")
        if with_abstract == 0:
            limitations.append(
                f"Evidencia: 0 de {total} documentos recuperados tienen resumen; no se inspeccionó "
                "su contenido y las referencias no equivalen a verificación científica."
            )
        elif isinstance(with_abstract, int) and with_abstract < total:
            limitations.append(
                f"Evidencia: solo {with_abstract} de {total} documentos recuperados tienen resumen; "
                "el resto se conoce por título/palabras clave."
            )
    if status == "SUCCESS":
        sel_lims = (draft.get("selected") or {}).get("limitations") if isinstance(draft, dict) else None
        if isinstance(sel_lims, list):
            for item in sel_lims:
                if isinstance(item, str) and item.strip() and item.strip() not in limitations:
                    limitations.append(item.strip())
    if not limitations:
        limitations.append("Asistencia preliminar sujeta a revisión y aprobación de asesor humano.")
    if grounding_state.get("backend") == "local_fallback":
        limitations.append(
            "El Grounding Agent AutoGen no respondió; se aplicó el protocolo local determinista con las mismas reglas."
        )
    if not research_lines:
        limitations.append(
            "No se cargaron líneas de investigación preliminares; no se inventaron entradas."
            + (f" Motivo: {research_lines_error}." if research_lines_error else "")
        )
    prelim_result = {
        "run_id": run_id,
        "request_id": request.get("request_id"),
        "status": status,
        "task": task,
        "evidence": evidence,
        "draft": draft,
        "validation": validation,
        "tokens_reported": tokens_reported,
        "metrics": {"llm_calls": llm_calls, "sessions": sessions_executed},
        "limitations": limitations,
    }
    report = roles.execute("report_generator", _generate_report, prelim_result)
    if callable(config.get("report_mutator")):
        report = config["report_mutator"](report)

    integrity = _verify_final_report_integrity(report, draft, evidence)
    if integrity.get("status") != "PASS":
        if integrity.get("status") == "integrity_unavailable":
            limitations.append(
                "El control final de integridad no pudo completarse; no se declara SUCCESS."
            )
            failure_reason = "report_integrity_unavailable"
        else:
            limitations.append(
                "Control final de integridad rechazó citas bibliográficas fuera de los documentos aprobados."
            )
            failure_reason = "report_integrity_failed"
        if status == "SUCCESS":
            status = "PARTIAL"
            close_reason = failure_reason
        # One definitive render with the final status and dictamen, then verify that document too.
        prelim_result.update(status=status, limitations=limitations, integrity=integrity)
        report = roles.execute("report_generator", _generate_report, prelim_result)
        if callable(config.get("report_mutator")):
            report = config["report_mutator"](report)
        recheck = _verify_final_report_integrity(report, draft, evidence)
        if recheck.get("status") != "PASS":
            report = _minimal_report(status, close_reason, limitations)
            integrity = {**recheck, "valid": False, "published_minimal_report": True}
        else:
            integrity = recheck

    _emit_trace(
        stage="report_generation",
        session_id=active_session_id,
        sender="report_generator",
        receiver="user_proxy",
        event_type="report.generated",
        summary=f"Structured Markdown report generated (status={status}, selected={has_draft_selected})",
        status="completed",
    )

    _emit_trace(
        stage="final_control",
        session_id=active_session_id,
        sender="user_proxy",
        receiver="report_generator",
        event_type="control.final",
        summary=(
            "Final Python integrity check K passed"
            if integrity.get("status") == "PASS"
            else (
                "Final Python integrity check K unavailable"
                if integrity.get("status") == "integrity_unavailable"
                else f"Final Python integrity check K failed: unauthorized_ids={integrity.get('unauthorized_ids')}"
            )
        ),
        status="PASS" if integrity.get("status") == "PASS" else "FAILED",
        extra={
            "cited_ids": integrity.get("cited_ids", []),
            "cited_line_ids": integrity.get("cited_line_ids", []),
            "unauthorized_ids": integrity.get("unauthorized_ids", []),
            "unauthorized_line_ids": integrity.get("unauthorized_line_ids", []),
            "scope": integrity.get("scope", "document_and_research_line_ids"),
            "document_refs_valid": integrity.get("document_refs_valid"),
            "line_refs_valid": integrity.get("line_refs_valid"),
            "integrity_status": integrity.get("status"),
            "published_minimal_report": bool(integrity.get("published_minimal_report", False)),
        },
    )

    elapsed_s = round(max(0.0, time.monotonic() - started_at), 4)
    logical_requests = getattr(budget, "logical_requests", llm_calls) if budget is not None else llm_calls
    retries = max(0, len(attempts) - logical_requests) if attempts else 0
    usage = getattr(
        budget,
        "usage",
        {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0,
         "attempts_with_usage": 0, "attempts_without_usage": 0},
    )
    if budget is not None:
        api_errors = budget.api_errors
        output_errors = budget.output_errors
    else:
        api_errors = sum(1 for a in attempts if isinstance(a, dict) and a.get("error_type") is not None)
        output_errors = 0
    if usage["attempts_with_usage"] and not usage["attempts_without_usage"]:
        usage_report = "complete"
    elif usage["attempts_with_usage"]:
        usage_report = "partial"
    else:
        usage_report = "unknown"
    wall_overrun = round(max(0.0, elapsed_s - float(config.get("max_seconds") or elapsed_s)), 4)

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
        record_role_exchange=False,
    )

    trace_path = None
    results_dir = config.get("results_dir")
    if results_dir:
        try:
            rdir = Path(results_dir)
            rdir.mkdir(parents=True, exist_ok=True)
            trace_path = str(rdir / f"trace_{_safe_trace_stem(run_id)}.jsonl")
            _write_trace_atomically(trace_path, trace_events)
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
        "report": report,
        "roles": roles.snapshot(),
        "role_exchanges": roles.exchanges,
        "camel_turn": camel_turn,
        "camel_turns": draft.get("camel_turns", []) if isinstance(draft, dict) else [],
        "tokens_reported": tokens_reported,
        "metrics": {
            "elapsed_s": elapsed_s,
            "llm_calls": llm_calls,
            "provider_attempts": llm_calls,
            "logical_requests": logical_requests,
            "retry_attempts": retries,
            "tokens_reported": tokens_reported,
            "sessions": sessions_executed,
            "retries": retries,
            "api_errors": api_errors,
            "output_errors": output_errors,
            "attempts_without_usage": usage["attempts_without_usage"],
            "usage_report": usage_report,
            "input_tokens_reported": usage["input_tokens"],
            "output_tokens_reported": usage["output_tokens"],
            "wall_overrun_s": wall_overrun,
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
        "grounding": {**grounding_state, "research_lines": len(research_lines), "research_lines_error": research_lines_error},
    }
    return run_result
