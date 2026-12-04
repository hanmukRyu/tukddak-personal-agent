"""기출 한 부로 하는 학교 세팅을 실제 화면(휴대폰 크기)에서 처음부터 끝까지 눌러 보고, 장면마다 캡처한다.

대화 모델은 실제 모델이다. 뚝딱은 두 가지로 돌릴 수 있다.
  흉내 서버(기본)   처음 쓰는 선생님의 첫 화면, 본 흐름, 잘 안 되는 경우 네 가지를 모두 본다. 분석 결과는 흉내 서버가 정해 둔 것이다
  stage             --stage-token-file 을 주면 뚝딱 stage 의 테스트 계정으로 돌린다. 실제로 기출을 올리고 폴더를 만든다(크레딧은 들지 않는다)

시험지는 지어낸 것이다(--exam-dir 의 PDF 와 쪽별 사진. evals/exam_setup_papers.py 로 만든다). 결과는 docs/demo/exam-setup/<label>/ 에 PNG 와 results.json 으로 남는다.

    .venv/bin/python -m evals.exam_setup_check --exam-dir <시험지 폴더>
    .venv/bin/python -m evals.exam_setup_check --exam-dir <시험지 폴더> --stage-token-file <토큰 파일> --env-file <.env> --only main later
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

BUTTON = "학교 기출 한 부로 우리 학교 세팅해 줘"
results: list[dict] = []


def note(name: str, seen: str, ok: bool | None = None) -> None:
    results.append({"name": name, "seen": seen, "ok": ok})
    print(("확인 " if ok is None else "통과 " if ok else "문제 ") + name + " — " + seen, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exam-dir", required=True, help="지어낸 시험지가 든 폴더(hanbit2_final.pdf 등)")
    ap.add_argument("--stage-token-file", help="뚝딱 stage 접근 토큰이 든 파일. 주면 흉내 서버 대신 stage 에 잇는다")
    ap.add_argument("--env-file", help="모델 키와 뚝딱 주소가 든 .env(저장소의 .env 를 읽지 못할 때)")
    ap.add_argument("--only", nargs="*", help="돌릴 장면: cold main later noschool mixed partial weak")
    ap.add_argument("--label", default=None)
    ap.add_argument("--port", type=int, default=8893)
    ap.add_argument("--web-port", type=int, default=5183)
    ap.add_argument("--model", default=os.getenv("PA_UI_MODEL", "gpt-6.1-terra"))
    ap.add_argument("--main-file", default=None, help="본 흐름에 쓸 시험지 파일 이름")
    ap.add_argument("--ask", default=None, help="나중에 범위만 말할 때의 말")
    ap.add_argument("--weak-file", default="hanbit2_mid_small.pdf", help="근거가 약한 경우에 쓸 시험지 파일 이름")
    args = ap.parse_args()
    if args.env_file:
        from dotenv import load_dotenv

        load_dotenv(args.env_file)
    stage = bool(args.stage_token_file)
    label = args.label or ("stage" if stage else "stub")
    os.environ["API_PORT"], os.environ["WEB_PORT"] = str(args.port), str(args.web_port)      # scripts/ui.py 가 읽는다
    os.environ.setdefault("EXAM_SETUP_POLL_SEC", "3" if stage else "1")
    shots = ROOT.parent / "docs" / "demo" / "exam-setup" / label
    shots.mkdir(parents=True, exist_ok=True)
    exams = Path(args.exam_dir)
    want = set(args.only or (["main", "later", "noschool", "mixed", "weak"] if stage else ["cold", "main", "later", "noschool", "mixed", "partial", "weak"]))

    from playwright.sync_api import sync_playwright

    import ui
    from evals.run import start_server
    from evals.tukddak_stub import EXAM_TYPES, EXAM_TYPES_SMALL, NEWBIE, TEACHER, serve

    world = None
    if stage:
        url = os.getenv("SUPABASE_URL") or ""
        assert "stqhhbefqkxconbabpmv" in url, "SUPABASE_URL 이 stage 가 아니에요. production 으로는 돌리지 않는다"
        os.environ.update(TUKDDAK_DEV_TOKEN=Path(args.stage_token_file).read_text().strip(), REQUIRE_LOGIN="")
        server = start_server(args.model, None, args.port, None)
    else:
        _, world = serve(args.port + 1000)
        token = world.issue(TEACHER, ttl=86400)["access_token"]
        server = start_server(args.model, None, args.port, {"url": f"http://localhost:{args.port + 1000}", "token": token})
    web = subprocess.Popen(["npm", "run", "dev"], cwd=ROOT.parent / "frontend", env={**os.environ, "API_PORT": str(args.port), "WEB_PORT": str(args.web_port)},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    api = httpx.Client(base_url=f"http://localhost:{args.port}", timeout=180)

    def fresh(alias: str | None = None, **knobs) -> None:
        """이 앱의 기록을 비운다. 흉내 서버면 뚝딱의 세계도 처음으로 돌린다(stage 의 계정은 그대로다)."""
        if world is not None:
            world.reset(alias=alias, off=False, **{"exam_sec": 5, **knobs})      # 진행 카드가 보이게 추출과 분석을 5초씩 걸리게 한다
        api.post("/api/demo/reset", json={"events": []})
        api.post("/api/usage/refresh")
        for _ in range(80):
            if (api.get("/api/usage").json() or {}).get("state"):
                break
            time.sleep(0.5)

    def tasks(kind: str = "exam_setup") -> list[dict]:
        return [t for t in api.get("/api/tasks").json() if t["kind"] == kind]

    def wait_task(until, timeout: float) -> dict | None:
        end = time.time() + timeout
        while time.time() < end:
            t = (tasks() or [None])[0]
            if t and until(t):
                return t
            time.sleep(2)
        return (tasks() or [None])[0]

    try:
        for _ in range(80):
            try:
                if httpx.get(f"http://localhost:{args.web_port}", timeout=2).status_code == 200:
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_context(**ui.MOBILE).new_page()

            def shot(name: str, full: bool = False) -> None:
                page.wait_for_timeout(700)
                page.screenshot(path=str(shots / f"{name}.png"), full_page=full)

            def card_shot(name: str, selector: str) -> None:
                """카드 하나를 통째로 찍는다(화면보다 길 수 있다)."""
                el = page.locator(selector).last
                if el.count():
                    el.scroll_into_view_if_needed()
                    hide = "document.querySelectorAll('.composer, .tabbar').forEach((n) => { n.style.visibility = '%s' })"      # 입력창과 아래 막대가 카드를 가리지 않게
                    page.evaluate(hide % "hidden")
                    page.wait_for_timeout(400)
                    el.screenshot(path=str(shots / f"{name}.png"))
                    page.evaluate(hide % "")

            def open_app() -> None:
                page.goto(f"http://localhost:{args.web_port}")
                page.wait_for_selector(".composer textarea", timeout=30000)
                page.wait_for_timeout(1500)

            def send(text: str, *files: str, timeout: int = 240_000) -> str:
                """파일을 붙이고(있으면) 한마디 보낸 뒤 답이 끝날 때까지 기다린다. 마지막 답의 글을 돌려준다."""
                if files:
                    page.set_input_files("input[data-attach='files']", [str(exams / f) for f in files])
                    page.wait_for_function(
                        "(n) => { const c = [...document.querySelectorAll('.attach-chip')]; return c.length >= n && c.every(x => x.dataset.state === 'ready' || x.dataset.state === 'failed') }",
                        arg=len(files), timeout=timeout)
                ui.say(page, text, timeout=timeout)
                return page.locator(".msg.assistant").last.inner_text()

            def approval() -> dict | None:
                got = [a for a in api.get("/api/approvals").json() if a["status"] == "pending" and a["tool"] == "tukddak_exam_setup"]
                return got[0] if got else None

            def rows_of(a: dict | None) -> dict:
                return dict(a["rows"]) if a else {}

            def press_start() -> None:
                page.locator(".card.approval").filter(has=page.locator(".card-actions button:not([disabled])")).last.locator(".card-actions button").last.click()
                try:      # 폴더를 잡고 기출을 올린 뒤에 진행 카드가 뜬다(stage 에서는 몇 초 넘게 걸린다)
                    page.locator(".card.task-card").last.wait_for(timeout=90000)
                except Exception:  # noqa: BLE001
                    pass
                page.wait_for_timeout(2500)

            def finish(name: str, timeout: float) -> dict | None:
                """분석이 끝나거나 선생님의 답을 기다릴 때까지 지켜본다."""
                t = wait_task(lambda t: t["status"] not in ("queued", "running") or (t.get("input") or {}).get("phase") == "consent", timeout)
                page.wait_for_timeout(5000)      # 화면이 알림을 받아 그릴 때까지
                return t

            def setups() -> list[dict]:
                return api.get("/api/exam-setups").json()

            def describe(s: dict) -> str:
                on = [f"{t['label']} {t['count']}" for t in s["types"] if t["on"]]
                off = [f"{t['label']} {t['count']}" for t in s["types"] if not t["on"]]
                return (f"{s['folder']} · {s['basis']} · 난이도 {s['difficulties']} (가늠 {s['difficulty_counts']}) · 켠 유형 {len(on)}가지 {on}"
                        + (f" · 꺼 둔 유형 {off}" if off else "") + (f" · 만들지 않는 유형 {s['unsupported']}" if s["unsupported"] else "") + (f" · 주의 {s['warnings']}" if s["warnings"] else ""))

            main_file = args.main_file or "hanbit2_final.pdf"

            # ---- 처음 쓰는 선생님: 첫 화면의 권유, 누르면 기출을 보내 달라고 안내한다 (흉내 서버만: stage 의 테스트 계정은 폴더가 많다)
            if "cold" in want and not stage:
                fresh(NEWBIE)
                for _ in range(60):      # 뒤에서 첫 화면을 고를 때까지
                    if BUTTON in [i["text"] for i in api.get("/api/starters").json()["items"]]:
                        break
                    time.sleep(1)
                open_app()
                try:      # 첫인사가 한 줄씩 다 적힌 뒤에 버튼이 나온다
                    page.locator(".welcome .starters button", has_text=BUTTON).first.wait_for(timeout=40000)
                except Exception:  # noqa: BLE001
                    pass
                shot("cold-1-first-screen")
                items = [i["text"] for i in api.get("/api/starters").json()["items"]]
                on_screen = page.locator(".welcome .starters button").all_inner_texts()
                note("폴더도 기록도 없는 선생님의 첫 화면에 권유가 보인다", f"서버가 고른 것 {items} · 화면의 버튼 {on_screen}", BUTTON in items and any(BUTTON in b for b in on_screen))
                btn = page.locator(".welcome .starters button", has_text=BUTTON)
                if btn.count():
                    btn.first.click()
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '1'", timeout=8000)
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=180_000)
                    page.wait_for_timeout(1200)
                    said = page.locator(".msg.assistant").last.inner_text()
                    shot("cold-2-pressed")
                    note("누르면 비서가 기출을 보내 달라고 바로 안내한다", said[:260], ("PDF" in said or "사진" in said) and "?" not in said.replace("보내 주실래요?", ""))

            # ---- 본 흐름: 기출을 올린다 → 확인 카드 → 맞아요, 시작 → 진행 → 먼저 기억 → 세팅 카드 → 이어서 할 일
            if "main" in want:
                if "cold" not in want or stage:
                    fresh(None if stage else NEWBIE)
                    open_app()
                said = send("우리 학교 지난 기말고사 기출이야. 세팅 좀 도와줘", main_file)
                a = approval()
                shot("main-1-confirm")
                card_shot("main-1-confirm-card", ".card.approval")
                note("기출을 올리면 확인 카드 한 장이 뜬다", f"답: {said[:160]!r} · 카드: {rows_of(a)}", bool(a))
                note("확인 카드를 누르기 전에는 아무것도 하지 않았다", f"진행 중인 분석 {len(tasks())}건, 기억 {len(setups())}건", not tasks() and not setups())
                if a:
                    page.locator(".card.approval .card-actions button").first.click()      # 고치기
                    page.wait_for_timeout(600)
                    card_shot("main-2-fix-form", ".card.approval")
                    note("'고치기'를 누르면 카드 안에서 학교·학년·시험을 고칠 수 있다", page.locator(".setup-fix").inner_text().replace("\n", " ")[:200], page.locator(".setup-fix").count() == 1)
                    page.locator(".setup-fix .card-actions button").first.click()          # 닫기
                    press_start()
                    shot("main-3-progress")
                    note("'맞아요, 시작'을 누르면 폴더를 잡고 진행 카드가 뜬다", page.locator(".card.task-card").last.inner_text().replace("\n", " ")[:160] if page.locator(".card.task-card").count() else "(진행 카드 없음)",
                         page.locator(".card.task-card").count() > 0)
                    started = time.time()
                    t = finish("main", 1500 if stage else 120)
                    took = int(time.time() - started)
                    got = setups()
                    note("분석이 끝나면 아무것도 누르지 않아도 기억이 남는다", f"{took}초 걸림 · 작업 {t and t['status']} · " + (describe(got[0]) if got else "기억 없음"), bool(got) and bool(t) and t["status"] == "done")
                    shot("main-4-done")
                    card_shot("main-4-setup-card", ".card.setup-card")
                    card_shot("main-5-next-card", ".card.choices-card")
                    body = page.inner_text("body")
                    order = [body.find(x) for x in ("분석 결과를 기억해 뒀어요", "세팅으로 기억했어요", "이어서 할 일")]
                    note("화면의 순서: 기억했다는 알림 → 세팅 카드 → 이어서 할 일", f"글자 위치 {order}", all(i >= 0 for i in order) and order == sorted(order))
                    # 대화를 닫았다가 다시 연다
                    page.goto("about:blank")
                    open_app()
                    again = setups()
                    shot("main-6-reopened")
                    note("대화를 닫았다 다시 열어도 기억이 그대로다", describe(again[0]) if again else "기억 없음", bool(again) and again == got)
                    if not stage:
                        api.post("/api/usage/refresh")
                        time.sleep(6)
                        items = [i["text"] for i in api.get("/api/starters").json()["items"]]
                        note("세팅이 된 뒤에는 첫 화면의 권유가 보이지 않는다", str(items), BUTTON not in items)

            # ---- 며칠 뒤: 범위만 말한다 → 기억한 유형과 난이도가 채워진 만들기 확인 카드
            if "later" in want:
                ui.new_story(page)
                ask = args.ask or "한빛고 2학년 9월 모의고사 29~34번으로 변형문제 만들어 줘"
                said = send(ask)
                gen = [x for x in api.get("/api/approvals").json() if x["status"] == "pending" and x["tool"] == "tukddak_generate"]
                shot("later-1-make-card")
                card_shot("later-1-make-card-only", ".card.approval")
                rows = dict(gen[0]["rows"]) if gen else {}
                note("범위만 말하면 기억한 유형과 난이도가 채워진 만들기 확인 카드가 뜬다", f"답: {said[:200]!r} · 카드: {rows}",
                     bool(gen) and "기출로 정한 세팅" in rows.get("난이도", "") and "기출로 정한 세팅" in rows.get("유형", ""))
                if gen:      # 확인만 한다. 만들지는 않는다(크레딧을 쓰지 않는다)
                    api.post(f"/api/approvals/{gen[0]['id']}/reject")

            # ---- 학교 이름을 못 읽었을 때: 짐작하지 않고 묻는다
            if "noschool" in want:
                fresh(None if stage else NEWBIE)
                open_app()
                said = send("이 기출로 세팅해 줘", "noschool.pdf")
                shot("noschool-1-asks")
                note("머리말에 학교 이름이 없으면 짐작하지 않고 묻는다", f"답: {said[:220]!r} · 확인 카드 {'있음' if approval() else '없음'}", approval() is None and "학교" in said)
                said = send("한빛고등학교야")
                a = approval()
                shot("noschool-2-card")
                note("학교를 말하면 뚝딱의 학교 목록에서 찾아 확인 카드를 띄운다", f"답: {said[:160]!r} · 카드: {rows_of(a)}", bool(a) and rows_of(a).get("학교", "").startswith("한빛고등학교"))
                if a:
                    api.post(f"/api/approvals/{a['id']}/reject")

            # ---- 한 번에 여러 학년: 고르는 카드 → 한 학년씩
            if "mixed" in want:
                fresh(None if stage else NEWBIE)
                open_app()
                said = send("우리 학교 지난 기말 기출들이야", "hanbit1_final_p1.jpg", "hanbit2_final_p1.jpg", "hanbit2_final_p2.jpg")
                shot("mixed-1-choose")
                card_shot("mixed-1-choose-card", ".card.choices-card")
                choices = page.locator(".card.choices-card").last.inner_text().replace("\n", " ") if page.locator(".card.choices-card").count() else ""
                note("학년이 다른 시험지가 섞이면 어느 학년부터 할지 고르는 카드가 뜬다", f"답: {said[:200]!r} · 카드: {choices[:200]!r}", "어느 학년부터" in choices and approval() is None)
                pick = page.locator(".card.choices-card button", has_text="2학년부터")
                if pick.count():
                    pick.last.click()
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '1'", timeout=8000)
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=240_000)
                    page.wait_for_timeout(1500)
                    a = approval()
                    shot("mixed-2-card")
                    note("학년을 고르면 그 학년의 사진만으로 확인 카드가 뜬다", f"카드: {rows_of(a)}", bool(a) and rows_of(a).get("학년") == "2학년" and "사진" in rows_of(a).get("자료", ""))
                    if a:
                        api.post(f"/api/approvals/{a['id']}/reject")

            # ---- 일부만 읽혔을 때: 선생님이 정한다 (흉내 서버만: stage 에서는 일부만 읽히게 만들 수 없다)
            if "partial" in want and not stage:
                fresh(NEWBIE, exam_missing=[15, 16, 17, 18])
                open_app()
                send("우리 학교 기출이야. 세팅해 줘", main_file)
                if approval():
                    press_start()
                    t = finish("partial", 120)
                    shot("partial-1-asks")
                    card_shot("partial-1-card", ".card.choices-card")
                    text = page.locator(".msg.assistant").last.inner_text().replace("\n", " ")
                    note("일부만 읽히면 멈춰서 어떻게 할지 묻는다", f"{text[:260]!r} · 기억 {len(setups())}건", bool(t) and (t.get("input") or {}).get("phase") == "consent" and not setups())
                    page.locator(".card.choices-card button", has_text="문항으로 진행").last.click()
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '1'", timeout=8000)
                    page.wait_for_function("() => document.querySelector('.composer')?.dataset.busy === '0'", timeout=240_000)
                    finish("partial", 120)
                    got = setups()
                    shot("partial-2-done")
                    card_shot("partial-2-setup-card", ".card.setup-card")
                    note("읽힌 문항으로 진행하면 그 기준이라고 적어 기억한다", describe(got[0]) if got else "기억 없음", bool(got) and "읽힌" in got[0]["basis"] and bool(got[0]["warnings"]))

            # ---- 기출이 한 부뿐이라 근거가 약할 때: 좁히지 않고 모두 켠다
            if "weak" in want:
                fresh(None if stage else NEWBIE, **({} if stage else {"exam_types": EXAM_TYPES_SMALL}))
                open_app()
                send("우리 학교 중간고사 기출이야. 세팅해 줘", args.weak_file)
                if approval():
                    press_start()
                    t = finish("weak", 1500 if stage else 120)
                    got = setups()
                    weak = [s for s in got if s["weak"]]
                    shot("weak-1-done")
                    card_shot("weak-1-setup-card", ".card.setup-card")
                    note("근거가 약하면 유형을 좁히지 않고 모두 켠 채 그렇다고 알린다", (describe(weak[0]) if weak else f"작업 {t and t['status']} · " + "; ".join(describe(s) for s in got)) or "기억 없음",
                         bool(weak) and all(x["on"] for x in weak[0]["types"]) and bool(weak[0]["warnings"]))
                else:
                    note("근거가 약한 경우", "확인 카드가 뜨지 않았다: " + page.locator(".msg.assistant").last.inner_text()[:200], False)
            if world is not None:
                world.exam_types = EXAM_TYPES
            browser.close()
    finally:
        (shots / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
        for p in (server, web):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
