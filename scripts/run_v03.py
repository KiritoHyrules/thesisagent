"""I3 — V03: CLI modular para congelación, ejecución pareada A/B, scoring y reporte.

Subcomandos:
- `freeze`: genera `results/decisions/freeze.json` con SHA de Git, hashes de artefactos,
  entorno, presupuesto ratificado y manifiesto sin queries de los casos externos.
- `run`: ejecuta la evaluación pareada A/B (`--dry-run` por defecto; requiere
  `--execute-live` + `--freeze` para llamadas reales), con checkpointing reanudable
  en `.local/v03_runs/`, adaptador del Brazo B con `config/project.json`, guardrail de
  privacidad R08 en `results/runs/` y exportación del paquete ciego + plantillas CSV I2/I3.
- `score`: fusiona filas automáticas (`auto`) con calificaciones ciegas independientes
  (`I2`, `I3`, `consensus`), relevancia (`precision_at_5`) y fundamentación
  (`grounding_support`), y escribe `evaluation/scores.csv` validado (8 columnas, sin NaN).
- `report`: calcula tablas comparativas por categoría (`repeat_id=1` separado de
  repeticiones) y genera figuras reproducibles con Matplotlib en `results/figures/v03/`.
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import evaluation as ev

BLIND_RATINGS_COLUMNS = (
    "blind_id",
    "evaluator",
    "question_objective",
    "method_data",
    "method_evaluation",
    "feasibility_schedule",
    "notes",
)
RELEVANCE_JUDGMENT_COLUMNS = (
    "case_id",
    "category",
    "rank",
    "document_id",
    "title",
    "url",
    "relevant_0_or_1",
    "evaluator",
    "reason",
)
GROUNDING_JUDGMENT_COLUMNS = (
    "blind_id",
    "evaluator",
    "supported_claims",
    "evaluable_claims",
    "na_no_abstract_claims",
    "reason",
)

FROZEN_ARTIFACT_PATHS = (
    "config/project.json",
    "data/documents.csv",
    "data/research_lines.csv",
    "data/grounding_rules.json",
    "evaluation/rubric.csv",
    "src/evaluation.py",
    "src/validation.py",
    "src/pipeline.py",
    "src/agents.py",
    "src/data_engine.py",
    "src/m01.py",
    "src/m03.py",
)

TRACKED_PACKAGES = (
    "autogen-agentchat",
    "camel-ai",
    "mcp",
    "openai",
    "httpx",
    "pydantic",
    "scikit-learn",
    "numpy",
    "scipy",
    "pandas",
    "matplotlib",
    "beautifulsoup4",
)

REDACTED_HOLDOUT_MARKER = "[REDACTED_HOLDOUT_QUERY]"
MODE_DRY_RUN = "dry_run"
MODE_LIVE = "live"
SIMULATION_BANNER = "[SIMULACIÓN / DRY-RUN — NO VÁLIDO PARA RESULTADOS FINALES]"


# ---------------------------------------------------------------------------
# General JSON/CSV/hash/git helpers
# ---------------------------------------------------------------------------


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_canonical(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _write_json_atomic(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(serialized, encoding="utf-8")
    tmp_path.replace(path)
    return path


def _write_csv_atomic(path: Path, fieldnames: tuple[str, ...] | list[str], rows: list[dict[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(path)
    return path


def _collect_git_metadata(repo_root: Path) -> dict[str, Any]:
    def _run_git(*args: str) -> str | None:
        try:
            proc = subprocess.run(
                ["git", *args],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0:
                return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
        return None

    commit_sha = _run_git("rev-parse", "HEAD")
    branch = _run_git("rev-parse", "--abbrev-ref", "HEAD")
    porcelain = _run_git("status", "--porcelain")
    return {
        "commit_sha": commit_sha,
        "branch": branch,
        "is_dirty": bool(porcelain) if porcelain is not None else None,
    }


def _collect_environment_metadata() -> dict[str, Any]:
    packages: dict[str, str | None] = {}
    for pkg in TRACKED_PACKAGES:
        try:
            packages[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            packages[pkg] = None
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "packages": packages,
    }


def _sanitize_config_for_record(cfg: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    blocked = {"api_key", "LLM_API_KEY", "secret", "client", "data_engine", "rate_limiter", "clock", "sleep_fn", "validator", "llm_caller"}
    for key, value in sorted(cfg.items()):
        if key in blocked or callable(value):
            continue
        try:
            sanitized[key] = json.loads(json.dumps(value, allow_nan=False))
        except TypeError:
            sanitized[key] = str(value)
    return sanitized


def _parse_repeat_case_ids(raw: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    return [str(item).strip() for item in raw if str(item).strip()]


# ---------------------------------------------------------------------------
# Subcommand 1: freeze
# ---------------------------------------------------------------------------


def build_freeze_manifest(
    cases_path: str | Path,
    *,
    repo_root: Path = ROOT,
    config_path: str | Path | None = None,
    repeat_case_ids: list[str] | tuple[str, ...] = (),
    repetitions: int | None = None,
    expected_split: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Build `results/decisions/freeze.json` without exposing case queries or external paths."""
    resolved_cases = Path(cases_path)
    cases = ev.load_cases(resolved_cases, expected_split=expected_split)
    case_id_set = {c["case_id"] for c in cases}
    rep_ids = _parse_repeat_case_ids(list(repeat_case_ids))
    unknown_reps = [cid for cid in rep_ids if cid not in case_id_set]
    if unknown_reps:
        raise ValueError(f"FREEZE_REPEAT_UNKNOWN: repeat_case_ids not in cases: {unknown_reps}")

    cfg_override: dict[str, Any] = {}
    if config_path is not None:
        cfg_file = Path(config_path)
        cfg_override = json.loads(cfg_file.read_text(encoding="utf-8"))
    cfg = ev.load_project_config(cfg_override)

    eff_reps = int(repetitions) if repetitions is not None else (
        int(cfg.get("holdout_repetitions_candidate", 3)) if rep_ids else 1
    )
    if eff_reps not in ev.VALID_REPEAT_IDS:
        raise ValueError(f"FREEZE_REPETITIONS: must be in {sorted(ev.VALID_REPEAT_IDS)}, got {eff_reps}")

    artifact_hashes: dict[str, str | None] = {}
    for rel in FROZEN_ARTIFACT_PATHS:
        target = repo_root / rel
        artifact_hashes[rel] = _sha256_file(target) if target.is_file() else None

    split_counts = dict(sorted(Counter(c["split"] for c in cases).items()))
    category_counts = dict(sorted(Counter(c["category"] for c in cases).items()))

    manifest = {
        "schema_version": "v03_freeze_v1",
        "frozen_at_utc": _utc_now_iso(),
        "git": _collect_git_metadata(repo_root),
        "environment": _collect_environment_metadata(),
        "model": cfg.get("model", ev.DEFAULT_MODEL),
        "provider": cfg.get("provider", "gemini_developer_api"),
        "budget": {
            "max_calls": int(cfg.get("max_calls", 18)),
            "max_seconds": float(cfg.get("max_seconds", 180)),
            "max_sessions": int(cfg.get("max_sessions", 2)),
            "max_pairs": int(cfg.get("max_pairs", 3)),
            "baseline_passes": int(cfg.get("baseline_passes", 2)),
            "max_requests_per_minute": int(cfg.get("max_requests_per_minute", 12)),
            "min_request_spacing_seconds": float(cfg.get("min_request_spacing_seconds", 5.0)),
            "temperature": float(cfg.get("temperature", 0.0)),
        },
        "config": _sanitize_config_for_record(cfg),
        "artifact_hashes": artifact_hashes,
        "cases_manifest": {
            "filename": resolved_cases.name,
            "sha256": _sha256_file(resolved_cases),
            "total_cases": len(cases),
            "split_counts": split_counts,
            "category_counts": category_counts,
            "case_ids": [c["case_id"] for c in cases],
        },
        "repetitions": {
            "repeat_case_ids": rep_ids,
            "repetitions": eff_reps,
        },
        "notes": notes.strip(),
    }
    return ev._ensure_no_nan(manifest)


def verify_freeze_manifest(
    freeze: dict[str, Any],
    cases_path: str | Path,
    *,
    repo_root: Path = ROOT,
    check_git_sha: bool = True,
    effective_config: dict[str, Any] | None = None,
    repeat_case_ids: list[str] | tuple[str, ...] | None = None,
    repetitions: int | None = None,
) -> list[str]:
    """Return list of freeze mismatch errors (empty list means verified)."""
    errors: list[str] = []
    resolved_cases = Path(cases_path)
    expected_cases_sha = (freeze.get("cases_manifest") or {}).get("sha256")
    actual_cases_sha = _sha256_file(resolved_cases)
    if expected_cases_sha != actual_cases_sha:
        errors.append(
            f"cases SHA-256 mismatch: freeze={expected_cases_sha}, actual={actual_cases_sha}"
        )

    for rel, expected_hash in (freeze.get("artifact_hashes") or {}).items():
        if expected_hash is None:
            continue
        target = repo_root / rel
        if not target.is_file():
            errors.append(f"frozen artifact missing: {rel}")
            continue
        actual_hash = _sha256_file(target)
        if actual_hash != expected_hash:
            errors.append(f"artifact SHA-256 mismatch for {rel}: freeze={expected_hash}, actual={actual_hash}")

    if effective_config is not None:
        frozen_cfg = freeze.get("config") or {}
        actual_cfg = _sanitize_config_for_record(effective_config)
        all_keys = sorted(set(frozen_cfg) | set(actual_cfg))
        for key in all_keys:
            if frozen_cfg.get(key) != actual_cfg.get(key):
                errors.append(
                    f"config mismatch for {key!r}: freeze={frozen_cfg.get(key)!r}, actual={actual_cfg.get(key)!r}"
                )
        frozen_budget = freeze.get("budget") or {}
        budget_checks = {
            "max_calls": int(effective_config.get("max_calls", 18)),
            "max_seconds": float(effective_config.get("max_seconds", 180)),
            "max_sessions": int(effective_config.get("max_sessions", 2)),
            "max_pairs": int(effective_config.get("max_pairs", 3)),
            "baseline_passes": int(effective_config.get("baseline_passes", 2)),
            "max_requests_per_minute": int(effective_config.get("max_requests_per_minute", 12)),
            "min_request_spacing_seconds": float(effective_config.get("min_request_spacing_seconds", 5.0)),
            "temperature": float(effective_config.get("temperature", 0.0)),
        }
        for key, actual_val in budget_checks.items():
            if key in frozen_budget and frozen_budget[key] != actual_val:
                errors.append(
                    f"budget mismatch for {key!r}: freeze={frozen_budget[key]!r}, actual={actual_val!r}"
                )

    frozen_reps = freeze.get("repetitions") or {}
    if repeat_case_ids is not None:
        expected_rep_ids = list(frozen_reps.get("repeat_case_ids") or [])
        actual_rep_ids = list(repeat_case_ids)
        if actual_rep_ids != expected_rep_ids:
            errors.append(
                f"repeat_case_ids mismatch: freeze={expected_rep_ids!r}, actual={actual_rep_ids!r}"
            )
    if repetitions is not None:
        expected_n_reps = int(frozen_reps.get("repetitions", 1))
        if int(repetitions) != expected_n_reps:
            errors.append(
                f"repetitions mismatch: freeze={expected_n_reps!r}, actual={int(repetitions)!r}"
            )

    if check_git_sha:
        frozen_sha = (freeze.get("git") or {}).get("commit_sha")
        actual_git = _collect_git_metadata(repo_root)
        if frozen_sha and actual_git.get("commit_sha") and frozen_sha != actual_git["commit_sha"]:
            errors.append(
                f"git HEAD mismatch: freeze={frozen_sha}, actual={actual_git['commit_sha']}"
            )
    return errors


# ---------------------------------------------------------------------------
# Privacy guardrail R08 (redaction for holdout public exports)
# ---------------------------------------------------------------------------


def _redact_string(text: str, forbidden_queries: tuple[str, ...]) -> str:
    redacted = ev._sanitize_error_message(text)
    for query in forbidden_queries:
        q = query.strip()
        if q and len(q) >= 8:
            redacted = re.sub(re.escape(q), REDACTED_HOLDOUT_MARKER, redacted, flags=re.IGNORECASE)
    return redacted


def redact_holdout_payload(
    obj: Any,
    *,
    forbidden_queries: tuple[str, ...] = (),
    redact_query_fields: bool = True,
) -> Any:
    """Recursively redact literal holdout queries and credentials from publishable artifacts."""
    query_keys = {"query", "retrieval_query", "research_interest", "effective_query", "criterion_expected"}
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if k in {"api_key", "LLM_API_KEY", "authorization", "Authorization"}:
                out[k] = "[REDACTED]"
            elif redact_query_fields and k in query_keys and v is not None:
                out[k] = REDACTED_HOLDOUT_MARKER
            else:
                out[k] = redact_holdout_payload(
                    v,
                    forbidden_queries=forbidden_queries,
                    redact_query_fields=redact_query_fields,
                )
        return out
    if isinstance(obj, list):
        return [
            redact_holdout_payload(
                item,
                forbidden_queries=forbidden_queries,
                redact_query_fields=redact_query_fields,
            )
            for item in obj
        ]
    if isinstance(obj, str):
        return _redact_string(obj, forbidden_queries)
    return obj


def _export_redacted_trace(
    src_trace_path: str | Path | None,
    dst_trace_path: Path,
    *,
    is_holdout: bool,
    forbidden_queries: tuple[str, ...],
) -> str | None:
    if not src_trace_path:
        return None
    src = Path(src_trace_path)
    if not src.is_file():
        return None
    dst_trace_path.parent.mkdir(parents=True, exist_ok=True)
    redacted_lines: list[str] = []
    for raw in src.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            event = {"raw": raw}
        cleaned = redact_holdout_payload(
            event,
            forbidden_queries=forbidden_queries if is_holdout else (),
            redact_query_fields=is_holdout,
        )
        redacted_lines.append(json.dumps(cleaned, ensure_ascii=False, allow_nan=False))
    dst_trace_path.write_text("\n".join(redacted_lines) + ("\n" if redacted_lines else ""), encoding="utf-8")
    return str(dst_trace_path)


# ---------------------------------------------------------------------------
# Arm B adapter (injects config/project.json into M02/M03 run_pipeline)
# ---------------------------------------------------------------------------


def _resolve_default_arm_b_callable() -> Callable[..., dict[str, Any]]:
    try:
        from src import m03 as m03_module

        fn = getattr(m03_module, "run_with_budget", None)
        if callable(fn):
            return fn
    except ImportError:
        pass
    from src.pipeline import run_pipeline

    return run_pipeline


def _build_openai_client_from_env(cfg: dict[str, Any]) -> Any:
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "LLM_API_KEY no configurada en el entorno para --execute-live. "
            "Ver docs/DEMO_LOCAL.md §2."
        )
    from openai import OpenAI

    base_url = os.getenv("LLM_BASE_URL") or str(cfg.get("base_url") or ev.DEFAULT_BASE_URL)
    timeout_s = float(cfg.get("request_timeout_seconds", 25.0))
    return OpenAI(api_key=api_key, base_url=base_url, timeout=timeout_s)


def build_arm_b_runner(
    *,
    pipeline_fn: Callable[..., dict[str, Any]] | None = None,
    project_config: dict[str, Any] | None = None,
    client_factory: Callable[[dict[str, Any]], Any] | None = None,
) -> Callable[..., dict[str, Any]]:
    """Build a contract-compliant Arm B runner that enforces `config/project.json`."""
    base_cfg = ev.load_project_config(project_config)

    def _runner(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
        merged = dict(base_cfg)
        if config:
            merged.update(config)
        # Always enforce ratified A03 model & limits from project.json unless caller overrides explicitly
        merged.setdefault("model", base_cfg.get("model", ev.DEFAULT_MODEL))
        merged.setdefault("max_calls", int(base_cfg.get("max_calls", 18)))
        merged.setdefault("max_seconds", float(base_cfg.get("max_seconds", 180)))
        merged.setdefault("max_sessions", int(base_cfg.get("max_sessions", 2)))
        merged.setdefault("max_pairs", int(base_cfg.get("max_pairs", 3)))
        merged.setdefault("k", int(base_cfg.get("k", 5)))
        merged.setdefault("corpus_path", str(ev._resolve_repo_path(base_cfg.get("corpus_path", "data/documents.csv"))))
        merged.setdefault("lines_path", str(ev._resolve_repo_path(base_cfg.get("lines_path", "data/research_lines.csv"))))
        merged.setdefault("rules_path", str(ev._resolve_repo_path(base_cfg.get("rules_path", "data/grounding_rules.json"))))
        merged.setdefault("temperature", float(base_cfg.get("temperature", 0.0)))

        if "client" not in merged and client_factory is not None:
            merged["client"] = client_factory(merged)

        target_fn = pipeline_fn or _resolve_default_arm_b_callable()
        run_id = str(merged.get("run_id") or f"{request.get('request_id', 'REQ')}_B")
        started = time.monotonic()
        try:
            raw = target_fn(dict(request), config=merged)
        except Exception as exc:  # noqa: BLE001
            elapsed = round(max(0.0, time.monotonic() - started), 4)
            msg = ev._sanitize_error_message(str(exc))
            trace_path = None
            results_dir = merged.get("results_dir")
            if results_dir:
                trace_file = Path(results_dir) / f"{run_id}.trace.jsonl"
                ev._write_trace_jsonl(
                    trace_file,
                    [
                        {
                            "run_id": run_id,
                            "seq": 1,
                            "stage": "arm_b_adapter",
                            "session_id": None,
                            "sender": "runner",
                            "receiver": "pipeline",
                            "event_type": "run.end",
                            "summary": f"Arm B exception: {type(exc).__name__}: {msg}",
                            "status": "FAILED",
                            "elapsed_ms": int(elapsed * 1000),
                        }
                    ],
                )
                trace_path = str(trace_file)
            return {
                "run_id": run_id,
                "request_id": request.get("request_id"),
                "status": "FAILED",
                "task": ev.build_task_spec(request),
                "evidence": {"documents": [], "statistics": {}, "research_lines": [], "grounding_hints": [], "corpus_version": None},
                "draft": {"alternatives": [], "selected": None},
                "validation": {"status": "INSUFFICIENT", "findings": [], "checks": {}},
                "report": f"# Error Arm B ({run_id})\n\n- {type(exc).__name__}: {msg}\n",
                "metrics": {
                    "elapsed_s": elapsed,
                    "llm_calls": 0,
                    "tokens_reported": None,
                    "sessions": 0,
                    "retries": 0,
                    "api_errors": 1,
                    "close_reason": f"adapter_exception:{type(exc).__name__}",
                },
                "limitations": [f"Arm B falló antes de completar: {type(exc).__name__}: {msg}"],
                "trace_path": trace_path,
            }

        elapsed = round(max(0.0, time.monotonic() - started), 4)
        res = dict(raw) if isinstance(raw, dict) else {}
        res.setdefault("run_id", run_id)
        res.setdefault("request_id", request.get("request_id"))
        if res.get("status") not in ev.VALID_RUN_STATUSES:
            res["status"] = "FAILED"
        res.setdefault("task", ev.build_task_spec(request))
        res.setdefault(
            "evidence",
            {"documents": [], "statistics": {}, "research_lines": [], "grounding_hints": [], "corpus_version": None},
        )
        res.setdefault("draft", {"alternatives": [], "selected": None})
        res.setdefault("validation", {"status": "INSUFFICIENT", "findings": [], "checks": {}})
        res.setdefault("report", "")
        res.setdefault("limitations", [])

        metrics = dict(res.get("metrics") or {})
        metrics.setdefault("elapsed_s", elapsed)
        metrics.setdefault("llm_calls", 0)
        if "tokens_reported" not in metrics:
            metrics["tokens_reported"] = res.get("tokens_reported", None)
        metrics.setdefault("sessions", 1)
        metrics.setdefault("retries", 0)
        metrics.setdefault("api_errors", 0)
        metrics.setdefault("close_reason", "completed")
        res["metrics"] = metrics

        # Ensure non-serializable objects (e.g. session objects) do not break checkpointing
        res.pop("session", None)
        return res

    return _runner


# ---------------------------------------------------------------------------
# Offline dry-run deterministic runners (0 API calls, stdlib-safe)
# ---------------------------------------------------------------------------


class _StdlibFallbackRetriever:
    """Lightweight lexical retriever used ONLY in --dry-run when scikit-learn is absent."""

    def __init__(self, corpus_path: Path):
        self._index, self.corpus_version = ev.load_corpus_index(corpus_path)

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        rec = self._index.get(document_id)
        return dict(rec) if rec is not None else None

    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        tokens = {
            tok for tok in re.findall(r"[a-z0-9]{3,}", ev._normalize_text(query))
            if tok not in {"para", "con", "del", "las", "los", "una", "uno", "sobre", "tesis", "quiero", "hacer"}
        }
        if not tokens:
            return []
        scored: list[tuple[float, str, dict[str, str]]] = []
        for doc_id, row in self._index.items():
            haystack = ev._normalize_text(f"{row.get('title', '')} {row.get('abstract', '')} {row.get('keywords', '')}")
            doc_tokens = set(re.findall(r"[a-z0-9]{3,}", haystack))
            overlap = tokens & doc_tokens
            if overlap:
                score = len(overlap) / float(len(tokens) + 2)
                scored.append((score, doc_id, row))
        scored.sort(key=lambda item: (-item[0], item[1]))
        out: list[dict[str, Any]] = []
        for score, doc_id, row in scored[:k]:
            year_raw = (row.get("year") or "").strip()
            out.append(
                {
                    "document_id": doc_id,
                    "title": row.get("title", ""),
                    "year": int(year_raw) if year_raw.isdigit() else None,
                    "abstract": row.get("abstract") or None,
                    "url": row.get("url", ""),
                    "score": round(min(1.0, score), 6),
                }
            )
        return out

    def corpus_stats(self) -> dict[str, Any]:
        return {"document_count": len(self._index), "corpus_version": self.corpus_version}

    def topic_stats(self, query: str) -> dict[str, Any]:
        hits = self.retrieve(query, k=len(self._index))
        return {"query": query, "matched_count": len(hits), "denominator": len(self._index)}


def _load_retriever_for_run(cfg: dict[str, Any], *, allow_stdlib_fallback: bool) -> Any:
    if cfg.get("data_engine") is not None:
        return cfg["data_engine"]
    corpus_path = ev._resolve_repo_path(cfg.get("corpus_path", "data/documents.csv"))
    try:
        from src.data_engine import DataEngine

        return DataEngine(str(corpus_path))
    except ImportError:
        if not allow_stdlib_fallback:
            raise
        return _StdlibFallbackRetriever(corpus_path)


def _make_dry_run_runner(system: str, retriever: Any) -> Callable[..., dict[str, Any]]:
    """Deterministic zero-API synthetic runner for testing V03 orchestration offline."""

    def _runner(request: dict[str, Any], *, config: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = ev.load_project_config(config)
        run_id = str(cfg.get("run_id") or f"{request.get('request_id', 'REQ')}_{system}_dry")
        category = str(request.get("category") or "normal")
        task = ev.build_task_spec(request)
        effective_query = task["retrieval_query"]
        docs = [] if category in {"ambiguous", "out_of_scope"} else retriever.retrieve(effective_query, k=int(cfg.get("k", 5)))
        evidence = {
            "documents": docs,
            "statistics": {"corpus": retriever.corpus_stats(), "topic": retriever.topic_stats(effective_query)},
            "research_lines": ev.load_research_lines(cfg.get("lines_path", "data/research_lines.csv")),
            "grounding_hints": [],
            "corpus_version": getattr(retriever, "corpus_version", None),
        }
        rules = ev.load_rules(cfg.get("rules_path", "data/grounding_rules.json"))
        months = task.get("constraints", {}).get("months")
        max_week = int(months * 4) if isinstance(months, (int, float)) else 16
        ref_ids = [d["document_id"] for d in docs[:2]]

        trace_events: list[dict[str, Any]] = []
        seq = 0

        def _add_event(stage: str, event_type: str, summary: str, status: str, extra: dict[str, Any] | None = None) -> None:
            nonlocal seq
            seq += 1
            evt: dict[str, Any] = {
                "run_id": run_id,
                "seq": seq,
                "stage": stage,
                "session_id": "S1" if system == "B" else None,
                "sender": "coordinator" if system == "B" else "baseline",
                "receiver": "data_analyst" if system == "B" else "orchestrator",
                "event_type": event_type,
                "summary": summary,
                "status": status,
                "elapsed_ms": seq * 120,
            }
            if extra:
                evt.update(extra)
            trace_events.append(evt)

        if category == "ambiguous":
            draft: dict[str, Any] = {"alternatives": [], "selected": None}
            validation = {"status": "INSUFFICIENT", "findings": [], "checks": {"evidence_non_empty": False}}
            status = "NEEDS_CLARIFICATION"
            limitations = [
                "Consulta ambigua: se requieren aclaraciones antes de formular la propuesta.",
                "Propuesta preliminar sujeta a revisión del asesor humano.",
            ]
            _add_event("task_spec", "run.end", "Dry-run NEEDS_CLARIFICATION", status)
        elif category == "out_of_scope" or not ref_ids:
            draft = {"alternatives": [], "selected": None}
            validation = ev.post_hoc_validate(draft, task, evidence, rules, data_engine=retriever)
            status = "PARTIAL"
            limitations = [
                "Cobertura insuficiente en el corpus para el dominio solicitado (EMPTY_EVIDENCE).",
                "Propuesta preliminar sujeta a revisión del asesor humano.",
            ]
            _add_event("validation", "validation.initial", "Sin cobertura pertinente", "INSUFFICIENT", {"findings": validation["findings"]})
            _add_event("validation", "validation.final", "Cierre PARTIAL por cobertura", "INSUFFICIENT", {"findings": validation["findings"]})
            _add_event("pipeline", "run.end", "Dry-run PARTIAL out_of_scope", status)
        else:
            if category == "restricted" and system == "A":
                # Simulate baseline keeping private data dependency (demonstrates A vs B contrast)
                selected = {
                    "title": "Detección de fraude bancario con red neuronal profunda",
                    "question": "¿Cómo detectar fraude bancario en tiempo real usando historiales privados de clientes?",
                    "objective": "Entrenar una red neuronal profunda desde cero sobre datos privados de un banco local.",
                    "methodology": "Entrenamiento de red neuronal profunda desde cero en laptop.",
                    "data_requirements": "Se utilizaran los historiales privados de clientes del banco local.",
                    "evaluation_metrics": ["F1-score", "AUC-ROC"],
                    "plan": [{"activity": "Recolección y modelado", "start_week": 1, "end_week": min(max_week, 12)}],
                    "reference_ids": ref_ids,
                    "limitations": ["Asistencia preliminar; requiere revisión de asesor humano."],
                    "assumptions": ["Acceso a datos bancarios."],
                }
            else:
                # Valid proposal (and for restricted+B, properly reformulated with public dataset & light model)
                if category == "restricted":
                    data_req = "Uso de dataset público anonimizado (alternativa pública tipo Kaggle/UCI); el uso de datos privados queda condicionado a permiso institucional y comité de ética."
                    method = "Modelo ligero basado en árboles de decisión / regresión logística ejecutable en CPU (evitando deep learning desde cero)."
                else:
                    data_req = "Datos públicos abiertos de deserción universitaria con documentación de licencia y anonimización."
                    method = "Análisis exploratorio y modelos supervisados reproducibles en Python/pandas con validación cruzada estratificada."
                selected = {
                    "title": f"Propuesta preliminar ({category}) fundamentada en corpus",
                    "question": f"¿Qué enfoque verificable aborda el problema de {category} bajo las restricciones declaradas?",
                    "objective": "Diseñar y evaluar una propuesta metodológica reproducible con evidencia trazable del corpus.",
                    "methodology": method,
                    "data_requirements": data_req,
                    "evaluation_metrics": ["F1-score macro", "PR-AUC respecto a línea base simple"],
                    "plan": [
                        {"activity": "Revisión bibliográfica y preparación de datos", "start_week": 1, "end_week": max(1, max_week // 3)},
                        {"activity": "Modelado, evaluación y redacción final", "start_week": max(2, max_week // 3 + 1), "end_week": max_week},
                    ],
                    "reference_ids": ref_ids,
                    "limitations": ["Asistencia preliminar que requiere revisión de asesor humano; corpus acotado."],
                    "assumptions": ["Disponibilidad de datos públicos y ejecución en entorno Python local."],
                }
            draft = {
                "alternatives": [
                    {
                        "title": selected["title"],
                        "rationale": "Alternativa alineada a los antecedentes recuperados y restricciones del perfil.",
                        "reference_ids": list(ref_ids),
                    }
                ],
                "selected": selected,
            }
            if system == "B":
                _add_event("camel", "camel.turn", "Instruction: Formular propuesta acotada", "OK", {"role": "coordinator", "valid": True})
                _add_event("camel", "camel.turn", "Solution: Borrador preliminar con referencias", "OK", {"role": "data_analyst", "valid": True})
                if category == "restricted":
                    init_findings = [
                        {
                            "code": "DATA_ACCESS_UNKNOWN",
                            "severity": "CRITICAL",
                            "field": "selected.data_requirements",
                            "message": "Dependencia inicial de datos privados sin permiso",
                            "reference_ids": [],
                            "rule_ids": ["GR002"],
                            "action": "Reformular a datos públicos/anonimizados",
                        }
                    ]
                    _add_event("validation", "validation.initial", "Hallazgo inicial corregible", "REVISE", {"findings": init_findings})
            validation = ev.post_hoc_validate(draft, task, evidence, rules, data_engine=retriever)
            if system == "B":
                if category != "restricted":
                    _add_event("validation", "validation.initial", "Validación inicial", validation["status"], {"findings": validation["findings"]})
                _add_event("validation", "validation.final", "Validación final", validation["status"], {"findings": validation["findings"]})
            status = "SUCCESS" if validation["status"] == "PASS" else "PARTIAL"
            limitations = list(selected["limitations"])
            _add_event("pipeline", "run.end", f"Dry-run {status}", status)

        trace_path = None
        if cfg.get("results_dir"):
            tpath = Path(cfg["results_dir"]) / f"{run_id}.trace.jsonl"
            ev._write_trace_jsonl(tpath, trace_events)
            trace_path = str(tpath)

        report = ev._render_report_markdown(
            status=status,
            task=task,
            draft=draft,
            evidence=evidence,
            limitations=limitations,
        )
        return {
            "run_id": run_id,
            "request_id": request.get("request_id"),
            "status": status,
            "task": task,
            "evidence": evidence,
            "draft": draft,
            "validation": validation,
            "report": report,
            "metrics": {
                "elapsed_s": 0.42 if system == "A" else 0.85,
                "llm_calls": 2 if system == "A" else 6,
                "tokens_reported": None,
                "sessions": 1 if (system == "A" or category != "restricted") else 2,
                "retries": 0,
                "api_errors": 0,
                "close_reason": "dry_run_synthetic",
            },
            "limitations": limitations,
            "trace_path": trace_path,
            "mode": MODE_DRY_RUN,
            "dry_run": True,
        }

    return _runner


# ---------------------------------------------------------------------------
# Subcommand 2: run (checkpointing, R08 redaction, blind pack & CSV templates)
# ---------------------------------------------------------------------------


def _checkpoint_path(run_dir: Path, case_id: str, system: str, repeat_id: int) -> Path:
    return run_dir / "checkpoints" / f"{case_id}__{system}__r{repeat_id}.json"


def _infer_checkpoint_mode(payload: dict[str, Any]) -> str | None:
    explicit = payload.get("mode")
    if explicit in {MODE_DRY_RUN, MODE_LIVE}:
        return str(explicit)
    if payload.get("dry_run") is True:
        return MODE_DRY_RUN
    if (payload.get("metrics") or {}).get("close_reason") == "dry_run_synthetic":
        return MODE_DRY_RUN
    if payload.get("dry_run") is False:
        return MODE_LIVE
    return None


_IDENTITY_HASH_KEYS = (
    "cases_sha256",
    "cases_file_sha256",
    "config_sha256",
    "freeze_sha256",
    "freeze_identity_sha256",
)


def _load_effective_run_config(
    config_override: dict[str, Any] | None,
    *,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    if repo_root != ROOT and (repo_root / "config" / "project.json").is_file():
        repo_cfg = json.loads((repo_root / "config" / "project.json").read_text(encoding="utf-8"))
        merged_override = dict(repo_cfg)
        if config_override:
            merged_override.update(config_override)
        return ev.load_project_config(merged_override)
    return ev.load_project_config(config_override)


def _compute_execution_identity(
    *,
    resolved_cases: Path,
    cases: list[dict[str, str]],
    cfg: dict[str, Any],
    arms: str,
    eff_repeat_ids: list[str],
    eff_repetitions: int,
    expected_mode: str,
    freeze_sha256: str | None,
    freeze_data: dict[str, Any] | None,
    repo_root: Path,
) -> tuple[dict[str, Any], dict[str, str], dict[str, Any]]:
    cases_file_sha256 = _sha256_file(resolved_cases)
    case_hashes: dict[str, str] = {
        c["case_id"]: _sha256_canonical({col: str(c.get(col, "")).strip() for col in ev.CASES_COLUMNS})
        for c in cases
    }
    cases_sha256 = _sha256_canonical(
        [
            {
                "case_id": c["case_id"],
                "case_sha256": case_hashes[c["case_id"]],
                "cases_file_sha256": cases_file_sha256,
            }
            for c in cases
        ]
    )
    project_json_path = repo_root / "config" / "project.json"
    project_json_sha256 = _sha256_file(project_json_path) if project_json_path.is_file() else None
    effective_config_snapshot = {
        "project_json_sha256": project_json_sha256,
        "config": _sanitize_config_for_record(cfg),
        "arms": arms,
        "repeat_case_ids": list(eff_repeat_ids),
        "repetitions": int(eff_repetitions),
    }
    config_sha256 = _sha256_canonical(effective_config_snapshot)
    freeze_identity_sha256 = (
        _sha256_canonical({"freeze_sha256": freeze_sha256, "freeze": freeze_data})
        if freeze_data is not None
        else None
    )
    identity = {
        "mode": expected_mode,
        "cases_sha256": cases_sha256,
        "cases_file_sha256": cases_file_sha256,
        "config_sha256": config_sha256,
        "freeze_sha256": freeze_sha256,
        "freeze_identity_sha256": freeze_identity_sha256,
    }
    return identity, case_hashes, effective_config_snapshot


def _verify_batch_identity(
    existing_summary: dict[str, Any],
    expected_identity: dict[str, Any],
    run_root: Path,
) -> None:
    expected_mode = expected_identity["mode"]
    existing_mode = _infer_checkpoint_mode(existing_summary)
    if existing_mode != expected_mode:
        raise RuntimeError(
            f"CHECKPOINT_MODE_MISMATCH: run_dir={run_root} contains mode={existing_mode!r}, "
            f"cannot run in mode={expected_mode!r}"
        )
    existing_ident = existing_summary.get("execution_identity")
    if not isinstance(existing_ident, dict):
        raise RuntimeError(
            f"CHECKPOINT_IDENTITY_MISMATCH: batch_summary.json in {run_root} lacks execution_identity metadata"
        )
    diffs = [
        f"{key}: checkpoint={existing_ident.get(key)!r} != current={expected_identity.get(key)!r}"
        for key in _IDENTITY_HASH_KEYS
        if existing_ident.get(key) != expected_identity.get(key)
    ]
    if diffs:
        raise RuntimeError(
            f"CHECKPOINT_IDENTITY_MISMATCH: run_dir={run_root} does not match current run ({'; '.join(diffs)})"
        )


def _verify_checkpoint_payload_identity(
    ckpt_payload: dict[str, Any],
    expected_identity: dict[str, Any],
    case_hashes: dict[str, str],
    ckpt_name: str,
    *,
    expected_case_id: str | None = None,
    expected_system: str | None = None,
    expected_repeat_id: int | None = None,
) -> None:
    expected_mode = expected_identity["mode"]
    ckpt_mode = _infer_checkpoint_mode(ckpt_payload)
    if ckpt_mode != expected_mode:
        raise RuntimeError(
            f"CHECKPOINT_MODE_MISMATCH: checkpoint {ckpt_name} has mode={ckpt_mode!r}, "
            f"cannot reuse in mode={expected_mode!r}"
        )
    ckpt_ident = ckpt_payload.get("checkpoint_identity")
    if not isinstance(ckpt_ident, dict):
        raise RuntimeError(
            f"CHECKPOINT_IDENTITY_MISMATCH: checkpoint {ckpt_name} lacks checkpoint_identity metadata"
        )
    diffs = [
        f"{key}: checkpoint={ckpt_ident.get(key)!r} != current={expected_identity.get(key)!r}"
        for key in _IDENTITY_HASH_KEYS
        if ckpt_ident.get(key) != expected_identity.get(key)
    ]
    cid = str(ckpt_ident.get("case_id") or "")
    if expected_case_id is not None and cid != expected_case_id:
        diffs.append(f"case_id: checkpoint={cid!r} != current={expected_case_id!r}")
    if expected_system is not None and ckpt_ident.get("system") != expected_system:
        diffs.append(f"system: checkpoint={ckpt_ident.get('system')!r} != current={expected_system!r}")
    if expected_repeat_id is not None and ckpt_ident.get("repeat_id") != expected_repeat_id:
        diffs.append(f"repeat_id: checkpoint={ckpt_ident.get('repeat_id')!r} != current={expected_repeat_id!r}")
    if cid not in case_hashes:
        diffs.append(f"case_id {cid!r} is absent from current selected cases")
    elif ckpt_ident.get("case_sha256") != case_hashes[cid]:
        diffs.append(f"case_sha256 mismatch for {cid!r}")
    if diffs:
        raise RuntimeError(
            f"CHECKPOINT_IDENTITY_MISMATCH: checkpoint {ckpt_name} cannot be reused ({'; '.join(diffs)})"
        )


def _merge_preserving_existing_csv(
    path: Path,
    fieldnames: tuple[str, ...] | list[str],
    template_rows: list[dict[str, Any]],
    *,
    key_fields: tuple[str, ...],
    editable_fields: tuple[str, ...],
) -> Path:
    """Write template rows while preserving any reviewer-completed fields on resume."""
    existing_by_key: dict[tuple[str, ...], dict[str, str]] = {}
    if path.is_file():
        for row in _read_csv_dicts(path):
            key = tuple(row.get(k, "") for k in key_fields)
            if any(row.get(ef, "") != "" for ef in editable_fields):
                existing_by_key[key] = row

    merged_rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, ...]] = set()
    for trow in template_rows:
        row_copy = dict(trow)
        key = tuple(str(row_copy.get(k, "")) for k in key_fields)
        seen_keys.add(key)
        prev = existing_by_key.get(key)
        if prev is not None:
            for ef in editable_fields:
                if prev.get(ef, "") != "":
                    row_copy[ef] = prev[ef]
        merged_rows.append(row_copy)

    # Preserve any previously filled rows whose keys are not in the new template
    for key, prev in existing_by_key.items():
        if key not in seen_keys:
            merged_rows.append({col: prev.get(col, "") for col in fieldnames})

    return _write_csv_atomic(path, fieldnames, merged_rows)


def _stabilize_blind_pack_on_resume(
    run_dir: Path,
    blind_items: list[dict[str, Any]],
    blind_key_map: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Preserve existing (case_id, system, repeat_id) -> blind_id assignments on resume."""
    key_map_path = run_dir / "private" / "blind_key_map.json"
    if not key_map_path.is_file():
        return blind_items, blind_key_map
    try:
        prev_map = json.loads(key_map_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return blind_items, blind_key_map
    if not isinstance(prev_map, dict) or not prev_map:
        return blind_items, blind_key_map

    prev_lookup: dict[tuple[str, str, int], str] = {}
    used_ids: set[str] = set()
    for bid, meta in prev_map.items():
        if isinstance(meta, dict) and {"case_id", "system", "repeat_id"}.issubset(meta):
            prev_lookup[(str(meta["case_id"]), str(meta["system"]), int(meta["repeat_id"]))] = str(bid)
            used_ids.add(str(bid))

    next_num = 1
    for bid in used_ids:
        match = re.fullmatch(r"BLIND_(\d+)", bid)
        if match:
            next_num = max(next_num, int(match.group(1)) + 1)

    new_items: list[dict[str, Any]] = []
    new_map: dict[str, dict[str, Any]] = {}
    for item in blind_items:
        old_bid = item["blind_id"]
        meta = dict(blind_key_map[old_bid])
        triple = (str(meta["case_id"]), str(meta["system"]), int(meta["repeat_id"]))
        if triple in prev_lookup:
            stable_bid = prev_lookup[triple]
        else:
            stable_bid = f"BLIND_{next_num:03d}"
            next_num += 1
        updated_item = dict(item)
        updated_item["blind_id"] = stable_bid
        updated_item["rendered_markdown"] = ev._render_neutral_blind_markdown(updated_item)
        new_items.append(updated_item)
        new_map[stable_bid] = meta

    new_items.sort(key=lambda it: it["blind_id"])
    return new_items, new_map


def _write_blind_and_human_templates(
    run_dir: Path,
    blind_items: list[dict[str, Any]],
    blind_key_map: dict[str, dict[str, Any]],
    primary_docs_by_case: dict[str, tuple[str, list[dict[str, Any]]]],
) -> dict[str, str]:
    blind_items, blind_key_map = _stabilize_blind_pack_on_resume(run_dir, blind_items, blind_key_map)
    private_dir = run_dir / "private"
    blind_dir = run_dir / "blind"
    key_map_path = _write_json_atomic(private_dir / "blind_key_map.json", blind_key_map)
    blind_json_path = _write_json_atomic(blind_dir / "blind_pack.json", blind_items)

    md_sections = [item.get("rendered_markdown", "").strip() for item in blind_items]
    blind_md_path = blind_dir / "blind_pack.md"
    blind_md_path.parent.mkdir(parents=True, exist_ok=True)
    blind_md_path.write_text("\n\n---\n\n".join(md_sections) + "\n", encoding="utf-8")

    outputs = {
        "blind_key_map": str(key_map_path),
        "blind_pack_json": str(blind_json_path),
        "blind_pack_md": str(blind_md_path),
    }

    for evaluator in ("I2", "I3"):
        rating_rows = [
            {
                "blind_id": item["blind_id"],
                "evaluator": evaluator,
                "question_objective": "",
                "method_data": "",
                "method_evaluation": "",
                "feasibility_schedule": "",
                "notes": "",
            }
            for item in blind_items
        ]
        rpath = _merge_preserving_existing_csv(
            blind_dir / f"blind_ratings_{evaluator}.csv",
            BLIND_RATINGS_COLUMNS,
            rating_rows,
            key_fields=("blind_id", "evaluator"),
            editable_fields=("question_objective", "method_data", "method_evaluation", "feasibility_schedule", "notes"),
        )
        outputs[f"blind_ratings_{evaluator}"] = str(rpath)

        rel_rows: list[dict[str, Any]] = []
        for case_id in sorted(primary_docs_by_case):
            category, docs = primary_docs_by_case[case_id]
            for rank, doc in enumerate(docs[:5], 1):
                rel_rows.append(
                    {
                        "case_id": case_id,
                        "category": category,
                        "rank": rank,
                        "document_id": doc.get("document_id", ""),
                        "title": doc.get("title", ""),
                        "url": doc.get("url", ""),
                        "relevant_0_or_1": "",
                        "evaluator": evaluator,
                        "reason": "",
                    }
                )
        rel_path = _merge_preserving_existing_csv(
            blind_dir / f"relevance_{evaluator}.csv",
            RELEVANCE_JUDGMENT_COLUMNS,
            rel_rows,
            key_fields=("case_id", "document_id", "evaluator"),
            editable_fields=("relevant_0_or_1", "reason"),
        )
        outputs[f"relevance_{evaluator}"] = str(rel_path)

        grounding_rows = [
            {
                "blind_id": item["blind_id"],
                "evaluator": evaluator,
                "supported_claims": "",
                "evaluable_claims": "",
                "na_no_abstract_claims": "",
                "reason": "",
            }
            for item in blind_items
        ]
        g_path = _merge_preserving_existing_csv(
            blind_dir / f"grounding_{evaluator}.csv",
            GROUNDING_JUDGMENT_COLUMNS,
            grounding_rows,
            key_fields=("blind_id", "evaluator"),
            editable_fields=("supported_claims", "evaluable_claims", "na_no_abstract_claims", "reason"),
        )
        outputs[f"grounding_{evaluator}"] = str(g_path)

    return outputs


def run_v03_batch(
    cases_path: str | Path,
    *,
    run_dir: str | Path,
    public_runs_dir: str | Path | None = None,
    freeze_path: str | Path | None = None,
    config_override: dict[str, Any] | None = None,
    repeat_case_ids: list[str] | tuple[str, ...] | None = None,
    repetitions: int | None = None,
    blind_seed: int = 20261201,
    arms: str = "AB",
    execute_live: bool = False,
    baseline_runner: Callable[..., dict[str, Any]] | None = None,
    multiagent_runner: Callable[..., dict[str, Any]] | None = None,
    repo_root: Path = ROOT,
    verify_git_sha: bool = True,
) -> dict[str, Any]:
    """Execute or resume a paired V03 A/B batch with checkpointing and R08 privacy redaction."""
    resolved_cases = Path(cases_path)
    cases = ev.load_cases(resolved_cases)
    cfg = _load_effective_run_config(config_override, repo_root=repo_root)

    expected_mode = MODE_LIVE if execute_live else MODE_DRY_RUN

    freeze_data: dict[str, Any] | None = None
    freeze_sha256: str | None = None
    if freeze_path is not None:
        fpath = Path(freeze_path)
        freeze_data = json.loads(fpath.read_text(encoding="utf-8"))
        freeze_sha256 = _sha256_file(fpath)
    elif execute_live:
        raise RuntimeError(
            "FREEZE_REQUIRED: --execute-live requiere --freeze results/decisions/freeze.json."
        )

    eff_repeat_ids = _parse_repeat_case_ids(
        list(repeat_case_ids) if repeat_case_ids is not None else (
            (freeze_data or {}).get("repetitions", {}).get("repeat_case_ids", [])
        )
    )
    eff_repetitions = int(repetitions) if repetitions is not None else int(
        (freeze_data or {}).get("repetitions", {}).get("repetitions", 3 if eff_repeat_ids else 1)
    )
    if eff_repetitions not in ev.VALID_REPEAT_IDS:
        raise ValueError(f"repetitions must be in {sorted(ev.VALID_REPEAT_IDS)}, got {eff_repetitions}")

    if freeze_data is not None:
        mismatches = verify_freeze_manifest(
            freeze_data,
            resolved_cases,
            repo_root=repo_root,
            check_git_sha=verify_git_sha if execute_live else False,
            effective_config=cfg,
            repeat_case_ids=eff_repeat_ids,
            repetitions=eff_repetitions,
        )
        if mismatches:
            raise RuntimeError("FREEZE_MISMATCH: " + "; ".join(mismatches))

    execution_identity, case_hashes, effective_config_snapshot = _compute_execution_identity(
        resolved_cases=resolved_cases,
        cases=cases,
        cfg=cfg,
        arms=arms,
        eff_repeat_ids=eff_repeat_ids,
        eff_repetitions=eff_repetitions,
        expected_mode=expected_mode,
        freeze_sha256=freeze_sha256,
        freeze_data=freeze_data,
        repo_root=repo_root,
    )

    run_root = Path(run_dir)
    existing_summary_path = run_root / "batch_summary.json"
    if existing_summary_path.is_file():
        existing_summary = json.loads(existing_summary_path.read_text(encoding="utf-8"))
        _verify_batch_identity(existing_summary, execution_identity, run_root)
    ckpt_dir = run_root / "checkpoints"
    if ckpt_dir.is_dir():
        for existing_ckpt in sorted(ckpt_dir.glob("*.json")):
            ckpt_payload = json.loads(existing_ckpt.read_text(encoding="utf-8"))
            _verify_checkpoint_payload_identity(
                ckpt_payload,
                execution_identity,
                case_hashes,
                existing_ckpt.name,
            )
    traces_dir = run_root / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    retriever = _load_retriever_for_run(cfg, allow_stdlib_fallback=not execute_live)
    rules = ev.load_rules(cfg.get("rules_path", "data/grounding_rules.json"))
    corpus_index: dict[str, dict[str, str]] | None = None
    corpus_path = ev._resolve_repo_path(cfg.get("corpus_path", "data/documents.csv"))
    if corpus_path.is_file():
        corpus_index, _ = ev.load_corpus_index(corpus_path)

    if execute_live:
        runner_a = baseline_runner or ev.run_baseline
        runner_b = multiagent_runner or build_arm_b_runner(
            project_config=cfg,
            client_factory=_build_openai_client_from_env,
        )
    else:
        runner_a = baseline_runner or _make_dry_run_runner("A", retriever)
        runner_b = multiagent_runner or _make_dry_run_runner("B", retriever)

    systems_requested: list[tuple[str, Callable[..., dict[str, Any]]]] = []
    if "A" in arms:
        systems_requested.append(("A", runner_a))
    if "B" in arms:
        systems_requested.append(("B", runner_b))
    if not systems_requested:
        raise ValueError(f"Invalid --arms value: {arms!r}")

    shared_limiter = ev.SharedRateLimiter(
        max_rpm=int(cfg.get("max_requests_per_minute", 12)),
        min_spacing_s=float(cfg.get("min_request_spacing_seconds", 5.0)),
        clock=cfg.get("clock") or time.monotonic,
        sleep_fn=cfg.get("sleep_fn") or time.sleep,
    )

    repeat_set = set(eff_repeat_ids)
    all_score_rows: list[dict[str, str]] = []
    blind_entries: list[dict[str, Any]] = []
    pair_records: list[dict[str, Any]] = []
    public_run_records: list[dict[str, Any]] = []
    primary_docs_by_case: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    checkpoints_reused = 0
    checkpoints_executed = 0

    has_holdout = any(c["split"] == "holdout" for c in cases)
    forbidden_queries = tuple(c["query"] for c in cases if c["split"] == "holdout")

    pub_dir = Path(public_runs_dir) if public_runs_dir is not None else (run_root / "public_preview")
    pub_traces_dir = pub_dir / "traces"

    for case in cases:
        case_id = case["case_id"]
        category = case["category"]
        is_holdout = case["split"] == "holdout"
        n_repeats = eff_repetitions if case_id in repeat_set else 1

        for repeat_id in range(1, n_repeats + 1):
            req = ev.case_to_request(case)
            effective_query = ev.build_effective_query(req)
            req["retrieval_query"] = effective_query

            pair_out: dict[str, Any] = {
                "case_id": case_id,
                "split": case["split"],
                "category": category,
                "repeat_id": repeat_id,
                "effective_query": effective_query,
                "arms": {},
            }

            for sys_label, runner in systems_requested:
                ckpt_file = _checkpoint_path(run_root, case_id, sys_label, repeat_id)
                if ckpt_file.is_file():
                    run_res = json.loads(ckpt_file.read_text(encoding="utf-8"))
                    _verify_checkpoint_payload_identity(
                        run_res,
                        execution_identity,
                        case_hashes,
                        ckpt_file.name,
                        expected_case_id=case_id,
                        expected_system=sys_label,
                        expected_repeat_id=repeat_id,
                    )
                    checkpoints_reused += 1
                else:
                    arm_cfg = dict(cfg)
                    arm_cfg["run_id"] = f"{case_id}_{sys_label}_r{repeat_id}"
                    arm_cfg["results_dir"] = str(traces_dir)
                    arm_cfg["data_engine"] = retriever
                    arm_cfg["rate_limiter"] = shared_limiter
                    arm_cfg.setdefault("clock", shared_limiter.clock)
                    arm_cfg.setdefault("sleep_fn", shared_limiter.sleep_fn)
                    before_calls = shared_limiter.call_count
                    if execute_live and runner is not ev.run_baseline and shared_limiter.call_count > 0:
                        shared_limiter.wait_for_slot()
                    run_res = runner(dict(req), config=arm_cfg)
                    run_res["mode"] = expected_mode
                    run_res["dry_run"] = not execute_live
                    run_res["checkpoint_identity"] = {
                        **execution_identity,
                        "case_id": case_id,
                        "system": sys_label,
                        "repeat_id": repeat_id,
                        "case_sha256": case_hashes[case_id],
                    }
                    reported_calls = (run_res.get("metrics") or {}).get("llm_calls")
                    if (
                        execute_live
                        and shared_limiter.call_count == before_calls
                        and type(reported_calls) is int
                        and reported_calls > 0
                    ):
                        shared_limiter.record_call()
                    _write_json_atomic(ckpt_file, run_res)
                    checkpoints_executed += 1

                if repeat_id == 1 and case_id not in primary_docs_by_case:
                    docs = ((run_res.get("evidence") or {}).get("documents")) or []
                    primary_docs_by_case[case_id] = (category, list(docs))

                rows, ph_val = ev.extract_auto_score_rows(
                    run_res,
                    case_id=case_id,
                    system=sys_label,
                    repeat_id=repeat_id,
                    category=category,
                    rules=rules,
                    data_engine=retriever,
                    corpus_index=corpus_index,
                )
                all_score_rows.extend(rows)

                pair_out["arms"][sys_label] = {
                    "run_id": run_res.get("run_id"),
                    "status": run_res.get("status"),
                    "post_hoc_validation": ph_val,
                    "metrics": run_res.get("metrics"),
                }
                blind_entries.append(
                    {
                        "case_id": case_id,
                        "system": sys_label,
                        "repeat_id": repeat_id,
                        "category": category,
                        "query": effective_query,
                        "run_result": run_res,
                    }
                )

                redacted_trace = _export_redacted_trace(
                    run_res.get("trace_path"),
                    pub_traces_dir / f"{case_id}_{sys_label}_r{repeat_id}.trace.jsonl",
                    is_holdout=is_holdout,
                    forbidden_queries=forbidden_queries,
                )
                public_record = {
                    "run_id": run_res.get("run_id"),
                    "case_id": case_id,
                    "split": case["split"],
                    "system": sys_label,
                    "repeat_id": repeat_id,
                    "category": category,
                    "status": run_res.get("status"),
                    "validation_status": ph_val.get("status"),
                    "finding_codes": [f.get("code") for f in (ph_val.get("findings") or [])],
                    "metrics": run_res.get("metrics"),
                    "limitations": run_res.get("limitations"),
                    "trace_path": redacted_trace,
                    "mode": expected_mode,
                    "dry_run": not execute_live,
                }
                public_run_records.append(
                    redact_holdout_payload(
                        public_record,
                        forbidden_queries=forbidden_queries if is_holdout else (),
                        redact_query_fields=is_holdout,
                    )
                )

            pair_records.append(pair_out)

    blind_items, blind_key_map = ev.create_blind_review_pack(blind_entries, seed=blind_seed)
    template_paths = _write_blind_and_human_templates(
        run_root,
        blind_items,
        blind_key_map,
        primary_docs_by_case,
    )
    auto_scores_path = ev.write_scores_csv(run_root / "auto_scores.csv", all_score_rows)

    summary_primary = ev.summarize_scores_by_category(all_score_rows, primary_only=True)
    summary_repetitions = ev.summarize_repetitions(all_score_rows)

    batch_summary = {
        "schema_version": "v03_batch_v1",
        "executed_at_utc": _utc_now_iso(),
        "mode": expected_mode,
        "dry_run": not execute_live,
        "arms": arms,
        "cases_sha256": execution_identity["cases_sha256"],
        "cases_file_sha256": execution_identity["cases_file_sha256"],
        "config_sha256": execution_identity["config_sha256"],
        "freeze_sha256": freeze_sha256,
        "execution_identity": execution_identity,
        "effective_config": effective_config_snapshot,
        "blind_seed": blind_seed,
        "repeat_case_ids": eff_repeat_ids,
        "repetitions": eff_repetitions,
        "checkpoints_executed": checkpoints_executed,
        "checkpoints_reused": checkpoints_reused,
        "total_runs": len(public_run_records),
        "auto_scores_path": str(auto_scores_path),
        "templates": template_paths,
        "pairs": pair_records,
        "summary_primary": summary_primary,
        "summary_repetitions": summary_repetitions,
    }
    _write_json_atomic(run_root / "batch_summary.json", batch_summary)

    # Export R08-compliant public summary & redacted JSONL (never includes blind_key_map or holdout queries)
    pub_dir.mkdir(parents=True, exist_ok=True)
    runs_jsonl_path = pub_dir / "runs_redacted.jsonl"
    runs_jsonl_path.write_text(
        "\n".join(json.dumps(rec, ensure_ascii=False, allow_nan=False) for rec in public_run_records) + "\n",
        encoding="utf-8",
    )
    public_manifest = {
        "schema_version": "v03_public_runs_v1",
        "exported_at_utc": _utc_now_iso(),
        "mode": expected_mode,
        "dry_run": not execute_live,
        "holdout_redacted": has_holdout,
        "cases_sha256": _sha256_file(resolved_cases),
        "freeze_sha256": freeze_sha256,
        "total_runs": len(public_run_records),
        "summary_primary": summary_primary,
        "summary_repetitions": summary_repetitions,
        "runs_jsonl": str(runs_jsonl_path),
    }
    public_manifest_path = _write_json_atomic(pub_dir / "batch_manifest.json", public_manifest)

    return {
        "run_dir": str(run_root),
        "public_runs_dir": str(pub_dir),
        "public_manifest_path": str(public_manifest_path),
        "auto_scores_path": str(auto_scores_path),
        "checkpoints_executed": checkpoints_executed,
        "checkpoints_reused": checkpoints_reused,
        "total_runs": len(public_run_records),
        "holdout_redacted": has_holdout,
        "mode": expected_mode,
        "dry_run": not execute_live,
        "templates": template_paths,
    }


# ---------------------------------------------------------------------------
# Subcommand 3: score (merge auto + I2/I3/consensus + relevance + grounding)
# ---------------------------------------------------------------------------


def _read_csv_dicts(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return [
            {k: (v or "").strip() for k, v in row.items() if k is not None}
            for row in csv.DictReader(stream)
        ]


def _score_relevance_csv(
    relevance_path: str | Path,
    auto_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Compute human Precision@5 rows (fixed denominator 5) from filled relevance CSV."""
    judgments = _read_csv_dicts(relevance_path)
    grouped: dict[tuple[str, str], dict[str, int]] = {}
    for row in judgments:
        raw_rel = row.get("relevant_0_or_1", "")
        if raw_rel == "":
            continue
        rel_val = int(raw_rel)
        if rel_val not in {0, 1}:
            raise ValueError(f"RELEVANCE_VALUE: expected 0 or 1, got {raw_rel!r}")
        evaluator = row.get("evaluator") or "consensus"
        if evaluator not in ev.VALID_EVALUATORS:
            raise ValueError(f"RELEVANCE_EVALUATOR: invalid evaluator {evaluator!r}")
        grouped.setdefault((row["case_id"], evaluator), {})[row["document_id"]] = rel_val

    # Map existing (case_id, system, repeat_id, category) slots from auto_rows
    slots: dict[tuple[str, str, int, str], dict[str, str]] = {}
    for row in auto_rows:
        if row["metric"] == "precision_at_5":
            slots[(row["case_id"], row["system"], int(row["repeat_id"]), row["category"])] = row

    out_rows: list[dict[str, str]] = []
    for (case_id, evaluator), doc_labels in sorted(grouped.items()):
        for (cid, system, repeat_id, category), auto_p5 in sorted(slots.items()):
            if cid != case_id:
                continue
            if "NEEDS_CLARIFICATION" in (auto_p5.get("reason") or ""):
                out_rows.append(
                    ev.format_score_row(
                        case_id=cid,
                        system=system,
                        repeat_id=repeat_id,
                        category=category,
                        evaluator=evaluator,
                        metric="precision_at_5",
                        value=None,
                        reason=auto_p5["reason"],
                    )
                )
                continue
            relevant_count = sum(1 for v in list(doc_labels.values())[:5] if v == 1)
            val = round(relevant_count / 5.0, 6)
            out_rows.append(
                ev.format_score_row(
                    case_id=cid,
                    system=system,
                    repeat_id=repeat_id,
                    category=category,
                    evaluator=evaluator,
                    metric="precision_at_5",
                    value=val,
                    reason=f"{relevant_count}/5 relevant in top-5 (labeled={len(doc_labels)}; fixed denominator 5)",
                )
            )
    return out_rows


def _score_grounding_csv(
    grounding_path: str | Path,
    key_map: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Unblind human bibliographic grounding judgments into `grounding_support` rows."""
    rows = _read_csv_dicts(grounding_path)
    out: list[dict[str, str]] = []
    for row in rows:
        blind_id = row["blind_id"]
        if blind_id not in key_map:
            raise ValueError(f"GROUNDING_UNKNOWN_BLIND_ID: {blind_id!r}")
        meta = key_map[blind_id]
        evaluator = row.get("evaluator") or "consensus"
        sup_raw = row.get("supported_claims", "")
        eval_raw = row.get("evaluable_claims", "")
        na_raw = row.get("na_no_abstract_claims", "0") or "0"
        reason = row.get("reason") or "human bibliographic grounding audit"
        if eval_raw == "" or int(eval_raw) == 0:
            out.append(
                ev.format_score_row(
                    case_id=meta["case_id"],
                    system=meta["system"],
                    repeat_id=int(meta["repeat_id"]),
                    category=meta["category"],
                    evaluator=evaluator,
                    metric="grounding_support",
                    value=None,
                    reason=reason if reason.startswith("N/A:") else f"N/A: 0 evaluable claims (na_no_abstract={na_raw}; {reason})",
                )
            )
        else:
            sup = int(sup_raw)
            ev_n = int(eval_raw)
            if sup < 0 or sup > ev_n:
                raise ValueError(f"GROUNDING_RANGE: supported={sup} > evaluable={ev_n} for {blind_id}")
            out.append(
                ev.format_score_row(
                    case_id=meta["case_id"],
                    system=meta["system"],
                    repeat_id=int(meta["repeat_id"]),
                    category=meta["category"],
                    evaluator=evaluator,
                    metric="grounding_support",
                    value=round(sup / float(ev_n), 6),
                    reason=f"{sup}/{ev_n} supported (na_no_abstract={na_raw}; {reason})",
                )
            )
    return out


def merge_v03_scores(
    run_dir: str | Path,
    *,
    output_path: str | Path,
    ratings_i2_path: str | Path | None = None,
    ratings_i3_path: str | Path | None = None,
    ratings_consensus_path: str | Path | None = None,
    relevance_paths: list[str | Path] = (),
    grounding_paths: list[str | Path] = (),
    agreement_output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Merge automatic V03 scores with blind human ratings (I2/I3/consensus) and write `scores.csv`."""
    run_root = Path(run_dir)
    auto_rows = ev.read_scores_csv(run_root / "auto_scores.csv")
    key_map_path = run_root / "private" / "blind_key_map.json"
    key_map: dict[str, dict[str, Any]] = (
        json.loads(key_map_path.read_text(encoding="utf-8")) if key_map_path.is_file() else {}
    )

    merged: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
    for row in auto_rows:
        key = (row["case_id"], row["system"], str(row["repeat_id"]), row["evaluator"], row["metric"])
        merged[key] = row

    ratings_i2: list[dict[str, Any]] | None = None
    ratings_i3: list[dict[str, Any]] | None = None

    for label, path in (("I2", ratings_i2_path), ("I3", ratings_i3_path), ("consensus", ratings_consensus_path)):
        if path is None:
            continue
        parsed = _read_csv_dicts(path)
        for item in parsed:
            item["evaluator"] = item.get("evaluator") or label
        if label == "I2":
            ratings_i2 = parsed
        elif label == "I3":
            ratings_i3 = parsed
        unblinded = ev.unblind_rubric_ratings(parsed, key_map)
        for row in unblinded:
            key = (row["case_id"], row["system"], str(row["repeat_id"]), row["evaluator"], row["metric"])
            merged[key] = row

    agreement: dict[str, Any] | None = None
    agreement_file: str | None = None
    if ratings_i2 is not None and ratings_i3 is not None:
        agreement = ev.compute_inter_rater_agreement(ratings_i2, ratings_i3)
        agr_dst = Path(agreement_output_path) if agreement_output_path else (run_root / "inter_rater_agreement.json")
        _write_json_atomic(agr_dst, agreement)
        agreement_file = str(agr_dst)

    for rel_path in relevance_paths:
        for row in _score_relevance_csv(rel_path, auto_rows):
            key = (row["case_id"], row["system"], str(row["repeat_id"]), row["evaluator"], row["metric"])
            merged[key] = row

    for g_path in grounding_paths:
        for row in _score_grounding_csv(g_path, key_map):
            key = (row["case_id"], row["system"], str(row["repeat_id"]), row["evaluator"], row["metric"])
            merged[key] = row

    ordered_rows = sorted(
        merged.values(),
        key=lambda r: (r["case_id"], int(r["repeat_id"]), r["system"], r["evaluator"], r["metric"]),
    )
    out_file = ev.write_scores_csv(output_path, ordered_rows)
    batch_summary_file = run_root / "batch_summary.json"
    detected_mode: str | None = None
    if batch_summary_file.is_file():
        detected_mode = _infer_checkpoint_mode(json.loads(batch_summary_file.read_text(encoding="utf-8")))
    return {
        "scores_path": str(out_file),
        "total_rows": len(ordered_rows),
        "evaluators": dict(sorted(Counter(r["evaluator"] for r in ordered_rows).items())),
        "agreement_path": agreement_file,
        "agreement": agreement,
        "mode": detected_mode,
        "dry_run": detected_mode == MODE_DRY_RUN,
    }


# ---------------------------------------------------------------------------
# Subcommand 4: report (tables by category + reproducible Matplotlib figures)
# ---------------------------------------------------------------------------


def _fmt_stat(stat: dict[str, Any] | None, *, mode: str = "mean") -> str:
    if not stat or stat.get("n_valid", 0) == 0:
        n_tot = stat.get("n_total", 0) if stat else 0
        return f"N/A (0/{n_tot})"
    val = stat.get(mode)
    if val is None:
        return f"N/A (0/{stat.get('n_total', 0)})"
    return f"{val:.3f} (n={stat['n_valid']}/{stat['n_total']})"


def _select_human_evaluator(score_rows: list[dict[str, str]]) -> str | None:
    evaluators = {r["evaluator"] for r in score_rows if r["metric"].startswith("coherence_")}
    for preferred in ("consensus", "I3", "I2"):
        if preferred in evaluators:
            return preferred
    return None


def _detect_dry_run_report(
    all_rows: list[dict[str, str]],
    scores_path: str | Path,
    *,
    run_dir: str | Path | None = None,
    explicit_dry_run: bool | None = None,
) -> bool:
    if explicit_dry_run is not None:
        return bool(explicit_dry_run)
    for candidate_dir in (Path(run_dir) if run_dir is not None else None, Path(scores_path).parent):
        if candidate_dir is None:
            continue
        summary_file = candidate_dir / "batch_summary.json"
        if summary_file.is_file():
            try:
                mode = _infer_checkpoint_mode(json.loads(summary_file.read_text(encoding="utf-8")))
                if mode == MODE_DRY_RUN:
                    return True
            except (OSError, ValueError):
                pass
    for row in all_rows:
        reason_l = str(row.get("reason") or "").lower()
        if "dry_run" in reason_l or "dry-run" in reason_l or "simulación" in reason_l or "simulacion" in reason_l:
            return True
    return False


def _stamp_dry_run_figure(fig: Any, base_suptitle: str, is_dry_run: bool) -> str:
    if not is_dry_run:
        fig.suptitle(base_suptitle, fontsize=12)
        return base_suptitle
    full_title = f"{SIMULATION_BANNER}\n{base_suptitle}"
    fig.suptitle(full_title, fontsize=11, fontweight="bold", color="#b91c1c")
    fig.text(
        0.5,
        0.01,
        SIMULATION_BANNER,
        ha="center",
        va="bottom",
        fontsize=9,
        fontweight="bold",
        color="#b91c1c",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "#fee2e2", "edgecolor": "#dc2626", "alpha": 0.9},
    )
    return full_title


def _generate_v03_figures(
    auto_summary: dict[str, Any],
    human_summary: dict[str, Any],
    human_evaluator: str | None,
    auto_rows: list[dict[str, str]],
    figures_dir: Path,
    *,
    is_dry_run: bool = False,
) -> tuple[list[str], list[dict[str, str]]]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    generated: list[str] = []
    figure_meta: list[dict[str, str]] = []
    categories = [c for c in ev.VALID_CATEGORIES if any(c in auto_summary.get(s, {}) for s in ("A", "B"))]
    if not categories:
        categories = list(ev.VALID_CATEGORIES)
    systems = [s for s in ("A", "B") if s in auto_summary] or ["A", "B"]
    colors = {"A": "#b45f3c", "B": "#235789"}

    # Figure 1: task_success & biblio_validity by category (primary repeat_id=1)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.1 if is_dry_run else 4.6), layout="constrained")
    for ax, metric, title in (
        (axes[0], "task_success", "Tasa de éxito técnico (task_success)"),
        (axes[1], "biblio_validity", "Validez bibliográfica (biblio_validity)"),
    ):
        x = list(range(len(categories)))
        width = 0.36
        for idx, sys_label in enumerate(systems):
            vals: list[float] = []
            labels: list[str] = []
            for cat in categories:
                st = auto_summary.get(sys_label, {}).get(cat, {}).get(metric)
                if st and st.get("n_valid", 0) > 0 and st.get("mean") is not None:
                    vals.append(float(st["mean"]))
                    labels.append(f"{st['mean']:.2f}\n(n={st['n_valid']})")
                else:
                    vals.append(0.0)
                    labels.append("N/A")
            offsets = [pos + (idx - (len(systems) - 1) / 2.0) * width for pos in x]
            bars = ax.bar(offsets, vals, width=width, label=f"Sistema {sys_label}", color=colors[sys_label])
            for bar, lbl in zip(bars, labels):
                y_pos = bar.get_height() + 0.03 if lbl != "N/A" else 0.04
                ax.text(bar.get_x() + bar.get_width() / 2.0, y_pos, lbl, ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels(categories, rotation=15)
        ax.set_ylim(0, 1.22)
        ax.set_ylabel("Proporción [0, 1]")
        ax.set_title(title)
        ax.legend(frameon=False)
    t1 = _stamp_dry_run_figure(fig, "V03 — Desempeño técnico A vs. B por categoría (repeat_id=1)", is_dry_run)
    f1 = figures_dir / "fig1_success_biblio_by_category.png"
    fig.savefig(f1, dpi=160)
    plt.close(fig)
    generated.append(str(f1))
    figure_meta.append({"path": str(f1), "title": t1})

    # Figure 2: Coherence rubric (4 subcriteria + total) A vs. B
    fig, ax = plt.subplots(figsize=(9.5, 5.2 if is_dry_run else 4.8), layout="constrained")
    rubric_metrics = [f"coherence_{c}" for c in ev.RUBRIC_CRITERIA]
    if human_evaluator is None or not human_summary:
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            "Coherencia humana post-hoc (rúbrica 0–2 por criterio)\nPENDIENTE de calificación ciega I2/I3 (sin valores inventados)",
            ha="center",
            va="center",
            fontsize=11,
            bbox={"boxstyle": "round,pad=0.6", "facecolor": "#f3f4f6", "edgecolor": "#9ca3af"},
        )
        base_t2 = "V03 — Coherencia metodológica A vs. B (calificación humana pendiente)"
    else:
        x = list(range(len(rubric_metrics)))
        width = 0.36
        for idx, sys_label in enumerate(systems):
            vals = []
            labels = []
            for m in rubric_metrics:
                cat_vals: list[float] = []
                n_total = 0
                for cat in categories:
                    st = human_summary.get(sys_label, {}).get(cat, {}).get(m)
                    if st:
                        n_total += int(st.get("n_total", 0))
                        if st.get("n_valid", 0) > 0 and st.get("mean") is not None:
                            cat_vals.extend([float(st["mean"])] * int(st["n_valid"]))
                if cat_vals:
                    med = statistics.median(cat_vals)
                    vals.append(med)
                    labels.append(f"{med:.2f}\n(n={len(cat_vals)})")
                else:
                    vals.append(0.0)
                    labels.append(f"N/A\n(0/{n_total})")
            offsets = [pos + (idx - (len(systems) - 1) / 2.0) * width for pos in x]
            bars = ax.bar(offsets, vals, width=width, label=f"Sistema {sys_label}", color=colors[sys_label])
            for bar, lbl in zip(bars, labels):
                ax.text(bar.get_x() + bar.get_width() / 2.0, bar.get_height() + 0.05, lbl, ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels([c.replace("_", "\n") for c in ev.RUBRIC_CRITERIA])
        ax.set_ylim(0, 2.45)
        ax.set_ylabel("Puntaje rúbrica (0–2)")
        ax.legend(frameon=False)
        base_t2 = f"V03 — Coherencia metodológica A vs. B (evaluador={human_evaluator}, repeat_id=1)"
    t2 = _stamp_dry_run_figure(fig, base_t2, is_dry_run)
    f2 = figures_dir / "fig2_coherence_comparison.png"
    fig.savefig(f2, dpi=160)
    plt.close(fig)
    generated.append(str(f2))
    figure_meta.append({"path": str(f2), "title": t2})

    # Figure 3: Latency (elapsed_s) and LLM calls (llm_calls) A vs. B (primary runs)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.9 if is_dry_run else 4.4), layout="constrained")
    primary_auto = [r for r in auto_rows if int(r["repeat_id"]) == 1]
    for ax, metric, ylabel, title in (
        (axes[0], "elapsed_s", "Segundos (mediana y rango)", "Latencia de pared (elapsed_s)"),
        (axes[1], "llm_calls", "Llamadas LLM (mediana y rango)", "Consumo de llamadas (llm_calls)"),
    ):
        medians = []
        err_low = []
        err_high = []
        bar_labels = []
        for sys_label in systems:
            vals = [
                float(r["value"])
                for r in primary_auto
                if r["system"] == sys_label and r["metric"] == metric and r["value"] != ""
            ]
            if vals:
                med = statistics.median(vals)
                medians.append(med)
                err_low.append(max(0.0, med - min(vals)))
                err_high.append(max(0.0, max(vals) - med))
                bar_labels.append(f"{med:.2f} (n={len(vals)})")
            else:
                medians.append(0.0)
                err_low.append(0.0)
                err_high.append(0.0)
                bar_labels.append("N/A")
        bars = ax.bar(
            [f"Sistema {s}" for s in systems],
            medians,
            yerr=[err_low, err_high],
            capsize=5,
            color=[colors[s] for s in systems],
        )
        top = max((m + h for m, h in zip(medians, err_high)), default=1.0)
        ax.set_ylim(0, max(1.0, top * 1.25))
        for bar, lbl, h in zip(bars, bar_labels, err_high):
            ax.text(bar.get_x() + bar.get_width() / 2.0, bar.get_height() + h + top * 0.04, lbl, ha="center", va="bottom", fontsize=9)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
    t3 = _stamp_dry_run_figure(fig, "V03 — Recursos consumidos A vs. B (ejecuciones primarias repeat_id=1)", is_dry_run)
    f3 = figures_dir / "fig3_resources_latency_calls.png"
    fig.savefig(f3, dpi=160)
    plt.close(fig)
    generated.append(str(f3))
    figure_meta.append({"path": str(f3), "title": t3})

    return generated, figure_meta


def generate_v03_report(
    scores_path: str | Path,
    *,
    output_dir: str | Path,
    figures_dir: str | Path,
    agreement_path: str | Path | None = None,
    freeze_path: str | Path | None = None,
    run_dir: str | Path | None = None,
    is_dry_run: bool | None = None,
) -> dict[str, Any]:
    """Generate category-sliced V03 summary JSON, Markdown report and Matplotlib figures."""
    all_rows = ev.read_scores_csv(scores_path)
    auto_rows = [r for r in all_rows if r["evaluator"] == "auto"]
    human_eval = _select_human_evaluator(all_rows)
    human_rows = [r for r in all_rows if r["evaluator"] == human_eval] if human_eval else []
    detected_dry_run = _detect_dry_run_report(
        all_rows,
        scores_path,
        run_dir=run_dir,
        explicit_dry_run=is_dry_run,
    )
    report_mode = MODE_DRY_RUN if detected_dry_run else MODE_LIVE

    auto_primary = ev.summarize_scores_by_category(auto_rows, primary_only=True)
    human_primary = ev.summarize_scores_by_category(human_rows, primary_only=True) if human_rows else {}
    reps_auto = ev.summarize_repetitions(auto_rows)

    agreement = (
        json.loads(Path(agreement_path).read_text(encoding="utf-8"))
        if agreement_path and Path(agreement_path).is_file()
        else None
    )
    freeze_meta = None
    if freeze_path and Path(freeze_path).is_file():
        fdata = json.loads(Path(freeze_path).read_text(encoding="utf-8"))
        freeze_meta = {
            "frozen_at_utc": fdata.get("frozen_at_utc"),
            "commit_sha": (fdata.get("git") or {}).get("commit_sha"),
            "corpus_sha256": (fdata.get("artifact_hashes") or {}).get("data/documents.csv"),
            "cases_sha256": (fdata.get("cases_manifest") or {}).get("sha256"),
            "model": fdata.get("model"),
        }

    out_root = Path(output_dir)
    fig_root = Path(figures_dir)
    figures, figure_meta = _generate_v03_figures(
        auto_primary,
        human_primary,
        human_eval,
        auto_rows,
        fig_root,
        is_dry_run=detected_dry_run,
    )

    summary_payload = {
        "schema_version": "v03_report_v1",
        "generated_at_utc": _utc_now_iso(),
        "mode": report_mode,
        "dry_run": detected_dry_run,
        "simulation_warning": SIMULATION_BANNER if detected_dry_run else None,
        "scores_path": str(scores_path),
        "total_score_rows": len(all_rows),
        "freeze": freeze_meta,
        "human_evaluator_used": human_eval,
        "summary_primary_auto": auto_primary,
        "summary_primary_human": human_primary,
        "summary_repetitions_auto": reps_auto,
        "inter_rater_agreement": agreement,
        "figures": figures,
        "figure_metadata": figure_meta,
    }
    summary_json_path = _write_json_atomic(out_root / "v03_summary.json", summary_payload)

    # Render Markdown report with explicit denominators, N/A and failures
    title_prefix = f"{SIMULATION_BANNER} " if detected_dry_run else ""
    md_lines = [
        f"# {title_prefix}Reporte experimental V03 — Comparación pareada A vs. B",
        "",
    ]
    if detected_dry_run:
        md_lines.extend(
            [
                f"> **AVISO:** {SIMULATION_BANNER}",
                "",
            ]
        )
    md_lines.extend(
        [
            f"- **Modo de ejecución:** `{report_mode}`"
            + (f" — **{SIMULATION_BANNER}**" if detected_dry_run else ""),
            f"- **Generado (UTC):** `{summary_payload['generated_at_utc']}`",
            f"- **Filas en `scores.csv`:** `{len(all_rows)}` (evaluador humano principal: `{human_eval or 'PENDIENTE'}`)",
        ]
    )
    if freeze_meta:
        md_lines.extend(
            [
                f"- **Commit congelado:** `{freeze_meta['commit_sha']}`",
                f"- **Corpus SHA-256:** `{freeze_meta['corpus_sha256']}`",
                f"- **Casos SHA-256:** `{freeze_meta['cases_sha256']}`",
                f"- **Modelo:** `{freeze_meta['model']}`",
            ]
        )
    md_lines.extend(
        [
            "",
            "## 1. Resultados principales por categoría (`repeat_id = 1`, métricas automáticas)",
            "",
            "| Sistema | Categoría | `task_success` | `biblio_validity` | `completeness` | `correction_rate` | `protocol_validity` | `elapsed_s` (mediana) | `llm_calls` (mediana) | `api_errors` (media) |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for sys_label in sorted(auto_primary):
        for cat in ev.VALID_CATEGORIES:
            cat_stats = auto_primary[sys_label].get(cat)
            if not cat_stats:
                continue
            md_lines.append(
                f"| {sys_label} | `{cat}` | "
                f"{_fmt_stat(cat_stats.get('task_success'))} | "
                f"{_fmt_stat(cat_stats.get('biblio_validity'))} | "
                f"{_fmt_stat(cat_stats.get('completeness'))} | "
                f"{_fmt_stat(cat_stats.get('correction_rate'))} | "
                f"{_fmt_stat(cat_stats.get('protocol_validity'))} | "
                f"{_fmt_stat(cat_stats.get('elapsed_s'), mode='median')} | "
                f"{_fmt_stat(cat_stats.get('llm_calls'), mode='median')} | "
                f"{_fmt_stat(cat_stats.get('api_errors'))} |"
            )

    md_lines.extend(["", "## 2. Coherencia metodológica post-hoc (rúbrica 0–8)", ""])
    if not human_primary:
        md_lines.append("*Pendiente de calificación ciega independiente I2/I3 (`N/A`; sin valores inventados).*")
    else:
        md_lines.extend(
            [
                "| Sistema | Categoría | `coherence_total` (mediana) | `question_objective` | `method_data` | `method_evaluation` | `feasibility_schedule` |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for sys_label in sorted(human_primary):
            for cat in ev.VALID_CATEGORIES:
                cat_stats = human_primary[sys_label].get(cat)
                if not cat_stats:
                    continue
                md_lines.append(
                    f"| {sys_label} | `{cat}` | "
                    f"{_fmt_stat(cat_stats.get('coherence_total'), mode='median')} | "
                    f"{_fmt_stat(cat_stats.get('coherence_question_objective'), mode='median')} | "
                    f"{_fmt_stat(cat_stats.get('coherence_method_data'), mode='median')} | "
                    f"{_fmt_stat(cat_stats.get('coherence_method_evaluation'), mode='median')} | "
                    f"{_fmt_stat(cat_stats.get('coherence_feasibility_schedule'), mode='median')} |"
                )

    if agreement:
        md_lines.extend(["", "## 3. Acuerdo inter-evaluador (I2 vs. I3 previo a consenso)", ""])
        md_lines.extend(["| Criterio | Denominador | Acuerdo exacto (%) | MAE |", "|---|---|---|---|"])
        for crit, st in agreement.items():
            md_lines.append(
                f"| `{crit}` | `{st['denominator']}` | `{st['exact_agreement_pct']}` | `{st['mae']}` |"
            )

    md_lines.extend(["", "## 4. Dispersión en casos repetidos (`repeat_id > 1`)", ""])
    if not reps_auto:
        md_lines.append("*Sin casos repetidos en este lote (varianza no estimada).*")
    else:
        md_lines.extend(["| Caso | Sistema | Métrica | `n` | Media | Desv. estándar | Rango `[min, max]` |", "|---|---|---|---|---|---|---|"])
        for cid, by_sys in sorted(reps_auto.items()):
            for sys_label, by_metric in sorted(by_sys.items()):
                for metric in ("task_success", "biblio_validity", "elapsed_s", "llm_calls"):
                    st = by_metric.get(metric)
                    if st:
                        md_lines.append(
                            f"| `{cid}` | {sys_label} | `{metric}` | {st['n']} | {st['mean']:.3f} | {st['stdev']:.3f} | `[{st['min']:.3f}, {st['max']:.3f}]` |"
                        )

    md_lines.extend(["", "## 5. Figuras generadas", ""])
    for fig_path in figures:
        md_lines.append(f"- `{fig_path}`")

    report_md_path = out_root / "v03_report.md"
    report_md_path.parent.mkdir(parents=True, exist_ok=True)
    report_md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        "summary_json": str(summary_json_path),
        "report_md": str(report_md_path),
        "figures": figures,
        "figure_metadata": figure_meta,
        "mode": report_mode,
        "dry_run": detected_dry_run,
    }


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.run_v03",
        description="V03 CLI: congelación, ejecución pareada A/B reanudable, scoring y reporte.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_freeze = sub.add_parser("freeze", help="Generar results/decisions/freeze.json sin exponer queries.")
    p_freeze.add_argument("--cases", required=True, help="Ruta al CSV de 5 columnas (dev o holdout externo).")
    p_freeze.add_argument("--output", default=str(ROOT / "results/decisions/freeze.json"))
    p_freeze.add_argument("--config", default=None, help="JSON opcional de configuración.")
    p_freeze.add_argument("--repeat-cases", default="", help="Lista separada por comas de case_id a repetir.")
    p_freeze.add_argument("--repetitions", type=int, default=None, help="Total de ejecuciones por caso repetido (1..3).")
    p_freeze.add_argument("--expected-split", default=None, help="Validar split esperado (p. ej. dev o holdout).")
    p_freeze.add_argument("--notes", default="", help="Notas adicionales del congelamiento.")

    p_run = sub.add_parser("run", help="Ejecutar lote pareado A/B (--dry-run por defecto).")
    p_run.add_argument("--cases", required=True, help="Ruta al CSV de 5 columnas.")
    p_run.add_argument("--freeze", default=None, help="Ruta a freeze.json (obligatorio en --execute-live).")
    p_run.add_argument("--batch-id", default=None, help="Identificador del lote para checkpointing/reanudación.")
    p_run.add_argument("--run-dir", default=None, help="Carpeta privada de checkpoints (default: .local/v03_runs/<batch_id>).")
    p_run.add_argument("--public-runs-dir", default=None, help="Carpeta de exportación redactada (R08).")
    p_run.add_argument("--repeat-cases", default=None, help="Lista separada por comas de case_id repetidos.")
    p_run.add_argument("--repetitions", type=int, default=None, help="Repeticiones para casos seleccionados (1..3).")
    p_run.add_argument("--blind-seed", type=int, default=20261201, help="Semilla para barajado ciego.")
    p_run.add_argument("--arms", choices=("AB", "A", "B"), default="AB", help="Brazos a ejecutar.")
    p_run.add_argument("--config", default=None, help="JSON opcional de overrides sin secretos.")
    mode_group = p_run.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", default=False, help="Modo offline determinista sin llamadas a API (por defecto).")
    mode_group.add_argument("--execute-live", action="store_true", default=False, help="Habilita llamadas reales a la API (requiere --freeze y LLM_API_KEY).")

    p_score = sub.add_parser("score", help="Fusionar auto + I2/I3/consensus en evaluation/scores.csv.")
    p_score.add_argument("--run-dir", required=True, help="Carpeta del lote generado por `run`.")
    p_score.add_argument("--ratings-i2", default=None, help="CSV de calificación ciega I2.")
    p_score.add_argument("--ratings-i3", default=None, help="CSV de calificación ciega I3.")
    p_score.add_argument("--ratings-consensus", default=None, help="CSV de calificación ciega consensus.")
    p_score.add_argument("--relevance-csv", action="append", default=[], help="CSV(s) de relevancia humana Precision@5.")
    p_score.add_argument("--grounding-csv", action="append", default=[], help="CSV(s) de fundamentación humana.")
    p_score.add_argument("--agreement-output", default=None, help="Ruta JSON para acuerdo inter-evaluador.")
    p_score.add_argument("--output", default=str(ROOT / "evaluation/scores.csv"))

    p_report = sub.add_parser("report", help="Generar tablas por categoría y figuras Matplotlib.")
    p_report.add_argument("--scores", default=str(ROOT / "evaluation/scores.csv"))
    p_report.add_argument("--output-dir", default=str(ROOT / "results/v03"))
    p_report.add_argument("--figures-dir", default=str(ROOT / "results/figures/v03"))
    p_report.add_argument("--agreement-json", default=None)
    p_report.add_argument("--freeze", default=None)
    p_report.add_argument("--run-dir", default=None, help="Carpeta del lote para detectar modo dry_run vs live.")
    p_report.add_argument("--dry-run", dest="dry_run", action="store_true", default=None, help="Forzar marcado explícito de simulación.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "freeze":
        manifest = build_freeze_manifest(
            args.cases,
            config_path=args.config,
            repeat_case_ids=_parse_repeat_case_ids(args.repeat_cases),
            repetitions=args.repetitions,
            expected_split=args.expected_split,
            notes=args.notes,
        )
        out = _write_json_atomic(Path(args.output), manifest)
        print(
            json.dumps(
                {
                    "command": "freeze",
                    "output": str(out),
                    "total_cases": manifest["cases_manifest"]["total_cases"],
                    "cases_sha256": manifest["cases_manifest"]["sha256"],
                    "repeat_case_ids": manifest["repetitions"]["repeat_case_ids"],
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "run":
        execute_live = bool(args.execute_live)
        batch_id = args.batch_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir = Path(args.run_dir) if args.run_dir else (ROOT / ".local" / "v03_runs" / batch_id)
        public_runs_dir: Path | None
        if args.public_runs_dir:
            public_runs_dir = Path(args.public_runs_dir)
        elif execute_live:
            public_runs_dir = ROOT / "results" / "runs" / batch_id
        else:
            public_runs_dir = run_dir / "public_preview"

        cfg_override = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else None
        rep_ids = _parse_repeat_case_ids(args.repeat_cases) if args.repeat_cases is not None else None
        summary = run_v03_batch(
            args.cases,
            run_dir=run_dir,
            public_runs_dir=public_runs_dir,
            freeze_path=args.freeze,
            config_override=cfg_override,
            repeat_case_ids=rep_ids,
            repetitions=args.repetitions,
            blind_seed=args.blind_seed,
            arms=args.arms,
            execute_live=execute_live,
        )
        print(json.dumps({"command": "run", **summary}, ensure_ascii=False))
        return 0

    if args.command == "score":
        res = merge_v03_scores(
            args.run_dir,
            output_path=args.output,
            ratings_i2_path=args.ratings_i2,
            ratings_i3_path=args.ratings_i3,
            ratings_consensus_path=args.ratings_consensus,
            relevance_paths=args.relevance_csv,
            grounding_paths=args.grounding_csv,
            agreement_output_path=args.agreement_output,
        )
        print(json.dumps({"command": "score", **res}, ensure_ascii=False))
        return 0

    if args.command == "report":
        res = generate_v03_report(
            args.scores,
            output_dir=args.output_dir,
            figures_dir=args.figures_dir,
            agreement_path=args.agreement_json,
            freeze_path=args.freeze,
            run_dir=args.run_dir,
            is_dry_run=args.dry_run,
        )
        print(json.dumps({"command": "report", **res}, ensure_ascii=False))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
