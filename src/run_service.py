"""Shared execution and persistence boundary for the CLI and the GUI (CF-03.1).

Both entry points call :func:`execute_request`; there is one request construction
(:mod:`src.request_adapter`) and one pipeline. Each execution owns a unique run
directory under the resolved project root, so two runs never overwrite each
other and the engine status stays separate from the storage status.
"""

from __future__ import annotations

import dataclasses
import json
import re
import uuid
from enum import Enum
from pathlib import Path
from typing import Any

from src.pipeline import run_pipeline
from src.request_adapter import RequestValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_ROOT = PROJECT_ROOT / "results" / "runs"
LOCAL_VOLUME_BYTES_PER_MINUTE = 256 * 1024
LOCAL_MAX_RPM = 12
LOCAL_MIN_SPACING_SECONDS = 5.0
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class PersistenceError(RuntimeError):
    """A run cannot be persisted without overwriting or escaping the results root."""


def _json_default(value: Any):
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (set, tuple)):
        return list(value)
    return str(value)


def _safe_run_id(value: Any) -> str:
    if value is None:
        return uuid.uuid4().hex
    if not isinstance(value, str) or not _RUN_ID_RE.match(value):
        raise RequestValidationError(
            "request_id", "usa solo letras, dígitos, guion o guion bajo (máximo 64 caracteres)"
        )
    return value


def _resolved_results_root(results_root: str | Path | None) -> Path:
    base = Path(results_root) if results_root is not None else DEFAULT_RESULTS_ROOT
    return base.expanduser().resolve()


def _live_rate_limiter(session: Any, ledger: Any):
    """Session-wide pacing that also honours attempts from a previous process."""
    from src.evaluation import SharedRateLimiter
    from src.operation import WINDOW_HOURS, utcnow

    limiter = SharedRateLimiter(
        max_rpm=LOCAL_MAX_RPM,
        min_spacing_s=LOCAL_MIN_SPACING_SECONDS,
    )
    now_utc = utcnow()
    now_mono = float(limiter.clock())
    recent: list[float] = []
    for entry in ledger.load()["entries"]:
        try:
            moment = _timestamp(entry)
        except (TypeError, ValueError):
            continue
        offset = (now_utc - moment).total_seconds()
        if 0 <= offset < WINDOW_HOURS * 3600 and offset < 60:
            recent.append(now_mono - offset)
    for moment in sorted(recent):
        limiter.record_call(moment)
    return limiter


def _timestamp(entry: dict):
    from datetime import datetime

    return datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00"))


def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        tmp.replace(path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_write_json(path: Path, data: Any) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False, default=_json_default) + "\n"
    _atomic_write_text(path, text)


def _persist_artifacts(run_dir: Path, result: dict) -> dict:
    errors: list[str] = []
    artifacts: dict[str, str] = {}
    for name, filename, payload in (
        ("run_json", "run.json", result),
        ("report_md", "report.md", result.get("report") or ""),
    ):
        target = run_dir / filename
        try:
            if name == "report_md":
                _atomic_write_text(target, str(payload))
            else:
                _atomic_write_json(target, payload)
            artifacts[name] = str(target)
        except (OSError, TypeError, ValueError) as exc:
            errors.append(f"{name}:{type(exc).__name__}")
    trace_path = result.get("trace_path")
    if trace_path:
        artifacts["trace"] = str(trace_path)
    else:
        errors.append("trace_missing")
    return {"ok": not errors, "run_dir": str(run_dir), "artifacts": artifacts, "errors": errors}


def _new_run_dir(base: Path, run_id: str) -> tuple[Path | None, str | None]:
    run_dir = base / run_id
    if run_dir.resolve().parent != base:
        raise PersistenceError("run directory escapes the results root")
    if base.exists() and not base.is_dir():
        return None, "directory_unavailable:NotADirectory"
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        if run_dir.exists():
            raise PersistenceError(f"run directory already exists: {run_id}") from exc
        return None, "directory_unavailable:FileExistsError"
    except OSError as exc:
        return None, f"directory_unavailable:{type(exc).__name__}"
    return run_dir, None


def execute_local(request: dict, *, results_root: str | Path | None = None, engine: Any = None) -> dict:
    """Deterministic local exploration persisted with its own labeled report."""
    from src.local_explore import explore, export_markdown

    if not isinstance(request, dict):
        raise RequestValidationError("request", "debe ser un objeto construido por el adaptador")
    run_id = _safe_run_id(request.get("request_id"))
    base = _resolved_results_root(results_root)
    result = explore(request.get("query"), engine=engine)
    result["request_id"] = run_id
    result["run_id"] = run_id
    run_dir, directory_error = _new_run_dir(base, run_id)
    if directory_error is not None:
        result["storage"] = {"ok": False, "run_dir": None, "artifacts": {}, "errors": [directory_error]}
        return result
    artifacts: dict[str, str] = {}
    errors: list[str] = []
    try:
        _atomic_write_json(run_dir / "exploration.json", result)
        artifacts["exploration_json"] = str(run_dir / "exploration.json")
    except (OSError, TypeError, ValueError) as exc:
        errors.append(f"exploration_json:{type(exc).__name__}")
    try:
        _atomic_write_text(run_dir / "antecedentes.md", export_markdown(result))
        artifacts["antecedentes_md"] = str(run_dir / "antecedentes.md")
    except OSError as exc:
        errors.append(f"antecedentes_md:{type(exc).__name__}")
    result["storage"] = {"ok": not errors, "run_dir": str(run_dir), "artifacts": artifacts, "errors": errors}
    return result


def _run_and_persist(
    payload: dict,
    *,
    run_id: str,
    base: Path,
    config: dict | None,
    client: Any,
    ledger: Any = None,
    admission: Any = None,
    live_session: Any = None,
) -> dict:
    run_config = {**(config or {}), "client": client, "run_id": run_id}
    if ledger is not None:
        run_config["ledger"] = ledger
        if live_session is not None:
            run_config.setdefault("rate_limiter", _live_rate_limiter(live_session, ledger))
            run_config["volume_bytes_per_minute"] = LOCAL_VOLUME_BYTES_PER_MINUTE
            if admission is not None:
                run_config["max_calls"] = min(
                    int(run_config.get("max_calls") or 18), int(admission.attempt_budget)
                )
    run_dir, directory_error = _new_run_dir(base, run_id)
    if directory_error is not None:
        result = run_pipeline(payload, config={**run_config, "results_dir": None})
        result["storage"] = {"ok": False, "run_dir": None, "artifacts": {}, "errors": [directory_error]}
    else:
        result = run_pipeline(payload, config={**run_config, "results_dir": str(run_dir)})
        result["storage"] = _persist_artifacts(run_dir, dict(result))
    if admission is not None:
        result["admission"] = admission.as_dict()
    return result


def execute_request(
    request: dict,
    *,
    client: Any,
    config: dict | None = None,
    results_root: str | Path | None = None,
    live_session: Any = None,
    ledger: Any = None,
) -> dict:
    """Run the pipeline once and persist JSON, Markdown and trace under a unique directory.

    ``client is None`` is local mode: no network, no consent, no ledger. A live client
    requires an explicit ``SessionConfig`` and a ledger; admission is evaluated again
    inside the single-live-run OS lock so two processes cannot both start.
    """
    if not isinstance(request, dict):
        raise RequestValidationError("request", "debe ser un objeto construido por el adaptador")
    payload = dict(request)
    run_id = _safe_run_id(payload.get("request_id"))
    payload["request_id"] = run_id
    base = _resolved_results_root(results_root)

    if client is None:
        return _run_and_persist(payload, run_id=run_id, base=base, config=config, client=None)

    from src.operation import AdmissionError, Ledger, evaluate_admission

    if live_session is None:
        raise AdmissionError("live_session_required")
    active_ledger = ledger if ledger is not None else Ledger()
    with active_ledger.run_lock():
        decision = evaluate_admission(live_session, active_ledger)
        if not decision.allowed:
            raise AdmissionError(decision.reason)
        return _run_and_persist(
            payload,
            run_id=run_id,
            base=base,
            config=config,
            client=client,
            ledger=active_ledger,
            admission=decision,
            live_session=live_session,
        )

