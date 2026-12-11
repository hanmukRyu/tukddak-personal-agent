"""회귀 평가에서 쓰는 가짜 맥. 맥 앱이 하는 일을 이 프로세스 안에서 흉내 낸다(서버의 주소를 거치지 않고 app/device.py 를 직접 부른다).

파일, 메모, 일정을 들고 있다가 비서가 시킨 일을 하고 답한다. 무엇을 시켰는지는 seen 에 남는다(검사가 본다).
주소(/api/device/*)까지 거치는 흉내는 tests/fake_mac.py 에 있다.
"""

from __future__ import annotations

import importlib
import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any


class _App:
    """앱의 모듈을 처음 쓸 때 읽는다. 이 파일은 장면 목록과 함께 일찍 읽히는데, 앱의 설정(app/config.py)은
    평가가 DB 와 흉내 서버를 정한 뒤에 읽혀야 한다(먼저 읽히면 평가가 '평가용 DB 로 설정되지 않았다'며 멈춘다)."""

    def __init__(self, name: str) -> None:
        self._name = name

    def __getattr__(self, attr: str) -> Any:
        return getattr(importlib.import_module(f"app.{self._name}"), attr)


db, device, materials = _App("db"), _App("device"), _App("materials")

MACS: dict[str, "EvalMac"] = {}      # 사용자 id → 그 사용자의 가짜 맥(검사가 찾아 본다)
_latest: "EvalMac | None" = None      # 이 프로세스에서 마지막으로 켠 맥. 장면은 하나씩 돌므로, 다음 맥이 켜지면 앞의 맥은 묻기를 그만둔다


def mine() -> "EvalMac":
    return MACS[db.uid()]


class EvalMac:
    def __init__(self, *, files: dict[str, bytes] | None = None, notes: list[dict] | None = None, events: list[dict] | None = None,
                 folders: tuple[str, ...] = ("문서", "다운로드"), online: bool = True, life_sec: float = 900) -> None:
        self.files = files or {}              # "문서/시험지/3과 본문.txt" → 바이트
        self.notes = notes or []              # {"id", "title", "folder", "text"}
        self.events = None if events is None else [dict(e) for e in events]      # None 이면 캘린더를 켜지 않은 맥
        self.folders, self.online, self.life_sec = folders, online, life_sec
        self.device_id, self.key = str(uuid.uuid4()), uuid.uuid4().hex * 2
        self.seen: list[dict] = []
        self._n = 0

    # ------------------------------------------------------------ 켜기

    def start(self) -> "EvalMac":
        """지금 사용자(db.uid())의 맥으로 등록하고, 켜 둔 맥이면 뒤에서 시킬 일을 받아 답한다."""
        global _latest
        user = db.uid()
        MACS[user] = _latest = self
        device.hello(self.device_id, self.key, "선생님의 맥", "eval", {"folders": list(self.folders), "notes": True, "calendar": self.events is not None})
        dev = device.authenticate(self.device_id, self.key)
        if self.events is not None:
            self._sync(dev)
        if not self.online:
            db.q("update devices set last_seen_at=:t where user_id=:u", t=db.now() - timedelta(minutes=10), u=user)
            return self
        threading.Thread(target=self._loop, args=(user,), daemon=True).start()
        return self

    def _sync(self, dev: dict) -> None:
        now = db.now_kst()
        device.replace_calendar(dev, {"start": (now - timedelta(days=30)).isoformat(), "end": (now + timedelta(days=180)).isoformat()}, self.events or [])

    def _loop(self, user: str) -> None:
        end = time.time() + self.life_sec
        with db.acting_as(user):
            while time.time() < end and _latest is self:
                try:
                    dev = device.authenticate(self.device_id, self.key)
                except device.Denied:      # 평가가 끝나 연결이 지워졌다
                    return
                for req in device.take(dev):
                    self._answer(dev, req)
                time.sleep(0.1)

    # ------------------------------------------------------------ 시킨 일 하기

    def _answer(self, dev: dict, req: dict) -> None:
        op, a = req["op"], req["args"]
        self.seen.append({"op": op, "args": a})
        try:
            if op == "files.read":
                data = self.files.get(self._path(a.get("path")))
                if data is None:
                    raise _No("not_found")
                chip = materials.create(str(a["path"]).rsplit("/", 1)[-1], data)
                device.finish(dev, req["id"], True, {"attachment_id": chip["id"]})
                return
            result = getattr(self, "_" + op.replace(".", "_"))(a)
            device.finish(dev, req["id"], True, result)
            if op in ("calendar.add", "calendar.update", "calendar.delete"):
                self._sync(dev)      # 진짜 맥 앱도 쓴 뒤에 사본을 다시 보낸다
        except _No as e:
            device.finish(dev, req["id"], False, error={"code": e.code})
        except materials.Rejected as e:
            device.finish(dev, req["id"], False, error={"code": "rejected", "message": e.message})

    def _path(self, path: Any) -> str:
        path = str(path or "")
        if ".." in path.split("/") or path.split("/")[0] not in self.folders:
            raise _No("not_allowed")
        return path

    def _files_search(self, a: dict) -> dict:
        q, folder = str(a.get("query") or "").lower().replace(" ", ""), str(a.get("folder") or "")
        hits = [p for p in self.files if (not folder or p.startswith(folder)) and all(w in p.lower().replace(" ", "") for w in ([q] if q else []))]
        if q and not hits:      # 낱말을 띄어 쓴 순서대로 찾지 못했으면 낱말마다 찾는다("3과 본문 파일" → 3과, 본문)
            words = [w for w in str(a.get("query") or "").lower().split() if w not in ("파일", "문서")]
            hits = [p for p in self.files if (not folder or p.startswith(folder)) and words and all(w in p.lower() for w in words)]
        return {"files": [{"path": p, "name": p.rsplit("/", 1)[-1], "size": len(self.files[p]), "modified": db.now_kst().isoformat()} for p in hits[:20]], "truncated": False}

    def _notes_search(self, a: dict) -> dict:
        words = [w for w in str(a.get("query") or "").lower().split() if w]
        hits = [n for n in self.notes if any(w in (n["title"] + " " + n["text"]).lower() for w in words)] if words else list(self.notes)
        return {"notes": [{"id": n["id"], "title": n["title"], "folder": n.get("folder", "메모"), "modified": db.now_kst().isoformat(), "snippet": n["text"][:120]} for n in hits[:10]]}

    def _notes_read(self, a: dict) -> dict:
        n = next((n for n in self.notes if n["id"] == a.get("id")), None)
        if n is None:
            raise _No("not_found")
        return {"id": n["id"], "title": n["title"], "folder": n.get("folder", "메모"), "modified": db.now_kst().isoformat(), "text": n["text"], "truncated": False}

    def _find(self, a: dict) -> dict:
        for e in self.events or []:
            if e["eid"] == a.get("eid") and device._dt(e["occurrence"]) == device._dt(a.get("occurrence")):
                return e
        raise _No("not_found")

    def _calendar_list(self, a: dict) -> dict:
        return {"events": [e for e in self.events or [] if device._dt(e["start"]) < device._dt(a["end"]) and device._dt(e["end"]) > device._dt(a["start"])]}

    def _calendar_add(self, a: dict) -> dict:
        self._n += 1
        e = event(f"N{self._n}", a["summary"], device._dt(a["start"]), device._dt(a["end"]), location=a.get("location"))
        self.events.append(e)
        return {"event": e}

    def _calendar_update(self, a: dict) -> dict:
        e = self._find(a)
        e.update({k: a[k] for k in ("summary", "start", "end", "location") if k in a})
        e["occurrence"] = e["start"]
        return {"event": e}

    def _calendar_delete(self, a: dict) -> dict:
        self.events.remove(self._find(a))
        return {"deleted": True}


class _No(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def event(eid: str, summary: str, start: datetime, end: datetime, **more: Any) -> dict:
    return {"eid": eid, "occurrence": start.isoformat(), "summary": summary, "start": start.isoformat(), "end": end.isoformat(), "all_day": False,
            "location": None, "calendar": "학교", "editable": True, "from_others": False, "attendees": [], **more}
