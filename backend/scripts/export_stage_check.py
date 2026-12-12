"""파일 받기(PDF, 한글)를 실제 뚝딱 stage 에서 처음부터 끝까지 확인한다. 받은 파일을 뚝딱 웹에서 직접 내보낸 파일과 견줄 수도 있다.

    .venv/bin/python scripts/export_stage_check.py                 # 휴대폰 크기 화면에서 로그인 → 받기 버튼 → 파일 확인, 걸린 시간
    .venv/bin/python scripts/export_stage_check.py --compare       # 더해서: 화면이 보이는 Chrome 으로 뚝딱 웹에서 직접 내보내 견준다
    .venv/bin/python scripts/export_stage_check.py --real-llm      # 대화의 "PDF 로 줘"를 실제 모델로(기본은 가짜 모델)

- 뚝딱 stage 의 테스트 계정으로 한다. 로그인 정보는 Doppler(tukddak/stg_test 의 TEST_USER_EMAIL, TEST_USER_PASSWORD)에서 읽는다.
  환경변수로 같은 이름을 주면 그것을 쓴다. 값은 출력하지 않는다. SUPABASE_URL 이 stage 가 아니면 멈춘다.
- 자료를 새로 만들지 않는다(크레딧이 나가지 않는다). 그 계정에 이미 있는 변형문제와 워크북 문제지를 골라, 이 앱이 만든 것처럼 '맡긴 일'에 올려 두고 받는다.
  --variant, --workbook 에 '<project id>:<sheet id>' 를 주면 그 문제지를 쓴다.
- 대화에서 "표지 빼고 해설지도 빼고 PDF 로 줘", "표지 제목은 … 1단에 글자 크기 11로"라고 해서, 이번 파일만 다르게 받는 것도 본다(뚝딱에 저장된 설정이 그대로인지까지).
- --compare 는 뚝딱 웹을 선생님처럼 여는 것이라(화면이 보이는 Chrome, 막는 것 없음, 진짜 window.print()) 그 계정에 '최근 자료' 표시와 사용 기록이 남는다.
  설정을 바꿔 견줄 때는 그 Chrome 에서도 뚝딱으로 가는 쓰기를 막는다(같은 값을 화면에서 직접 넣되 저장되지 않게. 테스트 계정의 자료가 바뀌지 않는다).
받은 파일과 견준 그림은 --out 폴더(기본: 임시 폴더)에 남는다.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
APP = int(os.getenv("PA_CHECK_PORT", "8796"))
PG = "agent@localhost:55432"
BASE = f"http://localhost:{APP}"
STAGE = "stqhhbefqkxconbabpmv"
results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    if os.getenv("PA_CHECK_RESULTS"):      # 공개 실행 기록(.github/workflows/stage-eval.yml)에 찍을 것만 따로 적는다: 항목의 이름과 통과 여부. 자세한 값에는 자료의 글이 들어 있다
        with open(os.environ["PA_CHECK_RESULTS"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"name": name, "ok": bool(cond)}, ensure_ascii=False) + "\n")
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def secret(name: str) -> str:
    if os.getenv(name):
        return os.environ[name]
    r = subprocess.run(["doppler", "secrets", "get", name, "--project", "tukddak", "--config", "stg_test", "--plain"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit(f"{name} 을(를) 찾지 못했어요. Doppler(tukddak/stg_test)에 로그인돼 있는지 보거나 환경변수로 주세요.")
    return r.stdout.strip()


def start_app(real_llm: bool) -> subprocess.Popen:
    for pid in subprocess.run(["lsof", "-ti", f"tcp:{APP}"], capture_output=True, text=True).stdout.split():
        subprocess.run(["kill", "-9", pid], check=False)
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in (DB, f"{DB}_dbos"):
            c.execute(text(f'drop database if exists "{name}" with (force)'))
        c.execute(text(f'create database "{DB}"'))
    env = {**os.environ, **ENV, **({} if real_llm else {"LLM_PROVIDER": "fake"})}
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


def seed(user_id: str, picks: dict[str, tuple[str, str] | None]) -> dict[str, dict]:
    """그 계정에 이미 있는 문제지를 이 앱이 만든 자료처럼 '맡긴 일'에 올린다(결과 카드에 필요한 것만 채운다). 뚝딱에는 아무것도 쓰지 않는다."""
    from app import db, generation, tukddak
    from app.config import settings

    out: dict[str, dict] = {}
    with db.acting_as(user_id):
        sheets = tukddak.sheets(limit=40)
        for kind in ("workbook", "variant"):      # 변형문제를 나중에 올린다: 대화에서 "방금 만든 자료"가 변형문제가 되게(한글 파일까지 받아 보려고)
            want = picks.get(kind)
            pool = [s for s in sheets if (s["type"] == "workbook") == (kind == "workbook") and s["type"] in (None, "workbook") and (not want or s["id"] == want[1])]
            for s in pool:
                items = tukddak.sheet_items(s["id"], kind)
                if kind == "workbook":
                    items = [x for x in items if x.get("generation_status") == "success"]
                if items:
                    break
            else:
                continue
            unit = generation.UNIT[kind]
            title = f"{s['title']} ({len(items)}{unit})"
            outcome = {"kind": kind, "unit": unit, "title": title, "total": len(items), "made": len(items), "missing": 0, "reasons": [], "charged": 0, "refunded": 0, "net": 0,
                       "balance": None, "sheet_id": s["id"], "url": f"{settings.tukddak_web_url}/worksheet?project={s['project_id']}&sheet={s['id']}",
                       "first": generation.view_items(items[:1], kind)[0], "headline": f"{generation.KIND_LABEL[kind]} {len(items)}{unit} (stage 에 있던 자료)"}
            row = db.one("""insert into tasks (user_id, title, kind, input, status, progress, result, outcome)
                            values (:u, :t, 'generation', cast(:i as jsonb), 'done', 100, :r, cast(:o as jsonb)) returning id""",
                         u=user_id, t=title, i={"kind": kind, "unit": unit, "total": len(items), "project_id": s["project_id"]}, r=outcome["headline"], o=outcome)
            out[kind] = {"task_id": row["id"], "project": s["project_id"], "sheet": s["id"], "title": title, "count": len(items)}
    return out


def login(page: Page, email: str, password: str) -> None:
    page.goto(BASE, wait_until="networkidle")
    page.get_by_role("button", name="이메일로 로그인").click()
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.get_by_role("button", name="로그인", exact=True).click()
    page.locator(".welcome-talk").wait_for(timeout=30000)


def download(page: Page, button) -> tuple[bytes, str, float, list[str]]:
    """받기 버튼을 눌러 파일이 내려올 때까지. (내용, 파일 이름, 걸린 초, 그동안 화면에 보인 진행 글)."""
    started, notes = time.time(), []
    with page.expect_download(timeout=120000) as dl:
        button.click()
        note = page.locator(".file-note[data-state='making']").first
        while not dl.is_done() and time.time() - started < 120:
            try:
                text = note.inner_text(timeout=300)
                if not notes or re.sub(r" \(\d+초\)", "", text) != re.sub(r" \(\d+초\)", "", notes[-1]):
                    notes.append(text)
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(200)
    return Path(dl.value.path()).read_bytes(), dl.value.suggested_filename, round(time.time() - started, 1), notes


def pdf_pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf))


# ---------------------------------------------------------------- 견주기: 뚝딱 웹에서 직접 내보내기

def stored_view(session: dict, sheet: str) -> dict:
    """뚝딱에 저장된 그 자료의 설정 전부(견주기 전후로 그대로인지 본다)."""
    r = httpx.get(f"{session['url']}/rest/v1/worksheet_sheets", params={"select": "material_settings", "id": f"eq.{sheet}"}, timeout=30,
                  headers={"apikey": session["key"], "authorization": f"Bearer {session['access_token']}"})
    return r.json()[0].get("material_settings") or {}


def last_card(page: Page) -> dict:
    """대화에 마지막으로 붙은 받기 카드(도구가 넘긴 설정을 보려고)."""
    tid = page.request.get(f"{BASE}/api/threads").json()[0]["id"]
    cards = [t["card"] for m in page.request.get(f"{BASE}/api/threads/{tid}/messages").json() for t in (m.get("meta") or {}).get("tools") or []
             if (t.get("card") or {}).get("kind") == "file"]
    return cards[-1] if cards else {}


def direct(session: dict, web: str, project: str, sheet: str, fmt: str, out: Path, options: dict | None = None) -> None:
    """뚝딱 웹에서 선생님처럼 직접 내보낸다: 화면이 보이는 Chrome, 진짜 window.print()(인쇄 창 없이 'PDF 로 저장'으로 바로 찍는 --kiosk-printing).
    options 를 주면 내보내기 전에 '디자인 설정'에서 그 값을 화면으로 넣는다. 그때는 뚝딱으로 가는 쓰기를 막아, 넣은 값이 테스트 계정의 자료에 저장되지 않게 한다."""
    from app import export

    work = Path(tempfile.mkdtemp(prefix="pa-direct-"))
    saved = work / "saved"
    saved.mkdir()
    (work / "Default").mkdir()
    (work / "Default" / "Preferences").write_text(json.dumps({
        "printing": {"print_preview_sticky_settings": {"appState": json.dumps({
            "recentDestinations": [{"id": "Save as PDF", "origin": "local", "account": ""}], "selectedDestinationId": "Save as PDF", "version": 2})}},
        "savefile": {"default_directory": str(saved)}, "download": {"default_directory": str(saved), "prompt_for_download": False}}))
    key = f"sb-{httpx.URL(session['url']).host.split('.')[0]}-auth-token"
    stored = {k: session[k] for k in ("access_token", "refresh_token", "expires_at", "expires_in", "token_type", "user")}
    try:
        with sync_playwright() as p:
            chrome = Path("/Applications/Google Chrome.app").exists() or shutil.which("google-chrome")
            ctx = p.chromium.launch_persistent_context(str(work), channel="chrome" if chrome else None, headless=False, args=["--kiosk-printing"],
                                                       viewport=export.VIEWPORT, locale="ko-KR", timezone_id="Asia/Seoul", accept_downloads=True,
                                                       service_workers="block" if options else "allow")
            ctx.add_init_script(f"if (location.origin === {json.dumps(web)}) localStorage.setItem({json.dumps(key)}, {json.dumps(json.dumps(stored))})")
            if options:
                export._Guard(web, session["url"]).install(ctx)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(f"{web}{export.SHEET_PATH}?project={project}&sheet={sheet}", wait_until="domcontentloaded")
            page.locator(export.EXPORT_BUTTON).wait_for(state="visible", timeout=60000)
            page.wait_for_timeout(6000)      # 선생님은 화면이 다 뜬 뒤에 누른다
            page.keyboard.press("Escape")    # 처음 여는 자료의 제목 편집 상태를 닫는다(글자는 넣지 않는다)
            if options:
                export._apply(page, options, time.monotonic() + 60)
            page.locator(export.EXPORT_BUTTON).click()
            item = page.get_by_role("menuitem", name=re.compile(export.MENU_ITEM[fmt]))
            item.wait_for(state="visible")
            if fmt == "pdf":
                item.click()
                end = time.time() + 60
                while time.time() < end and not [f for f in saved.glob("*.pdf") if f.stat().st_size > 0]:
                    page.wait_for_timeout(300)
                page.wait_for_timeout(1500)
                shutil.copy(next(saved.glob("*.pdf")), out)
            else:
                with page.expect_download(timeout=60000) as dl:
                    item.click()
                dl.value.save_as(str(out))
            ctx.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def compare_pdf(name: str, ours: Path, theirs: Path, out: Path) -> None:
    a, b = pdf_pages(ours.read_bytes()), pdf_pages(theirs.read_bytes())
    ok(f"{name} PDF: 쪽수가 같다", a == b and a > 0, f"이 앱 {a}쪽 / 뚝딱 웹 {b}쪽")
    if shutil.which("pdftotext"):
        text = lambda f, i: subprocess.run(["pdftotext", "-f", str(i), "-l", str(i), "-layout", str(f), "-"], capture_output=True, text=True).stdout  # noqa: E731
        same = [text(ours, i) == text(theirs, i) for i in range(1, min(a, b) + 1)]
        ok(f"{name} PDF: 쪽마다의 글자와 자리가 같다", all(same) and a == b, f"{sum(same)}/{len(same)}쪽")
    try:
        from PIL import Image, ImageChops
    except ImportError:
        Image = None
    if not (Image and shutil.which("pdftoppm")):
        print(f"     (pdftoppm 이나 Pillow 가 없어 {name} 의 화면 비교는 건너뜀)")
        return
    worst = 0.0
    for i in range(1, min(a, b) + 1):
        shots = []
        for tag, f in (("app", ours), ("web", theirs)):
            subprocess.run(["pdftoppm", "-r", "100", "-f", str(i), "-l", str(i), "-png", "-singlefile", str(f), str(out / f"{name}-{tag}-{i}")], check=True)
            shots.append(Image.open(out / f"{name}-{tag}-{i}.png").convert("RGB"))
        if shots[0].size != shots[1].size:
            worst = 100.0
            continue
        hist = ImageChops.difference(*shots).convert("L").histogram()
        worst = max(worst, sum(hist[32:]) / (shots[0].size[0] * shots[0].size[1]) * 100)
        if i in (1, min(a, b)):      # 첫 쪽과 마지막 쪽을 나란히: 왼쪽이 이 앱, 오른쪽이 뚝딱 웹
            w, h = shots[0].size
            side = Image.new("RGB", (w * 2 + 24, h), "white")
            side.paste(shots[0], (0, 0))
            side.paste(shots[1], (w + 24, 0))
            side.save(out / f"{name}-{'first' if i == 1 else 'last'}-app-vs-web.png")
    ok(f"{name} PDF: 쪽마다의 화면이 같다(100dpi, 뚜렷이 다른 픽셀 0.1% 아래)", worst < 0.1, f"가장 많이 다른 쪽이 {worst:.3f}%")


def compare_hwpx(ours: Path, theirs: Path) -> None:
    za, zb = zipfile.ZipFile(ours), zipfile.ZipFile(theirs)
    differ = [n for n in za.namelist() if n not in zb.namelist() or za.read(n) != zb.read(n)]
    dates = lambda z: re.sub(rb'(<opf:meta name="(Created|Modified)Date"[^>]*>)[^<]*', rb"\1", z.read("Contents/content.hpf"))  # noqa: E731
    ok("한글 파일: 압축 안의 파일 목록과 순서가 같다", za.namelist() == zb.namelist(), f"{len(za.namelist())}개")
    ok("한글 파일: 내용이 같다(다른 것은 만든 시각뿐)", set(differ) <= {"Contents/content.hpf"} and dates(za) == dates(zb),
       f"다른 파일: {differ or '없음'} · 본문 sha256 {hashlib.sha256(za.read('Contents/section0.xml')).hexdigest()[:12]}")


def check_hwpx_design(page: Page, task_id: int) -> None:
    url = f"{BASE}/api/generations/{task_id}/hwpx"
    # Reject options upstream cannot serialize rather than accepting the UI value.
    rejected = page.request.post(url, data={"font_size": 18, "paper": "B4", "header_right": "기말고사"})
    ok("한글 파일은 반영할 수 없는 판형 설정을 거절한다", rejected.status == 422)
    response = page.request.post(url, data={"font_size": 13.5}, timeout=120_000)
    events = [json.loads(line[6:]) for line in response.text().splitlines() if line.startswith("data: ")]
    done = next((e for e in events if e.get("done")), None)
    if not done:
        ok("한글 파일의 본문 글자 크기 13.5pt가 실제 XML에 반영된다", False, str(events[-1:] or response.status))
        return
    file = page.request.get(BASE + done["url"])
    with zipfile.ZipFile(io.BytesIO(file.body())) as z:
        root = ElementTree.fromstring(z.read("Contents/header.xml"))
        char = root.find(".//{http://www.hancom.co.kr/hwpml/2011/head}charPr[@id='0']")
        size = char.get("height") if char is not None else None
    ok("한글 파일의 본문 글자 크기 13.5pt가 실제 XML에 반영된다", size == "1350", f"height={size}")


# ---------------------------------------------------------------- 본 흐름

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--real-llm", action="store_true")
    ap.add_argument("--variant")
    ap.add_argument("--workbook")
    ap.add_argument("--out")
    args = ap.parse_args()
    out = Path(args.out or tempfile.mkdtemp(prefix="pa-export-stage-"))
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")
    app = start_app(args.real_llm)
    from app import export
    from app.config import settings

    web = settings.tukddak_web_url
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR")
            page = ctx.new_page()
            login(page, email, password)
            from app import db

            user_id = db.engine().connect().exec_driver_sql("select user_id from connections where provider='tukddak' limit 1").scalar()      # 방금 로그인한 그 계정(빈 DB 라 하나뿐이다)
            picks = {k: tuple(v.split(":")) if v else None for k, v in (("variant", args.variant), ("workbook", args.workbook))}
            made = seed(user_id, picks)
            ok("stage 계정에 받을 변형문제와 워크북이 있다(새로 만들지 않았다)", set(made) == {"variant", "workbook"}, str({k: (v["title"], v["sheet"][:8]) for k, v in made.items()}))
            r = httpx.post(f"{settings.supabase_url}/auth/v1/token", params={"grant_type": "password"}, headers={"apikey": settings.supabase_key},
                           json={"email": email, "password": password}, timeout=20)      # 뚝딱의 저장값을 읽어 보고, 견줄 때 선생님 자신의 브라우저처럼 쓰는 로그인
            session = {**r.json(), "url": settings.supabase_url, "key": settings.supabase_key}
            saved = stored_view(session, made["variant"]["sheet"])
            page.get_by_role("navigation", name="화면 이동").get_by_role("button", name="맡긴 일").click()
            page.locator(".gen-result").first.wait_for(timeout=15000)
            cards = {k: page.locator(".gen-result", has_text=v["title"]).first for k, v in made.items()}
            page.screenshot(path=str(out / "phone-result-cards.png"))

            v = cards["variant"]
            pdf, name, sec, notes = download(page, v.get_by_role("button", name="PDF 받기"))
            (out / "variant.pdf").write_bytes(pdf)
            ok("변형문제 PDF 가 휴대폰 폭의 결과 카드에서 받아진다", pdf.startswith(b"%PDF") and pdf_pages(pdf) > 1 and name.endswith(".pdf"), f"{name} · {pdf_pages(pdf)}쪽 · {len(pdf):,}B · {sec}초")
            ok("만드는 동안 진행이 보인다", len(notes) >= 2 and all("PDF ·" in n for n in notes), " → ".join(notes))
            hw, hname, hsec, notes = download(page, v.get_by_role("button", name="한글 파일 받기"))
            (out / "variant.hwpx").write_bytes(hw)
            info = export.check_hwpx(hw)
            ok("변형문제 한글 파일이 받아지고 열리는 파일이다(압축 구조, 안의 문서)", info["paragraphs"] > 0 and hname.endswith(".hwpx"), f"{hname} · 문단 {info['paragraphs']} · {len(hw):,}B · {hsec}초 · {' → '.join(notes)}")
            check_hwpx_design(page, made["variant"]["task_id"])

            v.get_by_role("button", name="문항 넘겨 보기").click()
            viewer = page.locator(".viewer")
            viewer.get_by_role("button", name="PDF 받기").wait_for(timeout=20000)
            page.screenshot(path=str(out / "phone-viewer.png"))
            pdf2, _, sec2, _ = download(page, viewer.get_by_role("button", name="PDF 받기"))
            hw2, _, hsec2, _ = download(page, viewer.get_by_role("button", name="한글 파일 받기"))
            ok("문항 넘겨 보기에서도 둘 다 받아진다", pdf_pages(pdf2) == pdf_pages(pdf) and export.check_hwpx(hw2)["paragraphs"] == info["paragraphs"], f"PDF {sec2}초 · 한글 {hsec2}초")
            viewer.get_by_role("button", name="닫기").click()

            w = cards["workbook"]
            wpdf, wname, wsec, _ = download(page, w.get_by_role("button", name="PDF 받기"))
            (out / "workbook.pdf").write_bytes(wpdf)
            ok("워크북 PDF 가 받아진다", wpdf.startswith(b"%PDF") and pdf_pages(wpdf) >= 1, f"{wname} · {pdf_pages(wpdf)}쪽 · {len(wpdf):,}B · {wsec}초")
            r = page.request.post(f"{BASE}/api/generations/{made['workbook']['task_id']}/hwpx")
            ok("워크북에는 한글 파일 버튼이 없고, 주소로 불러도 뚝딱의 안내로 답한다", w.get_by_role("button", name="한글 파일 받기").count() == 0 and r.status == 422, r.text()[:120])

            # 대화에서 부탁하기
            page.get_by_role("navigation", name="화면 이동").get_by_role("button", name="대화").click()
            for ask, label in (("방금 만든 자료 PDF 로 줘", "PDF 받기"), ("한글 파일로도 줘", "한글 파일 받기")):
                page.locator("textarea").fill(ask)
                page.locator("textarea").press("Enter")
                page.locator(".composer[data-busy='1']").wait_for(timeout=5000)
                page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
                card = page.locator(".file-card").last
                has = card.count() == 1 and card.get_by_role("button", name=label).count() == 1
                ok(f"대화에서 \"{ask}\"라고 하면 받기 카드가 붙는다" + (" (실제 모델)" if args.real_llm else " (가짜 모델)"), has, card.inner_text().replace("\n", " · ") if card.count() else "카드 없음")
                if has:
                    data, cname, csec, _ = download(page, card.get_by_role("button", name=label))
                    ok(f"그 카드의 '{label}'로 파일이 내려온다", len(data) > 1000 and cname.endswith(".pdf" if "PDF" in label else ".hwpx"), f"{cname} · {csec}초")
            page.screenshot(path=str(out / "phone-chat-cards.png"))

            # 이번 파일만 다르게: 표지와 해설지를 빼 달라고 한다
            page.locator("textarea").fill("표지 빼고 해설지도 빼고 PDF 로 줘")
            page.locator("textarea").press("Enter")
            page.locator(".composer[data-busy='1']").wait_for(timeout=5000)
            page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
            card = page.locator(".file-card").last
            ok("대화에서 \"표지 빼고 해설지도 빼고 PDF 로 줘\"라고 하면 그 부탁이 적힌 받기 카드가 붙는다", "표지 빼고" in card.inner_text() and "해설지 빼고" in card.inner_text(),
               card.inner_text().replace("\n", " · "))
            opt, _, osec, notes = download(page, card.get_by_role("button", name="PDF 받기"))
            (out / "variant.options.pdf").write_bytes(opt)
            ok("그 카드로 받은 PDF 는 표지와 해설지가 빠져 쪽수가 준다", 0 < pdf_pages(opt) < pdf_pages(pdf), f"{pdf_pages(pdf)}쪽 → {pdf_pages(opt)}쪽 · {osec}초 · {' → '.join(notes)}")
            switches = last_card(page).get("options") or {}
            page.screenshot(path=str(out / "phone-options-card.png"))

            # 스위치가 아닌 설정: 표지 제목과 선생님 이름, 판형, 글자 크기, 머리말
            page.locator("textarea").fill("표지 제목은 '기말 대비', 선생님 이름은 김뚝딱으로 하고, 머리말 오른쪽은 '2학기 기말고사', 1단에 글자 크기 11로 PDF 줘")
            page.locator("textarea").press("Enter")
            page.locator(".composer[data-busy='1']").wait_for(timeout=5000)
            page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
            card = page.locator(".file-card").last
            design = last_card(page).get("options") or {}
            want = {"cover": True, "layout": "1단", "font_size": 11.0, "cover_title": "기말 대비", "teacher_name": "김뚝딱", "header_right": "2학기 기말고사"}
            ok("대화에서 표지 제목, 선생님 이름, 머리말, 판형, 글자 크기를 말하면 그 값이 받기 카드에 실린다", design == want, f"{card.inner_text().replace(chr(10), ' · ')} | {design}")
            des, _, dsec, notes = download(page, card.get_by_role("button", name="PDF 받기"))
            (out / "variant.design.pdf").write_bytes(des)
            ok("그 카드로 받은 PDF 가 내려온다(1단이라 쪽수가 는다)", pdf_pages(des) > pdf_pages(pdf), f"{pdf_pages(pdf)}쪽 → {pdf_pages(des)}쪽 · {dsec}초 · {' → '.join(notes)}")
            if shutil.which("pdftotext"):
                text = subprocess.run(["pdftotext", str(out / "variant.design.pdf"), "-"], capture_output=True, text=True).stdout
                ok("표지 제목, 선생님 이름, 머리말이 인쇄본에 들어갔다", all(w in text for w in ("기말 대비", "김뚝딱", "2학기 기말고사")))
            ok("이 앱에서 설정을 바꿔 받은 뒤에도 뚝딱에 저장된 그 자료의 설정은 그대로다", stored_view(session, made["variant"]["sheet"]) == saved)
            page.screenshot(path=str(out / "phone-design-card.png"))

            # 다른 사람(로그인하지 않은 브라우저)은 받을 수 없다
            anon = b.new_context().request
            ok("로그인하지 않으면 받을 수 없다", anon.get(f"{BASE}/api/generations/{made['variant']['task_id']}/pdf").status == 401)
            b.close()

        if args.compare:
            for kind, fmt in (("variant", "pdf"), ("variant", "hwpx"), ("workbook", "pdf")):
                direct(session, web, made[kind]["project"], made[kind]["sheet"], fmt, out / f"{kind}.web.{fmt}")
            compare_pdf("variant", out / "variant.pdf", out / "variant.web.pdf", out)
            compare_pdf("workbook", out / "workbook.pdf", out / "workbook.web.pdf", out)
            compare_hwpx(out / "variant.hwpx", out / "variant.web.hwpx")
            # 설정을 바꾼 파일도 견준다: 뚝딱 웹에서 같은 값을 화면으로 직접 넣고 내보낸 것과(저장은 막은 채로)
            v = made["variant"]
            direct(session, web, v["project"], v["sheet"], "pdf", out / "variant.options.web.pdf", switches)
            compare_pdf("variant(표지·해설지 빼고)", out / "variant.options.pdf", out / "variant.options.web.pdf", out)
            direct(session, web, v["project"], v["sheet"], "pdf", out / "variant.design.web.pdf", design)
            compare_pdf("variant(표지 제목·1단·글자 11)", out / "variant.design.pdf", out / "variant.design.web.pdf", out)
            ok("견준 뒤에도 뚝딱에 저장된 그 자료의 설정은 그대로다", stored_view(session, v["sheet"]) == saved)
    finally:
        os.killpg(app.pid, 15)
    failed = [n for n, p, _ in results if not p]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else "") + f"\n받은 파일: {out}")
    sys.exit(1 if failed else 0)


DB = f"agent_stage_{APP}"
LOG = Path(tempfile.gettempdir()) / "pa-export-stage-check.log"
ENV = {"REQUIRE_LOGIN": "1", "LOGIN_ALLOWED_EMAILS": "", "BROWSER_MODE": "fake", "PUBLIC_BASE_URL": BASE, "USAGE_ANALYSIS": "0", "TUKDDAK_DEV_TOKEN": "",
       "TOKEN_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(), "SESSION_SECRET": base64.urlsafe_b64encode(os.urandom(32)).decode(),
       "DATABASE_URL": f"postgresql+psycopg://{PG}/{DB}", "DBOS_SYSTEM_DATABASE_URL": f"postgresql://{PG}/{DB}_dbos"}
os.environ.update(ENV)      # 이 스크립트도 같은 DB 와 보관 키로 앱의 코드를 부른다(문제지 고르기, 맡긴 일에 올리기)

if __name__ == "__main__":
    from app.config import settings as _settings

    if STAGE not in (_settings.supabase_url or ""):
        sys.exit("SUPABASE_URL 이 뚝딱 stage 가 아니에요. 이 확인은 stage 의 테스트 계정으로만 합니다.")
    main()
