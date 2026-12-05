"""인사와 함께 뜨는 제안(첫 화면 담당)을 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버, 모델은 가짜(규칙)다.

    .venv/bin/python scripts/starter_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
확인하는 것: 로그인하면 기다리지 않고 첫 화면이 뜨고, 뒤에서 고른 맞춤 제안이 맨 위에 실린다 → 빈자리에는 이 선생님이 지금 눌러도 되는 기본 문구만 놓인다(일정이 없으면 일정 버튼이 없다)
→ 제안이 2초 넘게 보인 뒤 다른 것을 써서 보내면 '안 눌렀다'가 유형별로 적힌다 → 잠깐 스치기만 했으면 적히지 않는다 → 누르면 그 글로 대화가 시작되고
비서가 확인 카드까지 띄우며 '눌렀다'가 적힌다 → 누른 제안은 다음 첫 화면에 다시 나오지 않는다 → 기억 기능을 끄면 맞춤 제안 없이 기본 문구만 보인다
→ 처음 온 선생님에게는 눌러 볼 것 하나만 뜨고, 한마디라도 한 뒤에는 다시 뜨지 않는다 → 일정을 넣으면 그 일정을 보여 달라는 버튼이 뜬다.
여기서 보는 것은 흐름이다. 제안의 글이 정말 누를 만한지는 실제 모델로 따로 본다(evals/starter_eval.py).
화면은 docs/demo/starters/ 에 남는다.
"""

from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_flow_check as g  # noqa: E402
from app import db, generation  # noqa: E402
from evals.tukddak_stub import NEWBIE, serve  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "starters"
VARIANT = "뚝딱고등학교 2학년 시험 범위로 변형문제 만들어 줘"
SAMPLE = "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"      # 아직 한마디도 안 한 선생님에게만 보이는 기본 문구(app/starter.py 의 SAMPLE)
SEE_SCHEDULE = "일정 좀 봐 줘"                                            # "이번 주 일정 좀 봐 줘", "다음 주 일정 좀 봐 줘"


SCHOOL = "뚝딱에 우리 학교 폴더 만들어 줘"
FIRST_VARIANT = "2026년 9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘"   # 처음 온 선생님의 첫 버튼(app/steward.py 의 first_buttons)
FIRST_WORKBOOK = "2026년 9월 고2 모의고사 20번으로 워크북 만들어 줘"
EXAM_SETUP = "학교 기출 한 부로 우리 학교 세팅해 줘"                              # app/nudges.py 의 EXAM_SETUP
VETERAN_BUTTONS = ["시험 준비 | 한빛고등학교 2학년 2학기 기말고사 날짜 등록할게",                # 만들어 온 선생님이 비서를 처음 열었을 때(app/starter.py 의 _intro_materials)
                   "늘 만드시던 20문항 | 한빛고등학교 2학년 시험 범위로 변형문제 20문항 만들어 줘", "한빛고등학교 2학년 시험 범위로 워크북 만들어 줘"]


def add_event(user: str, summary: str) -> None:
    """그 선생님의 캘린더에 한 시간 뒤의 일정을 넣는다. 가짜 모델이 "잡아줘"에 잡는 일정은 날짜가 먼 훗날로 정해져 있어서, 이번 주의 일정은 DB 에 직접 넣는다."""
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{g.PG}/agent_eval_{g.APP}", isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text("""insert into fake_calendar_events (user_id, summary, start_at, end_at)
                          values (:u, :s, now() + interval '1 hour', now() + interval '2 hours')"""), {"u": user, "s": summary})


def buttons(page: Page) -> list[str]:
    return [b.inner_text().replace("\n", " | ") for b in page.locator(".starters button").all()]


def standing(page: Page) -> dict:
    return page.request.get(f"{g.BASE}/api/starters/why").json()["standing"]


def first_screen(page: Page) -> None:
    """다른 탭에 다녀와 첫 화면을 새로 연다(제안을 다시 읽는다)."""
    g.tab(page, "나")
    g.tab(page, "대화")
    page.locator(".welcome-talk").wait_for()


def until(page: Page, cond, timeout: float = 20) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        page.wait_for_timeout(300)
    return False


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(g.STUB)
    app = g.start_app(STARTERS="1", USAGE_ANALYSIS="1")
    ok = g.ok
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            phone = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "locale": "ko-KR"}

            # ---------------------------------------------------------------- 시험이 8일 남은 선생님(저장해 둔 범위가 있다. 대화에서 알게 된 기억은 아직 없다)
            page = b.new_context(**phone).new_page()
            started = time.time()
            g.login(page, "teacher@example.com")
            ok("로그인하면 첫 화면이 제안을 기다리지 않고 뜬다", time.time() - started < 10, f"{time.time() - started:.1f}초")
            ok("뒤에서 고른 맞춤 제안이 첫 화면에 실린다(근거 꼬리표와 함께)", until(page, lambda: any(VARIANT in t and "시험 8일 전" in t for t in buttons(page))), str(buttons(page)))
            got = page.request.get(f"{g.BASE}/api/starters").json()
            ok("빈자리에는 기본 문구가 놓이고, 모두 세 개를 넘지 않는다",
               got["mode"] == "mixed" and got["items"][0]["source"] == "agent" and {i["source"] for i in got["items"][1:]} == {"intro"} and len(buttons(page)) <= 3, str(got))
            ok("일정이 없는 선생님에게 일정을 보여 달라는 버튼은 뜨지 않는다", not any(SEE_SCHEDULE in t or "브리핑" in t for t in buttons(page)), str(buttons(page)))
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / "1-first-login.png"))

            due = (date.today() + timedelta(days=3)).isoformat()
            for body in ({"content": "뚝딱고등학교 2학년 영어를 가르친다", "kind": "profile"}, {"content": "아침 회의를 싫어한다", "kind": "preference"},
                         {"content": "올해 안에 10km 마라톤 완주가 목표다", "kind": "goal"}, {"content": "생활기록부 세특 초안을 써야 한다", "kind": "todo", "due": due}):
                page.request.post(f"{g.BASE}/api/memories", data=body)
            personal = lambda: [i for i in page.request.get(f"{g.BASE}/api/starters").json()["items"] if i["source"] != "intro"]
            until(page, lambda: len(personal()) == 2 and not page.request.get(f"{g.BASE}/api/starters").json()["pending"])
            leads = {i["lead"] for i in personal() if i["lead"]}      # 화면이 인사를 쓰기 시작할 때 맨 위 제안이 가져온 한마디(그 뒤에 서버의 제안이 바뀔 수 있다)
            first_screen(page)
            until(page, lambda: len(buttons(page)) == 3)
            leads |= {i["lead"] for i in personal() if i["lead"]}
            ok("기억이 쌓이면 기억에서 고른 것을 먼저 싣고, 빈자리는 기본 문구로 채운다", len(buttons(page)) == 3 and "변형문제" in buttons(page)[0]
               and "세특 초안" in buttons(page)[1] and "마감" in buttons(page)[1], str(buttons(page)))
            talk = page.locator(".welcome-talk .bubble").all_inner_texts()
            # 이 선생님의 대화에는 뚝딱 담당의 첫인사가 있다. 화면은 제 소개를 다시 하지 않고 한마디만 건넨다
            ok("첫 화면의 인사는 뚝딱의 말풍선이고, 맨 위 제안이 가져온 한마디를 건넨다(첫인사가 이미 있으면 소개를 되풀이하지 않는다)",
               len(talk) == 1 and talk[0] in leads and "안녕하세요, 선생님." not in page.locator(".msgs").inner_text(), f"{talk} / {leads}")
            page.screenshot(path=str(SHOTS / "2-from-memory.png"))

            before = standing(page)
            page.wait_for_timeout(2600)                                   # 제안이 2초 넘게 화면에 떠 있었다
            g.say(page, "오늘 급식 뭐야")                                  # 보고도 다른 것을 써서 보냈다
            now = standing(page)
            ok("보고도 다른 것을 써서 보내면 그때 보인 유형마다 '안 눌렀다'가 적힌다", (before["variant"]["passes"], before["deadline"]["passes"]) == (0, 0)
               and (now["variant"]["passes"], now["deadline"]["passes"]) == (1, 1) and now["variant"]["misses"] == 1.0, str({k: now[k] for k in ("variant", "deadline")}))
            ok("한 번 안 눌렀다고 유형이 내려가지 않는다", now["variant"]["state"] == "ok" and now["variant"]["weight"] == 1.0)

            g.new_story(page)
            page.locator(".starters button").first.wait_for()
            g.say(page, "안녕하세요")                                      # 2초가 되기 전에 써서 보냈다(제안을 볼 틈이 없었다)
            ok("잠깐 스친 제안은 안 누른 것으로 적히지 않는다", standing(page)["variant"]["passes"] == 1 and standing(page)["deadline"]["passes"] == 1, str(standing(page)["variant"]))

            g.new_story(page)
            target = page.locator('.starters button[data-type="variant"]')     # 같은 일을 먼저 건네는 제안 카드가 잡으면 글이 그 카드의 것으로 바뀐다
            target.wait_for()
            picked_text = target.evaluate("el => [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('')")      # 꼬리표를 뺀 버튼의 글
            page.wait_for_timeout(2600)
            target.click()
            card = page.locator(".card.approval.pending")
            card.wait_for(timeout=30000)
            ok("제안을 누르면 그 글이 선생님의 말로 보내지고, 비서가 확인 카드까지 띄운다", picked_text in page.locator(".msg.user").last.inner_text()
               and "변형문제" in card.inner_text() and "만들까요?" in card.inner_text() and world.starts() == [], card.inner_text()[:160])
            page.locator(".composer[data-busy='0']").wait_for(timeout=60000)
            now = standing(page)
            ok("누른 유형은 '눌렀다'가 적히고 무시 점수가 덜린다. 함께 보인 유형은 안 누른 것으로 세지 않는다", now["variant"]["picks"] == 1 and now["variant"]["misses"] == 0
               and now["variant"]["weight"] > 1 and now["deadline"]["passes"] == 1, str({k: now[k] for k in ("variant", "deadline")}))
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "3-picked.png"))

            until(page, lambda: not page.request.get(f"{g.BASE}/api/starters").json()["pending"])
            g.new_story(page)
            page.locator(".starters button").first.wait_for()
            ok("누른 제안은 다음 첫 화면에 다시 나오지 않는다", not any(VARIANT in t for t in buttons(page)) and any("세특 초안" in t for t in buttons(page)), str(buttons(page)))
            why = page.request.get(f"{g.BASE}/api/starters/why").json()["last_run"]["candidates"]
            ok("왜 빠졌는지 기록에 남는다", any(c["type"] == "variant" and c["verdict"] == "dropped" and "이미 한 제안" in c["why"] for c in why), str(why)[:300])
            page.screenshot(path=str(SHOTS / "4-after-pick.png"))

            page.request.put(f"{g.BASE}/api/settings", data={"memory_enabled": False})      # 기억 기능을 껐다
            first_screen(page)
            page.locator(".starters button").first.wait_for()
            ok("기억 기능을 끄면 맞춤 제안 없이 기본 문구만 보인다", not any("세특" in t or "뚝딱고등학교" in t for t in buttons(page)) and 1 <= len(buttons(page)) <= 3
               and page.request.get(f"{g.BASE}/api/starters").json()["mode"] == "intro", str(buttons(page)))
            page.screenshot(path=str(SHOTS / "5-memory-off.png"))
            page.request.put(f"{g.BASE}/api/settings", data={"memory_enabled": True})

            # ---------------------------------------------------------------- 뚝딱에서 자료를 만들어 온 선생님이 비서를 처음 열었다(한마디도 안 했다)
            page = b.new_context(**phone).new_page()
            g.login(page, "veteran@example.com")
            # 시험일은 2학기 기말고사를 여쭙는 때(12월 20일까지)에만 여쭌다. 그 뒤에 돌리면 자료 버튼 둘만 뜬다.
            today = db.now_kst().date()
            asking = generation.calendar_season(today) == "2026-s2final" and generation._asking("2026-s2final", today)
            want = VETERAN_BUTTONS if asking else VETERAN_BUTTONS[1:]
            ok("만들어 온 선생님의 첫 화면: 시험일을 여쭙는 버튼과, 그 선생님의 학교·범위·늘 만드시던 20문항으로 쓴 자료 버튼이 뜬다. 눌러 볼 견본(TED)은 없다",
               until(page, lambda: buttons(page) == want, timeout=40), str(buttons(page)))
            page.locator(".usage-card").wait_for(timeout=30000)
            page.wait_for_timeout(900)
            spot = page.evaluate("""() => {
              const r = (q) => { const el = document.querySelector(q); return el ? el.getBoundingClientRect() : null }
              const card = r('.usage-card'), ask = r('.welcome-ask .bubble'), first = r('.starters button')
              const el = document.querySelector('.welcome-ask .bubble')
              return { card_above: card && ask ? card.bottom <= ask.top : null, gap: ask && first ? Math.round(first.top - ask.bottom) : null,
                       asks: document.querySelectorAll('.welcome-ask .bubble').length, ask: el ? el.textContent : '' }
            }""")
            whole = page.locator(".msgs").inner_text()
            if asking:
                ok("시험일을 여쭙는 한마디는 사용 기록 카드 아래, 버튼 바로 위에 선다",
                   bool(spot["card_above"]) and spot["gap"] is not None and 0 <= spot["gap"] <= 24 and spot["asks"] == 1 and "언제예요?" in spot["ask"], str(spot))
                ok("그 한마디가 소개를 대신하지 않는다(인사는 누구인지와 하는 일을 말하고, 여쭙는 말은 한 번만 나온다)",
                   "안녕하세요, 선생님." in whole and "맡겨 주세요" in whole and whole.count("언제예요?") == 1, whole[:200])
            else:
                print("NOTE 오늘은 시험일을 여쭙는 때가 아니다. 여쭙는 한마디의 자리는 보지 못했다", flush=True)
                ok("여쭐 것이 없으면 버튼 위에 한마디가 없고, 인사는 누구인지와 하는 일을 말한다", spot["asks"] == 0 and "안녕하세요, 선생님." in whole and "맡겨 주세요" in whole, str(spot))
            page.screenshot(path=str(SHOTS / "9-veteran-first-visit.png"))
            page.locator(".chat .msgs").evaluate("(el) => el.scrollTo(0, el.scrollHeight)")      # 사용 기록 카드가 길어, 버튼은 밀어 올려야 보인다
            page.wait_for_timeout(400)
            page.screenshot(path=str(SHOTS / "10-veteran-first-visit-buttons.png"))

            # ---------------------------------------------------------------- 처음 온 선생님(학교도, 만든 자료도, 기억도 없다)
            page = b.new_context(**phone).new_page()
            g.login(page, "new@example.com")
            ok("처음 온 선생님의 첫 버튼은 자료 만들기다(재료를 분명히 가리키는 변형문제와 워크북). 그 옆이 기출로 하는 학교 세팅이고, 일정 버튼은 없다",
               until(page, lambda: buttons(page) == [FIRST_VARIANT, FIRST_WORKBOOK, f"처음이라면 | {EXAM_SETUP}"]), str(buttons(page)))
            whole = page.locator(".msgs").inner_text()
            ok("인사는 한 번만 한다(뚝딱 담당의 첫인사가 있으면 화면이 제 소개를 다시 쓰지 않는다)", whole.count("반가워요") == 1 and "안녕하세요, 선생님." not in whole, whole[:300])
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / "6-newcomer.png"))
            page.wait_for_timeout(2600)
            g.say(page, "안녕하세요")
            ok("기본 문구는 안 눌러도 무시로 세지 않는다", all(s["misses"] == 0 for s in standing(page).values()))
            g.new_story(page)
            page.wait_for_timeout(2500)                                   # 인사를 다 쓸 때까지
            # 한 번 써 본 뒤 돌아오면, 뚝딱 계정의 상태에서 챙길 일을 찾아 앞에 건넨다(학교·학년 폴더도 만든 자료도 없다 → 기출로 하는 학교 세팅, 학교 폴더). 자료 만들기는 그 뒤다
            ok("한 번 써 본 선생님이 돌아오면 챙길 일을 앞에 건넨다(기출로 학교 세팅, 학교 폴더). 자료 만들기는 그 뒤다",
               until(page, lambda: buttons(page) == [f"처음이라면 | {EXAM_SETUP}", SCHOOL, FIRST_VARIANT]), str(buttons(page)))
            lead = page.request.get(f"{g.BASE}/api/starters").json()["items"][0]["lead"]
            ok("챙길 일은 뚝딱의 한마디와 함께 온다(맨 앞의 것 하나)", "학교 기출 한 부만 보내 주시면" in lead
               and until(page, lambda: any(lead in t for t in page.locator(".welcome-talk .bubble").all_inner_texts())), lead)
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / "8-nudge.png"))
            g.say(page, "지금은 괜찮아요")                                 # 그 한마디에 답했다
            ok("뚝딱이 건넨 한마디에 답하면 그 말이 대화에 남는다", until(page, lambda: any(lead in t for t in page.locator(".msg.assistant .bubble").all_inner_texts())),
               str(page.locator(".msg.assistant .bubble").all_inner_texts()[-3:]))
            add_event(NEWBIE, "학년 협의회")                               # 캘린더에 일정이 생겼다
            g.new_story(page)
            # 이 선생님의 세 자리는 챙길 일과 자료 만들기가 차지하고 있다. 일정 줄은 놓을 수 있는 줄이 됐는지로 본다(자리가 나면 뜬다)
            can = lambda: [x["text"] for x in page.request.get(f"{g.BASE}/api/starters/why").json()["default_lines"] if x["shown"]]
            ok("일정이 생기면 그 일정을 보여 달라는 줄과 아침 브리핑 줄을 놓을 수 있게 된다", until(page, lambda: any(SEE_SCHEDULE in t for t in can())
               and any("브리핑" in t for t in can())), str(can()))
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / "7-with-events.png"))
            ok("고르는 동안 뚝딱에는 읽기만 했다", all(m == "GET" or p.endswith(("/credit-balance", "/data-query", "/auth/v1/token", "/rpc/read_folder_exam_extractions"))      # 마지막 것은 그 학교의 기출 목록을 읽는 함수다(동형모의고사 제안)
                                                 for m, p, _ in world.requests),
               str([(m, p) for m, p, _ in world.requests if m != "GET"][:5]))
            b.close()
    finally:
        import os

        os.killpg(app.pid, 15)
        stub.shutdown()
    failed = [n for n, p, _ in g.results if not p]
    print(f"\n{len(g.results) - len(failed)}/{len(g.results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
