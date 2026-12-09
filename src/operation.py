"""Live-session confirmation, local admission and the shared attempt ledger.

Local mode never touches this module's ledger or network. A live run needs only
a persisted Free Tier/consent confirmation and an API key held by the caller;
limits, pacing and retries are managed internally. Nothing here reads, stores or
logs the API key.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

RATIFIED_MODEL = "gemini-3.1-flash-lite"
RUN_ATTEMPT_CAP = 18
WINDOW_ATTEMPT_CAP = 36
WINDOW_HOURS = 24
LEDGER_SCHEMA_VERSION = 1
CLOCK_TOLERANCE_SECONDS = 60


class OperationError(RuntimeError):
    """A live-session precondition failed; no HTTP may be attempted."""


class AdmissionError(OperationError):
    """The live run was blocked by preflight or ledger state."""


class LedgerError(OperationError):
    """The ledger cannot be read, written or trusted."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _parse(value: Any) -> datetime:
    if not isinstance(value, str):
        raise LedgerError("ledger_corrupt")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise LedgerError("ledger_corrupt") from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class SessionConfig:
    """Non-secret, in-memory confirmation of one live session.

    The student only confirms Free Tier and data treatment. Provider limits and
    local budgets are managed internally; no numeric quota is requested.
    """

    model: str
    confirmed_at: datetime
    free_tier_confirmed: bool
    consent_accepted: bool

    @classmethod
    def from_form(
        cls,
        *,
        model: str,
        free_tier_confirmed: bool,
        consent_accepted: bool,
        now: datetime | None = None,
    ) -> "SessionConfig":
        return cls.create(
            model=model,
            free_tier_confirmed=free_tier_confirmed,
            consent_accepted=consent_accepted,
            now=now,
        )

    @classmethod
    def create(
        cls,
        *,
        model: str,
        free_tier_confirmed: bool,
        consent_accepted: bool,
        now: datetime | None = None,
    ) -> "SessionConfig":
        if model != RATIFIED_MODEL:
            raise OperationError("model_not_ratified")
        if free_tier_confirmed is not True:
            raise OperationError("free_tier_not_confirmed")
        if consent_accepted is not True:
            raise OperationError("consent_missing")
        return cls(
            model=model,
            confirmed_at=(now or utcnow()).astimezone(timezone.utc),
            free_tier_confirmed=True,
            consent_accepted=True,
        )


MIN_RUN_ATTEMPTS = 3


@dataclass(frozen=True)
class Admission:
    allowed: bool
    reason: str
    local_window_remaining: int
    attempt_budget: int

    def as_dict(self) -> dict:
        return asdict(self)


def evaluate_admission(session: SessionConfig, ledger: "Ledger", now: datetime | None = None) -> Admission:
    """Use the local 36/24h window; adapt each run to the remaining budget.

    No per-session authorization is consumed. A run may start with a reduced
    budget (at least MIN_RUN_ATTEMPTS) and stops at the local cap; the ledger
    remains the only consumption record.
    """
    now = (now or utcnow()).astimezone(timezone.utc)
    used_window = ledger.count_since(now - timedelta(hours=WINDOW_HOURS), now=now)
    local_remaining = max(0, WINDOW_ATTEMPT_CAP - used_window)
    if session.model != RATIFIED_MODEL:
        return Admission(False, "model_not_ratified", local_remaining, 0)
    if not session.free_tier_confirmed or not session.consent_accepted:
        return Admission(False, "session_not_confirmed", local_remaining, 0)
    if local_remaining < MIN_RUN_ATTEMPTS:
        return Admission(False, "local_budget_exhausted", local_remaining, 0)
    return Admission(True, "admitted", local_remaining, min(RUN_ATTEMPT_CAP, local_remaining))


def default_ledger_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "ThesisAgentAI" / "ledger.json"


class _FileLock:
    """Short-lived OS file lock that is released when the handle closes."""

    def __init__(self, path: Path):
        self.path = path
        self._handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = open(self.path, "a+b")
        try:
            if self._handle.tell() == 0:
                self._handle.write(b"\0")
                self._handle.flush()
            self._handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._handle.close()
            self._handle = None
            raise LedgerError("lock_unavailable") from None
        return self

    def __exit__(self, *_exc):
        if self._handle is None:
            return
        try:
            self._handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._handle.close()
            self._handle = None


class Ledger:
    """Versioned local attempt ledger with durable writes and no secrets."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else default_ledger_path()
        self._write_lock_path = self.path.with_name(f"{self.path.name}.lock")
        self._run_lock_path = self.path.with_name(f"{self.path.name}.run.lock")

    def run_lock(self) -> _FileLock:
        """Exclusive single-live-run lock for GUI and CLI on this installation."""
        return _FileLock(self._run_lock_path)

    def load(self, *, now: datetime | None = None) -> dict:
        if not self.path.exists():
            return {"schema_version": LEDGER_SCHEMA_VERSION, "entries": [], "last_timestamp": None}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise LedgerError("ledger_corrupt") from None
        if (
            not isinstance(data, dict)
            or data.get("schema_version") != LEDGER_SCHEMA_VERSION
            or not isinstance(data.get("entries"), list)
        ):
            raise LedgerError("ledger_corrupt")
        moment_now = (now or utcnow()).astimezone(timezone.utc)
        last = data.get("last_timestamp")
        if last is not None:
            moment = _parse(last)
            if moment_now < moment - timedelta(seconds=CLOCK_TOLERANCE_SECONDS):
                raise LedgerError("clock_rollback")
        self._validate_entries(data["entries"], moment_now, data.get("last_timestamp"))
        return data

    def _validate_entries(self, entries: list, now: datetime, last_raw: Any) -> None:
        """Reject any malformed, mistyped or temporally incoherent entry (fail closed)."""
        seen: set[str] = set()
        latest = None
        for entry in entries:
            if not isinstance(entry, dict):
                raise LedgerError("ledger_corrupt")
            attempt_id = entry.get("attempt_id")
            run_id = entry.get("run_id")
            phase = entry.get("phase")
            model = entry.get("model")
            if not isinstance(attempt_id, str) or not attempt_id or attempt_id in seen:
                raise LedgerError("ledger_corrupt")
            seen.add(attempt_id)
            if not isinstance(run_id, str) or not run_id:
                raise LedgerError("ledger_corrupt")
            if not isinstance(phase, str) or not phase:
                raise LedgerError("ledger_corrupt")
            if not isinstance(model, str) or not model:
                raise LedgerError("ledger_corrupt")
            index = entry.get("attempt_index")
            if isinstance(index, bool) or not isinstance(index, int) or index < 1:
                raise LedgerError("ledger_corrupt")
            payload = entry.get("payload_bytes")
            if isinstance(payload, bool) or not isinstance(payload, int) or payload < 0:
                raise LedgerError("ledger_corrupt")
            if entry.get("egress") not in {"pending", "ok", "error"}:
                raise LedgerError("ledger_corrupt")
            status = entry.get("http_status")
            if status is not None and (isinstance(status, bool) or not isinstance(status, int)):
                raise LedgerError("ledger_corrupt")
            usage = entry.get("usage")
            if usage is not None and not isinstance(usage, dict):
                raise LedgerError("ledger_corrupt")
            timestamp = _parse(entry.get("timestamp"))
            if timestamp > now + timedelta(seconds=CLOCK_TOLERANCE_SECONDS):
                raise LedgerError("ledger_corrupt")
            if timestamp.year < 2020:
                raise LedgerError("ledger_corrupt")
            latest = timestamp if latest is None else max(latest, timestamp)
        if latest is not None and last_raw is not None:
            last = _parse(last_raw)
            if last < latest - timedelta(seconds=CLOCK_TOLERANCE_SECONDS):
                raise LedgerError("ledger_corrupt")
        elif latest is not None and last_raw is None:
            raise LedgerError("ledger_corrupt")

    def _save(self, data: dict, now: datetime) -> None:
        data["last_timestamp"] = _iso(now)
        payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=str(self.path.parent), prefix=f".{self.path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                try:
                    os.unlink(temp)
                except OSError:
                    pass

    def count_since(self, threshold: datetime, *, now: datetime | None = None) -> int:
        data = self.load(now=now)
        return sum(1 for entry in data["entries"] if _parse(entry["timestamp"]) >= threshold)

    def reserve(
        self,
        *,
        run_id: str,
        attempt_index: int,
        phase: str,
        model: str,
        payload_bytes: int,
        now: datetime | None = None,
    ) -> str:
        """Record the attempt before transport; a crash leaves it counted as consumed."""
        now = (now or utcnow()).astimezone(timezone.utc)
        with _FileLock(self._write_lock_path):
            data = self.load(now=now)
            if self.count_since(now - timedelta(hours=WINDOW_HOURS), now=now) >= WINDOW_ATTEMPT_CAP:
                raise LedgerError("window_exhausted")
            run_entries = [e for e in data["entries"] if isinstance(e, dict) and e.get("run_id") == run_id]
            if len(run_entries) >= RUN_ATTEMPT_CAP:
                raise LedgerError("run_cap_exhausted")
            attempt_id = uuid.uuid4().hex
            data["entries"].append(
                {
                    "attempt_id": attempt_id,
                    "timestamp": _iso(now),
                    "run_id": run_id,
                    "attempt_index": attempt_index,
                    "phase": phase,
                    "model": model,
                    "payload_bytes": payload_bytes,
                    "egress": "pending",
                    "http_status": None,
                    "usage": None,
                }
            )
            self._save(data, now)
        return attempt_id

    def finalize(
        self,
        attempt_id: str,
        *,
        egress: str,
        http_status: int | None = None,
        usage: dict | None = None,
        now: datetime | None = None,
    ) -> None:
        now = (now or utcnow()).astimezone(timezone.utc)
        with _FileLock(self._write_lock_path):
            data = self.load(now=now)
            for entry in data["entries"]:
                if isinstance(entry, dict) and entry.get("attempt_id") == attempt_id:
                    entry["egress"] = egress
                    entry["http_status"] = http_status
                    entry["usage"] = usage
                    self._save(data, now)
                    return
        raise LedgerError("unknown_attempt")

