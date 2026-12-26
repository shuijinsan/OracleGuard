"""Opt-in container isolation for executing model-generated candidate tests.

Threat model: a repair candidate is untrusted code written by a model.  Running
it directly on the developer machine gives it the developer's files, network,
credentials and process tree.  This module runs that code in a locked-down
container instead:

* fresh temporary work directory, repository mounted **read-only** at ``/repo``
* non-root user, ``--cap-drop ALL``, ``no-new-privileges``
* ``--network none``
* ``--cpus`` and ``--memory`` limits plus ``--pids-limit``
* wall-clock timeout, then ``<runtime> rm -f`` on the named container, which
  kills the whole process tree instead of just the CLI process

If no container runtime is available the module reports ``UNAVAILABLE`` and
refuses to run; it never silently degrades to unisolated execution.  The caller
decides whether to skip or fail.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_IMAGE = "python:3.12-slim"
SANDBOX_STATUS_OK = "READY"
SANDBOX_STATUS_UNAVAILABLE = "UNAVAILABLE"
# Never mount these into a container that runs model-written code: credentials,
# task evidence and virtualenvs are none of the candidate's business.
SECRET_EXCLUDES = (
    ".env",
    ".env.*",
    ".git",
    ".venv",
    "agent_runs",
    "agent_uploads",
    "__pycache__",
    "*.sqlite",
)


class SandboxUnavailable(RuntimeError):
    """No container runtime, or the runtime cannot start containers."""

    def __init__(self, message: str, *, detail: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.detail = detail or {}


@dataclass
class SandboxSpec:
    image: str = DEFAULT_IMAGE
    timeout_s: int = 300
    cpus: float = 1.0
    memory: str = "1g"
    pids_limit: int = 128
    network: str = "none"
    user: str = "65534:65534"
    extra_pip: list[str] = field(default_factory=list)

    def limits(self) -> dict[str, Any]:
        return {
            "cpus": self.cpus,
            "memory": self.memory,
            "pids_limit": self.pids_limit,
            "network": self.network,
            "user": self.user,
            "timeout_s": self.timeout_s,
        }


def detect_runtime() -> str | None:
    for candidate in ("docker", "podman"):
        if shutil.which(candidate):
            return candidate
    return None


def probe(runtime: str | None = None, *, timeout_s: int = 20) -> dict[str, Any]:
    """Return a structured, honest answer about whether isolation is possible."""

    binary = runtime or detect_runtime()
    if not binary:
        return {
            "status": SANDBOX_STATUS_UNAVAILABLE,
            "runtime": None,
            "reason": "no docker or podman binary on PATH",
            "isolation_verified": False,
        }
    try:
        proc = subprocess.run(
            [binary, "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "status": SANDBOX_STATUS_UNAVAILABLE,
            "runtime": binary,
            "reason": f"{type(exc).__name__}: {exc}",
            "isolation_verified": False,
        }
    if proc.returncode != 0:
        return {
            "status": SANDBOX_STATUS_UNAVAILABLE,
            "runtime": binary,
            "reason": (proc.stderr or proc.stdout or "runtime not reachable").strip()[:400],
            "isolation_verified": False,
        }
    return {
        "status": SANDBOX_STATUS_OK,
        "runtime": binary,
        "server_version": (proc.stdout or "").strip(),
        "isolation_verified": False,
        "reason": "runtime reachable; a real sandboxed run is still required to claim isolation",
    }


def build_command(
    *,
    runtime: str,
    repo: Path,
    work_dir: Path,
    spec: SandboxSpec,
    argv: list[str],
    name: str | None = None,
) -> list[str]:
    """The exact command line; kept pure so it can be reviewed and tested."""

    container = name or f"oracleguard-sbx-{uuid.uuid4().hex[:12]}"
    command = [
        runtime,
        "run",
        "--rm",
        "--name",
        container,
        "--network",
        spec.network,
        "--cpus",
        str(spec.cpus),
        "--memory",
        spec.memory,
        "--pids-limit",
        str(spec.pids_limit),
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        spec.user,
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "PYTHONUNBUFFERED=1",
        "-v",
        f"{repo}:/repo:ro",
        "-v",
        f"{work_dir}:/work:rw",
        "-w",
        "/work",
        spec.image,
        *argv,
    ]
    return command


def container_name_of(command: list[str]) -> str | None:
    if "--name" in command:
        index = command.index("--name")
        if index + 1 < len(command):
            return command[index + 1]
    return None


def _cleanup(runtime: str, name: str, *, timeout_s: int = 20) -> None:
    try:
        subprocess.run([runtime, "rm", "-f", name], capture_output=True, text=True, timeout=timeout_s)
    except (OSError, subprocess.TimeoutExpired):
        return


def stage_repo_copy(
    repo_root: str | Path,
    destination: str | Path,
    *,
    excludes: tuple[str, ...] = SECRET_EXCLUDES,
) -> dict[str, Any]:
    """Copy the code the candidate needs, without credentials or task evidence.

    A read-only mount still exposes every file it contains — including ``.env``
    with the model API key.  So the container gets a filtered copy instead, and
    the copy is what gets mounted at ``/repo:ro``.
    """

    import shutil as _shutil

    repo = Path(repo_root).resolve()
    dest = Path(destination).resolve()
    if dest == repo or repo in dest.parents:
        raise SandboxUnavailable("staged copy must live outside the repository")

    def ignore(directory: str, names: list[str]) -> set[str]:
        skipped: set[str] = set()
        for name in names:
            if name in excludes:
                skipped.add(name)
                continue
            for pattern in excludes:
                if pattern.endswith("*") and name.startswith(pattern.rstrip("*")):
                    skipped.add(name)
                    break
        return skipped

    if dest.exists():
        _shutil.rmtree(dest)
    _shutil.copytree(repo, dest, ignore=ignore, symlinks=False)
    copied = sum(1 for item in dest.rglob("*") if item.is_file())
    return {
        "destination": str(dest),
        "files": copied,
        "excluded": list(excludes),
        "note": "candidate sees this copy only; .env / .git / agent_runs are absent",
    }


def run_isolated(
    *,
    repo_root: str | Path,
    work_dir: str | Path,
    argv: list[str],
    spec: SandboxSpec | None = None,
    runtime: str | None = None,
) -> dict[str, Any]:
    """Run ``argv`` inside the container. Raises :class:`SandboxUnavailable`."""

    spec = spec or SandboxSpec()
    status = probe(runtime)
    if status["status"] != SANDBOX_STATUS_OK:
        raise SandboxUnavailable(status["reason"], detail=status)

    repo = Path(repo_root).resolve()
    work = Path(work_dir).resolve()
    if repo == work or repo in work.parents:
        raise SandboxUnavailable("work_dir must live outside the repository mount")

    binary = str(status["runtime"])
    command = build_command(runtime=binary, repo=repo, work_dir=work, spec=spec, argv=argv)
    name = container_name_of(command) or ""
    started = time.monotonic()
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=spec.timeout_s,
        )
        timed_out = False
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        code = None
    finally:
        if name:
            _cleanup(binary, name)

    return {
        "status": "TIMEOUT" if timed_out else ("OK" if code == 0 else "FAILED"),
        "exit_code": code,
        "timed_out": timed_out,
        "duration_s": round(time.monotonic() - started, 3),
        "command": command,
        "limits": spec.limits(),
        "stdout_tail": (stdout or "")[-4000:],
        "stderr_tail": (stderr or "")[-4000:],
        "note": "container removed after the run; isolation applies to this process only",
    }


def candidate_pytest_argv(candidate_rel: str) -> list[str]:
    """pytest of one candidate file, no cache, no coverage, no repo writes."""

    return [
        "python",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        f"/repo/{candidate_rel}",
    ]


def status_payload(runtime: str | None = None) -> dict[str, Any]:
    payload = probe(runtime)
    payload["spec"] = SandboxSpec().limits()
    payload["image"] = DEFAULT_IMAGE
    return payload


def describe() -> str:
    return json.dumps(status_payload(), ensure_ascii=False, indent=2)
