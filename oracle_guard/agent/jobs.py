"""Single-machine background jobs for long OracleGuard agent runs.

This is A008 slice 1: an auditable local job record around long Core runs. It is
a single-process thread pool, not a distributed queue. Records are JSON files so
the state survives a restart, cancellation is cooperative (a running Core
subprocess is not killed), and a job whose worker disappeared with the process is
marked ``INTERRUPTED`` instead of being silently retried.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

JOB_QUEUED = "QUEUED"
JOB_RUNNING = "RUNNING"
JOB_SUCCEEDED = "SUCCEEDED"
JOB_FAILED = "FAILED"
JOB_CANCELLED = "CANCELLED"
JOB_INTERRUPTED = "INTERRUPTED"

LIVE_STATUSES = frozenset({JOB_QUEUED, JOB_RUNNING})
SETTLED_STATUSES = frozenset({JOB_SUCCEEDED, JOB_FAILED, JOB_CANCELLED, JOB_INTERRUPTED})

JOB_ID_RE = re.compile(r"^job_[A-Za-z0-9]{6,32}$")
JOB_DIRNAME = "_jobs"

Worker = Callable[[dict[str, Any]], dict[str, Any]]


class JobNotResumable(RuntimeError):
    """Raised when a job cannot be safely resumed from its recorded state."""


class JobNotFound(KeyError):
    """Raised when a job id has no persisted record."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class JobStore:
    """Persist job records under ``<repo>/agent_runs/_jobs/``."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.dir = self.root / "agent_runs" / JOB_DIRNAME
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def path(self, job_id: str) -> Path:
        if not JOB_ID_RE.fullmatch(str(job_id)):
            raise JobNotFound(job_id)
        return self.dir / f"{job_id}.json"

    def create(
        self,
        *,
        kind: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        timeout_s: int = 900,
    ) -> dict[str, Any]:
        record = {
            "job_id": f"job_{uuid.uuid4().hex[:16]}",
            "kind": kind,
            "status": JOB_QUEUED,
            "payload": dict(payload),
            "idempotency_key": idempotency_key,
            "timeout_s": int(timeout_s),
            "task_id": None,
            "error": None,
            "note": "",
            "cancel_requested": False,
            "attempts": 0,
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
        }
        self.save(record)
        return record

    def save(self, record: dict[str, Any]) -> None:
        target = self.path(str(record["job_id"]))
        tmp = target.with_suffix(".json.tmp")
        with self._lock:
            tmp.write_text(
                json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            tmp.replace(target)

    def get(self, job_id: str) -> dict[str, Any]:
        target = self.path(job_id)
        if not target.is_file():
            raise JobNotFound(job_id)
        return json.loads(target.read_text(encoding="utf-8"))

    def update(self, job_id: str, **changes: Any) -> dict[str, Any]:
        with self._lock:
            record = self.get(job_id)
            record.update(changes)
            self.save(record)
            return record

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        records = []
        for path in self.dir.glob("job_*.json"):
            try:
                records.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        records.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return records[: max(int(limit), 0)]

    def find_by_idempotency(self, kind: str, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        for record in self.list(limit=1000):
            if record.get("kind") == kind and record.get("idempotency_key") == key:
                return record
        return None


class JobRunner:
    """Run long agent work in a bounded local thread pool with a persisted record."""

    def __init__(
        self,
        repo_root: str | Path,
        worker: Worker,
        *,
        store: JobStore | None = None,
        max_workers: int = 2,
        job_timeout_s: int = 900,
    ) -> None:
        self.repo = Path(repo_root).resolve()
        self.worker = worker
        self.store = store or JobStore(self.repo)
        self.job_timeout_s = int(job_timeout_s)
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, int(max_workers)), thread_name_prefix="og-job"
        )
        self._futures: dict[str, Future[Any]] = {}
        self._lock = threading.RLock()

    # -- submission -----------------------------------------------------
    def submit(
        self,
        *,
        kind: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
        timeout_s: int | None = None,
    ) -> dict[str, Any]:
        key = (idempotency_key or "").strip() or None
        with self._lock:
            existing = self.store.find_by_idempotency(kind, key)
            if existing and existing["status"] in {JOB_QUEUED, JOB_RUNNING, JOB_SUCCEEDED}:
                return {**existing, "reused": True}
            record = self.store.create(
                kind=kind,
                payload=payload,
                idempotency_key=key,
                timeout_s=int(timeout_s or self.job_timeout_s),
            )
            self._futures[record["job_id"]] = self._executor.submit(
                self._run, record["job_id"]
            )
            return {**record, "reused": False}

    def _run(self, job_id: str) -> None:
        record = self.store.get(job_id)
        if record.get("cancel_requested"):
            self.store.update(
                job_id,
                status=JOB_CANCELLED,
                finished_at=_now(),
                note="cancelled before the worker started",
            )
            return
        record = self.store.update(
            job_id,
            status=JOB_RUNNING,
            started_at=_now(),
            attempts=int(record.get("attempts") or 0) + 1,
        )
        try:
            result = self.worker(record["payload"])
        except Exception as exc:  # noqa: BLE001 - job boundary records failures
            self.store.update(
                job_id,
                status=JOB_FAILED,
                finished_at=_now(),
                error=f"{type(exc).__name__}: {exc}",
            )
            return
        payload = result if isinstance(result, dict) else {}
        self.store.update(
            job_id,
            status=JOB_SUCCEEDED,
            finished_at=_now(),
            task_id=payload.get("task_id"),
            note=str(payload.get("status") or ""),
        )

    # -- inspection and control -----------------------------------------
    def get(self, job_id: str) -> dict[str, Any]:
        return self.store.get(job_id)

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.store.list(limit=limit)

    def wait(self, job_id: str, timeout_s: float = 60.0) -> dict[str, Any]:
        """Block until the job settles or the timeout elapses."""

        with self._lock:
            future = self._futures.get(job_id)
        if future is not None:
            try:
                future.result(timeout=timeout_s)
            except Exception:  # noqa: BLE001 - the record already holds the error
                pass
        return self.store.get(job_id)

    def cancel(self, job_id: str, reason: str = "") -> dict[str, Any]:
        record = self.store.get(job_id)
        if record["status"] == JOB_QUEUED:
            if not record.get("cancel_requested"):
                return self.store.update(
                    job_id,
                    cancel_requested=True,
                    status=JOB_CANCELLED,
                    finished_at=_now(),
                    note=reason or "cancelled before start",
                )
            return self.store.update(
                job_id, status=JOB_CANCELLED, finished_at=_now(), note=reason or "cancelled"
            )
        if record["status"] == JOB_RUNNING:
            return self.store.update(
                job_id,
                cancel_requested=True,
                note=reason
                or "cancel requested; a running Core subprocess is cooperative and is not interrupted",
            )
        return record

    def resume(self, job_id: str, reason: str = "") -> dict[str, Any]:
        """Re-enqueue the original payload of a job that did not finish cleanly.

        This is a *job-level* retry: the same payload runs again as a new record
        that carries ``resumed_from``. It does not pretend to restore worker
        memory; graph tasks that own a SQLite checkpoint are resumed by the graph
        runtime instead. Live or already successful jobs are rejected so a resume
        can never duplicate work silently.
        """

        record = self.store.get(job_id)
        status = record["status"]
        if status in {JOB_QUEUED, JOB_RUNNING}:
            raise JobNotResumable(f"job {job_id} is still {status}; wait or cancel it first")
        if status == JOB_SUCCEEDED:
            raise JobNotResumable(
                f"job {job_id} already succeeded; submit a new job with a fresh idempotency key"
            )
        previous_key = str(record.get("idempotency_key") or "").strip()
        attempt = int(record.get("resume_count") or 0) + 1
        new_key = f"{previous_key}#resume{attempt}" if previous_key else None
        with self._lock:
            resumed = self.store.create(
                kind=str(record["kind"]),
                payload=dict(record.get("payload") or {}),
                idempotency_key=new_key,
                timeout_s=int(record.get("timeout_s") or self.job_timeout_s),
            )
            resumed = self.store.update(
                resumed["job_id"],
                resumed_from=job_id,
                resume_count=attempt,
                attempts=int(record.get("attempts") or 0),
                note=reason or f"resumed from {job_id} ({status})",
            )
            self._futures[resumed["job_id"]] = self._executor.submit(
                self._run, resumed["job_id"]
            )
        return {**resumed, "reused": False}

    def recover(self) -> list[dict[str, Any]]:
        """Mark jobs left live by a previous process as interrupted."""

        interrupted: list[dict[str, Any]] = []
        for record in self.store.list(limit=1000):
            if record["status"] not in LIVE_STATUSES:
                continue
            job_id = str(record["job_id"])
            with self._lock:
                future = self._futures.get(job_id)
            if future is not None and not future.done():
                continue
            interrupted.append(
                self.store.update(
                    job_id,
                    status=JOB_INTERRUPTED,
                    finished_at=_now(),
                    note=(
                        "worker process ended before the job finished; rerun the job "
                        "or resume the task from its checkpoint"
                    ),
                )
            )
        return interrupted

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=False)
