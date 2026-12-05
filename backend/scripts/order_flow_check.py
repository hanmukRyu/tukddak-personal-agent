"""승인한 일이 끝났다는 알림이 선생님이 그 뒤에 한 말 아래에 서는지 실제 브라우저(휴대폰 크기)로 확인한다. 뚝딱은 흉내 서버, 대화 모델은 가짜다.

    PA_CHECK_PORT=8827 PA_CHECK_STUB_PORT=8828 .venv/bin/python scripts/order_flow_check.py      # 화면은 frontend/dist 를 쓴다(먼저 npm run build)

2026-12-05 stage 에서 있었던 일을 그대로 만든다: 자료함에 넣기를 승인하고("다 되면 여기서 알려 드릴게요") 곧바로 다른 것을 묻는다.
서버는 그 말을 받은 뒤 어느 이야기인지 가리느라 한동안 적지 못하고(FAKE_ROUTE_SEC), 그 사이에 넣기가 끝난다. 답은 그 뒤로도 몇 초 걸린다(FAKE_REPLY_SEC).
확인하는 것
- 답을 받는 동안에 알림이 화면에 나타난다(답이 끝날 때까지 기다리지 않는다). 그 자리는 방금 한 질문의 아래다.
- 답이 끝난 뒤에도, 새로 고친 뒤에도 순서가 같다: 질문 → 다 됐다는 알림 → 답.
화면은 docs/demo/stage-qa-four/local/ 에 남는다(stage 에서 본 화면은 그 위 폴더에 있다).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import generation_flow_check as g  # noqa: E402
from evals import tukddak_stub as stub_mod  # noqa: E402
from progress_flow_check import NEW_A, attach, send  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "stage-qa-four" / "local"
ok = g.ok
QUESTION = "지금 미국 쪽 최근 정치 이슈가 어떻게 돼?"
# 화면에서 위에서부터 몇 번째 줄에 있는가(px). 없으면 null
TOPS = """(q) => {
  const top = (sel, text) => { const e = [...document.querySelectorAll(sel)].filter((x) => x.innerText.includes(text)).at(-1); return e ? Math.round(e.getBoundingClientRect().top + window.scrollY) : null }
  const box = document.querySelector('.bubble.typing') || [...document.querySelectorAll('.msg.assistant')].filter((x) => x.innerText.includes('(가짜 모델)')).at(-1)
  const said1 = [...document.querySelectorAll('.msg.assistant')].filter((x) => x.innerText.includes('묶음으로 지문')).at(-1)
  const r = said1 ? said1.getBoundingClientRect() : null, pad = document.querySelector('.composer')?.getBoundingClientRect()
  const visible = !!r && r.top >= 0 && r.bottom <= (pad ? pad.top : window.innerHeight) + 1
  return { visible, question: top('.msg.user', q), done: top('.line.green', '넣었어요'), said: top('.msg.assistant', '묶음으로 지문 1개를 넣었어요'),
           answer: box ? Math.round(box.getBoundingClientRect().top + window.scrollY) : null,
           busy: document.querySelector('.composer')?.dataset.busy, typing: !!document.querySelector('.bubble.typing') }
}"""


def in_order(t: dict) -> bool:
    return None not in (t["question"], t["done"], t["said"], t["answer"]) and t["question"] < t["done"] < t["said"] < t["answer"]


def stored(page: Page) -> list[str]:
    rows = page.request.get(f"{g.BASE}/api/chat/messages?limit=30").json()["messages"]
    return [(m.get("meta") or {}).get("kind") or ("질문" if m["content"] == QUESTION else m["role"]) for m in rows]


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = stub_mod.serve(g.STUB)
    app = g.start_app(FAKE_ROUTE_SEC="6", FAKE_REPLY_SEC="4")
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR").new_page()
            g.login(page, "teacher@example.com")
            world.agent_sec = 2.5      # 넣기는 질문을 받은 뒤, 그 질문이 적히기 전에 끝난다
            attach(page, "4과 본문.hwpx", NEW_A)
            send(page, "이거 뚝딱 자료함에 넣어 줘")
            card = page.locator(".card.approval").last
            card.get_by_role("button", name="넣기").click()
            page.locator(".msg.assistant .bubble", has_text="다 되면 여기서 알려 드릴게요").wait_for(timeout=10000)
            send(page, QUESTION, wait=False)

            # ---- 답을 받는 동안: 알림이 나타나고, 질문 아래에 선다
            page.wait_for_function("() => [...document.querySelectorAll('.line.green')].some((e) => e.innerText.includes('넣었어요'))", timeout=30000)
            page.wait_for_function("() => document.body.innerText.includes('묶음으로 지문 1개를 넣었어요')", timeout=10000)
            page.wait_for_timeout(900)      # 맨 아래로 내려가는 움직임이 끝난 뒤에 본다
            during = page.evaluate(TOPS, QUESTION)
            page.screenshot(path=str(SHOTS / "3a-notice-while-answering.png"))
            ok("답을 받는 동안에 다 됐다는 알림이 화면에 나타난다", during["busy"] == "1" and during["done"] is not None and during["said"] is not None, str(during))
            ok("그 알림은 방금 한 질문 아래, 쓰고 있는 답 위에 선다", in_order(during), str(during))
            ok("올려 보지 않아도 그 알림이 화면 안에 보인다", during["visible"], str(during))

            # ---- 답이 끝난 뒤
            page.locator(".composer[data-busy='0']").wait_for(timeout=60000)
            page.wait_for_timeout(1200)
            after = page.evaluate(TOPS, QUESTION)
            page.screenshot(path=str(SHOTS / "3b-notice-after-answer.png"))
            ok("답이 끝난 뒤에도 순서가 같다: 질문 → 알림 → 답", in_order(after) and not after["typing"], str(after))
            order = [k for k in stored(page) if k in ("질문", "approval_done", "registered", "assistant")]
            ok("서버에 적힌 순서도 같다(질문이 받은 때의 자리에 적혔다)", order[-4:] == ["질문", "approval_done", "registered", "assistant"], str(order))
            ok("같은 말이 두 번 보이지 않는다", page.locator(".msg.user", has_text=QUESTION).count() == 1
               and page.locator(".msg.assistant", has_text="묶음으로 지문 1개를 넣었어요").count() == 1, "")

            # ---- 새로 고친 뒤
            page.reload(wait_until="networkidle")
            page.locator(".msg.user", has_text=QUESTION).wait_for(timeout=15000)
            page.wait_for_timeout(800)
            again = page.evaluate(TOPS, QUESTION)
            page.screenshot(path=str(SHOTS / "3c-notice-after-reload.png"))
            ok("새로 고쳐도 순서가 같다", in_order(again), str(again))
            b.close()
    finally:
        os.killpg(app.pid, 15)
        stub.shutdown()
    failed = [n for n, p, _ in g.results if not p]
    print(f"\n{len(g.results) - len(failed)}/{len(g.results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
