"""맥 앱이 부르는 주소(/api/device/*). 모양은 설계 문서의 붙임에 있다(docs/superpowers/specs/2026-12-11-mac-app-design.md).

로그인이 켜진 서버에서는 문지기(main.access_gate)가 세션 쿠키를 먼저 본다. hello 를 뺀 주소는 여기에 더해 등록된 기기의 번호와 열쇠를 본다.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from . import db, device

router = APIRouter(prefix="/api/device")


class HelloIn(BaseModel):
    device_id: str
    key: str
    name: str = ""
    app_version: str = ""
    paused: bool = False
    capabilities: dict[str, Any] = Field(default_factory=dict)


class ResultIn(BaseModel):
    ok: bool
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


class CalendarIn(BaseModel):
    window: dict[str, str]
    events: list[dict[str, Any]] = Field(default_factory=list)


def _device(request: Request) -> dict:
    try:
        return device.authenticate(request.headers.get("x-device-id"), request.headers.get("x-device-key"))
    except device.Denied as e:
        raise HTTPException(e.status, e.detail) from None


@router.post("/hello")
def hello(body: HelloIn) -> dict:
    try:
        return device.hello(body.device_id, body.key, body.name, body.app_version, body.capabilities, body.paused)
    except device.Denied as e:
        raise HTTPException(e.status, e.detail) from None


@router.get("/requests")
def requests(request: Request) -> dict:
    return {"requests": device.take(_device(request))}


@router.post("/requests/{request_id}/result")
def result(request_id: int, body: ResultIn, request: Request) -> dict:
    dev = _device(request)
    row = db.one("select op from device_requests where id=:i and user_id=:u", i=request_id, u=db.uid())
    if row and row["op"] == "files.read" and body.ok:      # 파일은 올리기 주소로만 받는다. 여기로 '됐다'고만 하면 읽은 것이 없다
        raise HTTPException(400, "files.read 의 결과는 파일 올리기로 보내요")
    return {"ok": device.finish(dev, request_id, body.ok, body.result, body.error)}


@router.post("/requests/{request_id}/file")
async def file(request_id: int, request: Request, name: str = "파일") -> dict:
    """files.read 의 답: 요청 본문이 곧 파일이다. 선생님이 채팅에 보낸 자료와 같은 길로 받아 자료로 만든다."""
    from . import materials

    user_id = db.uid()

    def check() -> dict:
        with db.acting_as(user_id):
            dev = _device(request)
            if not device.pending(dev, request_id, "files.read"):
                raise HTTPException(404, "그 일은 없거나 이미 끝났어요")
            return dev

    dev = await run_in_threadpool(check)
    data = bytearray()
    async for block in request.stream():
        data += block
        if len(data) > materials.MAX_BYTES:
            break

    def make() -> dict:
        with db.acting_as(user_id):
            if len(data) > materials.MAX_BYTES:
                device.finish(dev, request_id, False, error={"code": "too_big"})
                return {"ok": False, "message": "파일이 너무 커요"}
            try:
                chip = materials.create(name, bytes(data), request.headers.get("content-type", ""))
            except materials.Rejected as e:
                device.finish(dev, request_id, False, error={"code": "rejected", "message": e.message})
                return {"ok": False, "message": e.message}
            return {"ok": device.finish(dev, request_id, True, {"attachment_id": chip["id"]})}

    return await run_in_threadpool(make)


@router.put("/calendar")
def calendar(body: CalendarIn, request: Request) -> dict:
    dev = _device(request)
    if not device.can(dev, "calendar"):
        raise HTTPException(409, "캘린더를 켜지 않았어요")
    try:
        count = device.replace_calendar(dev, body.window, body.events)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, f"일정의 모양이 맞지 않아요: {e}") from None
    return {"ok": True, "count": count}


@router.delete("")
def disconnect(request: Request) -> dict:
    device.disconnect(_device(request))
    return {"ok": True}
