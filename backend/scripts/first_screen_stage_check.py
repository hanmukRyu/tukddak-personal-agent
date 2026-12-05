"""배포된 서버에서, 뚝딱을 써 온 선생님이 비서를 처음 열었을 때의 첫 화면을 확인한다(휴대폰 크기 화면, 실제 모델).

    .venv/bin/python scripts/first_screen_stage_check.py --out <폴더> [--press]

- 뚝딱 stage 의 테스트 계정으로 로그인한다. 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다.
- 그 계정이 "사용 기록이 쌓였고 비서에게 아직 한마디도 안 한" 상태일 때만 본다. 아니면 무엇이 달랐는지 적고 멈춘다(계정을 고치지 않는다).
- 버튼이 화면에 보였다는 기록(/api/starters/seen)은 보내지 않는다. 보내면 "보고도 누르지 않았다"가 쌓여, 이틀째부터 그 버튼들이 쉬게 된다.
- 기억에서 고른 맞춤 제안이 앞자리를 차지한 계정에서는 기본 문구의 차례를 볼 수 없다. 그때는 그렇다고 적고 그 항목을 건너뛴다.
- --press 를 주면 맨 끝에 자료 버튼을 실제로 누른다. 그 글이 선생님의 말로 보내지고 비서가 확인 카드를 띄우는 데까지 본다.
  '만들기'는 누르지 않는다(크레딧을 쓰지 않는다). 다만 대화에 말이 남아, 그 계정은 더는 "한마디도 안 한 선생님"이 아니게 된다.
- 흉내 서버로 같은 화면을 보는 것은 scripts/starter_flow_check.py 다.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from scripts.export_stage_check import ok, results, secret  # noqa: E402

DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
PHONE = {"width": 390, "height": 844}
SAMPLE = "TED"
TEXT_MAX, HINT_MAX = 60, 18      # app/starter.py


def buttons(page: Page) -> list[dict]:
    return page.evaluate("""() => [...document.querySelectorAll('.starters button')].map((b) => {
      const hint = b.querySelector('small')
      return { hint: hint ? hint.textContent : '', text: [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('') }
    })""")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="화면을 찍어 둘 폴더")
    ap.add_argument("--press", action="store_true", help="맨 끝에 자료 버튼을 실제로 누른다(대화에 말이 남는다)")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errors: list[str] = []
        page = b.new_context(viewport=PHONE, device_scale_factor=2, locale="ko-KR").new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/starters/seen", lambda route: route.fulfill(status=200, content_type="application/json", body='{"ok": true}'))
        page.goto(DEPLOYED)
        page.get_by_role("button", name="이메일로 로그인").click(timeout=90000)      # 쉬고 있던 서버는 깨어나는 데 시간이 걸리고, 인사를 다 쓴 뒤에 단추가 나온다
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.get_by_role("button", name="로그인", exact=True).click()
        page.locator(".composer textarea").wait_for(timeout=60000)

        def api(path: str) -> dict:
            return page.request.get(DEPLOYED + path).json()

        # 뒤에서 다시 고르는 것을 잠깐 기다린다(배포 직후에는 새 기준으로 다시 고른다).
        # 여러 번 보고도 누르지 않은 계정은 '고르는 중'이 꺼지지 않으므로 끝까지 기다리지 않는다.
        got: dict = {}
        for _ in range(15):
            got = api("/api/starters")
            if not got.get("pending"):
                break
            page.wait_for_timeout(2000)
        state = api("/api/usage").get("state")
        print(f"NOTE 계정 상태: 사용 기록 {state}, 첫 화면 {got.get('welcome')}, 고르는 중 {got.get('pending')}", flush=True)
        if state != "history" or got.get("welcome") != "first":
            print("STOP 이 계정은 '사용 기록이 쌓였고 비서에게 아직 한마디도 안 한 선생님'이 아니다. 화면을 볼 수 없어 멈춘다.", flush=True)
            b.close()
            return 2

        page.reload()
        page.locator(".starters button").first.wait_for(timeout=60000)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(out / "1-first-visit-top.png"))
        shown = buttons(page)
        personal = [i["text"] for i in api("/api/starters")["items"] if i.get("source") != "intro"]
        if personal:
            print(f"NOTE 맞춤 제안 {len(personal)}개가 앞자리에 있다. 기본 문구로 온 버튼만 본다", flush=True)
        shown = [b_ for b_ in shown if b_["text"] not in personal]
        why = api("/api/starters/why")
        lines = {x["text"]: x for x in why.get("default_lines", [])}
        usual = next((re.search(r"(\d+)문항", b_["hint"]) for b_ in shown if b_["hint"].startswith("늘 만드시던")), None)
        print("NOTE 버튼: " + " / ".join(f"[{b_['hint']}] {b_['text']}" if b_["hint"] else b_["text"] for b_ in shown), flush=True)
        ok("눌러 볼 견본(TED 강연 찾기)이 뜨지 않는다", not any(SAMPLE in b_["text"] for b_ in shown))
        ok("버튼은 하나에서 세 개 사이다", 1 <= len(shown) + len(personal) <= 3, str(len(shown) + len(personal)))
        ok("버튼의 글과 꼬리표가 길이 제한 안이다", all(len(b_["text"]) <= TEXT_MAX and len(b_["hint"]) <= HINT_MAX for b_ in shown))
        make = next((b_ for b_ in shown if "변형문제" in b_["text"]), None)
        if make or not personal:
            ok("변형문제 버튼이 있다", bool(make))
        else:
            print("NOTE 맞춤 제안이 자리를 차지해 기본 문구의 변형문제 버튼은 보지 못했다", flush=True)
        if make and usual:
            ok("변형문제 버튼의 문항 수가 그 선생님이 한 번에 보통 만드는 수다(꼬리표와 같다)", f"변형문제 {usual[1]}문항" in make["text"], make["text"])
        elif make:
            ok("한 번에 보통 만드는 수를 모르면 5문항이다", "변형문제 5문항" in make["text"] and not make["hint"], make["text"])
        asks = [x for x in lines.values() if x.get("nudge") == "exam_date" and x["shown"]]
        exam = next((b_ for b_ in shown if "날짜 등록할게" in b_["text"]), None)
        if asks and not exam and personal:
            print("NOTE 맞춤 제안이 자리를 차지해 시험일을 여쭙는 버튼은 보지 못했다", flush=True)
            page.locator(".chat .msgs").evaluate("(el) => el.scrollTo(0, el.scrollHeight)")
            page.wait_for_timeout(500)
        elif asks:
            ok("이번 시험 날짜가 없는 폴더가 있으면 시험일을 여쭙는 버튼이 기본 문구의 맨 앞에 선다", bool(shown) and shown[0] == exam and exam["hint"] == "시험 준비", str(shown[:1]))
            page.locator(".chat .msgs").evaluate("(el) => el.scrollTo(0, el.scrollHeight)")
            page.wait_for_timeout(500)
            spot = page.evaluate("""() => {
              const r = (q) => { const el = document.querySelector(q); return el ? el.getBoundingClientRect() : null }
              const ask = r('.welcome-ask .bubble'), first = r('.starters button'), card = r('.usage-card')
              return { ask: ask ? document.querySelector('.welcome-ask .bubble').textContent : '', gap: ask ? Math.round(first.top - ask.bottom) : null,
                       card_above: card && ask ? card.bottom <= ask.top : null, asks: document.querySelectorAll('.welcome-ask .bubble').length }
            }""")
            ok("시험일을 여쭙는 한마디가 버튼 바로 위에 한 번 선다", "언제예요?" in spot["ask"] and spot["asks"] == 1 and spot["gap"] is not None and 0 <= spot["gap"] <= 24, str(spot))
            if spot["card_above"] is not None:
                ok("그 한마디는 사용 기록 카드 아래에 있다", spot["card_above"])
            else:
                print("NOTE 화면에 사용 기록 카드가 없어, 카드와 한마디의 자리는 보지 못했다", flush=True)
        else:
            print("NOTE 이 계정에는 시험일을 여쭐 폴더가 없다(이미 적었거나, 방학이거나, 쉬는 중이다). 시험일 버튼과 한마디는 보지 못했다", flush=True)
            page.locator(".chat .msgs").evaluate("(el) => el.scrollTo(0, el.scrollHeight)")
            page.wait_for_timeout(500)
        page.screenshot(path=str(out / "2-first-visit-buttons.png"))

        if args.press and make:
            page.locator(".starters button", has_text=make["text"]).click()
            page.locator(".msg.user .bubble", has_text=make["text"]).wait_for(timeout=20000)
            card = page.locator(".card", has_text="만들까요").last
            try:
                card.wait_for(timeout=120000)
                text = card.inner_text()
            except Exception:  # noqa: BLE001  (확인 카드가 뜨지 않았다. 비서가 되물었거나 답이 늦다)
                text = ""
            said = page.locator(".msg.assistant").last.inner_text()[:200]
            want = re.search(r"변형문제 (\d+)문항", make["text"])
            ok("자료 버튼을 누르면 비서가 되묻지 않고 확인 카드를 띄운다(실제 모델)", bool(text), said)
            if text and want:
                ok("확인 카드의 문항 수가 버튼의 글과 같다", f"변형문제 {want[1]}문항" in text, text[:200].replace("\n", " | "))
            page.wait_for_timeout(800)
            page.screenshot(path=str(out / "3-pressed.png"))
        ok("화면에 스크립트 오류가 없다", not errors, "; ".join(errors[:3]))
        b.close()
    bad = [name for name, passed, _ in results if not passed]
    print(f"{len(results) - len(bad)}/{len(results)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
