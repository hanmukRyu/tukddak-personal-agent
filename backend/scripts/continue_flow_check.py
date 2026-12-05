"""찾아 드린 강연으로 변형문제를 만드는 대화를 실제 화면(휴대폰 크기)과 실제 모델로 처음부터 끝까지 해 본다.

    .venv/bin/python scripts/continue_flow_check.py --mock               # 뚝딱 대신 흉내 서버(처음 온 선생님 계정)
    .venv/bin/python scripts/continue_flow_check.py --stage              # 뚝딱 stage 의 테스트 계정
    .venv/bin/python scripts/continue_flow_check.py --stage --generate   # 더해서: 만들기 확인 카드의 '만들기'까지 누른다(크레딧이 나간다)
    .venv/bin/python scripts/continue_flow_check.py --mock --read-card   # 읽기 확인 카드를 승인한 뒤 비서가 이어 가는 것을 화면에서 본다
                                                                          # (그 카드는 실제 대화에서 드물게만 떠서, 세 번째 말과 카드를 기록에 직접 심는다. 누른 뒤는 모두 실제다)

2026-12-04 에 대화가 끊긴 순서 그대로 한다(화면은 frontend/dist 를 쓴다. 먼저 npm run build):
  ① "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"(첫 화면의 버튼. 그 버튼이 떠 있으면 누르고, 없으면 같은 말을 친다)
  ② "1번영상으로 해보자"  ③ "아니 변형문제를 만들어야지"
그 뒤에는 선생님이 하듯이 뜨는 확인 카드를 누른다. 만들기 확인 카드가 뜨면 끝이다. 아무 카드도 없이 멈추면 실제 대화처럼 한 번 더 말한다.
웹은 실제로 찾고 읽는다. 모델이 고르는 강연은 돌릴 때마다 다르다. 화면과 대화 기록은 docs/demo/continue-material/<mock|stage>/ 에 남는다.

- stage: 로그인 정보는 Doppler(tukddak/stg_test 의 TEST_USER_EMAIL, TEST_USER_PASSWORD)에서 읽고 출력하지 않는다. SUPABASE_URL 이 stage 가 아니면 멈춘다.
  뚝딱에 쓰는 것은 자료함에 넣는 강연 지문 묶음 하나와, --generate 를 준 경우의 변형문제다.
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
os.environ.setdefault("PA_CHECK_PORT", "8812" if MOCK else "8813")
os.environ.setdefault("PA_CHECK_STUB_PORT", "8814")

STARTER = "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"
SAYS = ["1번영상으로 해보자", "아니 변형문제를 만들어야지"]
NUDGE = "1번영상으로 만들기로했잖아"
# --read-card: 세 번째 말과, 비서가 읽기 확인 카드를 띄운 답을 기록에 심는다(2026-12-05 평가에서 실제 모델이 이 카드를 띄울 때 한 말 그대로).
PLANT = '''
import json, sys
from app import db, gateway, tools  # noqa: F401
url, say = sys.argv[1], sys.argv[2]
row = db.q("select t.id, t.user_id from threads t join messages m on m.thread_id=t.id where m.role='user' order by m.id desc limit 1")[0]
with db.acting_as(str(row["user_id"])):
    spec = gateway.REGISTRY["material_open_url"]
    ctx = gateway.Ctx(thread_id=row["id"], tainted=True, call_id="planted-read")
    appr = gateway.create_approval(ctx, spec, {"url": url}, "T2")
    gateway.audit(spec.name, spec.version, "T2", {"url": url}, "approval_required", ctx, approval_id=appr["id"], detail={"from": "continue_flow_check"})
    text = "제가 잘못 짚었어요. 1번 영상으로 변형문제를 준비할게요.\\n\\n강연 원문을 받아 오려고 해요. 아래에서 확인해 주시면 변형문제 만들기를 이어갈게요."
    meta = {"tools": [{"type": "approval", "name": spec.name, "approval": appr}], "parts": [{"text": text}, {"tool": 0}]}
    db.q("insert into messages (thread_id, role, content, created_at) values (:t,'user',:c,:n)", t=row["id"], c=say, n=db.now())
    db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)", t=row["id"], c=text,
         m=json.dumps(meta, default=str, ensure_ascii=False), n=db.now())
    print("planted", appr["id"])
'''
results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def settle(page: Page, timeout: int = 300) -> None:
    """답이 끝나고, 승인 뒤에 비서가 이어서 쓰는 것도 끝나 화면이 더 바뀌지 않을 때까지 기다린다."""
    end, same, seen = time.time() + timeout, 0, ""
    while time.time() < end and same < 5:
        page.wait_for_timeout(2000)
        busy = page.locator(".composer[data-busy='1']").count() or page.locator(".msg.assistant .dots").count() or page.locator(".card.approval.executing").count()
        now = page.locator("main").inner_text()
        same = same + 1 if (now == seen and not busy) else 0
        seen = now


def say(page: Page, text: str) -> float:
    started = time.time()
    page.locator("textarea").fill(text)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=15000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=300000)
    settle(page, 60)
    return round(time.time() - started, 1)


def pending(page: Page) -> list[dict]:
    """떠 있는 확인 카드: 질문과 승인 버튼의 글자."""
    cards = page.locator(".card.approval.pending")
    return [{"title": cards.nth(i).locator(".card-title b").inner_text(), "button": cards.nth(i).locator(".pill.black").inner_text(), "at": i} for i in range(cards.count())]


def record(page: Page, base: str, out: Path) -> list[dict]:
    """대화 기록을 서버에서 읽어 글로 남긴다(무엇을 부르고 무엇이 보였는지)."""
    msgs = page.request.get(f"{base}/api/chat/messages?limit=100").json()["messages"]
    lines = []
    for m in msgs:
        meta = m.get("meta") or {}
        who = {"user": "선생님", "assistant": "비서", "event": "앱 알림"}[m["role"]]
        calls = [t["name"] for t in meta.get("tools") or [] if t.get("name")]
        shown = [t.get("summary") or (t.get("approval") or {}).get("title") or "" for t in meta.get("tools") or []]
        lines.append(f"**{who}**{'(승인 뒤 이어 간 답)' if meta.get('followup') and m['role'] == 'assistant' else ''}: " + m["content"].replace("\n", " ⏎ "))
        if calls:
            lines.append(f"- 부른 도구: {', '.join(calls)}")
        if shown:
            lines.append(f"- 화면의 도구 줄·카드: {' / '.join(s for s in shown if s)}")
    (out / "transcript.md").write_text("\n".join(lines) + "\n")
    return msgs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--stage", action="store_true")
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--read-card", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    if args.mock == args.stage:
        sys.exit("--mock 과 --stage 가운데 하나를 고른다.")
    out = Path(args.out) if args.out else ROOT.parent / "docs" / "demo" / "continue-material" / (("mock" if args.mock else "stage") + ("-read-card" if args.read_card else ""))
    if args.read_card and not args.mock:
        sys.exit("--read-card 는 기록에 카드를 심으므로 흉내 서버(--mock)에서만 한다.")
    says = SAYS[:1] if args.read_card else SAYS
    out.mkdir(parents=True, exist_ok=True)
    stub = None
    if args.mock:
        from evals.tukddak_stub import serve
        from scripts import generation_flow_check as g

        stub, _world = serve(g.STUB)
        app = g.start_app(LLM_PROVIDER=os.getenv("LLM_PROVIDER", "openai"), BROWSER_MODE="playwright", WELCOME_AWAY_MIN="60")
        base = g.BASE

        def login(page: Page) -> None:
            g.login(page, "new@example.com", typed=False)
    else:
        from scripts import export_stage_check as stage
        from app.config import settings

        if stage.STAGE not in (settings.supabase_url or ""):
            sys.exit("SUPABASE_URL 이 뚝딱 stage 가 아니에요. 이 확인은 stage 의 테스트 계정으로만 합니다.")
        stage.ENV["BROWSER_MODE"] = "playwright"
        stage.LOG = Path(tempfile.gettempdir()) / "pa-continue-stage-check.log"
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

    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True).new_page()
            login(page)
            page.wait_for_timeout(6000)      # 첫 화면의 제안이 올라올 때까지
            button = page.locator(".starters button", has_text="TED")
            shot(page, "first-screen")
            if button.count():      # 첫 화면의 그 버튼이 떠 있다
                print(f"첫 화면의 버튼을 누른다: {button.first.inner_text()!r}", flush=True)
                button.first.click()
                page.locator(".composer[data-busy='1']").wait_for(timeout=15000)
                page.locator(".composer[data-busy='0']").wait_for(timeout=300000)
                settle(page, 60)
            else:
                print("첫 화면에 그 버튼이 없어 같은 말을 친다", flush=True)
                say(page, STARTER)
            shot(page, "talks-found")
            for i, text in enumerate(says):
                sec = say(page, text)
                print(f"선생님: {text} ({sec}초)\n  비서: {page.locator('.msg.assistant').last.inner_text()[:200]!r}", flush=True)
                shot(page, f"said-{i + 2}")
            dots = False
            if args.read_card:
                import re
                import subprocess

                found = page.request.get(f"{base}/api/chat/messages?limit=100").json()["messages"]
                link = next((u for m in found if m["role"] == "assistant" for u in re.findall(r"https?://(?:www\.)?ted\.com/talks/[A-Za-z0-9\-]+_[A-Za-z0-9_\-]+", m["content"])), None)
                if not link:
                    sys.exit("찾아 준 강연 가운데 강연 페이지 주소가 없어요. 다시 돌려 주세요.")
                env = {**os.environ, "DATABASE_URL": f"postgresql+psycopg://{g.PG}/agent_eval_{g.APP}"}
                r = subprocess.run([sys.executable, "-c", PLANT, link + "?view=transcript", SAYS[1]], cwd=ROOT, env=env, capture_output=True, text=True)
                if "planted" not in r.stdout:
                    sys.exit(f"카드를 심지 못했어요: {r.stderr[-600:]}")
                print(f"심었다: 선생님 {SAYS[1]!r} → 읽기 확인 카드({link}?view=transcript)", flush=True)
                page.locator(".card.approval.pending").first.wait_for(timeout=15000)      # 화면은 3초마다 새 말을 읽는다
                shot(page, "read-card")
            nudged, made, pressed = False, False, []
            for _ in range(8):
                cards = pending(page)
                print(f"  떠 있는 확인 카드: {[(c['title'], c['button']) for c in cards]}", flush=True)
                make = next((c for c in cards if c["button"] == "만들기"), None)
                if make:
                    made = True
                    shot(page, "make-card")
                    break
                if cards:
                    c = cards[-1]
                    pressed.append(c["title"])
                    page.locator(".card.approval.pending").nth(c["at"]).locator(".pill.black").click()
                    page.wait_for_timeout(1500)
                    shot(page, f"pressed-{len(pressed)}")
                    if args.read_card and len(pressed) == 1:      # 읽기가 끝나고 비서가 이어 쓰는 동안 점 세 개가 보이는가
                        end = time.time() + 90
                        while time.time() < end and not dots:
                            dots = page.locator(".line.green + .msg.assistant .dots").count() > 0
                            page.wait_for_timeout(500)
                        if dots:
                            shot(page, "continuing")
                    settle(page)
                    shot(page, f"after-press-{len(pressed)}")
                    print(f"  눌렀다: {c['title']} → 그 뒤 화면의 마지막 말: {page.locator('.msg.assistant').last.inner_text()[:200]!r}", flush=True)
                    continue
                if not nudged:
                    nudged = True
                    sec = say(page, NUDGE)
                    print(f"선생님: {NUDGE} ({sec}초)\n  비서: {page.locator('.msg.assistant').last.inner_text()[:200]!r}", flush=True)
                    shot(page, "said-again")
                    continue
                break
            page.set_viewport_size({"width": 390, "height": 3600})      # 대화 전체가 한 장에 보이게 길게 찍는다
            page.wait_for_timeout(1500)
            shot(page, "whole-chat")
            page.set_viewport_size({"width": 390, "height": 844})
            msgs = record(page, base, out)
            third = next(m for m in msgs if m["role"] == "assistant" and msgs[msgs.index(m) - 1]["content"] == SAYS[1])
            calls = [t["name"] for t in (third.get("meta") or {}).get("tools") or [] if t.get("name")]
            if not args.read_card:
                ok("세 번째 말에서 고른 강연을 자료로 받으려 했다(저장된 범위를 묻지 않았다)", "material_open_url" in calls and "tukddak_overview" not in calls, ", ".join(calls))
            ok("다시 말하지 않아도 됐다", not nudged)
            ok("만들기 확인 카드까지 갔다", made, f"누른 확인 카드: {pressed}")
            follow = [m for m in msgs if m["role"] == "assistant" and (m.get("meta") or {}).get("followup")]
            reads = [m for m in msgs if m["role"] == "event" and (m.get("meta") or {}).get("followup")]
            if args.read_card:
                ok("읽기 확인 카드를 승인했다", bool(reads), f"누른 확인 카드: {pressed}")
                ok("비서가 이어 쓰는 동안 화면에 점 세 개가 보였다", dots)
            if reads:
                ok("읽기를 승인한 뒤 비서가 그 결과로 이어서 답했다", len(follow) == len(reads) and all(m["meta"]["followup"] == "done" for m in reads), f"승인 {len(reads)}번, 이어 간 답 {len(follow)}개")
            if made and args.generate:
                page.locator(".card.approval.pending .pill.black", has_text="만들기").click()
                page.wait_for_timeout(3000)
                shot(page, "making")
                end = time.time() + 900
                while time.time() < end and not any((m.get("meta") or {}).get("kind") in ("generation_done", "generation_lost") for m in
                                                    page.request.get(f"{base}/api/chat/messages?limit=100").json()["messages"]):
                    page.wait_for_timeout(5000)
                settle(page, 60)
                msgs = record(page, base, out)
                done = next((m for m in msgs if (m.get("meta") or {}).get("kind") == "generation_done"), None)
                ok("만들기를 눌러 변형문제가 실제로 만들어졌다", bool(done), (done or {}).get("content", "끝났다는 알림이 오지 않았어요")[:200])
                shot(page, "made")
            b.close()
    finally:
        import signal

        os.killpg(os.getpgid(app.pid), signal.SIGTERM)
        if stub:
            stub.shutdown()
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과 · 화면과 기록: {out}", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
