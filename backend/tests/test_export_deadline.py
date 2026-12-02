import signal
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from app import db, export, export_runner
from evals import tukddak_web_stub
from evals.tukddak_stub import TEACHER
from tests.conftest import wait_for
from tests.test_export import needs_chromium, real, tk  # noqa: F401 (fixtures)


def test_deadline_cleanup_stops_detached_browser_process_group():
    # Playwright launches Chromium in a different process group than its driver.
    # A dedicated browser worker must stop both groups, not just the Python/driver group.
    script = """
import subprocess, sys
browser = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
print(browser.pid, flush=True)
browser.wait()
"""
    with subprocess.Popen(
        [sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True,
    ) as worker:
        assert worker.stdout is not None
        child = int(worker.stdout.readline())
        assert child != worker.pid
        assert any(p.pid == child and p.parent == worker.pid and p.group == child for p in export_runner._processes())
        export_runner._stop(worker)
        assert worker.returncode == 0  # Worker reaped the terminated browser before exiting.
        wait_for(lambda: all(p.pid != child for p in export_runner._processes()), timeout=4)


def test_deadline_forces_a_hung_worker_to_exit():
    script = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); time.sleep(30)"
    with subprocess.Popen(
        [sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True,
    ) as worker:
        assert worker.stdout is not None and worker.stdout.readline().strip() == "ready"
        export_runner._stop(worker)
        assert worker.returncode == -signal.SIGKILL



def test_deadline_kills_resisting_detached_worker_even_if_its_parent_exits(tmp_path):
    term = tmp_path / "term"
    descendant = (
        "import pathlib, signal, sys, time; "
        "signal.signal(signal.SIGTERM, lambda *_: pathlib.Path(sys.argv[1]).touch()); "
        "print('ready', flush=True); time.sleep(10)"
    )
    script = """
import pathlib, subprocess, sys, time
term = pathlib.Path(sys.argv[2])
browser = subprocess.Popen([sys.executable, "-c", sys.argv[1], str(term)],
                           start_new_session=True, stdout=subprocess.PIPE, text=True)
assert browser.stdout.readline().strip() == "ready"
print(browser.pid, flush=True)
while not term.exists(): time.sleep(0.01)
"""
    with subprocess.Popen(
        [sys.executable, "-c", script, descendant, str(term)],
        stdout=subprocess.PIPE, text=True, start_new_session=True,
    ) as worker:
        assert worker.stdout is not None
        child = int(worker.stdout.readline())
        export_runner._stop(worker)
        assert term.exists() and worker.returncode == 0
        wait_for(lambda: all(p.pid != child or p.state.startswith("Z") for p in export_runner._processes()), timeout=4)


def test_cleanup_rejects_recycled_group_id():
    known = {(42, "before", 42)}
    recycled = export_runner._Process(42, 1, 42, "after", "S")
    assert export_runner._owned_groups([recycled], known) == set()


def test_linux_failed_worker_only_cleans_its_private_profile(tmp_path, monkeypatch):
    procfs = tmp_path / "proc"
    for pid, profile in ((101, "/tmp/private-job/profile"), (102, "/tmp/private-job-other/profile")):
        entry = procfs / str(pid)
        entry.mkdir(parents=True)
        # Linux /proc: state, parent, process group, followed by fields through starttime.
        (entry / "stat").write_text(f"{pid} (headless shell) S 1 {pid} " + "0 " * 16 + "111")
        (entry / "cmdline").write_bytes(b"chromium\0--user-data-dir=" + profile.encode() + b"\0")
    monkeypatch.setattr(export_runner, "_PROC", procfs)
    monkeypatch.setattr(export_runner.sys, "platform", "linux")
    signals = []
    monkeypatch.setattr(export_runner, "_signal_group", lambda *call: signals.append(call))
    export_runner._stop(SimpleNamespace(pid=99, returncode=1), "/tmp/private-job")
    assert signals == [(101, signal.SIGKILL)]

@needs_chromium
def test_never_ready_font_times_out_and_releases_slot(real, monkeypatch):
    # The first print has a font promise that never resolves after window.print;
    # the second is unchanged, and must succeed with the same one-slot gate.
    page = tukddak_web_stub.PAGE
    hung = page.replace(
        "function startPrint() {",
        'function startPrint() { Object.defineProperty(document.fonts, "ready", {configurable: true, value: new Promise(() => {})});',
    )
    assert hung != page
    monkeypatch.setattr(tukddak_web_stub, "PAGE", hung)
    monkeypatch.setattr(export, "_gate", threading.BoundedSemaphore(1))
    monkeypatch.setattr(export, "TOTAL_SEC", 6)
    steps = []
    began = time.monotonic()
    with db.acting_as(TEACHER), pytest.raises(export.ExportError) as error:
        export.make(real.task["id"], "pdf", step=steps.append)
    assert error.value.code == "TIMEOUT" and time.monotonic() - began < 10
    assert "PDF 로 찍는 중" in steps  # Last synchronous Playwright call was waiting on the font.

    monkeypatch.setattr(tukddak_web_stub, "PAGE", page)
    monkeypatch.setattr(export, "TOTAL_SEC", 20)
    monkeypatch.setattr(export, "GATE_WAIT_SEC", 0.1)
    with db.acting_as(TEACHER):
        assert export.make(real.task["id"], "pdf")["bytes"] > 0
