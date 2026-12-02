"""Export artifact expiry and scope checks without a browser."""

import os
import stat
import time

from app.export_files import ExportFiles


def test_download_ids_identify_exactly_one_artifact_and_scope():
    files = ExportFiles(keep=60)
    scope = ("teacher", 23, "pdf")
    try:
        asked = time.monotonic()
        first = files.save(scope, "same-options", {"name": "a.pdf"}, b"first")
        second = files.save(scope, "same-options", {"name": "a.pdf"}, b"second")
        assert first["download"] != second["download"]
        assert files.recent("same-options", asked) == second
        assert files.recent("same-options", time.monotonic()) is None
        assert files.read(scope, first["download"])["data"] == b"first"
        assert files.read(scope, second["download"])["data"] == b"second"
        for wrong_scope in (("other", 23, "pdf"), ("teacher", 24, "pdf"), ("teacher", 23, "hwpx")):
            assert files.read(wrong_scope, first["download"]) is None
    finally:
        files.close()


def test_private_file_closes_on_expiry_without_any_followup_requests():
    files = ExportFiles(keep=0.5)
    scope = ("teacher", 23, "pdf")
    try:
        artifact = files.save(scope, "key", {}, b"private document")
        handle = files._files[artifact["download"]].data
        props = os.fstat(handle.fileno())
        assert stat.S_IMODE(props.st_mode) == 0o600
        assert props.st_nlink == 0
        deadline = time.monotonic() + 3
        while not handle.closed and time.monotonic() < deadline:
            time.sleep(0.01)
        assert handle.closed
        assert files.read(scope, artifact["download"]) is None
    finally:
        files.close()
