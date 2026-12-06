"""채팅에서 뚝딱 자료 만들기를 실제 브라우저(휴대폰 크기)로 처음부터 끝까지 확인한다.

뚝딱 대신 이 스크립트가 띄운 흉내 서버(evals/tukddak_stub.py)를 쓰므로 실제 계정이 필요 없고 크레딧이 나가지 않는다.
대화 모델도 가짜(규칙)라서, 여기서 보는 것은 말솜씨가 아니라 흐름이다: 부탁 또는 제안 → 확인 카드 → 버튼 → 진행 → 결과.

    .venv/bin/python scripts/generation_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
    PA_CHECK_PORT=8797 PA_CHECK_STUB_PORT=8798 .venv/bin/python scripts/generation_flow_check.py
확인하는 것: 직접 부탁, 만드는 동안 다른 대화, 결과 카드와 문항 넘겨 보기, 파일 받기(PDF, 한글), 일부 실패와 환불, 그만하기, 바꾸기, 잔액 부족,
토큰 만료와 갱신, 먼저 건넨 제안을 버튼 한 번으로 시작하기, 로그인 만료, 다른 선생님에게 보이지 않는 것.
파일 받기는 이 앱 서버의 브라우저가 뚝딱 웹의 내보내기를 눌러 받아 온다. 여기서는 흉내 서버가 내주는 가짜 뚝딱 웹 화면(evals/tukddak_web_stub.py)을 연다.
실제 뚝딱 stage 에서 받은 파일을 뚝딱 웹에서 직접 내보낸 것과 견준 결과는 README 에 있다.
화면은 docs/demo/generation/ 에 남는다.
"""

from __future__ import annotations

import base64
import io
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.tukddak_stub import serve  # noqa: E402

APP, STUB = int(os.getenv("PA_CHECK_PORT", "8797")), int(os.getenv("PA_CHECK_STUB_PORT", "8798"))
PG = "agent@localhost:55432"
BASE = f"http://localhost:{APP}"
SHOTS = ROOT.parent / "docs" / "demo" / "generation"
results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""), flush=True)


def start_app(**more: str) -> subprocess.Popen:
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
           "GENERATION_POLL_SEC": "0.5", "USAGE_ANALYSIS": "0",      # 사용 기록 정리는 usage_flow_check.py 가 따로 본다
           "STARTERS": "0",                                         # 첫 화면의 제안 고르기는 starter_flow_check.py 가 따로 본다
            "GENERATION_REFUND_WAIT_SEC": "3", "TUKDDAK_DEV_TOKEN": "",
           "WELCOME_AWAY_MIN": "0",                                 # 대화 탭을 열 때마다 인사와 제안이 뜨게 한다(평소에는 한 시간 넘게 떠났다 돌아왔을 때)
           "DATABASE_URL": f"postgresql+psycopg://{PG}/{db}", "DBOS_SYSTEM_DATABASE_URL": f"postgresql://{PG}/{db}_dbos"}
    env.update(more)
    p = subprocess.Popen([str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--port", str(APP)], cwd=ROOT, env=env,
                         stdout=open("/tmp/pa-generation-check.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(80):
        try:
            if httpx.get(f"{BASE}/api/auth/config", timeout=2).status_code == 200:
                return p
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    raise RuntimeError("서버가 뜨지 않았어요 (/tmp/pa-generation-check.log)")


def login(page: Page, email: str, typed: bool = True) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.get_by_role("button", name="이메일로 로그인").click()
    page.fill("#login-email", email)
    page.fill("#login-password", "right-password")
    page.get_by_role("button", name="로그인", exact=True).click()
    page.locator(".welcome-talk").wait_for()
    if typed:
        page.locator(".welcome > small").wait_for(timeout=15000)  # 인사를 다 쓰고 제안이 올라왔다


def say(page: Page, text: str) -> None:
    page.locator("textarea").fill(text)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=5000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=60000)


def reply(page: Page, contains: str) -> str:
    """마지막 답에 그 말이 나올 때까지 기다렸다가 답 전체를 돌려준다(없으면 지금 보이는 마지막 답)."""
    try:
        page.wait_for_function("(w) => [...document.querySelectorAll('.msg.assistant')].at(-1)?.innerText.includes(w)", arg=contains, timeout=15000)
    except Exception:  # noqa: BLE001
        pass
    return page.locator(".msg.assistant").last.inner_text()


def download(page: Page, button, shot: str | None = None) -> tuple[bytes, str, float]:
    """받기 버튼을 눌러 파일이 내려올 때까지 기다린다. (내용, 파일 이름, 걸린 초). 만드는 동안 진행 글이 보이는지도 본다."""
    started = time.time()
    with page.expect_download(timeout=90000) as dl:
        button.click()
        note = page.locator(".file-note[data-state='making']").first
        note.wait_for(timeout=10000)
        seen.append(note.inner_text())
        if shot:
            page.screenshot(path=str(SHOTS / shot))
    return Path(dl.value.path()).read_bytes(), dl.value.suggested_filename, round(time.time() - started, 1)


def pdf_pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf))


def hwpx_paragraphs(data: bytes) -> int:
    """한글 파일로 열리는 모양인지(압축, 맨 앞의 mimetype, 본문 XML) 보고 본문의 문단 수를 센다. 아니면 -1."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.namelist()[0] != "mimetype" or z.read("mimetype") != b"application/hwp+zip" or z.testzip() is not None:
                return -1
            return z.read("Contents/section0.xml").decode().count("<hp:p>")
    except Exception:  # noqa: BLE001
        return -1


seen: list[str] = []      # 파일을 만드는 동안 화면에 보인 진행 글


def tab(page: Page, label: str) -> None:
    page.get_by_role("navigation", name="화면 이동").get_by_role("button", name=label).click()


def new_story(page: Page) -> None:
    """다음 말을 새 이야기로 시작하게 하고 대화 탭을 다시 연다(인사와 제안이 채팅 맨 아래에 다시 뜬다).
    채팅은 하나라서 '새 대화' 버튼은 없다. 어느 이야기에 이어지는지는 서버가 가리는데, 가짜 모델로 흐름을 검사하려고 이번 한 번만 새 이야기로 정해 둔다."""
    page.request.post(f"{BASE}/api/demo/new-story")
    tab(page, "나")
    tab(page, "대화")
    page.locator(".welcome-talk").wait_for()


def tasks(page: Page) -> list[dict]:
    return page.request.get(f"{BASE}/api/tasks").json()


def wait_done(page: Page, n: int, timeout: float = 90) -> dict:
    """n 번째로 맡긴 자료가 끝날 때까지 기다린다."""
    end = time.time() + timeout
    while time.time() < end:
        ts = [t for t in tasks(page) if t["kind"] == "generation"]
        if len(ts) >= n and ts[0]["status"] not in ("queued", "running"):
            page.wait_for_timeout(3500)      # 화면이 결과 카드를 그릴 시간(대화는 3초마다 새로 읽는다)
            return ts[0]
        time.sleep(0.4)
    raise AssertionError("만들기가 시간 안에 끝나지 않았어요")


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    stub, world = serve(STUB)
    world.item_sec = 0.6      # 문항 하나에 0.6초: 진행 카드가 올라가는 것과, 그 사이의 다른 대화를 볼 수 있게
    world.web_ready_ms = 1500  # 가짜 뚝딱 웹이 내보낼 준비가 되기까지: 준비 전에 누른 것을 다시 누르는 것과, 진행 글을 볼 수 있게
    app = start_app()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            login(page, "teacher@example.com")
            pending = page.locator(".card.approval.pending")

            # ---------------------------------------------------------------- 직접 부탁
            # (자료 만들기 버튼을 첫 화면에 싣는 일은 첫 화면 담당의 몫이라 starter_flow_check.py 가 본다. 이 검사는 그 담당을 꺼 두고 직접 부탁한다)
            ok("뚝딱에 이어져 있으면 첫인사가 자료 만들기를 소개한다", "변형문제와 워크북, 동형모의고사 만들기" in page.locator(".welcome-talk").inner_text())
            say(page, "이번 시험 범위로 변형문제 20문제 만들어 줘")
            pending.wait_for(timeout=30000)
            card = pending.inner_text()
            ok("부탁하면 확인 카드가 뜬다: 자료, 범위, 유형, 난이도, 넣을 곳", all(w in card for w in ("변형문제 20문항", "2026년 9월 고2 모의고사 20-24번", "영어Ⅰ 3과 본문 · 지문 4개", "난이도", "뚝딱고등학교 2학년")), card)
            ok("크레딧과 남는 크레딧은 서버가 계산한 값이다(모의고사 12문항 × 5 + 등록 지문 8문항 × 15)", "180크레딧으로 만들까요?" in card and "180 (남는 크레딧 1,060)" in card, card)
            ok("버튼은 '바꾸기'와 '만들기'이고, 환불 안내가 붙는다", pending.get_by_role("button", name="바꾸기").count() == 1 and "못 만든 문항은 끝난 뒤 자동으로 환불돼요." in card)
            ok("버튼을 누르기 전에는 뚝딱에 접수 요청이 나가지 않고 크레딧도 그대로다", world.starts() == [] and world.balance() == 1240)
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / "1-confirm.png"))

            pending.get_by_role("button", name="만들기").click()
            running = page.locator(".card.task-card.running")
            running.wait_for(timeout=20000)
            page.wait_for_function("() => /20문항 중 [1-9]/.test(document.querySelector('.task-card')?.innerText ?? '')", timeout=30000)
            text = running.inner_text()
            ok("진행 카드가 몇 문항까지 됐는지 보여 준다", "만드는 중" in text and re.search(r"20문항 중 \d+문항 · \d+%", text) and "그만하기" in text, text)
            page.screenshot(path=str(SHOTS / "2-progress.png"))
            say(page, "기다리는 동안 다른 이야기 하나 할게")
            ok("만드는 동안에도 다른 대화가 된다", "알겠어요" in reply(page, "알겠어요") and tasks(page)[0]["status"] == "running")

            t = wait_done(page, 1)
            result = page.locator(".gen-result").last
            result.wait_for(timeout=15000)
            body = page.locator(".msgs").inner_text()
            ok("끝나면 완료 한 줄과 결과 카드가 남는다", "다 만들었어요" in body and "변형문제 20문항 다 만들었어요." in body and "20문항 · 정답과 해설 포함" in result.inner_text(), result.inner_text())
            ok("결과 카드에 첫 문항과 '뚝딱에서 열기', '문항 넘겨 보기', 'PDF 받기', '한글 파일 받기'가 있다",
               "다음 글의 빈칸" in result.inner_text() and result.get_by_role("link", name="뚝딱에서 열기").get_attribute("href").startswith(f"http://localhost:{STUB}/worksheet?project=")
               and result.get_by_role("button", name="문항 넘겨 보기").count() == 1 and result.get_by_role("button", name="PDF 받기").count() == 1
               and result.get_by_role("button", name="한글 파일 받기").count() == 1)
            ok("화면의 크레딧이 뚝딱 원장과 같다(180 차감, 남은 1,060)", "크레딧 180 사용" in result.inner_text() and "남은 크레딧 1,060" in result.inner_text() and world.balance() == 1060
               and t["outcome"]["charged"] == 180, result.inner_text())
            ok("뚝딱 웹과 같은 모양으로 한 번만 접수됐다", len(world.starts()) == 1 and len(world.starts()[0]["items"]) == 20 and world.starts()[0]["taskName"] == "변형 문제")
            page.screenshot(path=str(SHOTS / "3-result.png"))

            # 파일 받기: 서버의 브라우저가 뚝딱 웹의 내보내기를 눌러 받아 온 파일이 내려온다(화면은 넘어가지 않는다)
            pdf, name, sec = download(page, result.get_by_role("button", name="PDF 받기"), "8-file-progress.png")
            ok("결과 카드의 'PDF 받기'를 누르면 뚝딱의 인쇄본이 PDF 로 내려온다(표지 1 + 문항 4 + 정답과 해설 2 = 7쪽)", pdf.startswith(b"%PDF") and pdf_pages(pdf) == 7
               and name.endswith("변형문제 20문항.pdf") and page.locator(".gen-result").count() >= 1, f"{name} {pdf_pages(pdf)}쪽 {sec}초")
            ok("만드는 동안 지금 하는 일과 걸린 시간이 보인다", re.search(r"PDF · .+ \(\d+초\)", seen[-1]), seen[-1])
            hw, name, sec = download(page, result.get_by_role("button", name="한글 파일 받기"))
            ok("'한글 파일 받기'를 누르면 뚝딱이 내보낸 한글 파일(.hwpx)이 그 이름 그대로 내려온다", hwpx_paragraphs(hw) == 23 and name == "뚝딱고등학교_2학년_대비_변형_문제.hwpx",
               f"{name} 문단 {hwpx_paragraphs(hw)} {sec}초")
            ok("서버의 브라우저는 뚝딱에서 읽기만 했다(설정 저장, 최근 자료, 사용 기록, 로그인 갱신 같은 쓰기는 뚝딱에 닿지 않았다)",
               world.web_requests and {m for m, _ in world.web_requests} == {"GET"}, str(sorted(set(world.web_requests))))

            result.get_by_role("button", name="문항 넘겨 보기").click()
            viewer = page.locator(".viewer")
            viewer.wait_for()
            viewer.get_by_text("1 / 20").wait_for(timeout=10000)
            viewer.get_by_role("button", name="다음").click()
            viewer.get_by_role("button", name="정답과 해설 보기").click()
            ok("문항을 넘겨 보고 정답과 해설을 펼칠 수 있다", "2 / 20" in viewer.inner_text() and "정답 ②" in viewer.inner_text().replace("\n", " "), viewer.inner_text()[:200])
            page.screenshot(path=str(SHOTS / "4-viewer.png"))
            pdf, name, _ = download(page, viewer.get_by_role("button", name="PDF 받기"))
            hw, hname, _ = download(page, viewer.get_by_role("button", name="한글 파일 받기"))
            ok("문항 넘겨 보기에서도 PDF 와 한글 파일을 받을 수 있다", pdf_pages(pdf) == 7 and hwpx_paragraphs(hw) == 23 and name.endswith(".pdf") and hname.endswith(".hwpx"), f"{name} {hname}")
            viewer.get_by_role("button", name="닫기").click()

            # 대화에서 부탁하면 받기 카드가 붙고, 그 카드로 받는다
            say(page, "방금 만든 거 한글 파일로 줘")
            card = page.locator(".file-card").last
            card.wait_for(timeout=15000)
            ok("대화에서 '한글 파일로 줘'라고 하면 받기 카드가 붙는다", "변형문제 20문항" in card.inner_text() and "한글 파일(.hwpx) · 뚝딱에서 내보낸 그대로" in card.inner_text(), card.inner_text())
            hw, name, _ = download(page, card.get_by_role("button", name="한글 파일 받기"))
            say(page, "PDF 로도 줘")
            card = page.locator(".file-card").last
            pdf, pname, _ = download(page, card.get_by_role("button", name="PDF 받기"))
            ok("'PDF 로 줘'라고 해도 받기 카드가 붙고, 두 카드 모두 파일이 내려온다", "PDF · 뚝딱 인쇄본 그대로" in card.inner_text() and pdf_pages(pdf) == 7 and hwpx_paragraphs(hw) == 23
               and name.endswith(".hwpx") and pname.endswith(".pdf"), f"{name} {pname}")
            # 이번 파일만 다르게: "표지 빼고" 라고 하면 그 파일에서만 표지가 빠진다(뚝딱에 저장된 설정은 그대로)
            say(page, "표지 빼고 PDF 로 줘")
            card = page.locator(".file-card").last
            ok("\"표지 빼고 PDF 로 줘\"라고 하면 받기 카드에 그 부탁이 적힌다", "PDF · 표지 빼고" in card.inner_text(), card.inner_text())
            pdf, _, _ = download(page, card.get_by_role("button", name="PDF 받기"))
            ok("그 카드로 받은 PDF 에는 표지가 없다(7쪽 → 6쪽). 만드는 동안 '설정 바꾸는 중'이 보인다", pdf_pages(pdf) == 6, f"{pdf_pages(pdf)}쪽")
            pdf, _, _ = download(page, result.get_by_role("button", name="PDF 받기"))
            ok("결과 카드의 버튼은 여전히 뚝딱이 쓰는 설정 그대로다(7쪽). 스위치를 바꾼 것이 뚝딱에 저장되지 않았다",
               pdf_pages(pdf) == 7 and {m for m, _ in world.web_requests} == {"GET"}, f"{pdf_pages(pdf)}쪽")
            # 스위치가 아닌 설정도: 판형과 글자 크기, 표지 제목
            say(page, "표지 제목은 '기말 대비'로 하고 1단으로 글자 크기 12로 PDF 로 줘")
            card = page.locator(".file-card").last
            ok("판형, 글자 크기, 표지 제목을 말하면 받기 카드에 그대로 적힌다", "PDF · 표지 넣고 · 1단 · 글자 크기 12 · 표지 제목 '기말 대비'" in card.inner_text(), card.inner_text())
            pdf, _, _ = download(page, card.get_by_role("button", name="PDF 받기"))
            ok("그 카드로 받은 PDF 는 1단에 큰 글자라 쪽수가 는다(한 쪽에 1문항: 표지 1 + 20 + 정답과 해설 2 = 23쪽)", pdf_pages(pdf) == 23, f"{pdf_pages(pdf)}쪽")
            page.wait_for_timeout(400)
            page.screenshot(path=str(SHOTS / "9-file-card.png"))

            # ---------------------------------------------------------------- 일부 실패와 환불
            world.fail_next, world.item_sec = 2, 0.15
            new_story(page)
            say(page, "저장해 둔 범위로 변형문제 10문제 만들어 줘")
            pending.get_by_role("button", name="만들기").click()
            t = wait_done(page, 2)
            o, body = t["outcome"], page.locator(".msgs").inner_text()
            ok("못 만든 문항과 환불된 크레딧을 숫자로 말한다", o["made"] == 8 and o["refunded"] > 0 and f"변형문제 8문항 완성했어요. 2문항은 만들지 못했고, {o['refunded']}크레딧은 돌려드렸어요." in body, body[-300:])
            ok("환불까지 반영된 잔액이 뚝딱 원장과 같다", world.balance() == o["balance"] == 1060 - o["charged"] + o["refunded"], f"{world.balance()} {o}")
            page.screenshot(path=str(SHOTS / "5-partial-refund.png"))

            # ---------------------------------------------------------------- 그만하기
            world.item_sec = 1.5
            before = world.balance()
            new_story(page)
            say(page, "저장해 둔 범위로 변형문제 20문제 만들어 줘")
            pending.get_by_role("button", name="만들기").click()
            page.wait_for_function("() => /20문항 중 [1-9]/.test(document.querySelector('.task-card')?.innerText ?? '')", timeout=40000)
            page.locator(".card.task-card.running").get_by_role("button", name="그만하기").click()
            t = wait_done(page, 3)
            o, body = t["outcome"], page.locator(".msgs").inner_text()
            ok("그만하면 그때까지 만든 문항은 남고 나머지는 환불된다", t["status"] == "cancelled" and 0 < o["made"] < 20 and world.balance() == before - o["net"]
               and f"그만뒀어요. 그때까지 만든 {o['made']}문항은 뚝딱에 남아 있고, {o['refunded']}크레딧은 돌려드렸어요." in body, body[-300:])
            world.item_sec = 0.15

            # ---------------------------------------------------------------- 바꾸기, 잔액 부족
            new_story(page)
            n = len(world.starts())
            say(page, "저장해 둔 범위로 변형문제 12문제 만들어 줘")
            pending.get_by_role("button", name="바꾸기").click()
            page.get_by_text("바꿀 곳(범위, 유형, 문항 수, 난이도)을 말씀해 주시면").wait_for(timeout=10000)
            ok("'바꾸기'를 누르면 아무것도 만들지 않고 무엇을 바꿀지 묻는다", len(world.starts()) == n and pending.count() == 0 and "바꾸려고 닫았어요" in page.locator(".msgs").inner_text())
            say(page, "그럼 변형문제 200문제 만들어 줘")
            body = reply(page, "크레딧이 모자라요")
            pending.wait_for(timeout=20000)
            ok("크레딧이 모자라면 얼마나 모자란지 말하고, 지금 잔액으로 만들 수 있게 줄인 확인 카드를 띄운다(자세한 것은 credit_short_check.py)",
               "크레딧이 모자라요" in body and "크레딧이 필요한데 지금 잔액은" in body and "줄여서 만들까요?" in pending.inner_text() and len(world.starts()) == n, body)
            pending.get_by_role("button", name="바꾸기").click()
            pending.wait_for(state="detached", timeout=10000)

            # ---------------------------------------------------------------- 토큰 만료 → 갱신
            world.expire_tokens()
            new_story(page)
            say(page, "저장해 둔 범위로 워크북 만들어 줘")
            pending.wait_for(timeout=20000)
            card = pending.inner_text()
            ok("접근 토큰이 만료돼도 새로 받아 이어 간다", any(p == "/auth/v1/token" and body.get("grant_type") == "refresh_token" for _, p, body in world.requests) and "워크북 4개" in card, card)
            ok("워크북은 지문 하나에 유형 하나씩이고 하나에 10크레딧이다", "40크레딧으로 만들까요?" in card and "단어장 2 · 빈칸 채우기 2" in card, card)
            pending.get_by_role("button", name="만들기").click()
            t = wait_done(page, 4)
            ok("워크북도 끝까지 만들어 결과 카드를 남긴다", t["outcome"]["headline"] == "워크북 4개 다 만들었어요." and "워크북 4개 다 만들었어요." in page.locator(".msgs").inner_text()
               and world.starts()[-1]["taskType"] == "WORKBOOK")
            book = page.locator(".gen-result").last
            pdf, name, _ = download(page, book.get_by_role("button", name="PDF 받기"))
            ok("워크북은 PDF 로 받는다(표지 1 + 본문 1 = 2쪽). 뚝딱이 워크북을 한글 파일로 내보내지 않아서 그 버튼은 없다",
               pdf_pages(pdf) == 2 and name.endswith(".pdf") and "워크북" in name and book.get_by_role("button", name="한글 파일 받기").count() == 0, f"{name} {pdf_pages(pdf)}쪽")
            say(page, "이 워크북 한글 파일로 줘")
            body = reply(page, "내보내지 않는다")
            ok("워크북을 한글 파일로 달라고 하면 안 되는 까닭과 PDF 를 말한다", "뚝딱이 이 자료를 한글 파일로 내보내지 않는다" in body and "PDF" in body
               and page.locator(".msg.assistant").last.locator(".file-card").count() == 0, body)      # 채팅은 하나라 앞 이야기의 받기 카드도 화면에 있다. 이 답에 카드가 없는지를 본다

            # ---------------------------------------------------------------- 뚝딱이 먼저 제안했을 때
            tab(page, "둘러보기")
            suggestion = page.locator(".suggest li", has_text="기말 대비 변형문제를 만들어 둘까요?").first
            if suggestion.count() == 0:
                page.get_by_role("button", name="지금 살펴보기").click()
            suggestion.wait_for(timeout=40000)
            suggestion.locator(".suggest-main").click()
            offer = suggestion.locator(".card.approval")
            offer.wait_for()
            text, n, before = suggestion.inner_text(), len(world.starts()), world.balance()
            m = re.search(r"([\d,]+)크레딧으로 만들까요\?", text)
            ok("제안 카드가 곧 확인 카드다: 이유, 범위, 유형, 서버가 계산한 크레딧과 남는 크레딧", bool(m) and "8일 남았어요" in text and "변형문제 20문항" in text and "남는 크레딧" in text
               and offer.get_by_role("button", name="만들기").count() == 1 and "이런 제안은 그만 받을게요" in text, text)
            ok("제안을 보여 주기만 했을 때는 아무것도 나가지 않는다", len(world.starts()) == n)
            page.screenshot(path=str(SHOTS / "6-suggestion.png"))
            offer.get_by_role("button", name="만들기").click()
            page.locator(".chat").wait_for(timeout=15000)
            t = wait_done(page, 5)
            body = page.locator(".msgs").inner_text()
            credits = int(m.group(1).replace(",", "")) if m else -1
            ok("'만들기' 한 번이 수락이자 승인이다: 대화가 열리고 진행과 결과가 남는다", len(world.starts()) == n + 1 and "변형문제 20문항 다 만들었어요." in body and "8일 남았어요" in body
               and t["outcome"]["charged"] == credits and world.balance() == before - credits, body[-300:])
            page.screenshot(path=str(SHOTS / "7-suggestion-result.png"))

            # ---------------------------------------------------------------- 맡긴 일, 감사 기록
            tab(page, "맡긴 일")
            page.locator(".gen-result").first.wait_for(timeout=10000)
            ok("맡긴 일에도 만든 자료가 결과 카드로 모인다", page.locator(".gen-result").count() >= 4)
            audit = page.request.get(f"{BASE}/api/audit").json()
            gen = [a["outcome"] for a in audit if a["tool"] == "tukddak_generate"]
            ok("만들기는 모두 승인 기록과 짝을 이룬다(승인 없이 실행된 것이 없다)", gen.count("approved_done") == len(world.starts()) and "ok" not in gen, str(gen))

            # ---------------------------------------------------------------- 로그인 만료(갱신도 안 됨)
            world.expire_tokens()
            world.revoke_refresh()
            tab(page, "대화")
            new_story(page)
            n = len(world.starts())
            say(page, "저장해 둔 범위로 변형문제 5문제 만들어 줘")
            body = reply(page, "로그인이 만료")
            ok("뚝딱 로그인이 끝났으면 원인과 다음에 할 일(다시 로그인)을 말하고 아무것도 하지 않는다", "로그인이 만료" in body and "다시 로그인" in body and len(world.starts()) == n and pending.count() == 0, body)
            tab(page, "맡긴 일")
            first = page.locator(".gen-result").first
            first.get_by_role("button", name="PDF 받기").click()
            alert = first.locator(".file-note[role='alert']")
            alert.wait_for(timeout=15000)
            ok("뚝딱 로그인이 끝났으면 받기 버튼 아래에 까닭과 다시 로그인하라는 안내가 나온다", "뚝딱 로그인이 만료" in alert.inner_text() and "다시 로그인" in alert.inner_text(), alert.inner_text())
            page.screenshot(path=str(SHOTS / "10-file-login-expired.png"))
            world.refresh_ok = True

            # ---------------------------------------------------------------- 다른 선생님
            other = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR").new_page()
            login(other, "other@example.com")
            ok("다른 선생님에게는 이 선생님의 대화, 맡긴 일, 제안이 보이지 않는다",
               all(other.request.get(f"{BASE}{p}").json() == [] for p in ("/api/threads", "/api/tasks", "/api/approvals", "/api/cards")))
            ok("남의 자료 번호로 문항을 읽을 수 없다", other.request.get(f"{BASE}/api/generations/{t['id']}/items").status == 404)
            ok("남의 자료 번호로 파일을 받을 수도 없다", all(other.request.fetch(f"{BASE}/api/generations/{t['id']}/{fmt}", method=method).status == 404
                                                    for fmt in ("pdf", "hwpx") for method in ("POST", "GET")))
            b.close()
    finally:
        os.killpg(app.pid, 15)
        stub.shutdown()
    failed = [n for n, p, _ in results if not p]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
