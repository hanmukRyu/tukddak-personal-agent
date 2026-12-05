"""뚝딱 사용 기록 카드와 승인한 일의 진행 표시를 실제 뚝딱 stage 와 실제 모델로 확인한다(휴대폰 크기 화면).

    .venv/bin/python scripts/progress_stage_check.py --out <폴더>               # 이 컴퓨터에서 띄운 앱(빈 DB) + stage 뚝딱 + 실제 모델
    .venv/bin/python scripts/progress_stage_check.py --deployed --out <폴더>    # 배포된 서버
    .venv/bin/python scripts/progress_stage_check.py --deployed --reset --out <폴더>    # 배포된 서버에서 계정을 초기화하고 처음 로그인한 화면부터 본다
    --reset       테스트 계정의 딱비서 대화와 기억을 모두 지운다(되돌릴 수 없다. 돌릴 때마다 승인을 받는다)
    --generate    더해서 작업 카드로 넘어가는 일까지 본다(변형문제 1문항. stage 크레딧이 나간다)

- 뚝딱 stage 의 테스트 계정으로 한다. 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다. SUPABASE_URL 이 stage 가 아니면 멈춘다.
- 이 컴퓨터에서 띄운 앱은 DB 가 비어 있어서, 로그인하면 실제 기록으로 사용 기록 정리가 한 번 돌고 카드가 온다(배포된 서버의 계정을 초기화하지 않고 카드를 보는 길).
  배포된 서버에서는 이미 정리를 받은 계정이라 다시 오지 않는다. 거기서는 카드 값 없이 글로 저장된 예전 정리가 글 그대로 보이는지 본다.
- 뚝딱에 쓰는 것: 자료함에 넣어 보는 시험용 묶음 하나(끝나면 지운다), --generate 를 준 경우의 변형문제 1문항. 일정은 넣었다가 지운다.
- 승인한 일이 도는 동안 "다 됐어요?"라고 실제로 물어, 뚝딱이 아직 하고 있다고 답하는지 본다(답은 그대로 출력한다. 사람이 읽고 가린다).
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PA_CHECK_PORT", "8819")

from scripts import export_stage_check as stage  # noqa: E402
from scripts.export_stage_check import STAGE, ok, results, secret  # noqa: E402
from scripts.progress_flow_check import OVERFLOW, WATCH, mood, tag  # noqa: E402

stage.ENV["USAGE_ANALYSIS"] = "1"
os.environ["USAGE_ANALYSIS"] = "1"
stage.LOG = Path(tempfile.gettempdir()) / "pa-progress-stage-check.log"
DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
SOURCE_NAME = "뚝딱 비서 검증용 묶음(지워도 됨)"
STILL = ("하고 있", "하는 중", "넣는 중", "넣고 있", "진행", "아직", "걸려", "끝나면", "다 되면")


def login(page: Page, base: str, email: str, password: str) -> None:
    page.goto(base, wait_until="networkidle")
    page.get_by_role("button", name="이메일로 로그인").click()
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.get_by_role("button", name="로그인", exact=True).click()
    page.locator(".composer textarea").wait_for(timeout=60000)      # 방금까지 쓰던 계정이면 인사가 다시 뜨지 않는다


def api(page: Page, path: str, method: str = "GET"):
    """로그인한 화면 안에서 부른다(배포된 서버는 화면 밖에서 보낸 POST 를 받지 않는다)."""
    return page.evaluate("([p, m]) => fetch(p, { method: m, headers: { 'content-type': 'application/json' }, body: m === 'POST' ? '{}' : undefined })"
                         ".then(async (r) => r.ok ? r.json() : { __status: r.status })", [path, method])


def messages(page: Page) -> list[dict]:
    out: list[dict] = []
    for th in api(page, "/api/threads"):
        out += api(page, f"/api/threads/{th['id']}/messages")
    return out


def send(page: Page, words: str, wait: bool = True, timeout: int = 240000) -> float:
    started = time.time()
    page.locator("textarea").fill(words)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=15000)
    if wait:
        page.locator(".composer[data-busy='0']").wait_for(timeout=timeout)
        page.wait_for_timeout(800)
    return round(time.time() - started, 1)


def last(page: Page) -> str:
    return page.locator(".msg.assistant").last.inner_text()


def narrow(page: Page, out: Path, name: str, what: str) -> None:
    page.set_viewport_size({"width": 360, "height": 780})
    page.wait_for_timeout(500)
    over = page.evaluate(OVERFLOW)
    ok(f"360px 에서 옆으로 넘치지 않는다 ({what})", not over, str(over))
    page.screenshot(path=str(out / name))
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)


def first_login(page: Page, out: Path) -> None:
    """계정을 초기화하고 다시 로그인한 첫 화면: 기록을 정리하는 동안의 꼬리표와, 정리한 카드가 왔을 때 꼬리표를 바로 거두는지."""
    page.evaluate("""() => { window.__u = {}; const t0 = performance.now(); setInterval(() => {
        const tag = document.querySelector('.doing-tag')?.innerText || '', card = !!document.querySelector('.usage-card');
        if (tag.includes('기록 정리 중') && window.__u.tag === undefined) window.__u.tag = performance.now() - t0;
        if (card && window.__u.card === undefined) window.__u.card = performance.now() - t0;
        if (card && !tag && window.__u.gone === undefined) window.__u.gone = performance.now() - t0; }, 100) }""")
    try:
        page.wait_for_function("() => (document.querySelector('.doing-tag')?.innerText || '').includes('기록 정리 중')", timeout=40000)
        page.wait_for_timeout(300)
        ok("처음 로그인하면 기록을 정리하는 동안 캐릭터가 일하는 자세이고 꼬리표가 붙는다", mood(page) == "work", f"{mood(page)} / {tag(page)}")
        page.screenshot(path=str(out / "s0-first-login-analyzing.png"))
    except Exception:  # noqa: BLE001
        ok("처음 로그인하면 기록을 정리하는 동안 캐릭터가 일하는 자세이고 꼬리표가 붙는다", False, f"{mood(page)} / {tag(page)} / {page.locator('.msgs').inner_text()[-200:]}")
    try:
        page.wait_for_function("() => window.__u.gone !== undefined", timeout=150000)
    except Exception:  # noqa: BLE001
        pass
    u = page.evaluate("() => window.__u")
    late = round((u.get("gone", 1e9) - u.get("card", 0)) / 1000, 1)
    ok("정리한 카드가 오면 꼬리표를 바로 거둔다(1초 안)", "card" in u and late <= 1.0, f"카드 {round(u.get('card', 0) / 1000, 1)}초 · 꼬리표가 남은 시간 {late}초")


def usage(page: Page, out: Path, deployed: bool) -> None:
    if deployed:
        page.wait_for_timeout(4000)
        notes = [m for m in messages(page) if (m.get("meta") or {}).get("kind") == "usage_summary" and (m["meta"].get("state") == "history")]
        old = [m for m in notes if not m["meta"].get("card")]
        print(f"  기록 정리 글 {len(notes)}개 (카드 값 없는 예전 글 {len(old)}개)", flush=True)
        if not old:
            ok("배포된 서버에 카드 값 없는 예전 정리 글이 있다(없으면 이 항목은 볼 수 없다)", False, "없음")
            return
        head = old[-1]["content"].split("\n")[0][:30]
        wrap = page.locator(".msg-wrap", has_text=head).last
        for _ in range(30):      # 오래된 글은 '앞의 이야기 더 보기'를 눌러야 나온다
            if wrap.count() or not page.locator("button.older").count():
                break
            page.locator("button.older").click()
            page.wait_for_timeout(1200)
        shown = wrap.count() > 0
        if shown:
            wrap.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
        ok("카드 값 없이 글로 저장된 예전 정리는 글 그대로 보인다", shown and wrap.locator(".usage-card").count() == 0 and "기억" in wrap.inner_text(), wrap.inner_text()[:120].replace("\n", " / ") if shown else "화면에 없음")
        page.screenshot(path=str(out / "s1-usage-old-text.png"))
        return
    card = page.locator(".usage-card")
    try:
        card.wait_for(timeout=120000)
    except Exception:  # noqa: BLE001
        ok("실제 기록으로 정리한 카드가 온다", False, page.locator(".msgs").inner_text()[-300:])
        return
    page.wait_for_timeout(1500)
    meta = next(m["meta"] for m in messages(page) if (m.get("meta") or {}).get("kind") == "usage_summary" and (m["meta"].get("card")))
    c = meta["card"]
    t = " ".join(card.inner_text().split())
    shape = {"made": c["made"], "kinds": c.get("kinds"), "schools": len(c["schools"]), "folders": len(c["folders"]), "size": c.get("size"), "rhythm": bool(c.get("rhythm")),
             "layout": len(c.get("layout") or []), "later": c["later"]}
    same = (f"{c['made']}개를 보고 정리했어요" in t and all(f"{name} {n}개" in t for name, n in c["schools"])
            and (not c.get("size") or f"{c['size']['variant']}문항 변형문제 한 번에" in t)
            and (not c.get("rhythm") or f"작업 {c['rhythm']['total']}건 중 {c['rhythm']['on']}건" in t))
    ok("실제 기록으로 정리한 카드가 오고, 숫자가 서버가 계산해 실어 준 값 그대로다", same, str(shape))
    heads = page.locator(".u-school-head")
    ok("가장 많이 쓴 학교만 펼쳐져 있다", heads.count() == len(c["folders"]) and (heads.count() == 0 or page.locator(".u-school-body").count() == 1), f"학교 {heads.count()}곳")
    over = page.evaluate(OVERFLOW)
    ok("390px 에서 옆으로 넘치지 않는다 (기록 정리 카드)", not over, str(over))
    page.set_viewport_size({"width": 390, "height": 2400})
    page.wait_for_timeout(400)
    card.screenshot(path=str(out / "s1-usage-card.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    card.scroll_into_view_if_needed()
    narrow(page, out, "s1-usage-card-360.png", "기록 정리 카드")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deployed", action="store_true")
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--usage-only", action="store_true", help="사용 기록 정리(카드 또는 예전 글)만 본다")
    ap.add_argument("--reset", action="store_true", help="배포된 서버의 테스트 계정을 초기화하고 처음 로그인한 화면부터 본다(되돌릴 수 없다)")
    ap.add_argument("--out")
    args = ap.parse_args()
    out = Path(args.out or tempfile.mkdtemp(prefix="pa-progress-stage-"))
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")

    from app import materials_fake as fake
    from app.config import settings
    from evals import material_samples as samples

    if STAGE not in settings.supabase_url:
        sys.exit("SUPABASE_URL 이 stage 가 아니에요. 멈춥니다.")
    r = httpx.post(f"{settings.supabase_url}/auth/v1/token", params={"grant_type": "password"}, headers={"apikey": settings.supabase_key},
                   json={"email": email, "password": password}, timeout=20)
    r.raise_for_status()
    head = {"apikey": settings.supabase_key, "authorization": f"Bearer {r.json()['access_token']}"}

    def sources() -> list[dict]:
        return httpx.get(f"{settings.supabase_url}/rest/v1/user_passage_sources", headers=head, timeout=30,
                         params={"select": "id,source_name,total_passages", "source_name": f"eq.{SOURCE_NAME}", "deleted_at": "is.null"}).json()

    def clean() -> None:      # 뚝딱 웹이 묶음을 지울 때와 같이 deleted_at 을 찍는다
        for s in sources():
            httpx.patch(f"{settings.supabase_url}/rest/v1/user_passage_sources", headers=head, timeout=30, params={"id": f"eq.{s['id']}"},
                        json={"deleted_at": datetime.now(timezone.utc).isoformat()})

    base = DEPLOYED if args.deployed else stage.BASE
    app = None if args.deployed else stage.start_app(True)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True)
            page = ctx.new_page()
            login(page, base, email, password)
            status = api(page, "/api/status")
            print(f"  서버: {'배포된 서버' if args.deployed else '이 컴퓨터'} · 모델 {status.get('model') or status.get('llm')}", flush=True)
            if args.deployed and args.reset:      # 기록 정리는 로그인할 때 시작된다. 초기화한 뒤 새 브라우저로 다시 로그인한다
                res = api(page, "/api/demo/reset", "POST")
                ok("테스트 계정을 초기화했다", not (isinstance(res, dict) and res.get("__status")), str(res)[:80])
                ctx.close()
                ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True)
                page = ctx.new_page()
                login(page, base, email, password)
                first_login(page, out)
            usage(page, out, args.deployed and not args.reset)
            if args.deployed and args.reset:      # 새로 고쳐도 카드가 카드로 남아 있다
                page.reload(wait_until="networkidle")
                page.wait_for_timeout(2500)
                ok("새로 고쳐도 정리한 카드가 그대로 있다", page.locator(".usage-card").count() == 1, str(page.locator(".usage-card").count()))
            if args.usage_only:
                b.close()
                sys.exit(report(out))      # 아래 finally 가 정리한 뒤에 끝난다

            # ---------------------------------------------------------------- 자료함에 넣기
            clean()
            api(page, "/api/demo/new-story", "POST")
            page.evaluate(WATCH)
            own = samples.hwpx(["Unit 3. Why Examples Stick", fake.OWN_PASSAGE])
            page.locator("input[data-attach='files']").set_input_files([{"name": "3과 본문.hwpx", "mimeType": "application/octet-stream", "buffer": own}])
            page.locator(".attach-chip[data-state='ready'], .attach-chip[data-state='failed']").first.wait_for(timeout=150000)
            send(page, f"이거 '{SOURCE_NAME}'라는 이름으로 뚝딱 자료함에 넣어 줘")
            appr = page.locator(".card.approval").last
            if not appr.get_by_role("button", name="넣기").count():
                ok("자료함에 넣기 확인 카드가 뜬다", False, last(page)[:200])
            else:
                page.screenshot(path=str(out / "s2a-register-before.png"))
                started = time.time()
                appr.get_by_role("button", name="넣기").click()
                appr.locator(".doing").wait_for(timeout=5000)
                doing = appr.locator(".doing").inner_text()
                ok("누른 직후 승인 카드 안에 진행 줄이 선다", "자료함에 넣는 중…" in doing and "1분쯤 걸려요" in doing and appr.locator(".bar.flow").count() == 1, doing.replace("\n", " / "))
                page.screenshot(path=str(out / "s2b-register-pressed.png"))
                said = page.locator(".msg.assistant .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요")
                said.wait_for(timeout=10000)
                page.locator(".doing-tag").wait_for(timeout=10000)
                page.wait_for_timeout(400)
                ok("뚝딱이 말풍선 하나로 알리고, 캐릭터가 일하는 자세에 꼬리표가 붙는다", said.count() == 1 and mood(page) == "work" and tag(page) == "자료함에 넣는 중",
                   f"{said.inner_text()} / {mood(page)} / {tag(page)} · 누른 지 {round(time.time() - started, 1)}초")
                over = page.evaluate(OVERFLOW)
                ok("390px 에서 옆으로 넘치지 않는다 (실행 중)", not over, str(over))
                page.screenshot(path=str(out / "s2c-register-running.png"))

                # 도는 동안 실제로 묻는다
                send(page, "방금 맡긴 자료함에 넣기 다 됐어요?", wait=False)
                page.wait_for_timeout(1500)
                during = {"dots": page.locator(".bubble.typing").count(), "tag": tag(page), "doing": appr.locator(".doing").count()}
                page.screenshot(path=str(out / "s2d-register-asked.png"))
                page.locator(".composer[data-busy='0']").wait_for(timeout=240000)
                page.wait_for_timeout(600)
                answer = last(page)
                state = next((a["status"] for a in api(page, "/api/approvals") if a.get("tool") == "tukddak_register_passage"), None)
                print(f"  물음 \"다 됐어요?\"에 대한 답(그때 승인 상태 {state}, 누른 지 {round(time.time() - started, 1)}초): {answer!r}", flush=True)
                ok("도는 동안 다른 말을 보내도 꼬리표와 진행 줄이 그대로다", during["tag"] == "자료함에 넣는 중" and during["doing"] == 1, str(during))
                if state == "executing":
                    ok("도는 동안 됐는지 물으면 아직 하고 있다고 답한다(끝났다고 하지 않는다)", any(w in answer for w in STILL) and "넣었어요" not in answer, answer[:200].replace("\n", " / "))
                    page.screenshot(path=str(out / "s2e-register-answered.png"))
                    page.reload(wait_until="networkidle")
                    try:
                        page.locator(".card.approval .doing").wait_for(timeout=8000)
                        ok("새로 고쳐도 진행 줄, 꼬리표, 뚝딱의 말이 그대로다", tag(page) == "자료함에 넣는 중"
                           and page.locator(".msg.assistant .bubble", has_text="그동안 다른 것을 부탁하셔도 돼요").count() >= 1, str(tag(page)))
                        page.wait_for_timeout(500)
                        page.screenshot(path=str(out / "s2f-register-after-reload.png"))
                    except Exception:  # noqa: BLE001
                        print("  새로 고친 사이에 넣기가 끝났어요(새로 고친 뒤의 화면은 보지 못했어요)", flush=True)
                    page.evaluate(WATCH)
                else:
                    print("  답이 오기 전에 넣기가 끝났어요(도는 동안의 답으로 보지 않는다)", flush=True)
                page.wait_for_function("() => document.body.innerText.includes('넣었어요') && !document.querySelector('.card.approval .doing')", timeout=240000)
                took = round(time.time() - started, 1)
                page.wait_for_timeout(700)
                seen = page.evaluate("() => window.__seen.moods")
                got = sources()
                ok("끝나면 꼬리표와 진행 줄을 거두고 결과가 대화에 남는다(stage 자료함에 묶음이 생겼다)", tag(page) is None and len(got) == 1, f"{took}초 · 표정 {seen} · 묶음 {len(got)}")
                page.screenshot(path=str(out / "s2g-register-done.png"))
                narrow(page, out, "s2g-register-done-360.png", "끝난 뒤")
                clean()
                ok("시험용 묶음을 지웠다", sources() == [])

            # ---------------------------------------------------------------- 금방 끝나는 일: 일정을 넣었다가 지운다
            api(page, "/api/demo/new-story", "POST")
            page.wait_for_timeout(3000)
            send(page, "내일 오후 3시에 '진행 표시 확인용' 일정 하나 넣어 줘")
            send(page, "방금 넣은 '진행 표시 확인용' 일정 지워 줘")
            quick = page.locator(".card.approval.pending").last
            if not quick.count():
                ok("일정 지우기 확인 카드가 뜬다", False, last(page)[:200])
            else:
                before = [(m.get("meta") or {}).get("kind") for m in messages(page)].count("approval_started")
                page.evaluate(WATCH)
                quick.locator("button.pill.black").click()
                page.wait_for_timeout(150)
                page.screenshot(path=str(out / "s3a-quick-pressed.png"))
                page.wait_for_function("() => !document.querySelector('.card.approval.pending') && !document.querySelector('.card.approval .state .spin')", timeout=60000)
                page.wait_for_timeout(3500)
                s = page.evaluate("() => window.__seen")
                after = [(m.get("meta") or {}).get("kind") for m in messages(page)].count("approval_started")
                ok("금방 끝나는 일은 카드의 상태 줄에만 돌아가는 표시가 나오고, 뚝딱의 말·꼬리표·막대가 없다", s["spin"] >= 1 and s["doing"] == 0 and s["tag"] == 0 and after == before, f"{s} · 말 {before}→{after}")
                page.screenshot(path=str(out / "s3b-quick-done.png"))

            # ---------------------------------------------------------------- 작업 카드로 넘어가는 일
            if args.generate:
                api(page, "/api/demo/new-story", "POST")
                page.wait_for_timeout(3000)
                send(page, "2026년 9월 고2 모의고사 21번으로 변형문제 1문제만 만들어 줘")
                gen = page.locator(".card.approval.pending").last
                if not gen.count() or not gen.get_by_role("button", name="만들기").count():
                    ok("만들기 확인 카드가 뜬다", False, last(page)[:300])
                else:
                    page.evaluate(WATCH)
                    gen.get_by_role("button", name="만들기").click()
                    task = page.locator(".task-card.running")
                    task.wait_for(timeout=60000)
                    page.wait_for_function("() => /만드는 중 · \\d+%/.test(document.querySelector('.doing-tag')?.innerText || '')", timeout=30000)
                    s = page.evaluate("() => window.__seen")
                    ok("작업 카드로 넘어갈 때 '다 됐어요'를 짓지 않고, 작업 카드와 꼬리표가 같은 진행 표시를 쓴다", "done" not in s["moods"] and task.locator(".doing .bar").count() == 1,
                       f"{s['moods']} / {tag(page)} / {task.locator('.doing').inner_text()[:80]!r}")
                    over = page.evaluate(OVERFLOW)
                    ok("390px 에서 옆으로 넘치지 않는다 (작업 카드)", not over, str(over))
                    page.screenshot(path=str(out / "s4a-task-running.png"))
                    # 만들기가 도는 동안 자료함에 넣기를 더 맡긴다. 꼬리표는 먼저 시작한 만들기를 적고 뒤의 수만 는다(만들기가 먼저 끝나면 보지 못한다)
                    page.locator("input[data-attach='files']").set_input_files([{"name": "3과 본문.hwpx", "mimeType": "application/octet-stream", "buffer": own}])
                    page.locator(".attach-chip[data-state='ready'], .attach-chip[data-state='failed']").first.wait_for(timeout=150000)
                    send(page, f"이거 '{SOURCE_NAME}'라는 이름으로 뚝딱 자료함에 넣어 줘")
                    more = page.locator(".card.approval").last
                    if more.get_by_role("button", name="넣기").count() and page.locator(".task-card.running").count():
                        more.get_by_role("button", name="넣기").click()
                        try:
                            page.wait_for_function("() => (document.querySelector('.doing-tag')?.innerText || '').includes('외 1건')", timeout=8000)
                            page.wait_for_timeout(600)      # 캐릭터가 자세를 바꾸는 동안을 기다린다
                            ok("두 가지가 함께 돌면 꼬리표에 먼저 시작한 일을 적고 나머지는 수로 세며, 캐릭터는 일하는 자세다",
                               (tag(page) or "").startswith("자료 만드는 중 · ") and mood(page) == "work", f"{tag(page)} / {mood(page)}")
                            page.screenshot(path=str(out / "s4c-two-jobs.png"))
                            page.locator(".tabbar button").nth(2).click()
                            page.wait_for_timeout(1200)
                            page.screenshot(path=str(out / "s4d-inbox-doing.png"))
                            print(f"  맡긴 일 화면: {' / '.join(page.locator('.view').last.inner_text().split(chr(10))[:12])}", flush=True)
                            page.locator(".tabbar button").nth(0).click()
                        except Exception:  # noqa: BLE001
                            print(f"  두 가지가 함께 도는 화면은 보지 못했어요(하나가 먼저 끝났어요): {tag(page)}", flush=True)
                    else:
                        print("  넣기를 맡기기 전에 만들기가 끝났어요(두 가지가 함께 도는 화면은 보지 못했어요)", flush=True)
                    page.wait_for_function("() => !document.querySelector('.task-card.running') && !document.querySelector('.doing-tag')", timeout=420000)
                    page.wait_for_timeout(800)
                    s = page.evaluate("() => window.__seen")
                    ok("만들기가 끝나면 '다 됐어요'를 짓고 꼬리표를 거둔다", "done" in s["moods"] or "fail" in s["moods"], str(s["moods"]))
                    page.screenshot(path=str(out / "s4b-task-done.png"))
            b.close()
    finally:
        try:
            clean()
        except Exception as e:  # noqa: BLE001
            print(f"  시험용 묶음을 지우지 못했어요: {type(e).__name__}", flush=True)
        if app:
            os.killpg(app.pid, 15)
    sys.exit(report(out))


def report(out: Path) -> int:
    """통과한 수와 실패한 항목을 적고, 종료 코드를 돌려준다(하나라도 실패했으면 1)."""
    failed = [n for n, p, _ in results if not p]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else "") + f"\n화면: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    main()
