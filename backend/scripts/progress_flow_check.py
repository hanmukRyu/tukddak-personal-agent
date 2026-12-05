"""뚝딱 사용 기록 카드와, 승인한 일이 뒤에서 도는 동안의 진행 표시를 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버, 대화 모델은 가짜다.

    PA_CHECK_PORT=8817 PA_CHECK_STUB_PORT=8818 .venv/bin/python scripts/progress_flow_check.py      # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
확인하는 것
- 기록 정리 카드: 학교가 여럿인 선생님(숫자가 계산한 값 그대로, 가장 많이 쓴 학교만 펼침), 기록이 적은 선생님(빠진 것을 한 줄로), 카드 값이 없는 예전 글(글 그대로).
- 자료함에 넣기(오래 걸린다고 적어 둔 일): 누른 직후, 실행 중, 실행 중에 다른 부탁, 새로 고친 뒤, 끝남, 실패.
- 금방 끝나는 일(초대 보내기): 말풍선·꼬리표·막대 없이 카드의 상태 줄만.
- 작업 카드로 넘어가는 일(변형문제 만들기): 넘어갈 때 '다 됐어요'를 짓지 않고, 작업 카드와 꼬리표가 같은 진행 표시를 쓴다.
- 390px 과 360px 에서 옆으로 넘치지 않는다.
화면은 docs/demo/usage-card/ 에 남는다.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

from playwright.sync_api import Page, sync_playwright
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_flow_check as g  # noqa: E402
from app import materials_fake as fake  # noqa: E402
from evals import material_samples as samples  # noqa: E402
from evals import tukddak_stub as stub_mod  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "usage-card"
FEW = "55555555-aaaa-4bbb-8ccc-000000000005"
ok = g.ok
# 뚝딱 자료함에 없는 지문 둘(이미 있는 지문이면 넣기 확인 카드를 띄우지 않는다)
NEW_A = ("Gardeners who keep a notebook through the seasons learn that the weather they remember is rarely the weather that happened. A late frost feels common "
         "because it once ruined a crop, while ten mild springs leave no trace at all. Writing things down each week replaces the vivid exception with the ordinary pattern, "
         "and the ordinary pattern is what tells them when to plant.")
NEW_B = ("Bridges in old harbor towns were often built by people who never expected to cross them. Stonemasons laid foundations knowing the work would take two generations, "
         "and they carved small marks into the lowest blocks where no traveler would ever look. Those hidden marks suggest that pride in careful work does not depend on an audience; "
         "it depends on the belief that someone, someday, will rely on what was made.")
SPEECH = "네, 자료함에 넣을게요. 1분쯤 걸려요. 그동안 다른 것을 부탁하셔도 돼요. 다 되면 여기서 알려 드릴게요."

OVERFLOW = """() => {
  const out = []
  if (document.documentElement.scrollWidth > document.documentElement.clientWidth + 1) out.push('page ' + document.documentElement.scrollWidth)
  for (const el of document.querySelectorAll('.card, .bubble, .doing, .doing-tag, .u-tiles > div, .u-stats > div, .u-bars > div, .u-school-head, .rows > div, .head'))
    if (el.scrollWidth > el.clientWidth + 1) out.push(el.className + ' ' + el.scrollWidth + '>' + el.clientWidth)
  const w = document.documentElement.clientWidth
  for (const el of document.querySelectorAll('.card, .bubble, .doing-tag')) { const r = el.getBoundingClientRect(); if (r.right > w + 1 || r.left < -1) out.push('off ' + el.className) }
  return out
}"""

# 화면에 한 번이라도 나타난 것을 적어 둔다(금방 끝나는 일은 지나간 뒤에 보면 남아 있지 않다)
WATCH = """() => {
  window.__seen = { tag: 0, doing: 0, spin: 0, moods: [] }
  const look = () => {
    const s = window.__seen
    if (document.querySelector('.doing-tag')) s.tag++
    if (document.querySelector('.card.approval .doing')) s.doing++
    if (document.querySelector('.card.approval .state .spin')) s.spin++
    const m = document.querySelector('.who .mascot')?.dataset.state
    if (m && s.moods.at(-1) !== m) s.moods.push(m)
  }
  new MutationObserver(look).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true })
  look()
}"""


def mood(page: Page) -> str | None:
    return page.locator(".who .mascot").get_attribute("data-state")


def tag(page: Page) -> str | None:
    t = page.locator(".doing-tag")
    return t.inner_text() if t.count() else None


def shot(page: Page, name: str) -> None:
    page.screenshot(path=str(SHOTS / name))


def narrow(page: Page, name: str, what: str) -> None:
    """360px 로 좁혀 넘치는 것이 없는지 보고 찍은 뒤 390px 로 돌린다."""
    page.set_viewport_size({"width": 360, "height": 780})
    page.wait_for_timeout(400)
    over = page.evaluate(OVERFLOW)
    ok(f"360px 에서 옆으로 넘치지 않는다 ({what})", not over, str(over))
    shot(page, name)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)


def messages(page: Page) -> list[dict]:
    out: list[dict] = []
    for th in page.request.get(f"{g.BASE}/api/threads").json():
        out += page.request.get(f"{g.BASE}/api/threads/{th['id']}/messages").json()
    return out


def few_records(world) -> None:
    """기록이 적은 선생님: 학교 하나, 변형문제 2장과 워크북 2장. 문항과 작업 기록이 모자라 유형·난이도·요일·한 번에 만드는 양은 말하지 못한다."""
    stub_mod.EMAILS["few@example.com"] = FEW
    world.ledger.append({"id": str(uuid.uuid4()), "user_id": FEW, "amount": 500, "type": "grant", "reference_id": None, "description": "시험용", "created_at": "2026-11-01T00:00:00Z"})
    pid = "cccccccc-0000-4000-8000-000000000005"
    world.projects.append({"id": pid, "user_id": FEW, "title": "새봄고등학교 1학년 대비", "school": "새봄고등학교", "grade": "1", "semester": "기타", "is_shared": False,
                           "deleted_at": None, "updated_at": "2026-11-20T00:00:00Z"})
    for i, kind in enumerate(["variation", "variation", "workbook", "workbook"]):
        world.worksheet_sheets.append({"id": str(uuid.uuid4()), "project_id": pid, "title": "워크북" if kind == "workbook" else "변형 문제", "type": None if kind == "variation" else kind,
                                       "section_types": ["vocab_test"] if kind == "workbook" else None, "deleted_at": None, "created_at": f"2026-11-1{i}T01:00:00Z", "material_settings": None})


def usage_cards(b, world, phone: dict) -> None:
    few_records(world)
    app = g.start_app(USAGE_ANALYSIS="1")
    try:
        # ---------------------------------------------------------------- 학교가 여럿인 선생님
        page = b.new_context(**phone).new_page()
        world.slow = 3.0      # 기록을 읽는 데 시간이 걸리게 해서 정리하는 동안을 본다(아래에서 푼다)
        g.login(page, "veteran@example.com", typed=False)
        page.locator(".welcome-note.pending").wait_for(timeout=15000)
        page.locator(".doing-tag").wait_for(timeout=15000)
        ok("기록을 정리하는 동안에도 캐릭터가 일하는 자세이고 꼬리표가 붙는다(안내 카드는 같은 돌아가는 표시를 쓴다)", tag(page) == "기록 정리 중" and mood(page) == "work"
           and page.locator(".welcome-note.pending .spin").count() == 1, f"{mood(page)} {tag(page)}")
        shot(page, "0-usage-analyzing.png")
        world.slow = 0.0
        card = page.locator(".usage-card")
        card.wait_for(timeout=60000)
        page.locator(".welcome > small").wait_for(timeout=30000)
        page.wait_for_timeout(600)
        t = card.inner_text()
        meta = next(m["meta"] for m in messages(page) if (m.get("meta") or {}).get("kind") == "usage_summary")
        c = meta["card"]
        ok("정리가 끝나면 글 대신 카드가 선다(뚝딱의 첫 한마디는 말풍선으로 남는다)", "정리해 뒀어요" in page.locator(".msg.assistant", has=card).locator(".bubble").inner_text()
           and "변형문제와 워크북 11개를 보고 정리했어요" in t, t[:200])
        ok("카드의 숫자가 서버가 계산해 실어 준 값 그대로다", c["made"] == 11 and c["kinds"] == [["변형문제", 9], ["워크북", 2]] and c["schools"] == [["한빛고등학교 2학년", 8], ["한빛고등학교 1학년", 3]]
           and all(f"{n}개" in t for _, n in c["schools"]) and f"{c['size']['variant']}문항" in t.replace("\n", "") and f"작업 {c['rhythm']['total']}건 중 {c['rhythm']['on']}건" in t, str(c)[:400])
        heads = page.locator(".u-school-head")
        ok("정리가 끝나면 꼬리표를 거둔다", tag(page) is None, str(tag(page)))
        ok("가장 많이 쓴 학교만 펼쳐 두고, 닫힌 학교도 숫자를 한 줄로 보인다", heads.nth(0).get_attribute("aria-expanded") == "true" and heads.nth(1).get_attribute("aria-expanded") == "false"
           and "%" in heads.nth(1).inner_text() and page.locator(".u-school-body").count() == 1, heads.nth(1).inner_text())
        ok("최근 30일 크레딧은 카드에 없고, 맺음 안내는 그대로 있다", "크레딧" not in t and "'나 > 기억'에서 고치거나 지우시면 돼요" in t)
        over = page.evaluate(OVERFLOW)
        ok("390px 에서 옆으로 넘치지 않는다 (기록 정리 카드)", not over, str(over))
        card.scroll_into_view_if_needed()
        page.evaluate("() => { const box = document.querySelector('.chat .msgs'); const c = document.querySelector('.usage-card'); box.scrollTop += c.getBoundingClientRect().top - 150 }")
        page.wait_for_timeout(300)
        shot(page, "1-usage-card-390.png")
        page.set_viewport_size({"width": 390, "height": 2200})      # 카드 전체를 한 장에 담는다
        page.wait_for_timeout(300)
        card.screenshot(path=str(SHOTS / "1b-usage-card-whole.png"))
        page.set_viewport_size({"width": 390, "height": 844})
        heads.nth(1).click()
        ok("닫힌 학교를 누르면 그 학교가 펼쳐지고 먼저 것은 닫힌다", heads.nth(1).get_attribute("aria-expanded") == "true" and heads.nth(0).get_attribute("aria-expanded") == "false")
        card.screenshot(path=str(SHOTS / "1c-usage-card-other-school.png"))
        heads.nth(0).click()
        narrow(page, "1d-usage-card-360.png", "기록 정리 카드")

        # ---------------------------------------------------------------- 기록이 적은 선생님
        page2 = b.new_context(**phone).new_page()
        g.login(page2, "few@example.com", typed=False)
        card2 = page2.locator(".usage-card")
        card2.wait_for(timeout=60000)
        page2.locator(".welcome > small").wait_for(timeout=30000)
        t2 = card2.inner_text()
        ok("기록이 적으면 말할 수 없는 칸은 만들지 않고, 빠진 것을 한 줄로 알린다", "유형과 난이도, 한 번에 만드시는 양, 주로 만드시는 요일은 자료가 조금 더 쌓이면 정리해 둘게요." in t2
           and "언제, 얼마나" not in t2 and "출력 설정" not in t2 and "새봄고등학교 1학년" in t2, t2)
        over = page2.evaluate(OVERFLOW)
        ok("390px 에서 옆으로 넘치지 않는다 (기록이 적은 카드)", not over, str(over))
        card2.screenshot(path=str(SHOTS / "2-usage-card-few-records.png"))
        narrow(page2, "2b-usage-card-few-records-360.png", "기록이 적은 카드")

        # ---------------------------------------------------------------- 카드 값이 없는 예전 글
        with create_engine(f"postgresql+psycopg://{g.PG}/agent_eval_{g.APP}", isolation_level="AUTOCOMMIT").connect() as conn:
            conn.execute(text("update messages set meta = meta - 'card' where meta->>'kind' = 'usage_summary'"))
        page.reload(wait_until="networkidle")
        page.locator(".welcome-talk").wait_for()
        old = page.locator(".msg-wrap", has_text="기록을 정리해 뒀어요")
        old.wait_for(timeout=15000)
        ot = old.inner_text()
        ok("카드 값 없이 글로만 저장된 예전 정리는 글 그대로 보인다", page.locator(".usage-card").count() == 0 and "한빛고등학교 2학년(8개)" in ot and "'나 > 기억'에서 고치거나 지우시면 돼요" in ot, ot[:300])
        old.scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        shot(page, "3-usage-old-text.png")
    finally:
        os.killpg(app.pid, 15)


def attach(page: Page, name: str, body: str) -> None:
    page.locator("input[data-attach='files']").set_input_files([{"name": name, "mimeType": "application/octet-stream", "buffer": samples.hwpx(["Unit 3", body])}])
    page.locator(".attach-chip[data-state='ready']").wait_for(timeout=60000)


def send(page: Page, words: str, wait: bool = True) -> None:
    page.locator("textarea").fill(words)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=8000)
    if wait:
        page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
        page.wait_for_timeout(700)


def progress(b, world, phone: dict) -> None:
    app = g.start_app()
    try:
        page = b.new_context(**phone).new_page()
        g.login(page, "teacher@example.com")
        page.evaluate(WATCH)

        # ---------------------------------------------------------------- 자료함에 넣기: 오래 걸린다고 적어 둔 일
        world.agent_sec = 14.0
        attach(page, "3과 본문.hwpx", fake.OWN_PASSAGE)
        send(page, "이거 뚝딱 자료함에 넣어 줘")
        appr = page.locator(".card.approval").last
        ok("누르기 전에는 캐릭터가 물어보는 자세이고 꼬리표가 없다", mood(page) == "ask" and tag(page) is None and "뚝딱 자료함에 넣을까요?" in appr.inner_text(), f"{mood(page)} {tag(page)}")
        shot(page, "4a-register-before.png")
        appr.get_by_role("button", name="넣기").click()
        appr.locator(".doing").wait_for(timeout=3000)
        doing = appr.locator(".doing").inner_text()
        ok("누른 직후 승인 카드 안에 진행 줄이 선다(무엇을 하는지, 파란 글, 흐르는 막대. %는 없다)", "자료함에 넣는 중…" in doing and "지문을 분석하고 있어요 · 1분쯤 걸려요" in doing
           and appr.locator(".bar.flow").count() == 1 and "%" not in doing and appr.locator(".card-actions").count() == 0, doing)
        shot(page, "4b-register-pressed.png")
        page.locator(".msg.assistant .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요").wait_for(timeout=8000)
        page.locator(".doing-tag").wait_for(timeout=8000)
        page.wait_for_timeout(500)
        said = page.locator(".msg.assistant .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요")
        ok("승인 직후 뚝딱이 말풍선 하나로 알린다(무엇을, 얼마나, 그동안 다른 부탁을 해도 된다는 것)", said.count() == 1 and said.inner_text().strip() == SPEECH, said.all_inner_texts().__str__())
        ok("실행 중에는 캐릭터가 일하는 자세이고 이름표 아래에 꼬리표가 붙는다", mood(page) == "work" and tag(page) == "자료함에 넣는 중", f"{mood(page)} {tag(page)}")
        ok("실행 중에도 입력 칸이 열려 있다", page.locator("textarea").is_enabled() and page.locator(".composer[data-busy='0']").count() == 1)
        over = page.evaluate(OVERFLOW)
        ok("390px 에서 옆으로 넘치지 않는다 (실행 중)", not over, str(over))
        shot(page, "4c-register-running.png")
        narrow(page, "4c-register-running-360.png", "실행 중")

        # 실행 중에 다른 부탁
        # 가짜 모델은 곧바로 답한다. 답을 쓰는 동안을 보려고 이 화면의 채팅 요청만 조금 늦춘다(아래에서 새로 고치면 풀린다)
        page.evaluate("""() => { const f = window.fetch.bind(window)
          window.fetch = (u, o) => String(u).includes('/api/chat') ? new Promise((r) => setTimeout(r, 2500)).then(() => f(u, o)) : f(u, o) }""")
        send(page, "기다리는 동안 다른 이야기 하나 할게", wait=False)
        page.locator(".bubble.typing").wait_for(timeout=3000)
        page.wait_for_timeout(500)
        busy = {"dots": page.locator(".bubble.typing").count(), "tag": tag(page), "doing": appr.locator(".doing").count(), "mood": mood(page)}
        shot(page, "4d-register-other-request.png")
        page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
        page.wait_for_timeout(800)
        ok("실행 중에 다른 부탁을 하면 답을 쓰는 동안(점 세 개)에도 꼬리표와 진행 줄이 그대로다", busy["dots"] >= 1 and busy["tag"] == "자료함에 넣는 중" and busy["doing"] == 1, str(busy))
        ok("그 부탁의 답을 받은 뒤에도 넣기는 계속 돈다", page.locator(".card.approval .doing").count() == 1 and tag(page) == "자료함에 넣는 중" and mood(page) == "work", f"{mood(page)} {tag(page)}")
        shot(page, "4e-register-answered.png")

        # 새로 고친 뒤
        page.reload(wait_until="networkidle")
        page.locator(".card.approval .doing").wait_for(timeout=15000)
        page.locator(".doing-tag").wait_for(timeout=15000)
        ok("새로 고쳐도 진행 줄, 꼬리표, 뚝딱의 말이 그대로 있다", tag(page) == "자료함에 넣는 중" and mood(page) == "work"
           and page.locator(".msg.assistant .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요").count() == 1, f"{mood(page)} {tag(page)}")
        page.wait_for_timeout(500)
        shot(page, "4f-register-after-reload.png")
        page.evaluate(WATCH)

        # 끝남
        page.wait_for_function("() => document.body.innerText.includes('묶음으로 지문 1개를 넣었어요')", timeout=60000)
        page.wait_for_function("() => !document.querySelector('.doing-tag')", timeout=8000)
        seen = page.evaluate("() => window.__seen.moods")
        state = page.locator(".card.approval.done .state").last.inner_text()
        ok("끝나면 '다 됐어요' 표정을 짓고, 꼬리표와 진행 줄을 거두고, 카드와 대화에 결과가 남는다", "done" in seen and page.locator(".card.approval .doing").count() == 0
           and state == "승인했어요" and page.locator(".line.green", has_text="넣었어요").count() >= 1, f"{seen} {state}")
        shot(page, "4g-register-done.png")

        # ---------------------------------------------------------------- 실패
        world.agent_sec, world.agent_down = 0.0, True
        g.new_story(page)
        page.evaluate(WATCH)
        attach(page, "4과 본문.hwpx", NEW_A)
        send(page, "이거 뚝딱 자료함에 넣어 줘")
        bad = page.locator(".card.approval").last
        if bad.get_by_role("button", name="넣기").count():
            bad.get_by_role("button", name="넣기").click()
            page.wait_for_function("() => [...document.querySelectorAll('.card.approval')].at(-1).classList.contains('failed')", timeout=60000)
            page.wait_for_timeout(600)
            seen = page.evaluate("() => window.__seen.moods")
            ok("실패하면 '잘 안 됐어요' 표정을 짓고 꼬리표를 거둔다", "fail" in seen and tag(page) is None and bad.locator(".doing").count() == 0, f"{seen} {bad.inner_text()}")
            shot(page, "5-register-failed.png")
        else:
            ok("실패를 일으킬 수 있다(넣기 확인 카드가 떴다)", False, page.locator(".msg.assistant").last.inner_text())
        world.agent_down = False
        page.wait_for_timeout(3000)      # '잘 안 됐어요' 표정이 가신 뒤에 다음 장면을 본다

        # ---------------------------------------------------------------- 금방 끝나는 일
        g.new_story(page)
        page.evaluate(WATCH)
        send(page, "민지(minji@example.com)를 이번 주 토요일 저녁 7시 저녁 약속에 초대해 줘")
        quick = page.locator(".card.approval").last
        quick.get_by_role("button", name="승인").click()
        page.wait_for_timeout(120)
        shot(page, "6a-quick-pressed.png")
        page.wait_for_function("() => [...document.querySelectorAll('.card.approval')].at(-1).classList.contains('done')", timeout=20000)
        page.wait_for_timeout(3500)
        s = page.evaluate("() => window.__seen")
        kinds = [(m.get("meta") or {}).get("kind") for m in messages(page)]
        ok("금방 끝나는 일은 카드의 상태 줄에만 돌아가는 표시가 나온다(진행 줄·꼬리표 없음)", s["spin"] >= 1 and s["doing"] == 0 and s["tag"] == 0, str(s))
        ok("금방 끝나는 일에는 뚝딱이 시작한다는 말을 남기지 않는다", kinds.count("approval_started") == 2 and "approval_done" in kinds[-2:] and "초대를 보냈어요" in page.locator(".msgs").inner_text(), f"{kinds.count('approval_started')} {kinds[-3:]}")
        shot(page, "6b-quick-done.png")

        # 오래 걸린다고 적어 두지 않은 일이 몇 초를 넘겼을 때. 가짜 캘린더는 곧바로 끝나서, 그 승인을 6초 전부터 실행 중인 것으로 잠깐 돌려놓고 화면을 본다
        aid = [a for a in page.request.get(f"{g.BASE}/api/approvals").json() if a["tool"] == "calendar_invite"][0]["id"]
        with create_engine(f"postgresql+psycopg://{g.PG}/agent_eval_{g.APP}", isolation_level="AUTOCOMMIT").connect() as conn:
            conn.execute(text("update approvals set status='executing', decided_at=now() - interval '6 seconds' where id=:i"), {"i": aid})
            try:
                quick.locator(".doing").wait_for(timeout=8000)
                page.locator(".doing-tag").wait_for(timeout=8000)
                late = quick.locator(".doing").inner_text()
                ok("적어 두지 않은 일도 몇 초를 넘기면 진행 줄과 꼬리표가 붙는다(뚝딱의 말은 없다)", "초대를 보내는 중…" in late and "생각보다 조금 더 걸리고 있어요" in late and tag(page) == "초대를 보내는 중"
                   and [(m.get("meta") or {}).get("kind") for m in messages(page)].count("approval_started") == 2, f"{late} / {tag(page)}")
                shot(page, "6c-quick-took-longer.png")
                # 둘째 줄이 가장 긴 일(웹의 마지막 단추 누르기). 걸리는 시간이 줄 끝에 있어서, 좁은 화면에서 잘리지 않고 줄이 바뀌는지 본다
                conn.execute(text("update approvals set tool='web_submit' where id=:i"), {"i": aid})
                page.wait_for_function("() => (document.querySelector('.card.approval .doing small.blue')?.innerText || '').includes('누르고 있어요')", timeout=8000)
                page.set_viewport_size({"width": 360, "height": 780})
                page.wait_for_timeout(400)
                whole = page.evaluate("() => { const e = [...document.querySelectorAll('.card.approval .doing small.blue')].pop(); return e.scrollWidth <= e.clientWidth + 1 ? e.innerText : null }")
                ok("진행 줄의 둘째 줄이 길어도 360px 에서 걸리는 시간이 잘리지 않는다", whole == "화면이 그대로인지 보고 누르고 있어요 · 조금 걸릴 수 있어요" and not page.evaluate(OVERFLOW), str(whole))
                page.set_viewport_size({"width": 390, "height": 844})
            finally:
                conn.execute(text("update approvals set status='done', tool='calendar_invite' where id=:i"), {"i": aid})
        page.wait_for_function("() => !document.querySelector('.doing-tag')", timeout=8000)
        page.wait_for_timeout(3000)

        # ---------------------------------------------------------------- 작업 카드로 넘어가는 일
        world.item_sec = 0.5
        g.new_story(page)
        page.evaluate(WATCH)
        send(page, "이번 시험 범위로 변형문제 20문제 만들어 줘")
        gen = page.locator(".card.approval").last
        gen.get_by_role("button", name="만들기").click()
        task = page.locator(".task-card.running")
        task.wait_for(timeout=20000)
        page.wait_for_function("() => /자료 만드는 중 · \\d+%/.test(document.querySelector('.doing-tag')?.innerText || '')", timeout=15000)
        s = page.evaluate("() => window.__seen")
        ok("작업 카드로 넘어가는 일은 넘어갈 때 '다 됐어요'를 짓지 않는다", "done" not in s["moods"] and mood(page) == "work", str(s))
        ok("작업 카드도 같은 진행 줄을 쓰고(막대는 %만큼 찬다), 꼬리표에 무엇을 얼마나 했는지 보인다", task.locator(".doing .bar").count() == 1 and task.locator(".bar.flow").count() == 0
           and "%" in task.locator(".doing small.blue").inner_text(), f"{task.inner_text()} / {tag(page)}")
        over = page.evaluate(OVERFLOW)
        ok("390px 에서 옆으로 넘치지 않는다 (작업 카드)", not over, str(over))
        shot(page, "7a-task-running.png")
        narrow(page, "7a-task-running-360.png", "작업 카드")

        # 여러 일이 함께 돌 때의 꼬리표
        world.agent_sec = 8.0
        attach(page, "5과 본문.hwpx", NEW_B)
        send(page, "이거 뚝딱 자료함에 넣어 줘")
        both = page.locator(".card.approval").last
        if both.get_by_role("button", name="넣기").count():
            both.get_by_role("button", name="넣기").click()
            page.wait_for_function("() => (document.querySelector('.doing-tag')?.innerText || '').includes('외 1건')", timeout=10000)
            page.wait_for_timeout(600)      # 캐릭터가 자세를 바꾸는 동안을 기다린다
            ok("두 가지가 함께 돌면 꼬리표에 먼저 시작한 일을 적고 나머지는 수로 세며, 캐릭터는 일하는 자세다",
               (tag(page) or "").startswith("자료 만드는 중 · ") and (tag(page) or "").endswith("% 외 1건") and mood(page) == "work", f"{tag(page)} / {mood(page)}")
            shot(page, "7b-two-jobs.png")
        g.wait_done(page, 1)
        page.wait_for_function("() => !document.querySelector('.doing-tag')", timeout=40000)
        s = page.evaluate("() => window.__seen")
        ok("만들기가 끝나면 '다 됐어요'를 짓고 꼬리표를 거둔다", "done" in s["moods"] and tag(page) is None, str(s))
        shot(page, "7c-task-done.png")
    finally:
        os.killpg(app.pid, 15)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = stub_mod.serve(g.STUB)
    world.item_sec = 0.2
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            phone = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "locale": "ko-KR"}
            if only in ("", "usage"):
                usage_cards(b, world, phone)
            if only in ("", "progress"):
                progress(b, world, phone)
            b.close()
    finally:
        stub.shutdown()
    failed = [n for n, p, _ in g.results if not p]
    print(f"\n{len(g.results) - len(failed)}/{len(g.results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
