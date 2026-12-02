import signal
import subprocess
import sys
import threading
import time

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
        assert (child, worker.pid, child) in export_runner._processes()
        export_runner._stop(worker)
        assert worker.returncode == 0  # Worker reaped the terminated browser before exiting.
        wait_for(lambda: all(pid != child for pid, _, _ in export_runner._processes()), timeout=4)



def test_deadline_forces_a_hung_worker_to_exit():
    script = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); time.sleep(30)"
    with subprocess.Popen(
        [sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True,
    ) as worker:
        assert worker.stdout is not None and worker.stdout.readline().strip() == "ready"
        export_runner._stop(worker)
        assert worker.returncode == -signal.SIGKILL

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
