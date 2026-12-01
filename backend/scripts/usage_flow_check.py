"""뚝딱 담당(사용 기록 정리)을 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버, 대화 모델은 가짜다.

    .venv/bin/python scripts/usage_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
확인하는 것: 기록이 있는 선생님이 로그인하면 정리가 뒤에서 돌고 한 번 알린다 → 기억 화면에 '뚝딱 사용 습관'으로 모인다 → 지운 줄은 다시 정리해도 돌아오지 않는다
→ 범위만 말한 만들기 부탁의 확인 카드에 그 학교에서 쓰던 조합이 잡힌다. 처음 온 선생님과 아직 만든 자료가 없는 선생님에게는 처음 해 볼 만한 것을 권한다.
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
from evals.tukddak_stub import serve  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "usage"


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
            g.login(page, "veteran@example.com")
            note = page.locator(".welcome-note")
            note.wait_for(timeout=30000)
            ok("로그인하면 뒤에서 정리하고, 끝나면 첫 화면에서 한 번 알린다", "뚝딱 기록을 정리해 뒀어요" in note.inner_text(), note.inner_text())
            note.click()
            page.locator(".msg.assistant").first.wait_for(timeout=10000)
            text = page.locator(".msgs").inner_text()
            ok("누르면 정리한 내용이 대화로 열린다", "뚝딱에서 자료 만드신 기록을 정리해 뒀어요" in text and "한빛고등학교 2학년(8개)" in text
               and "일요일 저녁(18~22시)" in text and "한 번에 보통 20문항" in text and "'나 > 기억'에서 고치거나 지우시면 돼요" in text, text[:300])
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / "1-summary.png"))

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
            page.get_by_role("button", name="새 대화").click()
            ok("한 번 열어 본 정리는 첫 화면에 다시 뜨지 않는다", page.locator(".welcome h2").count() == 1 and page.locator(".welcome-note").count() == 0)
            g.say(page, "저장해 둔 범위로 변형문제 만들어 줘")            # 유형도, 문항 수도, 난이도도 말하지 않았다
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

            # ---------------------------------------------------------------- 뚝딱 계정만 있고 학교가 없는 선생님
            page = b.new_context(**phone).new_page()
            g.login(page, "new@example.com")
            page.locator(".welcome-note").wait_for(timeout=30000)
            page.locator(".welcome-note").click()
            page.locator(".msg.assistant").first.wait_for(timeout=10000)
            text = page.locator(".msgs").inner_text()
            ok("학교가 없는 선생님에게는 정리 대신 무엇부터 하면 되는지 알린다", "아직 담당 학교와 학년이 없어요" in text and "학교와 학년을 한 번 등록" in text, text[:200])
            ok("그런 선생님에게 지어낸 습관을 기억하지 않는다", page.request.get(f"{g.BASE}/api/memories").json() == [] and page.request.get(f"{g.BASE}/api/cards").json() == [])
            page.screenshot(path=str(SHOTS / "4-no-school.png"))

            # ---------------------------------------------------------------- 폴더와 등록 지문은 있는데 아직 만든 자료가 없는 선생님
            page = b.new_context(**phone).new_page()
            g.login(page, "teacher@example.com")
            page.locator(".welcome-note").wait_for(timeout=30000)
            g.tab(page, "둘러보기")
            first = page.locator(".suggest li", has_text="첫 변형문제를 만들어 볼까요?").first
            first.wait_for(timeout=30000)
            first.locator(".suggest-main").click()
            offer = first.locator(".card.approval")
            offer.wait_for()
            text = first.inner_text()
            ok("만든 자료가 없는 선생님에게는 가진 재료로 첫 자료를 준비해 둔다", "아직 만든 자료가 없어요" in text and "등록해 두신 '영어Ⅰ 3과 본문' 지문" in text
               and "변형문제 5문항" in text and "75크레딧으로 만들까요?" in text and world.starts() == [], text)
            page.screenshot(path=str(SHOTS / "5-first-material.png"))
            offer.get_by_role("button", name="만들기").click()
            page.locator(".chat").wait_for(timeout=15000)
            t = g.wait_done(page, 1)
            ok("'만들기' 한 번으로 첫 자료가 만들어진다", len(world.starts()) == 1 and t["outcome"]["made"] == 5 and "변형문제 5문항 다 만들었어요." in page.locator(".msgs").inner_text())
            page.wait_for_timeout(4000)
            titles = [x["title"] for x in page.request.get(f"{g.BASE}/api/threads").json()]
            ok("첫 자료를 만든 직후에 같은 안내를 또 보내지 않는다", titles.count("뚝딱에서 처음 해 볼 만한 것") == 1, str(titles))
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
