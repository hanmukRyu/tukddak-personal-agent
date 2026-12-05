"""뚝딱 담당(사용 기록 정리)을 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버, 대화 모델은 가짜다.

    .venv/bin/python scripts/usage_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
확인하는 것: 기록이 있는 선생님이 로그인하면 정리가 뒤에서 돌고(그동안 첫 화면에 '정리하고 있어요') 한 번 알린다 → 기억 화면에 '뚝딱 사용 습관'으로 모인다
→ 지운 줄은 다시 정리해도 돌아오지 않는다 → 범위만 말한 만들기 부탁의 확인 카드에 그 학교에서 쓰던 조합이 잡힌다.
정리한 글은 인사 아래, 진행 카드가 있던 자리에 선다(인사가 먼저 있었다). 다른 탭에 갔다 오거나 새로 고쳐도, 말을 보낸 뒤에도 그 순서다.
처음 온 선생님은 인사로 맞고, 학교를 묻지 않고 바로 만들며, 만드는 동안 학교와 학년을 여쭤봐 폴더를 대신 등록한다. 폴더만 있는 선생님에게는 인사에 첫 자료의 확인 카드를 붙인다.
화면은 docs/demo/usage/ 에 남는다.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_flow_check as g  # noqa: E402
from evals.tukddak_stub import NEWBIE, serve  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "usage"
SUMMARY = "뚝딱에서 자료를 만드신 기록을 정리해 뒀어요"


def places(page) -> dict:
    """첫 화면의 것들이 채팅 안에서 선 높이(위에서부터). 없는 것은 None 이다. card 는 떠 있는 진행 카드의 수, card_at 은 그 카드의 높이."""
    return page.evaluate("""(summary) => {
      const box = document.querySelector('.chat .msgs')
      const y = (el) => el ? Math.round(el.getBoundingClientRect().top + box.scrollTop) : null
      const wraps = [...document.querySelectorAll('.msg-wrap')]
      return { hello: y(document.querySelector('.welcome-talk .bubble')), guide: y(document.querySelector('.welcome-talk .bubble.soft')),
               summary: y(wraps.find((e) => e.innerText.includes(summary))), first_hello: y(wraps.find((e) => e.innerText.includes('선생님, 반가워요!'))),
               said: y(document.querySelector('.msg.user')), buttons: y(document.querySelector('.welcome .starters')),
               made: y(wraps.find((e) => e.innerText.includes('다 만들었어요'))), card_at: y(document.querySelector('.welcome-note.pending')),
               foot: y(document.querySelector('.welcome > small')), card: document.querySelectorAll('.welcome-note.pending').length,
               writing: document.querySelectorAll('.welcome-talk .dots, .welcome-talk .caret').length }
    }""", SUMMARY)


def in_order(p: dict, *names: str) -> bool:
    """그 이름들이 모두 화면에 있고, 적은 순서대로 위에서 아래로 서 있다."""
    ys = [p[n] for n in names]
    return all(y is not None for y in ys) and ys == sorted(ys) and len(set(ys)) == len(ys)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(g.STUB)
    world.item_sec = 0.2
    app = g.start_app(USAGE_ANALYSIS="1")
    ok = g.ok
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            phone = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "locale": "ko-KR"}

            # ---------------------------------------------------------------- 기록이 있는 선생님
            page = b.new_context(**phone).new_page()
            world.slow = 3.0                                             # 기록을 읽는 데 오래 걸리게 한다(화면이 첫인사를 기다리는 시간보다 길게. 아래에서 풀어 준다)
            g.login(page, "veteran@example.com", typed=False)         # 정리하는 동안의 안내를 보려고 인사를 다 쓰기를 기다리지 않는다
            pending = page.locator(".welcome-note.pending")
            pending.wait_for(timeout=15000)
            ok("처음 정리하는 동안 첫 화면에 '정리하고 있어요'가 보이고, 그동안에도 쓸 수 있다", "뚝딱 기록을 정리하고 있어요" in pending.inner_text()
               and "그동안 평소처럼 쓰셔도 돼요" in pending.inner_text() and page.locator("textarea").is_enabled(), pending.inner_text())
            page.screenshot(path=str(SHOTS / "0-analyzing.png"))        # 첫인사를 기다리는 동안: 점 세 개와 진행 카드
            page.locator(".welcome > small").wait_for(timeout=30000)     # 기다릴 만큼 기다린 뒤 인사를 다 썼다. 정리는 아직 끝나지 않았다
            before = places(page)
            ok("정리가 오래 걸리면 화면이 먼저 인사를 쓰고, 그동안 인사, 안내 말풍선, 진행 카드 순으로 선다", before["card"] == 1 and before["summary"] is None
               and in_order(before, "hello", "guide", "card_at", "buttons", "foot"), str(before))
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "0b-greeted-while-analyzing.png"))
            world.slow = 0.0
            note = page.locator(".msg-wrap", has_text=SUMMARY)
            note.wait_for(timeout=40000)
            ok("로그인하면 뒤에서 정리하고, 끝나면 정리한 글이 같은 채팅 안으로 온다(따로 열 대화가 없다)", note.count() == 1
               and page.locator("button.welcome-note").count() == 0, note.inner_text()[:80])
            text = page.locator(".msgs").inner_text()
            flat = " ".join(text.split())      # 정리한 내용은 카드로 선다(숫자는 서버가 계산해 실어 준 값. progress_flow_check.py 가 카드를 따로 본다)
            ok("정리한 내용이 채팅에 카드로 보인다", SUMMARY in text and page.locator(".usage-card").count() == 1 and "한빛고등학교 2학년 8개" in flat
               and "일요일 저녁18~22시" in flat and "20문항 변형문제 한 번에" in flat and "'나 > 기억'에서 고치거나 지우시면 돼요" in text, flat[:400])
            # 인사가 먼저 있었고 정리한 글이 나중에 왔다. 화면에서도 그 순서다: 정리한 글은 진행 카드가 있던 자리(안내 말풍선 아래)에 선다
            after = places(page)
            ok("정리가 끝나면 정리한 글이 인사와 안내 말풍선 아래, 진행 카드가 있던 자리에 온다(카드는 거둔다)",
               in_order(after, "hello", "guide", "summary", "buttons", "foot") and after["card"] == 0, f"{before} → {after}")
            ok("정리한 글이 와도 보던 자리가 그대로다(글의 첫머리가 화면 안에 있다)", note.locator(".bubble").first.is_visible()
               and page.locator(".welcome-talk .bubble").first.is_visible() and 0 < note.bounding_box()["y"] < 700, str(note.bounding_box()))
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "1-summary.png"))
            g.tab(page, "나")
            held = []                                                    # 제안을 다시 읽어 오는 것을 붙잡아 둔다(느린 연결)
            page.route("**/api/starters", lambda route: held.append(route))
            g.tab(page, "대화")
            page.locator(".welcome-talk").wait_for(timeout=5000)
            back = places(page)
            ok("다른 탭에 갔다 오면 제안을 다시 읽기 전에도 인사가 제자리에 있다(정리한 글이 맨 위에 혼자 섰다가 내려가지 않는다)",
               len(held) > 0 and in_order(back, "hello", "guide", "summary") and back["writing"] == 0, f"{len(held)} {back}")
            hold, held = held, []                                        # 이제 놓아준다. 그사이 새로 붙잡힌 것은 그대로 보낸다
            page.unroute("**/api/starters")
            for route in hold:
                try:
                    route.continue_()
                except Exception:  # noqa: BLE001  (붙잡기를 풀 때 이미 보내진 것)
                    pass
            page.locator(".welcome .starters").wait_for(timeout=15000)  # 제안이 돌아왔다
            back = places(page)
            ok("다른 탭에 갔다 와도 순서가 그대로고, 다 써 보인 인사를 다시 쓰지 않는다", in_order(back, "hello", "guide", "summary", "buttons", "foot")
               and back["writing"] == 0 and back["card"] == 0, str(back))
            page.reload(wait_until="networkidle")
            page.locator(".welcome > small").wait_for(timeout=15000)
            again = places(page)
            ok("화면을 새로 고쳐도 순서가 그대로다", in_order(again, "hello", "guide", "summary", "foot") and again["card"] == 0, str(again))
            page.screenshot(path=str(SHOTS / "1b-after-reload.png"))
            # 정리가 이미 끝난 뒤에 새로 들어온 선생님: 정리한 글이 먼저 와 있었으니, 지금처럼 그 아래에 인사가 선다
            later = b.new_context(**phone).new_page()
            g.login(later, "veteran@example.com")
            seen = places(later)
            ok("정리가 끝난 뒤에 다시 들어온 선생님에게는 지금처럼 정리한 글 아래에 인사가 선다", in_order(seen, "summary", "hello", "guide", "foot")
               and seen["card"] == 0, str(seen))
            later.context.close()

            g.tab(page, "나")
            page.get_by_role("button", name="기억").click()
            group = page.locator("section", has=page.get_by_role("heading", name="뚝딱 사용 습관"))
            group.wait_for(timeout=10000)
            lines = group.locator(".mem-list li")
            ok("기억 화면에 '뚝딱 사용 습관'으로 따로 모이고, 어디서 나온 기억인지 적혀 있다", lines.count() == 11 and "뚝딱 사용 기록에서 정리한 것" in group.inner_text()
               and "고치신 것은 다시 덮어쓰지 않아요" in group.inner_text(), group.inner_text()[:200])
            page.screenshot(path=str(SHOTS / "2-memories.png"))
            rhythm = group.locator(".mem-list li", has_text="일요일 저녁")
            rhythm.get_by_role("button", name="지우기").click()
            page.wait_for_function("() => !document.body.innerText.includes('일요일 저녁(18~22시)에 만든다')", timeout=10000)
            reads = len(world.requests)
            group.get_by_role("button", name="지금 다시 정리").click()
            end = time.time() + 20
            while time.time() < end and not any("worksheet_sheet_items" in p for _, p, _ in world.requests[reads:]):
                time.sleep(0.3)
            page.wait_for_timeout(4000)
            ok("지운 줄은 다시 정리해도 돌아오지 않는다", any("worksheet_sheet_items" in p for _, p, _ in world.requests[reads:]) and lines.count() == 10
               and "일요일 저녁" not in group.inner_text(), f"{lines.count()}줄")

            page.get_by_role("button", name="뒤로").click()
            g.tab(page, "대화")
            g.new_story(page)
            ok("정리한 글은 한 번만 온다", page.locator(".welcome-talk").count() == 1 and page.locator(".msg-wrap", has_text=SUMMARY).count() == 1)
            g.say(page, "저장해 둔 범위로 변형문제 만들어 줘")            # 유형도, 문항 수도, 난이도도 말하지 않았다
            spoke = places(page)
            ok("선생님이 말을 보낸 뒤에도 정리한 글은 그 말보다 위에 그대로 있다", in_order(spoke, "summary", "said") and spoke["hello"] is None, str(spoke))
            pending = page.locator(".card.approval.pending")
            pending.wait_for(timeout=30000)
            card = pending.inner_text()
            ok("범위만 말해도 그 학교에서 쓰던 조합으로 확인 카드가 뜬다(20문항, 난이도 중, 지문 그대로, 자주 쓰던 유형)",
               all(w in card for w in ("변형문제 20문항", "한빛 2학년 기말 지문 · 지문 4개", "빈칸 › 낱말 5", "어법 › 밑줄 판별(틀린 것) 5", "그대로 (V1)", "한빛고등학교 2학년",
                                       "300크레딧으로 만들까요?")) and "중" in card, card)
            ok("확인 카드를 띄웠을 뿐 아직 뚝딱에 접수하지 않았다", world.starts() == [])
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "3-usual-plan.png"))
            ok("정리하는 동안 뚝딱에는 읽기만 했다", all(m == "GET" or p.endswith(("/credit-balance", "/data-query", "/auth/v1/token")) for m, p, _ in world.requests))

            # ---------------------------------------------------------------- 처음 온 선생님(학교도, 만든 자료도 없다)
            page = b.new_context(**phone).new_page()
            g.login(page, "new@example.com")
            hello = page.locator(".msg-wrap", has_text="선생님, 반가워요!")
            hello.wait_for(timeout=30000)
            ok("처음 온 선생님은 채팅 안의 첫인사로 맞는다", hello.count() == 1 and page.locator("button.welcome-note").count() == 0)
            ok("뚝딱 담당의 첫인사는 지금처럼 화면의 인사 위에 선다", in_order(places(page), "first_hello", "hello"), str(places(page)))
            text = hello.inner_text()
            ok("첫인사는 반가움과 도울 일부터 말하고, 학교나 등록을 꺼내지 않는다", "선생님, 반가워요! 오늘부터 선생님 수업 준비를 옆에서 도울 조교" in text
               and "가볍게 하나 만들어 보실래요?" in text and not any(w in text for w in ("없어요", "등록", "학교", "PC")), text[:300])
            whole = page.locator(".msgs").inner_text()
            talk = page.locator(".welcome-talk .bubble").all_inner_texts()
            ok("인사는 한 번만 한다: 뚝딱 담당의 첫인사가 있으면 화면이 제 소개를 다시 쓰지 않는다", whole.count("반가워요") == 1 and "안녕하세요, 선생님." not in whole
               and "맡겨 주세요" not in whole and len(talk) == 1 and talk[0].startswith("시험지나 교재 사진"), f"{talk} / {whole[:300]}")
            page.screenshot(path=str(SHOTS / "4-hello.png"))
            g.say(page, "9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘")
            pending = page.locator(".card.approval.pending")
            pending.wait_for(timeout=30000)
            card = pending.inner_text()
            ok("학교를 묻지 않고 바로 확인 카드를 띄운다(넣을 곳 줄이 없다)", "25크레딧으로 만들까요?" in card and "변형문제 5문항" in card and "넣을 곳" not in card
               and not [p for p in world.projects if p["user_id"] == NEWBIE] and world.starts() == [], card)
            page.screenshot(path=str(SHOTS / "5-card-without-school.png"))
            pending.get_by_role("button", name="만들기").click()
            ask = page.locator(".msg.assistant", has_text="어느 학교 몇 학년 수업에 쓰실 자료예요?")
            ask.wait_for(timeout=30000)
            mine = [p for p in world.projects if p["user_id"] == NEWBIE]
            ok("'만들기'를 누르면 바로 만들기 시작하고, 기다리는 동안 학교와 학년을 이유와 함께 여쭤본다", len(world.starts()) == 1 and len(mine) == 1
               and mine[0]["school"] is None and "학교·학년별 폴더에 모아 두거든요" in ask.inner_text() and "나중에 말씀해 주셔도 돼요" in ask.inner_text(), ask.inner_text())
            page.screenshot(path=str(SHOTS / "6-ask-while-waiting.png"))
            g.say(page, "한빛고 2학년")
            page.wait_for_timeout(800)
            mine = [p for p in world.projects if p["user_id"] == NEWBIE]
            ok("답하면 비서가 폴더를 등록하고(뚝딱 웹으로 보내지 않는다) 만들던 자료를 그 폴더에 넣는다", len(mine) == 1 and mine[0]["school"] == "한빛고등학교"
               and mine[0]["grade"] == "2" and "한빛고등학교 2학년 폴더를 만들어 뒀어요" in page.locator(".msgs").inner_text(), str(mine))
            t = g.wait_done(page, 1)
            ok("자료는 그대로 다 만들어지고, 결과에 넣은 폴더가 적힌다", t["outcome"]["made"] == 5 and t["outcome"]["folder"] == "한빛고등학교 2학년"
               and "변형문제 5문항 다 만들었어요." in page.locator(".msgs").inner_text(), str(t["outcome"])[:200])
            page.screenshot(path=str(SHOTS / "7-registered.png"))
            ok("처음 온 선생님에게 지어낸 습관을 기억하지 않는다", page.request.get(f"{g.BASE}/api/memories").json() == [])

            # ---------------------------------------------------------------- 폴더와 등록 지문은 있는데 아직 만든 자료가 없는 선생님
            page = b.new_context(**phone).new_page()
            before = len(world.starts())
            g.login(page, "teacher@example.com")
            offer = page.locator(".card.approval.pending")
            offer.wait_for(timeout=40000)
            text = page.locator(".msgs").inner_text()
            ok("만든 자료가 없는 선생님에게는 인사와 함께, 가진 재료로 준비한 첫 자료의 확인 카드를 채팅 안에 건넨다", "선생님, 반가워요!" in text
               and "뚝딱고등학교 2학년 폴더와 등록해 두신 '영어Ⅰ 3과 본문' 지문, 잘 봤어요." in text and "변형문제 5문항" in text
               and "75크레딧으로 만들까요?" in text and len(world.starts()) == before, text[:400])
            page.locator(".welcome > small").wait_for(timeout=15000)
            text = page.locator(".msgs").inner_text()
            ok("첫 자료의 확인 카드를 붙인 인사 뒤에도 화면이 제 소개를 다시 쓰지 않는다", text.count("반가워요") == 1 and "안녕하세요, 선생님." not in text, text[:300])
            page.screenshot(path=str(SHOTS / "8-first-material.png"))
            offer.get_by_role("button", name="만들기").click()
            t = g.wait_done(page, 1)
            made = places(page)
            ok("첫인사의 카드로 만든 결과는 그 인사 바로 아래에 이어진다(화면의 안내와 버튼은 그 아래에 있다)", in_order(made, "first_hello", "made", "guide", "buttons"), str(made))
            ok("'만들기' 한 번으로 같은 대화에서 첫 자료가 만들어지고, 폴더가 있으니 학교는 묻지 않는다", len(world.starts()) == before + 1 and t["outcome"]["made"] == 5
               and "변형문제 5문항 다 만들었어요." in page.locator(".msgs").inner_text() and "어느 학교 몇 학년" not in page.locator(".msgs").inner_text())
            page.wait_for_timeout(4000)
            titles = [x["title"] for x in page.request.get(f"{g.BASE}/api/threads").json()]
            ok("첫 자료를 만든 직후에 첫인사를 또 보내지 않는다", titles.count("뚝딱의 첫인사") == 1, str(titles))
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
