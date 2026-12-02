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
from typing import Any, Callable

_BACKEND = Path(__file__).resolve().parents[1]
_BROWSER_ENV = {
    "PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
    "BROWSER_NO_SANDBOX", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_NODEJS_PATH",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR",
}


def _processes() -> list[tuple[int, int, int]]:
    """Return PID, parent PID and process group (Linux container and macOS dev)."""
    if sys.platform.startswith("linux"):
        result = []
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                # The executable name is parenthesized and may contain spaces.
                _, parent, group, *_ = (entry / "stat").read_text().rsplit(")", 1)[1].split()
                result.append((int(entry.name), int(parent), int(group)))
            except (OSError, ValueError, IndexError):
                pass  # exited while /proc was being read
        return result
    output = subprocess.check_output(["/bin/ps", "-axo", "pid=,ppid=,pgid="], text=True, timeout=1)
    return [tuple(map(int, row.split())) for row in output.splitlines() if row.strip()]


def _signal_group(group: int, sig: signal.Signals) -> None:
    try:
        os.killpg(group, sig)
    except ProcessLookupError:
        pass


def _stop(proc: subprocess.Popen) -> None:
    """Terminate the worker and any Chromium groups Playwright detached from it."""
    groups = {proc.pid}
    try:
        rows = _processes()
    except (OSError, subprocess.SubprocessError):
        rows = []
    descendants = {proc.pid}
    while children := {pid for pid, parent, _ in rows if parent in descendants} - descendants:
        descendants.update(children)
    detached = {group for pid, _, group in rows if pid in descendants and group > 1 and group != proc.pid}
    if detached:
        # Let the browser driver reap its children and the worker close its driver.
        for group in detached:
            _signal_group(group, signal.SIGTERM)
        try:
            proc.wait(timeout=0.5)
            return
        except subprocess.TimeoutExpired:
            pass
    _signal_group(proc.pid, signal.SIGSTOP)
    try:
        # Freeze descendants before walking deeper so a stopped driver/browser cannot
        # open new sessions between discovery and termination.
        seen = {proc.pid}
        until = time.monotonic() + 0.5
        while time.monotonic() < until:
            children = [(pid, group) for pid, parent, group in _processes() if parent in seen and pid not in seen]
            if not children:
                break
            seen.update(pid for pid, _ in children)
            for _, group in children:
                if group > 1 and group not in groups:
                    groups.add(group)
                    _signal_group(group, signal.SIGSTOP)
    except (OSError, subprocess.SubprocessError):
        logging.getLogger("uvicorn.error").warning("could not inspect export browser process tree")
    finally:
        for group in groups | detached:
            _signal_group(group, signal.SIGKILL)
        proc.wait(timeout=2)


def run(
    *, url: str, sheet_id: str, token: str, fmt: str, step: Callable[[str], None],
    options: dict[str, Any] | None, web: str, api: str, login_required: bool, timeout: float,
) -> dict:
    """Relay progress; wait only until the deadline, then stop the browser process tree."""
    from .export import ExportError

    deadline = time.monotonic() + timeout
    result = None
    # Keep credentials out of argv, browser environment, logs and named files.
    with tempfile.TemporaryDirectory(prefix="pa-render-") as tmp, tempfile.TemporaryFile() as request:
        request.write(json.dumps({
            "url": url, "sheet_id": sheet_id, "token": token, "fmt": fmt, "options": options,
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
                if proc.poll() is None:
                    _stop(proc)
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
