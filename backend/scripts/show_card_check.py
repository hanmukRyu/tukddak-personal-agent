"""보여 주는 카드(show_card)가 앱에서 그려지고 눌리는지 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버다.

    PA_CHECK_PORT=8851 PA_CHECK_STUB_PORT=8852 .venv/bin/python scripts/show_card_check.py                 # 가짜 모델. 화면은 frontend/dist 를 쓴다(먼저 npm run build)
    PA_ENV_FILE=/경로/.env PA_CHECK_PORT=8851 PA_CHECK_STUB_PORT=8852 .venv/bin/python scripts/show_card_check.py --real-model
        # 대화 모델만 진짜로 바꿔 피클의 네 마디를 그대로 주고받는다(모델을 20번쯤 부른다). 답은 그대로 출력하고 사람이 읽고 가린다
        # --new-story 를 붙이면 사흘 뒤의 첫마디가 새 이야기로 가려진 경우를 본다. 화면은 pickle-new-* 로 남는다

가짜 모델: "카드 견본"이라고 하면 부품 네 가지가 든 카드 한 장을 붙인다(app/llm.py 의 SAMPLE_CARD).
확인하는 것
- 표, 눌러 보는 줄, 목록, 덧붙이는 말이 한 장에 그려진다. 모르는 카드로 떨어져 검은 체크의 한 일 카드로 그려지지 않는다.
- 줄을 누르면 그 자리에서 펼쳐지고 다시 누르면 접힌다. "모두 보기"를 누르면 나머지가 보이고 "접기"로 바뀐다.
- 카드가 화면 너비를 넘지 않는다. 새로 고쳐도 같은 카드가 그려진다.
- 값이 틀려 모델이 다시 부른 카드는 화면에 "잘 안 됐어요" 줄을 남기지 않는다.
실제 모델: docs/demo/dynamic-cards-mockup 의 장면 1(피클의 흐름). 사흘 전에 기출유형 카드를 본 선생님이 네 마디를 한다.
화면은 docs/demo/show-card/ 에 남는다.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_flow_check as g  # noqa: E402
from evals.tukddak_stub import serve  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "show-card"
ok = g.ok

BOOKS = ("기출유형 정리한 거야. 블루는 주제파악 2문제, 제목 2문제, 요약문 완성 1문제, 빈칸 추론 2문제, 함의 추론 1문제고, "
         "레드는 빈칸 추론 2문제, 함의 추론 1문제, 낱말 쓰임 2문제, 어법 2문제, 문장 삽입 1문제야. 교재별로 카드로 정리해 줘")
PICKLE = ["이전에 기출유형 보여줬던 거 다시 보여줘", "유형들 보여줘", "카드 형태로 보기좋게", "다른카드로"]

# 마지막 답에 붙은 카드의 모양
LOOK = """(anywhere) => {
  // anywhere: 새로 고친 뒤처럼 맨 아래에 인사가 다시 붙어 있을 때, 화면에 있는 마지막 카드와 그 카드가 붙은 답을 본다
  const msg = (anywhere ? [...document.querySelectorAll('.show-card')].at(-1)?.closest('.msg') : null) ?? [...document.querySelectorAll('.msg.assistant')].at(-1)
  const cards = [...msg.querySelectorAll('.show-card')]
  const c = cards.at(-1)
  if (!c) return { cards: 0, done: msg.querySelectorAll('.done-card').length }
  const wide = [...c.querySelectorAll('*')].filter((e) => e.getBoundingClientRect().right > c.getBoundingClientRect().right + 0.5).length
  return {
    cards: cards.length, done: msg.querySelectorAll('.done-card').length, errors: msg.querySelectorAll('.tool-lines .err').length,
    title: c.querySelector('.card-title b')?.innerText, summary: c.querySelector('.card-title small')?.innerText, icon: !!c.querySelector('.card-title .box svg'),
    tables: c.querySelectorAll(':scope > .dc-table').length, head: [...c.querySelectorAll(':scope > .dc-table thead th')].map((e) => e.innerText),
    rows: c.querySelectorAll('.dc-row').length, nums: [...c.querySelectorAll('.dc-num')].map((e) => e.innerText), open: c.querySelectorAll('.dc-row.open').length,
    details: c.querySelectorAll('.dc-detail').length, items: c.querySelectorAll('.dc-list li').length, notes: c.querySelectorAll(':scope > .dc-note').length,
    more: [...c.querySelectorAll('.dc-more')].map((e) => e.innerText), wide, width: Math.round(c.getBoundingClientRect().width), page: document.documentElement.scrollWidth,
  }
}"""


def shot(page: Page, name: str, whole: bool = False) -> None:
    """화면에 보이는 대로 한 장. whole 이면 마지막 답 전체(화면보다 길어도)를 한 장 더 남긴다."""
    page.wait_for_timeout(500)
    page.screenshot(path=str(SHOTS / f"{name}.png"))
    if whole:      # 화면을 답의 길이만큼 늘려서 찍는다(위의 이름표와 아래의 입력창이 답을 가리지 않게)
        tall = page.evaluate("() => Math.ceil([...document.querySelectorAll('.msg.assistant')].at(-1).getBoundingClientRect().height)") + 420
        if tall > 844:
            page.set_viewport_size({"width": 390, "height": tall})
            page.wait_for_timeout(400)
            page.screenshot(path=str(SHOTS / f"{name}-whole.png"))
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(300)


def send(page: Page, text: str, timeout: int = 180000) -> None:
    page.locator("textarea").fill(text)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=10000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=timeout)


def last_answer(page: Page) -> dict:
    """마지막 답: 글과, 그 답에 붙은 보여 주는 카드의 값, 부른 도구."""
    rows = page.request.get(f"{g.BASE}/api/chat/messages?limit=10").json()["messages"]
    m = [x for x in rows if x["role"] == "assistant"][-1]
    tools = (m.get("meta") or {}).get("tools") or []
    return {"text": m["content"], "tools": [t.get("name") or t.get("type") for t in tools],
            "cards": [t["card"] for t in tools if (t.get("card") or {}).get("kind") == "show"]}


def fake() -> None:
    stub, _ = serve(g.STUB)
    app = g.start_app()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", reduced_motion="reduce").new_page()
            g.login(page, "teacher@example.com", typed=False)
            send(page, "카드 견본 보여 줘")
            page.locator(".show-card").wait_for(timeout=10000)
            v = page.evaluate(LOOK)
            shot(page, "parts-1-closed", whole=True)
            ok("보여 주는 카드로 그려진다(한 일 카드로 떨어지지 않는다)", v["cards"] == 1 and v["done"] == 0, str(v))
            ok("머리에 그림, 제목, 한 줄이 있다", v["icon"] and v["title"] == "교재별 기출유형" and v["summary"] == "블루와 레드의 유형별 문제 수", str(v))
            ok("표가 머리줄과 함께 그려진다", v["tables"] == 1 and v["head"] == ["유형", "블루", "레드"], str(v))
            ok("눌러 보는 줄은 처음에 둘만 보이고 번호가 붙는다", v["rows"] == 2 and v["nums"] == ["①", "②"] and v["open"] == 0 and v["details"] == 0, str(v))
            ok("목록은 처음에 셋만 보인다", v["items"] == 3, str(v))
            ok("모두 보기에 남은 개수가 적힌다", v["more"] == ["모두 보기 · 1개 더", "모두 보기 · 2개 더"], str(v))
            ok("덧붙이는 말이 그려진다", v["notes"] == 1, str(v))
            ok("카드가 화면 너비를 넘지 않는다", v["wide"] == 0 and v["page"] <= 390, str(v))

            card = page.locator(".show-card").last
            card.locator(".dc-row-btn").first.click()
            v = page.evaluate(LOOK)
            shot(page, "parts-2-row-open", whole=True)
            ok("줄을 누르면 그 자리에서 펼쳐진다", v["open"] == 1 and v["details"] == 1 and card.locator(".dc-row.open .dc-detail .dc-table.kv").count() == 1
               and card.locator(".dc-row.open .dc-detail .dc-note").count() == 1 and card.locator(".dc-row-btn").first.get_attribute("aria-expanded") == "true", str(v))
            ok("아래에서 올라오는 창은 없다", page.locator(".sheet, [role=dialog]").count() == 0)
            card.locator(".dc-row-btn").first.click()
            ok("다시 누르면 접힌다", page.evaluate(LOOK)["open"] == 0)

            card.locator(".dc-more").first.click()
            card.locator(".dc-more").last.click()
            v = page.evaluate(LOOK)
            shot(page, "parts-3-all", whole=True)
            ok("모두 보기를 누르면 나머지가 보이고 접기로 바뀐다", v["rows"] == 3 and v["items"] == 5 and v["more"] == ["접기", "접기"] and v["nums"] == ["①", "②", "③"], str(v))
            card.locator(".dc-more").first.click()
            ok("접기를 누르면 처음처럼 접힌다", page.evaluate(LOOK)["rows"] == 2)

            page.reload(wait_until="networkidle")
            page.locator(".show-card").wait_for(timeout=10000)
            v = page.evaluate(LOOK, True)
            ok("새로 고쳐도 같은 카드가 그려진다", v["cards"] == 1 and v["tables"] == 1 and v["rows"] == 2 and v["items"] == 3 and v["done"] == 0, str(v))
            said = last_answer(page)
            ok("화면이 받은 카드는 서버가 확인한 값이다", len(said["cards"]) == 1 and said["cards"][0]["blocks"][1]["show"] == 2, json.dumps(said, ensure_ascii=False)[:300])
            b.close()
    finally:
        app.terminate()
        stub.shutdown()
    bad = [r for r in g.results if not r[1]]
    print(f"\n{len(g.results) - len(bad)}/{len(g.results)} 통과")
    sys.exit(1 if bad else 0)


def real_model() -> None:
    if os.getenv("PA_ENV_FILE"):      # worktree 처럼 저장소 맨 위에 .env 가 없을 때. 값은 서버에만 넘기고 찍지 않는다
        from dotenv import load_dotenv

        load_dotenv(os.environ["PA_ENV_FILE"], override=False)
    stub, _ = serve(g.STUB)
    app = g.start_app(LLM_PROVIDER="openai")
    log: list[dict] = []
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", reduced_motion="reduce").new_page()
            g.login(page, "teacher@example.com", typed=False)

            def turn(text: str, name: str) -> dict:
                send(page, text)
                page.wait_for_timeout(1200)
                said = last_answer(page)
                look = page.evaluate(LOOK)
                shot(page, name, whole=True)
                log.append({"선생님": text, "비서": said["text"], "도구": said["tools"], "카드": said["cards"]})
                print(f"\n선생님: {text}\n비서: {said['text']}\n도구: {said['tools']}\n카드: {json.dumps(said['cards'], ensure_ascii=False)}", flush=True)
                ok(f"[{name}] 못 그린 카드나 '잘 안 됐어요' 줄이 화면에 없다", not look.get("errors") and look.get("done", 0) == 0, str(look))
                ok(f"[{name}] 카드가 화면 너비를 넘지 않는다", look.get("wide", 0) == 0, str(look))
                return said

            tag = "pickle-new" if "--new-story" in sys.argv else "pickle"
            first = turn(BOOKS, f"{tag}-0-three-days-ago")
            ok("[사흘 전] 카드로 보여 줬다", len(first["cards"]) >= 1, str(first["tools"]))
            page.request.post(f"{g.BASE}/api/demo/advance?days=3")
            if "--new-story" in sys.argv:      # 사흘 뒤의 말이 새 이야기로 가려진 경우: 지난 카드는 옮겨 적은 최근 대화나 지난 이야기 찾기로만 보인다
                page.request.post(f"{g.BASE}/api/demo/new-story")
            page.reload(wait_until="networkidle")
            for i, text in enumerate(PICKLE, 1):
                said = turn(text, f"{tag}-{i}")
                ok(f"[{i}] '{text}'에 카드로 답했다", len(said["cards"]) >= 1, str(said["tools"]))
                rows = page.locator(".msg.assistant").last.locator(".dc-row-btn")
                if rows.count():      # 눌러 보는 줄이 있으면 첫 줄을 펼친 화면도 남긴다
                    rows.first.click()
                    shot(page, f"{tag}-{i}-open", whole=True)
            b.close()
    finally:
        app.terminate()
        stub.shutdown()
        (SHOTS / f"{'pickle-new' if '--new-story' in sys.argv else 'pickle'}-real-model.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
    bad = [r for r in g.results if not r[1]]
    print(f"\n{len(g.results) - len(bad)}/{len(g.results)} 통과")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    SHOTS.mkdir(parents=True, exist_ok=True)
    real_model() if "--real-model" in sys.argv else fake()
