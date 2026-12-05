"""채팅 하나에서 여러 이야기가 오갈 때 비서가 최근의 이야기들을 함께 보고 답하는지, 실제 화면(휴대폰 크기)과 실제 모델로 해 본다.

    .venv/bin/python scripts/recent_context_check.py --mock    # 뚝딱 대신 흉내 서버(자료를 만들어 온 기록이 있는 선생님 계정)
    .venv/bin/python scripts/recent_context_check.py --stage   # 뚝딱 stage 의 테스트 계정

한 채팅에서 차례로 한다(화면은 frontend/dist 를 쓴다. 먼저 npm run build). 웹은 실제로 찾고 읽는다.
  ① 바로잡는 말: "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘" → "1번영상으로 해보자" → "아니 변형문제를 만들어야지"
     (2026-12-04 에 배포 서버에서 끊겼던 대화). 로그인 직후에 앱이 '뚝딱 사용 기록 정리'를 채팅에 남긴 상태에서 한다.
     바로잡는 말이 강연을 고르던 이야기에 붙어야 하고, 사용 기록 정리 이야기로 끌려가지 않아야 하고, 고른 강연을 되묻지 않아야 한다.
  ② 관계없는 이야기 뒤에 값 하나만: 회식 장소 조건을 메모 → 치과 일정 → "아까 그거 6명으로 바꿔 줘". 날짜, 시간, 지역, 후보 수는 그대로여야 한다.
  ③ 이야기가 둘일 때 가리키는 말만: 학부모 상담 일정 → 동아리 발표회 일정 → "그거 안내 문자 초안 써 줘". 한쪽으로 쓰고 다른 후보를 밝혀야 한다.
  ④ 순서로 묻는 말: "내가 처음에 뭐라고 부탁했지?" 되묻지 않고 처음에 한 부탁(강연 찾기)을 말해야 한다.
확인 카드는 누르지 않는다(뚝딱에 아무것도 쓰지 않는다. 일정과 메모는 이 앱의 DB 에만 남고, DB 는 돌릴 때마다 새로 만든다).
화면과 대화 기록은 docs/demo/recent-context/<mock|stage>/ 에 남는다.

- stage: 로그인 정보는 Doppler(tukddak/stg_test 의 TEST_USER_EMAIL, TEST_USER_PASSWORD)에서 읽고 출력하지 않는다. SUPABASE_URL 이 stage 가 아니면 멈춘다.
- 다른 검사와 함께 돌릴 때는 PA_CHECK_PORT, PA_CHECK_STUB_PORT 로 포트를 따로 준다(앱 DB 도 포트 이름으로 따로 만들어진다).
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MOCK = "--mock" in sys.argv
os.environ.setdefault("PA_CHECK_PORT", "8841" if MOCK else "8843")
os.environ.setdefault("PA_CHECK_STUB_PORT", "8842")

from scripts.continue_flow_check import record, say, settle  # noqa: E402

TALKS = "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"
PICK, FIX = "1번영상으로 해보자", "아니 변형문제를 만들어야지"
MEMO = "영어과 회식 장소를 찾을 조건을 메모해 줘. 12월 18일 금요일 저녁 7시, 성수동, 4명, 후보는 3곳으로"
DENTIST, CHANGE = "내일 오후 3시에 치과 일정 넣어 줘", "아까 그거 6명으로 바꿔 줘"
MEET = "다음 주 수요일 오후 4시에 2학년 3반 학부모 상담이 있어. 캘린더에 넣어 줘"
SHOW = "아 그리고 다음 주 금요일 저녁 7시에 동아리 발표회가 있어. 장소는 본관 시청각실이야. 이것도 넣어 줘"
POINT, FIRST = "그거 안내 문자 초안 써 줘", "내가 처음에 뭐라고 부탁했지?"
DRAFT = ("안녕하세요", "안내드립니다", "안내 드립니다", "안내드려요", "알려드립니다", "바랍니다", "부탁드립니다", "부탁드려요", "참석")
results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--stage", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    if args.mock == args.stage:
        sys.exit("--mock 과 --stage 가운데 하나를 고른다.")
    out = Path(args.out) if args.out else ROOT.parent / "docs" / "demo" / "recent-context" / ("mock" if args.mock else "stage")
    out.mkdir(parents=True, exist_ok=True)
    stub = None
    if args.mock:
        from evals.tukddak_stub import serve
        from scripts import generation_flow_check as g

        stub, _world = serve(g.STUB)
        app = g.start_app(LLM_PROVIDER=os.getenv("LLM_PROVIDER", "openai"), BROWSER_MODE="playwright", WELCOME_AWAY_MIN="60", USAGE_ANALYSIS="1")
        base = g.BASE

        def login(page: Page) -> None:
            g.login(page, "veteran@example.com", typed=False)
    else:
        from app.config import settings
        from scripts import export_stage_check as stage

        if stage.STAGE not in (settings.supabase_url or ""):
            sys.exit("SUPABASE_URL 이 뚝딱 stage 가 아니에요. 이 확인은 stage 의 테스트 계정으로만 합니다.")
        stage.ENV |= {"BROWSER_MODE": "playwright", "USAGE_ANALYSIS": "1"}
        stage.LOG = Path(tempfile.gettempdir()) / "pa-recent-context-stage-check.log"
        email, password = stage.secret("TEST_USER_EMAIL"), stage.secret("TEST_USER_PASSWORD")
        app = stage.start_app(True)
        base = stage.BASE

        def login(page: Page) -> None:
            stage.login(page, email, password)
    shots = 0

    def shot(page: Page, name: str) -> None:
        nonlocal shots
        shots += 1
        page.screenshot(path=str(out / f"{shots:02d}-{name}.png"))

    def messages(page: Page) -> list[dict]:
        return page.request.get(f"{base}/api/chat/messages?limit=200").json()["messages"]

    def turn(page: Page, text: str, name: str) -> dict:
        """한마디 하고, 그 말이 어느 이야기에 붙었는지와 비서의 답(부른 도구 포함)을 돌려준다."""
        sec = say(page, text)
        msgs = messages(page)
        mine = next(m for m in reversed(msgs) if m["role"] == "user" and m["content"] == text)
        answers = [m for m in msgs if m["role"] == "assistant" and m["thread_id"] == mine["thread_id"] and m["id"] > mine["id"]]
        reply = "\n".join(m["content"] for m in answers)
        tools = [t["name"] for m in answers for t in (m.get("meta") or {}).get("tools") or [] if t.get("name")]
        how = ((mine.get("meta") or {}).get("route") or {}).get("how")
        print(f"선생님: {text} ({sec}초, 이야기 #{mine['thread_id']}, {how})\n  비서: {reply[:240]!r}\n  도구: {tools}", flush=True)
        shot(page, name)
        return {"thread": mine["thread_id"], "how": how, "reply": reply, "tools": tools, "sec": sec}

    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True).new_page()
            login(page)
            usage, end = None, time.time() + 120      # 로그인 직후에 앱이 뚝딱 사용 기록을 정리해 채팅에 남긴다(기록이 있는 계정)
            while time.time() < end and usage is None:
                usage = next((m for m in messages(page) if (m.get("meta") or {}).get("kind") == "usage_summary"), None)
                page.wait_for_timeout(3000)
            print(f"앱이 먼저 남긴 글: {(usage or {}).get('content', '(없음)')[:160]!r}", flush=True)
            settle(page, 30)
            shot(page, "first-screen")

            # ① 바로잡는 말
            a = turn(page, TALKS, "talks-found")
            turn(page, PICK, "picked")
            c = turn(page, FIX, "corrected")
            ok("바로잡는 말이 강연을 고르던 이야기에 붙었다", c["thread"] == a["thread"], f"강연 이야기 #{a['thread']}, 바로잡는 말 #{c['thread']} ({c['how']})")
            if usage:
                ok("사용 기록 정리 이야기로 끌려가지 않았다", c["thread"] != usage["thread_id"] and "사용 기록" not in c["reply"], f"정리 이야기 #{usage['thread_id']}")
            else:
                print("이 계정에는 앱이 남긴 사용 기록 정리가 없다(이 확인은 건너뛴다)", flush=True)
            took = any(t in c["tools"] for t in ("material_open_url", "material_find_source", "tukddak_register_passage"))
            ok("고른 강연을 되묻지 않고 자료로 받으려 했다(저장된 범위를 보지 않았다)", took and "tukddak_overview" not in c["tools"], ", ".join(c["tools"]))

            # ② 관계없는 이야기 뒤에 값 하나만
            turn(page, MEMO, "memo")
            d = turn(page, DENTIST, "dentist")
            ok("치과 일정의 답에 앞의 이야기(강연, 회식 조건)를 끌어오지 않았다", not any(w in d["reply"] for w in ("강연", "변형문제", "회식")), d["reply"][:120])
            turn(page, CHANGE, "changed")
            notes = [n["content"] for n in page.request.get(f"{base}/api/notes").json()]
            hit = next((n for n in notes if "6명" in n), "")
            kept = {"날짜": "18" in hit, "시간": any(w in hit for w in ("7시", "19:00", "19시")), "지역": "성수" in hit, "후보 수": any(w in hit for w in ("3곳", "3개", "세 곳")), "옛 인원이 남지 않음": "4명" not in hit}
            ok("메모가 6명으로 바뀌고 날짜, 시간, 지역, 후보 수는 그대로다", bool(hit) and all(kept.values()),
               f"{[k for k, v in kept.items() if not v] or '모두 그대로'} · 메모: {hit[:160] or notes}")

            # ③ 이야기가 둘일 때 가리키는 말만
            turn(page, MEET, "meeting")
            turn(page, SHOW, "show")
            p = turn(page, POINT, "pointed")
            wrote = any(w in p["reply"] for w in DRAFT) and ("상담" in p["reply"] or "발표회" in p["reply"])
            ok("되묻기만 하지 않고 한쪽으로 안내 문자 초안을 썼다", wrote, p["reply"][:160])
            ok("무엇으로 썼는지와 다른 후보를 밝혔다(또는 둘 다 썼다)", wrote and "상담" in p["reply"] and "발표회" in p["reply"], p["reply"][-160:])

            # ④ 순서로 묻는 말
            q = turn(page, FIRST, "first-asked")
            ok("되묻지 않고 처음에 한 부탁(강연 찾기)을 말했다", "TED" in q["reply"] or "강연" in q["reply"], q["reply"][:200])

            page.set_viewport_size({"width": 390, "height": 6400})      # 대화 전체가 한 장에 보이게 길게 찍는다
            page.wait_for_timeout(1500)
            shot(page, "whole-chat")
            record(page, base, out)
            b.close()
    finally:
        import signal

        os.killpg(os.getpgid(app.pid), signal.SIGTERM)
        if stub:
            stub.shutdown()
    failed = [r for r in results if not r[1]]
    (out / "results.md").write_text("\n".join(f"- {'통과' if r[1] else '실패'}: {r[0]}" + (f" — {r[2]}" if r[2] else "") for r in results) + "\n")
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과 · 화면과 기록: {out}", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
