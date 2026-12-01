"""I1 — M03: estabilización, presupuesto, terminación, errores y telemetría."""

from __future__ import annotations

import time

from src.pipeline import run_pipeline


def run_with_budget(request: dict, *, config: dict | None = None) -> dict:
    config = dict(config or {})
    start = time.monotonic()
    telemetry = {
        "started_at": start,
        "elapsed_s": 0.0,
        "terminated_by": None,
        "error": None,
    }
    try:
        max_seconds = config.get("max_seconds", 180)
        deadline = start + max_seconds
        if time.monotonic() >= deadline:
            telemetry["terminated_by"] = "time_limit"
            telemetry["elapsed_s"] = time.monotonic() - start
            return _failed_result(request, telemetry, "time_limit")
        result = run_pipeline(request, config=config)
        telemetry["elapsed_s"] = time.monotonic() - start
        if telemetry["elapsed_s"] >= max_seconds:
            telemetry["terminated_by"] = "time_limit"
        else:
            telemetry["terminated_by"] = "completed"
        result.setdefault("telemetry", telemetry)
        result.setdefault("metrics", {}).update({"elapsed_s": round(telemetry["elapsed_s"], 4)})
        return result
    except Exception as exc:  # noqa: BLE001
        telemetry["elapsed_s"] = time.monotonic() - start
        telemetry["terminated_by"] = "error"
        telemetry["error"] = {"type": type(exc).__name__, "message": str(exc)}
        return _failed_result(request, telemetry, "error", exc)


def _failed_result(request, telemetry, reason, exc=None):
    return {
        "run_id": request.get("request_id"),
        "request_id": request.get("request_id"),
        "status": "FAILED",
        "task": None,
        "session": None,
        "evidence": None,
        "draft": None,
        "validation": {},
        "report": None,
        "metrics": {"llm_calls": 0, "elapsed_s": round(telemetry["elapsed_s"], 4)},
        "limitations": [f"M03 terminated: {reason}"],
        "trace_path": None,
        "attempts": [],
        "diagnostic": {"error_type": type(exc).__name__, "message": str(exc)} if exc else None,
        "telemetry": telemetry,
    }
