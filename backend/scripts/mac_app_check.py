"""진짜 맥 앱을 로컬 서버에 붙여, 비서의 도구가 이 맥의 파일·메모·캘린더에 닿는지 본다. 모델은 가짜이고 뚝딱은 부르지 않는다.

    PA_CHECK_PORT=8871 .venv/bin/python scripts/mac_app_check.py server      # 서버를 띄워 둔다(화면은 frontend/dist. 먼저 npm run build)
    macos/scripts/run-dev.sh http://localhost:8871 <허락할 폴더>              # 다른 터미널에서 맥 앱을 그 서버에 붙인다(macos/README.md)
    PA_CHECK_PORT=8871 .venv/bin/python scripts/mac_app_check.py check --folder <허락할 폴더> [--notes] [--calendar] [--keep]

server 는 그 포트가 비어 있을 때만 뜨고(남의 서버를 끝내지 않는다) agent_eval_<포트> DB 를 새로 만든다. 로그인은 꺼져 있다(한 사용자).
check 는 같은 DB 에 붙어 도구를 직접 부른다(대화와 모델을 거치지 않는다). 도구 → 서버의 요청 표 → 맥 앱 → 답까지의 길을 본다.
- 파일: --folder 에 글 하나를 써 두고, 찾기와 읽기(첨부로 올라와 읽힌다), 허락하지 않은 길의 거절을 본다.
- --notes: 메모 앱에서 찾고 첫 메모를 읽는다. 처음에는 맥이 "메모를 제어하도록 허용"을 묻는다. 메모의 글은 찍지 않고 글자 수만 찍는다.
- --calendar: 내일 일정 하나를 넣고, 다시 읽어 있는지 보고, 옮기고, 지운다(--keep 이면 지우지 않아 캘린더 앱에서 볼 수 있다). 처음에는 맥이 캘린더 접근을 묻는다.
"""

from __future__ import annotations

import argparse
import base64
import os
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PORT = int(os.getenv("PA_CHECK_PORT", "8871"))
PG = "agent@localhost:55432"
DB = f"agent_eval_{PORT}"
BASE = f"http://localhost:{PORT}"
ENV = {"LLM_PROVIDER": "fake", "BROWSER_MODE": "fake", "REQUIRE_LOGIN": "0", "PUBLIC_BASE_URL": BASE, "STARTERS": "0", "USAGE_ANALYSIS": "0",
       "TUKDDAK_DEV_TOKEN": "", "DEMO_ACCESS_CODE": "", "SUPABASE_URL": "", "SUPABASE_PUBLISHABLE_KEY": "",
       "DATABASE_URL": f"postgresql+psycopg://{PG}/{DB}", "DBOS_SYSTEM_DATABASE_URL": f"postgresql://{PG}/{DB}_dbos"}
PASSAGE = ("The idea that we should all eat less meat is hardly new. Many people have already cut down on beef and pork for the sake of their health. "
           "What is new is the argument that doing so is one of the most effective things an individual can do to protect the planet. "
           "Raising animals for food takes far more land and water than growing plants, and it produces a large share of the greenhouse gases that warm the earth. "
           "Even replacing a few meals a week with beans, grains, and vegetables can reduce a household's footprint more than switching to an electric car.")
results: list[tuple[str, bool]] = []


def ok(name: str, cond, detail: str = "") -> bool:
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)
    return bool(cond)


def server() -> int:
    if subprocess.run(["lsof", "-ti", f"tcp:{PORT}"], capture_output=True, text=True).stdout.split():
        print(f"{PORT} 포트를 이미 누가 쓰고 있어요. PA_CHECK_PORT 로 빈 포트를 주세요.")
        return 2
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in (DB, f"{DB}_dbos"):
            c.execute(text(f'drop database if exists "{name}" with (force)'))      # 이 포트의 DB 만. 매번 빈 DB 에서 시작한다
        c.execute(text(f'create database "{DB}"'))
    env = {**os.environ, **ENV, "TOKEN_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode()}
    print(f"서버: {BASE} (DB {DB}, 가짜 모델, 로그인 꺼짐). 끝내려면 Ctrl-C", flush=True)
    return subprocess.call([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", str(PORT)], cwd=ROOT, env=env)


def check(args) -> int:
    os.environ.update(ENV)
    from app import db, device, gateway, materials
    from app import tools  # noqa: F401  도구를 등록한다
    from app.config import LOCAL_USER

    n = 0

    def call(name: str, a: dict, tid: int) -> dict:
        nonlocal n
        n += 1
        assert name in gateway.REGISTRY and gateway.REGISTRY[name].offered(), f"{name} 도구가 이 계정에 없다(맥이 연결되지 않았다)"
        return gateway.call(gateway.Ctx(thread_id=tid, call_id=f"check-{n}"), name, a)[0]

    with db.acting_as(LOCAL_USER):
        end = time.time() + args.wait
        while time.time() < end and not ((dev := device.current()) and device.online(dev)):
            time.sleep(1)
        dev = device.current()
        if not ok("맥 앱이 서버에 연결돼 있다", dev and device.online(dev), f"{BASE} 에 붙인 맥 앱이 없어요" if not dev else dev["name"]):
            return 1
        caps = dev["capabilities"]
        print(f"   맥이 알린 것: 폴더 {len(caps.get('folders') or [])}개, 메모 {caps.get('notes')}, 캘린더 {caps.get('calendar')}, 잠시 멈춤 {dev['paused']}")
        tid = db.one("insert into threads (user_id, title) values (:u,'맥 앱 확인') returning id", u=LOCAL_USER)["id"]
        db.q("insert into messages (thread_id, role, content) values (:t,'user','맥 앱 확인')", t=tid)

        if args.folder:
            folder = Path(args.folder).expanduser().resolve()
            stamp = time.strftime("%H%M%S")
            name = f"뚝딱확인 {stamp} 3과 본문.txt"
            (folder / name).write_text(PASSAGE, encoding="utf-8")
            try:
                found: dict = {}
                for _ in range(20):      # Spotlight 가 새 파일을 알 때까지 조금 걸릴 수 있다
                    found = call("mac_files_search", {"query": f"뚝딱확인 {stamp}"}, tid)
                    if found.get("files"):
                        break
                    time.sleep(1.5)
                hit = next((f for f in found.get("files") or [] if f["name"] == name), None)
                if ok("허락한 폴더에 둔 파일을 이름으로 찾는다", hit, str(found.get("message") or [f["name"] for f in found.get("files") or []])):
                    read = call("mac_file_read", {"path": hit["path"]}, tid)
                    ok("그 파일을 읽어 첨부로 올린다", read.get("status") == "ok" and read.get("attachment_id"), str({k: read.get(k) for k in ("status", "message", "english_passages")}))
                    if read.get("attachment_id"):
                        att = db.one("select name, data, reading from attachments where id=:i and user_id=:u", i=read["attachment_id"], u=LOCAL_USER)
                        ok("올라온 원본이 파일과 같다", att["name"] == name and bytes(att["data"] or b"") == PASSAGE.encode(), f"{len(att['data'] or b'')}바이트")
                        ok("자료 담당이 그 글을 읽었다", read.get("english_passages", 0) >= 1, materials.brief(att["reading"]) or "")
                label = hit["path"].split("/")[0] if hit else "문서"      # 서버에는 폴더의 이름부터의 길만 온다(맥의 전체 경로는 오지 않는다)
                for what, path in (("이 맥의 전체 경로로는 읽지 않는다", str(Path.home() / ".ssh" / "config")),
                                   ("허락한 폴더에서 .. 로 빠져나가는 길은 읽지 않는다", f"{label}/../../etc/hosts"),
                                   ("허락한 폴더 안의 숨긴 파일은 읽지 않는다", f"{label}/.DS_Store")):
                    out = call("mac_file_read", {"path": path}, tid)
                    ok(what, out.get("status") == "error" and not out.get("attachment_id"), str(out.get("message")))
            finally:
                (folder / name).unlink(missing_ok=True)

        if args.notes:
            found = call("mac_notes_search", {"query": args.notes_query}, tid)
            notes = found.get("notes") or []
            if ok("메모 앱에서 찾는다", found.get("status") != "error", str(found.get("message") or f"{len(notes)}개")) and notes:
                read = call("mac_note_read", {"id": notes[0]["id"]}, tid)
                ok("찾은 메모를 읽는다", read.get("status") != "error" and "text" in read, str(read.get("message") or f"{len(read.get('text') or '')}자"))
            elif not notes:
                print(f"   '{args.notes_query}' 가 든 메모가 없어 읽기는 보지 못했어요(--notes-query 로 다른 말을 주세요)")

        if args.calendar:
            start = (db.now_kst() + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
            title = f"뚝딱 조교 확인 {time.strftime('%H%M%S')} (지워도 됩니다)"
            added = call("calendar_add_event", {"summary": title, "start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()}, tid)
            if ok("맥의 캘린더에 일정을 넣는다", added.get("status") == "ok", str(added.get("message") or added.get("event", {}).get("id"))):
                eid = added["event"]["id"]
                live = device.ask("calendar.list", {"start": start.isoformat(), "end": (start + timedelta(hours=2)).isoformat()})
                ok("맥의 캘린더를 다시 읽으면 그 일정이 있다", any(e["summary"] == title for e in live.get("events") or []), f"{len(live.get('events') or [])}개")
                listed = call("calendar_list", {"start": start.isoformat(), "end": (start + timedelta(hours=2)).isoformat()}, tid)
                ok("일정 도구가 그 일정을 읽는다", any(e["summary"] == title for e in listed.get("events") or []))
                later = start + timedelta(hours=2)
                moved = call("calendar_update_event", {"event_id": eid, "start": later.isoformat(), "end": (later + timedelta(hours=1)).isoformat()}, tid)
                if moved.get("status") == "approval_required":
                    print("   옮기기는 확인 카드를 거치는 일이라 여기서는 보지 않았어요")
                else:
                    ok("그 일정을 두 시간 뒤로 옮긴다", moved.get("status") == "ok", str(moved.get("message") or ""))
                if args.keep:
                    print(f"   캘린더 앱에서 내일 '{title}' 를 볼 수 있어요. 본 뒤에 지워 주세요.")
                else:
                    row = db.one("select eid, occurrence from device_calendar_events where id=:i and user_id=:u", i=int(eid), u=LOCAL_USER)
                    gone = device.ask("calendar.delete", {"eid": row["eid"], "occurrence": row["occurrence"].isoformat()}) if row else {}
                    ok("넣은 일정을 지운다", gone.get("deleted") is True)

    bad = [n for n, good in results if not good]
    print(f"\n{len(results) - len(bad)}/{len(results)} 통과" + (f", 실패: {bad}" if bad else ""))
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("server")
    c = sub.add_parser("check")
    c.add_argument("--folder", help="맥 앱에서 허락해 둔 폴더. 여기에 확인용 글 하나를 썼다 지운다")
    c.add_argument("--notes", action="store_true")
    c.add_argument("--notes-query", default="메모")
    c.add_argument("--calendar", action="store_true")
    c.add_argument("--keep", action="store_true", help="넣은 일정을 지우지 않는다")
    c.add_argument("--wait", type=float, default=30, help="맥 앱이 붙기를 기다리는 시간(초)")
    args = ap.parse_args()
    return server() if args.cmd == "server" else check(args)


if __name__ == "__main__":
    raise SystemExit(main())
