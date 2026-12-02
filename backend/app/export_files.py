"""Short-lived process-local artifacts; never store export options with them."""

from __future__ import annotations

import secrets
import tempfile
import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from typing import BinaryIO


@dataclass(frozen=True)
class _File:
    scope: tuple[str, int, str]
    key: str
    expires_at: float
    data: BinaryIO
    meta: dict


class ExportFiles:
    def __init__(self, keep: float):
        self._keep = keep
        self._changed = threading.Condition()
        self._files: dict[str, _File] = {}
        self._latest: dict[str, str] = {}
        self._sweeper: threading.Thread | None = None

    def save(self, scope: tuple[str, int, str], key: str, meta: dict, data: bytes) -> dict:
        with self._changed:
            download = secrets.token_urlsafe(24)
            # Owner-only, and unlinked on Linux/macOS. The OS closes it even after a crash.
            file = tempfile.TemporaryFile(mode="w+b", prefix="pa-export-")
            try:
                file.write(data)
                file.flush()
            except BaseException:
                with suppress(OSError):
                    file.close()
                raise
            result = {**meta, "download": download, "made_at": time.monotonic()}
            self._files[download] = _File(scope, key, result["made_at"] + self._keep, file, result)
            self._latest[key] = download
            if self._sweeper is None:
                self._sweeper = threading.Thread(target=self._sweep, name="export-expiry", daemon=True)
                self._sweeper.start()
            self._changed.notify()
            return result

    def recent(self, key: str, asked: float) -> dict | None:
        with self._changed:
            f = self._files.get(self._latest.get(key, ""))
            return f.meta if f and f.expires_at > time.monotonic() and f.meta["made_at"] >= asked else None

    def read(self, scope: tuple[str, int, str], download: str) -> dict | None:
        with self._changed:
            f = self._files.get(download)
            if not f or f.scope != scope or f.expires_at <= time.monotonic():
                return None
            try:
                f.data.seek(0)
                return {**f.meta, "data": f.data.read()}
            except OSError:
                return None

    def _sweep(self) -> None:
        with self._changed:
            while self._files:
                # Published entries are ordered by monotonic time and have the same TTL.
                download, f = next(iter(self._files.items()))
                remaining = f.expires_at - time.monotonic()
                if remaining > 0:
                    self._changed.wait(remaining)
                    continue
                with suppress(OSError):
                    f.data.close()
                del self._files[download]
                if self._latest.get(f.key) == download:
                    del self._latest[f.key]
            self._sweeper = None

    def close(self) -> None:
        with self._changed:
            for f in self._files.values():
                with suppress(OSError):
                    f.data.close()
            self._files.clear()
            self._latest.clear()
            self._changed.notify()
