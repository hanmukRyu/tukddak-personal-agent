"""채팅에서 동형모의고사 만들기를 실제 브라우저(휴대폰 크기)로 처음부터 끝까지 확인한다.

뚝딱 대신 이 스크립트가 띄운 흉내 서버(evals/tukddak_stub.py)를 쓰므로 실제 계정이 필요 없고 크레딧이 나가지 않는다.
대화 모델도 가짜(규칙)라서, 여기서 보는 것은 말솜씨가 아니라 흐름이다. 실제 뚝딱 stage 에서는 억지로 만들 수 없는 경우
(일부 문항을 못 만든 경우, 크레딧이 모자란 경우)까지 화면으로 본다.

    .venv/bin/python scripts/mockexam_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
    PA_CHECK_PORT=8797 PA_CHECK_STUB_PORT=8798 .venv/bin/python scripts/mockexam_flow_check.py
확인하는 것: 기출이 없을 때의 안내 → 기출을 보내 분석이 끝나면 확인 카드가 이어진다 → 카드 안에서 유형별 문항 수와 난이도를 고친다 →
시험이 가까운 학교의 제안 카드(누르면 확인 카드만 뜬다) → 만들기, 진행, 결과, 문항 넘겨 보기, 파일 받기(PDF, 한글, 학교 시험지 양식 PDF) →
일부 문항을 못 만들었을 때의 환불 → 그만하기 → 크레딧이 모자랄 때 고르는 카드.
화면은 docs/demo/mock-exam/fake/ 에 남는다.
"""

from __future__ import annotations

import base64
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals import material_samples as samples  # noqa: E402
from evals.tukddak_stub import TEACHER, serve  # noqa: E402

APP, STUB = int(os.getenv("PA_CHECK_PORT", "8797")), int(os.getenv("PA_CHECK_STUB_PORT", "8798"))
PG = "agent@localhost:55432"
BASE = f"http://localhost:{APP}"
SHOTS = ROOT.parent / "docs" / "demo" / "mock-exam" / "fake"
LOG = "/tmp/pa-mockexam-check.log"
EXAM = "뚝딱고등학교_2학년_2026학년도_1학기_기말고사_영어_기출.jpg"      # 가짜 모델은 사진의 머리말을 파일 이름에서 읽는다
ITEM = [{"number": "1", "instruction": "다음 글의 주제로 가장 적절한 것은?", "passage": "A " * 60, "choices": ["① a", "② b"]}]
results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""), flush=True)


def start_app() -> subprocess.Popen:
    for pid in subprocess.run(["lsof", "-ti", f"tcp:{APP}"], capture_output=True, text=True).stdout.split():
        subprocess.run(["kill", "-9", pid], check=False)       # 이 포트의 서버만 내린다
    db = f"agent_eval_{APP}"
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in (db, f"{db}_dbos"):
            c.execute(text(f'drop database if exists "{name}" with (force)'))     # 매번 빈 DB 에서 시작한다
        c.execute(text(f'create database "{db}"'))
    env = {**os.environ, "REQUIRE_LOGIN": "1", "SUPABASE_URL": f"http://localhost:{STUB}", "SUPABASE_PUBLISHABLE_KEY": "stub-key",
           "LOGIN_ALLOWED_EMAILS": "", "LLM_PROVIDER": "fake", "BROWSER_MODE": "fake", "PUBLIC_BASE_URL": BASE,
           "TOKEN_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(), "TUKDDAK_WEB_URL": f"http://localhost:{STUB}",
           "GENERATION_POLL_SEC": "0.5", "EXAM_SETUP_POLL_SEC": "0.3", "USAGE_ANALYSIS": "0", "STARTERS": "0",
           "GENERATION_REFUND_WAIT_SEC": "3", "TUKDDAK_DEV_TOKEN": "", "WELCOME_AWAY_MIN": "0",
           "DATABASE_URL": f"postgresql+psycopg://{PG}/{db}", "DBOS_SYSTEM_DATABASE_URL": f"postgresql://{PG}/{db}_dbos"}
    p = subprocess.Popen([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", str(APP)], cwd=ROOT, env=env,
                         stdout=open(LOG, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(80):
        try:
            if httpx.get(f"{BASE}/api/auth/config", timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    raise RuntimeError(f"서버가 뜨지 않았어요 ({LOG})")


def login(page: Page, email: str) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.get_by_role("button", name="이메일로 로그인").click()
    page.fill("#login-email", email)
    page.fill("#login-password", "right-password")
    page.get_by_role("button", name="로그인", exact=True).click()
    page.locator(".welcome-talk").wait_for()
    page.locator(".welcome > small").wait_for(timeout=15000)      # 인사를 다 썼다


def say(page: Page, text: str) -> None:
    page.locator("textarea").fill(text)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=5000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=60000)
    page.wait_for_timeout(500)


def tab(page: Page, label: str) -> None:
    page.get_by_role("navigation", name="화면 이동").get_by_role("button", name=label).click()


def new_story(page: Page) -> None:
    """다음 말을 새 이야기로 시작하게 하고 대화 탭을 다시 연다(가짜 모델로 흐름을 검사하려고 이번 한 번만 새 이야기로 정해 둔다)."""
    page.request.post(f"{BASE}/api/demo/new-story")
    tab(page, "나")
    tab(page, "대화")
    page.locator(".welcome-talk").wait_for()


def tasks(page: Page, kind: str = "generation") -> list[dict]:
    return [t for t in page.request.get(f"{BASE}/api/tasks").json() if t["kind"] == kind]


def wait_done(page: Page, n: int, kind: str = "generation", timeout: float = 90) -> dict:
    """n 번째로 맡긴 일이 끝날 때까지 기다린다."""
    end = time.time() + timeout
    while time.time() < end:
        ts = tasks(page, kind)
        if len(ts) >= n and ts[0]["status"] not in ("queued", "running"):
            page.wait_for_timeout(3500)      # 화면이 결과 카드를 그릴 시간(대화는 3초마다 새로 읽는다)
            return ts[0]
        time.sleep(0.4)
    raise AssertionError("맡긴 일이 시간 안에 끝나지 않았어요")


def download(page: Page, button) -> tuple[bytes, str]:
    with page.expect_download(timeout=90000) as dl:
        button.click()
    return Path(dl.value.path()).read_bytes(), dl.value.suggested_filename


def shot(page: Page, name: str, bottom: bool = True) -> None:
    if bottom:
        page.evaluate("() => { const s = document.querySelector('.msgs'); if (s) s.scrollTop = s.scrollHeight }")
    page.wait_for_timeout(500)
    page.screenshot(path=str(SHOTS / name))


def money(world, charge: str) -> tuple[int, int]:
    rows = [r for r in world.ledger if r["id"] == charge or r["reference_id"] == charge]
    return -int(sum(r["amount"] for r in rows if r["type"] == "use")), int(sum(r["amount"] for r in rows if r["type"] == "refund"))


def mock_tasks(world) -> list[dict]:
    return [t for t in world.background_tasks if t["task_type"] == "SCHOOL_EXAM_MOCK"]


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(STUB)
    world.mock_item_sec = 0.4      # 문항 하나에 0.4초: 진행 카드의 숫자가 오르는 것을 볼 수 있게
    world.mock_paper = {"status": "succeeded", "page_count": 8, "pdf_url": f"http://localhost:{STUB}/school-paper.pdf"}
    app = start_app()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            login(page, "teacher@example.com")
            pending = page.locator(".card.approval.pending")
            msgs = page.locator(".msgs")

            # ---------------------------------------------------------------- 기출이 없을 때 → 기출을 보내면 분석 뒤에 확인 카드가 이어진다
            ok("첫인사가 동형모의고사를 소개한다", "동형모의고사" in page.locator(".welcome-talk").inner_text(), page.locator(".welcome-talk").inner_text())
            say(page, "동형모의고사 만들어 줘")
            body = msgs.inner_text()
            ok("기출이 없으면 확인 카드 없이 기출부터 보내 달라고 한다", pending.count() == 0 and "기출이 없어요" in body and "올려 주시면" in body and mock_tasks(world) == [], body[-300:])
            shot(page, "2-no-exams.png")
            page.locator("input[data-attach='files']").set_input_files([{"name": EXAM, "mimeType": "image/jpeg", "buffer": samples.photo(ITEM)}])
            page.wait_for_function("() => document.querySelectorAll('.attach-chip[data-state=ready]').length >= 1", timeout=60000)
            say(page, "우리 학교 지난 기출이야. 세팅 좀 도와줘")
            pending.wait_for(timeout=30000)
            ok("기출을 보내면 기출 세팅 확인 카드가 뜬다", "맞아요, 시작" in pending.inner_text(), pending.inner_text())
            pending.get_by_role("button", name="맞아요, 시작").click()
            wait_done(page, 1, "exam_setup")
            pending.wait_for(timeout=20000)
            card, body = pending.inner_text(), msgs.inner_text()
            ok("분석이 끝나면 부탁해 둔 동형모의고사의 확인 카드가 바로 이어진다", "600크레딧으로 만들까요?" in card and "부탁하신 동형모의고사는" in body and "이어서 할 일" not in body.split("부탁하신 동형모의고사는")[-1], card)
            ok("확인 카드: 자료, 학교, 기출, 범위, 유형, 난이도, 크레딧과 남는 크레딧, 걸리는 시간", all(w in card for w in (
                "동형모의고사 30문항", "뚝딱고등학교 2학년", "기출 비중대로", "기출 수준", "600 (남는 크레딧 640)", "보통 20~45분 걸려요", "바꾸기", "만들기")), card)
            ok("버튼을 누르기 전에는 아무것도 접수되지 않고 크레딧도 그대로다", mock_tasks(world) == [] and world.balance() == 1240)
            shot(page, "3-card-after-analysis.png")

            # ---------------------------------------------------------------- 카드 안에서 유형별 문항 수와 난이도를 고친다
            pending.get_by_role("button", name="바꾸기").click()
            form = page.locator(".mock-fix")
            form.wait_for()
            first = form.locator(".mock-types li").first
            first.get_by_role("button").first.click()
            first.get_by_role("button").first.click()
            form.get_by_role("button", name="더 어렵게").click()
            ok("주문서에서 고치는 대로 합계와 크레딧이 바뀐다", "모두 28문항 · 560크레딧 · 남는 크레딧 680" in form.inner_text(), form.locator(".mock-total").inner_text())
            page.evaluate("() => document.querySelector('.mock-fix .mock-total').scrollIntoView({block: 'center'})")
            shot(page, "4-order-form.png", bottom=False)
            form.get_by_role("button", name="고친 대로 다시 보기").click()
            page.locator(".card.approval.pending", has_text="560크레딧으로 만들까요?").wait_for(timeout=15000)
            card = pending.inner_text()
            ok("고친 값으로 확인 카드가 다시 뜬다: 28문항, 더 어렵게, 선생님이 고친 값", pending.count() == 1 and all(w in card for w in ("동형모의고사 28문항", "더 어렵게", "선생님이 고친 값", "560 (남는 크레딧 680)")), card)
            shot(page, "4-card-refit.png")
            pending.get_by_role("button", name="바꾸기").click()
            form.get_by_role("button", name="이번에는 만들지 않을게요").click()
            page.get_by_text("동형모의고사는 만들지 않을게요. 만든 것도 차감된 것도 없어요.").wait_for(timeout=10000)
            ok("'이번에는 만들지 않을게요'를 누르면 아무것도 만들지 않는다", pending.count() == 0 and mock_tasks(world) == [] and world.balance() == 1240)

            # ---------------------------------------------------------------- 뚝딱에 올려 둔 기출: 분석하기 전에 어느 기출인지 보여 드리고 여쭌다
            setup_id = page.request.get(f"{BASE}/api/exam-setups").json()[0]["id"]
            page.request.delete(f"{BASE}/api/exam-setups/{setup_id}")      # 비서의 기억에는 없고 뚝딱에만 기출이 있는 선생님(뚝딱 웹에서 올려 둔 경우)
            analyses = lambda: len([1 for _m, p, _b in world.requests if p.endswith("/school-exam/profile/start")])  # noqa: E731
            started = analyses()
            new_story(page)
            say(page, "동형모의고사 만들어 줘")
            pick = page.locator(".choices-card").last
            pick.wait_for(timeout=15000)
            text, body = pick.inner_text(), msgs.inner_text()
            ok("뚝딱에 올려 둔 기출은 분석하기 전에 어느 기출인지 보여 주고 고르게 한다", all(w in text for w in (
                "어느 기출로 할까요?", "학기·시험 종류를 읽지 못했어요", "에 올림", "시험지에 적힌 학교는 한빛고예요", "이 기출로 분석하기", "새 기출 보내기"))
                and "뚝딱에 올려 두신 기출이 1부 있어요" in body, text)
            ok("고르기 전에는 분석을 맡기지 않고 확인 카드도 없다", analyses() == started and pending.count() == 0 and len(tasks(page, "exam_setup")) == 1)
            shot(page, "5-pick-uploaded-exam.png")
            pick.get_by_role("button", name="이 기출로 분석하기").click()
            wait_done(page, 2, "exam_setup")
            pending.wait_for(timeout=20000)
            ok("'이 기출로 분석하기'를 고르면 그때 분석하고, 끝나면 확인 카드가 이어진다", analyses() == started + 1 and "600크레딧으로 만들까요?" in pending.inner_text(), pending.inner_text())
            shot(page, "5-pick-uploaded-exam-card.png")
            pending.get_by_role("button", name="바꾸기").click()
            form.get_by_role("button", name="이번에는 만들지 않을게요").click()
            page.get_by_text("동형모의고사는 만들지 않을게요. 만든 것도 차감된 것도 없어요.").last.wait_for(timeout=10000)

            # ---------------------------------------------------------------- 시험이 가까운 학교: 제안 카드는 권하기만 한다
            tab(page, "둘러보기")
            suggestion = page.locator(".suggest li", has_text="대비 동형모의고사를 만들어 둘 수 있어요.").first
            if suggestion.count() == 0:
                page.get_by_role("button", name="지금 살펴보기").click()
            suggestion.wait_for(timeout=40000)
            suggestion.locator(".suggest-main").click()
            offer = suggestion.locator(".card.approval")
            offer.wait_for()
            text = suggestion.inner_text()
            ok("시험이 가까우면 동형모의고사를 권한다: 남은 날, 기출, 범위, 크레딧, '확인 카드 보기'", all(w in text for w in (
                "8일 남았어요", "동형모의고사 30문항을 준비할까요?", "저장해 두신 범위", "600 (확인 카드에서 한 번 더 보여 드려요)", "크레딧은 그 카드의 ‘만들기’를 눌러야 나가요"))
                and offer.get_by_role("button", name="확인 카드 보기").count() == 1 and offer.get_by_role("button", name="만들기").count() == 0, text)
            page.evaluate("() => document.querySelector('.suggest li .card.approval')?.scrollIntoView({block: 'center'})")
            shot(page, "7-suggestion.png", bottom=False)
            offer.get_by_role("button", name="확인 카드 보기").click()
            page.locator(".chat").wait_for(timeout=15000)
            pending.wait_for(timeout=15000)
            ok("제안을 눌러도 만들기는 시작되지 않는다. 대화에 확인 카드만 뜬다", "600크레딧으로 만들까요?" in pending.inner_text() and mock_tasks(world) == [] and world.balance() == 1240
               and tasks(page) == [], pending.inner_text())
            shot(page, "7-suggestion-card.png")

            # ---------------------------------------------------------------- 만들기 → 진행 → 결과 → 문항 넘겨 보기 → 파일 받기
            pending.get_by_role("button", name="만들기").click()
            running = page.locator(".card.task-card.running")
            running.wait_for(timeout=20000)
            page.wait_for_function("() => /30문항 중 [1-9]/.test(document.querySelector('.task-card')?.innerText ?? '')", timeout=30000)
            text = running.inner_text()
            ok("진행 카드가 몇 문항까지 됐는지 보여 주고 그만하기를 준다", re.search(r"30문항 중 \d+문항 · \d+%", text) and "그만하기" in text, text)
            ok("접수하면서 600크레딧이 차감됐다", world.balance() == 640 and len(mock_tasks(world)) == 1)
            shot(page, "5-progress.png")
            page.reload(wait_until="networkidle")      # 앱을 닫았다 열어도 이어진다
            page.locator(".card.task-card").last.wait_for(timeout=15000)
            t = wait_done(page, 1)
            result = page.locator(".gen-result").last
            result.wait_for(timeout=15000)
            o, text = t["outcome"], result.inner_text()
            bt = mock_tasks(world)[0]
            ok("끝나면 결과 카드가 남는다: 30문항, 첫 문항, 크레딧", t["status"] == "done" and "동형모의고사 30문항 다 만들었어요." in msgs.inner_text() and "30문항 · 정답과 해설 포함" in text
               and "크레딧 600 사용" in text and "남은 크레딧 640" in text, text)
            ok("차감과 환불이 뚝딱의 크레딧 기록과 같다(600 차감, 환불 없음)", money(world, bt["metadata"]["charge_id"]) == (600, 0) == (o["charged"], o["refunded"]) and world.balance() == o["balance"] == 640)
            ok("문제지로 묶은 뒤에 작업을 닫았다", bt["status"] == "done" and bt["completed_count"] == 30 and any(s["type"] == "mock" for s in world.worksheet_sheets))
            ok("받기 버튼: PDF, 한글 파일, 학교 시험지 양식 PDF, 문항 넘겨 보기", all(result.get_by_role("button", name=n).count() == 1 for n in ("PDF 받기", "한글 파일 받기", "문항 넘겨 보기"))
               and result.get_by_role("link", name=re.compile("학교 시험지 양식 PDF 받기")).count() == 1, text)
            shot(page, "1-result.png")
            pdf, name = download(page, result.get_by_role("button", name="PDF 받기"))
            hw, hname = download(page, result.get_by_role("button", name="한글 파일 받기"))
            ok("PDF 와 한글 파일이 내려온다(동형모의고사 문제지에는 표지 칸이 없다)", pdf.startswith(b"%PDF") and name.endswith(".pdf") and hw[:2] == b"PK" and hname.endswith(".hwpx"), f"{name} {hname}")
            result.get_by_role("button", name="문항 넘겨 보기").click()
            viewer = page.locator(".viewer")
            viewer.wait_for()
            viewer.get_by_text("1 / 30").wait_for(timeout=10000)
            viewer.get_by_role("button", name="다음").click()
            viewer.get_by_role("button", name="정답과 해설 보기").click()
            ok("문항을 넘겨 보고 정답과 해설을 펼칠 수 있다", "2 / 30" in viewer.inner_text() and "정답" in viewer.inner_text(), viewer.inner_text()[:200])
            shot(page, "7-viewer.png", bottom=False)
            viewer.get_by_role("button", name="닫기").click()

            # ---------------------------------------------------------------- 일부 문항을 못 만들었을 때: 환불만 한다
            world.mock_deliver, world.mock_item_sec = 2, 0.2
            new_story(page)
            say(page, "동형모의고사 3문항 만들어 줘")
            pending.get_by_role("button", name="만들기").click()
            t = wait_done(page, 2)
            o, body = t["outcome"], msgs.inner_text()
            bt = mock_tasks(world)[-1]
            ok("3문항 중 2문항만 만들어지면 2문항을 문제지로 묶고 1문항 값을 돌려준다", (o["made"], o["missing"], o["charged"], o["refunded"]) == (2, 1, 60, 20)
               and money(world, bt["metadata"]["charge_id"]) == (60, 20) and world.balance() == o["balance"], str(o))
            ok("빠진 문항을 더 만들지는 묻지 않는다", "더 만들" not in body.split("동형모의고사 3문항")[-1] and pending.count() == 0, body[-300:])
            shot(page, "6-shortfall.png")
            world.mock_deliver = None

            # ---------------------------------------------------------------- 그만하기
            world.mock_item_sec = 1.5
            before = world.balance()
            new_story(page)
            say(page, "동형모의고사 6문항 만들어 줘")
            pending.get_by_role("button", name="만들기").click()
            page.wait_for_function("() => /6문항 중 [1-5]문항/.test([...document.querySelectorAll('.task-card.running')].at(-1)?.innerText ?? '')", timeout=40000)
            page.locator(".card.task-card.running").get_by_role("button", name="그만하기").click()
            t = wait_done(page, 3)
            o = t["outcome"]
            bt = mock_tasks(world)[-1]
            ok("그만하면 그때까지 만든 문항은 문제지로 남고 나머지는 환불된다", t["status"] == "cancelled" and 0 < o["made"] < 6 and world.balance() == before - o["net"]
               and money(world, bt["metadata"]["charge_id"]) == (120, o["refunded"]) and o["refunded"] == (6 - o["made"]) * 20, str(o))
            shot(page, "5-stopped.png")
            world.mock_item_sec = 0.2

            # ---------------------------------------------------------------- 크레딧이 모자랄 때
            can = world.balance() // 20
            new_story(page)
            say(page, "동형모의고사 만들어 줘")
            body = msgs.inner_text()
            ok("크레딧이 모자라면 확인 카드 없이 잔액으로 되는 문항 수를 고르게 한다", pending.count() == 0 and f"{can}문항으로 줄여 만들기" in body and "크레딧을 채운 뒤 30문항 만들기" in body
               and f"지금 잔액은 {world.balance():,}크레딧이에요" in body, body[-400:])
            shot(page, "4-short-of-credits.png")
            n = len(mock_tasks(world))
            page.get_by_text(f"{can}문항으로 줄여 만들기").last.click()
            pending.wait_for(timeout=30000)
            ok("줄여 만들기를 고르면 그 문항 수로 확인 카드가 뜬다(아직 차감되지 않는다)", f"동형모의고사 {can}문항" in pending.inner_text() and len(mock_tasks(world)) == n, pending.inner_text())
            shot(page, "4-short-of-credits-card.png")

            # ---------------------------------------------------------------- 기존 흐름: 변형문제는 그대로다
            new_story(page)
            say(page, "이번 시험 범위로 변형문제 3문제 만들어 줘")
            pending.last.wait_for(timeout=30000)
            ok("변형문제 확인 카드는 전과 같다", "변형문제 3문항" in pending.last.inner_text() and "크레딧으로 만들까요?" in pending.last.inner_text(), pending.last.inner_text())
            b.close()
    finally:
        os.killpg(app.pid, 15)
        stub.shutdown()
    failed = [n for n, p, _ in results if not p]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    assert TEACHER
    main()
