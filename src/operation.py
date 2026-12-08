"""Live-session preflight, admission and the shared attempt ledger (CF-03.4).

Local mode never touches this module's ledger or network. A live run needs an
explicit session confirmation (free tier, consent, current RPM/TPM, a verified
daily margin and an authorization of new attempts) and a ledger entry reserved
*before* each HTTP attempt. Nothing here reads, stores or logs the API key.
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
MARGIN_RATIO = 0.8
CONFIRMATION_HOURS = 24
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
    """Non-secret, in-memory confirmation of one live session."""

    model: str
    rpm: int
    tpm: int
    daily_margin: int | None
    authorized_attempts: int
    confirmed_at: datetime
    free_tier_confirmed: bool
    consent_accepted: bool

    @classmethod
    def create(
        cls,
        *,
        model: str,
        rpm: Any,
        tpm: Any,
        daily_margin: Any,
        authorized_attempts: Any,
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
        for name, value in (("rpm", rpm), ("tpm", tpm)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise OperationError(f"invalid_{name}")
        if daily_margin is not None:
            if isinstance(daily_margin, bool) or not isinstance(daily_margin, int) or daily_margin < 0:
                raise OperationError("invalid_daily_margin")
        if isinstance(authorized_attempts, bool) or not isinstance(authorized_attempts, int):
            raise OperationError("invalid_authorization")
        if not 1 <= authorized_attempts <= RUN_ATTEMPT_CAP:
            raise OperationError("invalid_authorization")
        return cls(
            model=model,
            rpm=rpm,
            tpm=tpm,
            daily_margin=daily_margin,
            authorized_attempts=authorized_attempts,
            confirmed_at=(now or utcnow()).astimezone(timezone.utc),
            free_tier_confirmed=True,
            consent_accepted=True,
        )


@dataclass(frozen=True)
class Admission:
    allowed: bool
    reason: str
    local_window_remaining: int
    margin_cap: int
    authorized_remaining: int
    required: int = RUN_ATTEMPT_CAP

    def as_dict(self) -> dict:
        return asdict(self)


def evaluate_admission(session: SessionConfig, ledger: "Ledger", now: datetime | None = None) -> Admission:
    """Apply §3.1: L=36-24h, A=min(L, floor(0.8R), remaining authorization)."""
    now = (now or utcnow()).astimezone(timezone.utc)
    used_window = ledger.count_since(now - timedelta(hours=WINDOW_HOURS), now=now)
    local_remaining = max(0, WINDOW_ATTEMPT_CAP - used_window)
    if now - session.confirmed_at > timedelta(hours=CONFIRMATION_HOURS):
        return Admission(False, "confirmation_expired", local_remaining, 0, 0)
    if session.model != RATIFIED_MODEL:
        return Admission(False, "model_not_ratified", local_remaining, 0, 0)
    if session.daily_margin is None:
        return Admission(False, "margin_unknown", local_remaining, 0, 0)
    margin_cap = min(local_remaining, int(session.daily_margin * MARGIN_RATIO))
    used_authorization = ledger.count_since(session.confirmed_at, now=now)
    authorized_remaining = max(0, session.authorized_attempts - used_authorization)
    allowed = margin_cap >= RUN_ATTEMPT_CAP and authorized_remaining >= RUN_ATTEMPT_CAP
    reason = "admitted" if allowed else (
        "insufficient_margin" if margin_cap < RUN_ATTEMPT_CAP else "insufficient_authorization"
    )
    return Admission(allowed, reason, local_remaining, margin_cap, authorized_remaining)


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
        last = data.get("last_timestamp")
        if last is not None:
            moment = _parse(last)
            if (now or utcnow()) < moment - timedelta(seconds=CLOCK_TOLERANCE_SECONDS):
                raise LedgerError("clock_rollback")
        return data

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
        return sum(1 for entry in data["entries"] if isinstance(entry, dict) and _entry_time(entry) >= threshold)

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


def _entry_time(entry: dict) -> datetime:
    try:
        return _parse(entry.get("timestamp"))
    except LedgerError:
        return datetime.min.replace(tzinfo=timezone.utc)
