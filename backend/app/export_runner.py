"""Run one browser export in a process that can be stopped even if Playwright hangs."""

from __future__ import annotations

import json
import logging
import os
import selectors
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, NamedTuple

_BACKEND = Path(__file__).resolve().parents[1]
_PROC = Path("/proc")
_BROWSER_ENV = {
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
    "BROWSER_NO_SANDBOX", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_NODEJS_PATH",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR",
}


class _Process(NamedTuple):
    pid: int
    parent: int
    group: int
    started: str
    state: str
    has_profile: bool = False

    @property
    def identity(self) -> tuple[int, str, int]:
        return self.pid, self.started, self.group


def _processes(profile_root: str | None = None) -> list[_Process]:
    """Read process identities, optionally recognizing a reparented Chromium on Linux."""
    if sys.platform.startswith("linux"):
        result = []
        profile = os.fsencode(f"--user-data-dir={profile_root}/") if profile_root else None
        for entry in _PROC.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                # stat starts with "(executable name)" then state, ppid, pgrp, ... starttime.
                fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
                state, parent, group, started = fields[0], fields[1], fields[2], fields[19]
            except (OSError, ValueError, IndexError):
                continue  # exited while /proc was being read
            owned = False
            if profile is not None:
                try:
                    if entry.stat().st_uid == os.getuid():
                        owned = any(arg.startswith(profile) for arg in (entry / "cmdline").read_bytes().split(b"\0"))
                except OSError:
                    pass
            result.append(_Process(int(entry.name), int(parent), int(group), started, state, owned))
        return result
    output = subprocess.check_output(
        ["/bin/ps", "-axo", "pid=,ppid=,pgid=,stat=,lstart="], text=True, timeout=1,
    )
    result = []
    for row in output.splitlines():
        if row.strip():
            pid, parent, group, state, started = row.split(maxsplit=4)
            result.append(_Process(int(pid), int(parent), int(group), started, state))
    return result


def _snapshot(profile_root: str | None = None) -> list[_Process]:
    try:
        return _processes(profile_root)
    except (OSError, subprocess.SubprocessError, ValueError):
        logging.getLogger("uvicorn.error").warning("could not inspect export browser process tree")
        return []


def _signal_group(group: int, sig: signal.Signals) -> None:
    try:
        os.killpg(group, sig)
    except ProcessLookupError:
        pass


def _owned_groups(rows: list[_Process], known: set[tuple[int, str, int]]) -> set[int]:
    # Confirm a known member is still alive; a bare group number might have been reused.
    return {p.group for p in rows if p.group > 1 and not p.state.startswith("Z") and (p.identity in known or p.has_profile)}


def _descendants(rows: list[_Process], root: int) -> list[_Process]:
    lineage = {root, *(p.pid for p in rows if p.has_profile)}
    while children := {p.pid for p in rows if p.parent in lineage} - lineage:
        lineage.update(children)
    return [p for p in rows if p.pid in lineage and p.pid != root]


def _stop(proc: subprocess.Popen, profile_root: str | None = None) -> None:
    """Terminate the worker and any Chromium groups Playwright detached from it."""
    rows = _snapshot(profile_root)
    # Do not trust the old worker PID's lineage once Popen has reaped it.
    known = {p.identity for p in _descendants(rows, proc.pid)} if proc.returncode is None else set()
    detached = _owned_groups(rows, known) - {proc.pid}
    if proc.returncode is not None:
        # A crashed worker can leave a browser with the private job-specific profile alive.
        for group in detached:
            _signal_group(group, signal.SIGKILL)
        return
    for group in detached:
        _signal_group(group, signal.SIGTERM)
    if detached:
        # Let the browser driver reap children, but don't assume worker exit means all did.
        try:
            proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            pass
        else:
            for group in _owned_groups(_snapshot(profile_root), known) - {proc.pid}:
                _signal_group(group, signal.SIGKILL)
            return

    _signal_group(proc.pid, signal.SIGSTOP)
    try:
        # Freeze the worker before the last snapshot so its driver cannot launch another
        # browser. Include any separate groups discovered before graceful shutdown.
        rows = _snapshot(profile_root)
        known.update(p.identity for p in _descendants(rows, proc.pid))
        for group in _owned_groups(rows, known) - {proc.pid}:
            _signal_group(group, signal.SIGKILL)
    finally:
        _signal_group(proc.pid, signal.SIGKILL)
        proc.wait(timeout=2)


def run(
    *, url: str, sheet_id: str, token: str, fmt: str, step: Callable[[str], None],
    options: dict[str, Any] | None, web: str, api: str, login_required: bool, timeout: float, mock: bool = False,
) -> dict:
    """Relay progress; wait only until the deadline, then stop the browser process tree."""
    from .export import ExportError

    deadline = time.monotonic() + timeout
    result = None
    # Keep credentials out of argv, browser environment, logs and named files.
    with tempfile.TemporaryDirectory(prefix="pa-render-") as tmp, tempfile.TemporaryFile() as request:
        tmp = str(Path(tmp).resolve())
        request.write(json.dumps({
            "url": url, "sheet_id": sheet_id, "token": token, "fmt": fmt, "options": options, "mock": mock,
            "web": web, "api": api, "login_required": login_required, "timeout": timeout,
        }).encode())
        request.seek(0)
        proc = subprocess.Popen(
            [sys.executable, "-m", "app.export_runner", tmp], cwd=_BACKEND,
            stdin=request, stdout=subprocess.PIPE, start_new_session=True,
            env={**{key: os.environ[key] for key in _BROWSER_ENV & os.environ.keys()},
                 "TMPDIR": tmp, "PYTHON_DOTENV_DISABLED": "1"},
        )
        assert proc.stdout is not None
        try:
            with selectors.DefaultSelector() as reader:
                reader.register(proc.stdout, selectors.EVENT_READ)
                pending = b""
                while reader.select(max(0, deadline - time.monotonic())):
                    if time.monotonic() >= deadline:
                        raise subprocess.TimeoutExpired(proc.args, timeout)
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    pending += chunk
                    *lines, pending = pending.split(b"\n")
                    for line in lines:
                        event = json.loads(line)
                        if "step" in event:
                            step(event["step"])
                        else:
                            result = event
                else:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
            if proc.wait(timeout=max(0, deadline - time.monotonic())) or result is None:
                raise ExportError("WEB", "뚝딱의 내보내기를 실행하지 못했어요. 잠시 뒤에 다시 받아 주세요.")
            if "error" in result:
                raise ExportError(result["error"], result["message"])
            return {**result, "data": Path(tmp, "file").read_bytes()}
        except subprocess.TimeoutExpired:
            raise ExportError("TIMEOUT", "뚝딱이 답하는 데 너무 오래 걸려서 그만뒀어요. 잠시 뒤에 다시 받아 주세요.") from None
        finally:
            try:
                if proc.poll() != 0 or result is None:
                    _stop(proc, tmp)
            finally:
                proc.stdout.close()


def _child(output: Path) -> None:
    from . import export

    def emit(event: dict) -> None:
        print(json.dumps(event), flush=True)

    params = json.load(sys.stdin)
    export.settings = replace(export.settings, tukddak_web_url=params.pop("web"))
    export.auth.cfg.supabase_url = params.pop("api")
    export.auth.cfg.required = params.pop("login_required")
    export.TOTAL_SEC = params.pop("timeout")
    try:
        result = export._run_browser(**params, step=lambda message: emit({"step": message}))
    except export.ExportError as e:
        emit({"error": e.code, "message": str(e)})
    else:
        (output / "file").write_bytes(result.pop("data"))
        emit(result)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    _child(Path(sys.argv[1]))
