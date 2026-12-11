"""맥 앱을 흉내 내는 가짜 기기. 진짜 맥 앱이 부르는 주소(/api/device/*)를 그대로 부른다.

answers 에 일(op)마다 답을 넣어 둔다: 값이면 그대로 결과가 되고, 함수면 인자를 받아 결과를 돌려주고, FakeMac.Error 면 못 했다고 답한다.
files.read 의 답은 (파일 이름, 바이트)다. 진짜 맥 앱처럼 파일 올리기 주소로 보낸다.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Callable

from fastapi.testclient import TestClient

from app import main


class FakeMac:
    class Error(Exception):
        def __init__(self, code: str, message: str = "") -> None:
            super().__init__(code)
            self.code, self.message = code, message

    def __init__(self, client: TestClient | None = None, *, folders: list[str] | None = None, notes: bool = True, calendar: bool = False,
                 answers: dict[str, Any] | None = None, name: str = "선생님의 맥") -> None:
        self.c = client or TestClient(main.app)
        self.device_id, self.key = str(uuid.uuid4()), uuid.uuid4().hex + uuid.uuid4().hex
        self.capabilities = {"folders": ["문서", "다운로드"] if folders is None else folders, "notes": notes, "calendar": calendar}
        self.answers: dict[str, Any] = answers or {}
        self.name = name
        self.seen: list[dict] = []          # 받은 일(op 와 args)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def headers(self) -> dict[str, str]:
        return {"x-device-id": self.device_id, "x-device-key": self.key}

    def hello(self, paused: bool = False, **changes: Any) -> Any:
        self.capabilities.update(changes)
        return self.c.post("/api/device/hello", json={"device_id": self.device_id, "key": self.key, "name": self.name, "app_version": "test",
                                                      "paused": paused, "capabilities": self.capabilities})

    def poll(self) -> list[dict]:
        r = self.c.get("/api/device/requests", headers=self.headers)
        assert r.status_code == 200, r.text
        return r.json()["requests"]

    def answer(self, req: dict) -> Any:
        self.seen.append({"op": req["op"], "args": req["args"]})
        a = self.answers.get(req["op"], FakeMac.Error("unsupported"))
        try:
            a = a(req["args"]) if isinstance(a, Callable) and not isinstance(a, Exception) else a
            if isinstance(a, Exception):
                raise a
        except FakeMac.Error as e:
            return self.c.post(f"/api/device/requests/{req['id']}/result", headers=self.headers, json={"ok": False, "error": {"code": e.code, "message": e.message}})
        if req["op"] == "files.read":
            name, data = a
            return self.c.post(f"/api/device/requests/{req['id']}/file", params={"name": name}, content=data, headers={**self.headers, "content-type": "application/octet-stream"})
        return self.c.post(f"/api/device/requests/{req['id']}/result", headers=self.headers, json={"ok": True, "result": a})

    def push_calendar(self, events: list[dict], start: str = "2029-12-01T00:00:00+09:00", end: str = "2030-07-01T00:00:00+09:00") -> Any:
        return self.c.put("/api/device/calendar", headers=self.headers, json={"window": {"start": start, "end": end}, "events": events})

    def start(self) -> "FakeMac":
        """등록하고, 뒤에서 시킬 일을 받아 답한다."""
        assert self.hello().status_code == 200

        def loop() -> None:
            while not self._stop.is_set():
                for req in self.poll():
                    self.answer(req)
                time.sleep(0.05)

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
