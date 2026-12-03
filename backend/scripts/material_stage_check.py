"""선생님이 보낸 자료를 실제 뚝딱 stage 와 실제 모델로 처음부터 끝까지 확인한다(휴대폰 크기 화면).

    .venv/bin/python scripts/material_stage_check.py                # 의도별로 한 번씩: 고르기, 풀이, 해석본, 출처, 자료함에 넣기, 만들기 확인 카드, 주소
    .venv/bin/python scripts/material_stage_check.py --generate     # 더해서: 만들기 확인 카드의 '만들기'까지 누른다(변형문제 1문항. 크레딧이 나간다)
    .venv/bin/python scripts/material_stage_check.py --out <폴더>    # 화면과 시험용 자료를 남길 곳(기본: 임시 폴더)

- 뚝딱 stage 의 테스트 계정으로 한다. 로그인 정보는 Doppler(tukddak/stg_test 의 TEST_USER_EMAIL, TEST_USER_PASSWORD)에서 읽고 출력하지 않는다.
  SUPABASE_URL 이 stage 가 아니면 멈춘다.
- 시험용 자료는 이 스크립트가 만든다: 뚝딱에 이미 있는 모의고사 문항 두 개를 시험지처럼 그려 기울이고 그늘을 넣은 사진, 같은 내용의 PDF 와 한글 파일(.hwpx),
  그리고 뚝딱에 없는 지문 하나를 담은 한글 파일(자료함에 넣어 볼 것). 진짜 휴대폰으로 찍은 사진이 아니다.
- 뚝딱에 쓰는 것은 두 가지뿐이다: 자료함에 넣어 보는 시험용 묶음 하나(확인한 뒤 바로 지운다), 그리고 --generate 를 준 경우의 변형문제 1문항.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PA_CHECK_PORT", "8792")

from scripts import export_stage_check as stage  # noqa: E402
from scripts.export_stage_check import BASE, STAGE, login, ok, results, secret  # noqa: E402

stage.ENV["BROWSER_MODE"] = "playwright"      # 주소의 글을 실제로 읽는다
stage.LOG = Path(tempfile.gettempdir()) / "pa-material-stage-check.log"
ARTICLE = "https://simple.wikipedia.org/wiki/Evergreen"      # 짧은 영어 글(공개된 백과사전 글. 선생님의 정보는 보내지 않는다)
SOURCE_NAME = "뚝딱 비서 검증용 묶음(지워도 됨)"
times: dict[str, float] = {}


def attach(page: Page, name: str, mime: str, data: bytes) -> float:
    """파일을 고르고 다 읽을 때까지 걸린 시간을 잰다."""
    started = time.time()
    page.locator("input[data-attach='files']").set_input_files([{"name": name, "mimeType": mime, "buffer": data}])
    page.locator(".attach-chip[data-state='ready'], .attach-chip[data-state='failed']").first.wait_for(timeout=150000)
    return round(time.time() - started, 1)


def send(page: Page, text: str = "", timeout: int = 240000) -> float:
    started = time.time()
    if text:
        page.locator("textarea").fill(text)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=10000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=timeout)
    page.wait_for_timeout(800)
    return round(time.time() - started, 1)


def new_chat(page: Page) -> None:
    page.request.post(f"{BASE}/api/demo/new-story")      # 채팅은 하나다. 다음 말을 새 이야기로 시작하게 한다
    page.locator(".welcome-talk").wait_for()


def last(page: Page) -> str:
    return page.locator(".msg.assistant").last.inner_text()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    out = Path(args.out or tempfile.mkdtemp(prefix="pa-material-stage-"))
    out.mkdir(parents=True, exist_ok=True)
    email, password = secret("TEST_USER_EMAIL"), secret("TEST_USER_PASSWORD")
    from app import db, materials, tukddak
    from app import materials_fake as fake
    from app.config import settings
    from evals import material_samples as samples

    # 뚝딱에 있는 모의고사 문항 두 개로 시험용 자료를 만든다(테스트 계정으로 읽기만 한다)
    r = httpx.post(f"{settings.supabase_url}/auth/v1/token", params={"grant_type": "password"}, headers={"apikey": settings.supabase_key},
                   json={"email": email, "password": password}, timeout=20)
    r.raise_for_status()
    head = {"apikey": settings.supabase_key, "authorization": f"Bearer {r.json()['access_token']}"}

    def query(table: str, select: str, filters: list[tuple]) -> list[dict]:
        got = httpx.post(f"{settings.supabase_url}/functions/v1/data-query", headers=head, timeout=40,
                         json={"table": table, "select": select, "limit": 10, "filters": [{"column": c, "op": o, "value": v} for c, o, v in filters]})
        return got.json().get("data") or []

    exam = query("original_exams", "exam_id,year,month,grade", [("year", "eq", 2026), ("month", "eq", 9), ("grade", "eq", 2)])[0]
    rows = {q["number"]: q for q in query("original_questions", "number,instruction,passage_refined,passage_raw,choices,correct_answer,underlines",
                                          [("exam_id", "eq", exam["exam_id"]), ("number", "in", [21, 31])])}
    blocks = [{"number": str(n), "instruction": rows[n]["instruction"], "passage": (rows[n]["passage_refined"] or rows[n]["passage_raw"]).replace("­", "-"),
               "choices": [f"{c['label']} {c['text']}" for c in rows[n]["choices"]]} for n in (21, 31)]
    official = {str(n): materials.CIRCLED[int(rows[n]["correct_answer"]) - 1] for n in (21, 31)}
    under = ((rows[21].get("underlines") or [{}])[0] or {}).get("term") or ""
    label = f"{exam['year']}년 {exam['month']}월 고{exam['grade']} 모의고사"
    photo = samples.photo(blocks, title=f"{exam['year']}학년도 {exam['month']}월 고{exam['grade']} 전국연합학력평가 영어 영역", underline=under, tilt=2.2)
    pdf = samples.text_pdf(blocks, title="영어 영역", underline=under)
    own = samples.hwpx(["Unit 3. Why Examples Stick", fake.OWN_PASSAGE])
    for name, data in (("photo.jpg", photo), ("exam.pdf", pdf), ("own-passage.hwpx", own)):
        (out / name).write_bytes(data)

    app = stage.start_app(True)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True)
            page = ctx.new_page()
            login(page, email, password)
            user_id = db.engine().connect().exec_driver_sql("select user_id from connections where provider='tukddak' limit 1").scalar()

            # ---------------------------------------------------------------- 사진만 보내기 → 고르기 → 풀이
            times["사진 한 장 읽기"] = attach(page, "IMG_3021.jpg", "image/jpeg", photo)
            chip = page.locator(".attach-chip small").inner_text()
            ok("시험지 사진을 읽고 무엇이 들어 있는지 칩에 보인다", chip == "문제 2개 (21, 31번)", f"{chip} · {times['사진 한 장 읽기']}초")
            with db.acting_as(user_id):
                reading = db.one("select reading from attachments where user_id=:u order by id desc limit 1", u=user_id)["reading"]
            likes = [round(materials.likeness(bk["passage"], it["passage"]), 3) for bk, it in zip(blocks, reading["items"])]
            ok("사진에서 옮겨 적은 지문이 원문과 같다(낱말 네 개 토막이 겹치는 비율)", min(likes) >= 0.97, str(likes))
            ok("밑줄 친 곳과 선지 다섯 개를 그대로 옮겼다", f"<u>{under}</u>" in reading["items"][0]["passage"] and [len(it["choices"]) for it in reading["items"]] == [5, 5],
               reading["items"][0]["passage"][:80])
            times["말 없이 보내기"] = send(page)
            card = page.locator(".choices-card").last
            ok("말 없이 보내면 실제 모델도 짐작하지 않고 고르는 카드를 붙인다", card.count() == 1 and page.locator(".work-card").count() == 0, last(page)[:120])
            page.screenshot(path=str(out / "1-choices.png"))
            card.locator("button[data-choice='solve']").click()
            started = time.time()
            page.locator(".composer[data-busy='1']").wait_for(timeout=10000)
            page.locator(".composer[data-busy='0']").wait_for(timeout=240000)
            times["문제 2개 풀기"] = round(time.time() - started, 1)
            work = page.locator(".work-card").last
            sub = work.locator(".card-title small").inner_text()
            ok("문제 풀기: 두 문항의 정답이 뚝딱에 있는 공식 정답과 같다", f"21번 {official['21']}" in sub and f"31번 {official['31']}" in sub, f"{sub} · {times['문제 2개 풀기']}초")
            work.get_by_role("button", name="풀이 보기").click()
            text = work.locator(".work-text").inner_text()
            ok("풀이에 공식 정답이라는 표시와 근거가 있다", text.count("공식 정답이에요") == 2 and len(text) > 200, text[:160].replace("\n", " / "))
            ok("답에서는 정답만 짧게 말한다(풀이는 카드에)", len(last(page).split("정답과 풀이")[0]) < 260, last(page).split("정답과 풀이")[0].replace("\n", " / "))
            page.screenshot(path=str(out / "2-solved.png"))

            # ---------------------------------------------------------------- PDF → 해석본
            new_chat(page)
            times["PDF 한 쪽 읽기"] = attach(page, "9월 모의고사 21, 31번.pdf", "application/pdf", pdf)
            times["해석본(지문 2개)"] = send(page, "해석본 만들어 줘")
            work = page.locator(".work-card").last
            ok("PDF 를 보내고 \"해석본 만들어 줘\": 되묻지 않고 해석본 카드를 붙인다", "해석본" in work.inner_text() and "지문 2개" in work.inner_text() and page.locator(".choices-card").count() == 0,
               f"{work.locator('.card-title small').inner_text()} · {times['해석본(지문 2개)']}초")
            work.get_by_role("button", name="해석본 보기").click()
            text = work.locator(".work-text").inner_text()
            hangul = sum("가" <= c <= "힣" for c in text)
            ok("해석본에 문장마다 영어 원문과 한국어 해석이 있다", text.count("(1)") == 2 and hangul > 300 and blocks[0]["passage"][:40] in text, f"한글 {hangul}자 · {text[:120]!r}")
            page.screenshot(path=str(out / "3-translated.png"))

            # ---------------------------------------------------------------- 사진 → 출처
            new_chat(page)
            attach(page, "IMG_3021.jpg", "image/jpeg", photo)
            times["출처 찾기(지문 2개)"] = send(page, "이거 출처가 어디야?")
            src = page.locator(".done-card").last.inner_text()
            ok("출처 찾기: 뚝딱의 모의고사 지문과 맞춰 보고 연도·월·학년·번호를 돌려준다", f"{label} 21번" in src and f"{label} 31번" in src, f"{src!r} · {times['출처 찾기(지문 2개)']}초")
            ok("답도 그 출처를 말한다", f"{exam['year']}년 {exam['month']}월" in last(page) and "21번" in last(page), last(page)[:200].replace("\n", " / "))
            page.screenshot(path=str(out / "4-source.png"))

            # ---------------------------------------------------------------- 한글 파일 → 자료함에 넣기(확인 카드) → 넣기 → 뚝딱에서 확인 → 지우기
            def sources() -> list[dict]:
                got = httpx.get(f"{settings.supabase_url}/rest/v1/user_passage_sources", headers=head, timeout=30,
                                params={"select": "id,source_name,total_passages,input_type,deleted_at", "source_name": f"eq.{SOURCE_NAME}", "deleted_at": "is.null"})
                return got.json()

            for s in sources():      # 지난 실행이 남긴 것이 있으면 치운다
                with db.acting_as(user_id):
                    tukddak.delete_ext_source(s["id"])
            new_chat(page)
            times["한글 파일 읽기"] = attach(page, "3과 본문.hwpx", "application/octet-stream", own)
            ok("한글 파일(.hwpx)을 읽는다", page.locator(".attach-chip small").inner_text() == "영어 지문 1개", page.locator(".attach-chip").inner_text())
            send(page, f"이거 '{SOURCE_NAME}'라는 이름으로 뚝딱 자료함에 넣어 줘")
            appr = page.locator(".card.approval").last
            ok("자료함에 넣기: 확인 카드에 묶음 이름, 지문, 크레딧이 들지 않는다는 것이 적힌다",
               "뚝딱 자료함에 넣을까요?" in appr.inner_text() and SOURCE_NAME in appr.inner_text() and "들지 않아요" in appr.inner_text(), appr.inner_text().replace("\n", " / ")[:200])
            ok("'넣기'를 누르기 전에는 stage 의 자료함에 아무것도 없다", sources() == [])
            page.screenshot(path=str(out / "5-register-card.png"))
            balance = httpx.post(f"{settings.supabase_url}/functions/v1/credit-balance", headers=head, json={}, timeout=30).json().get("balance")
            started = time.time()
            appr.get_by_role("button", name="넣기").click()
            page.wait_for_function("() => document.body.innerText.includes('묶음으로 지문 1개를 넣었어요')", timeout=240000)
            times["자료함에 넣기(지문 1개)"] = round(time.time() - started, 1)
            got = sources()
            ok("'넣기'를 누르면 stage 의 뚝딱 자료함에 그 이름의 묶음이 생긴다", len(got) == 1 and got[0]["total_passages"] == 1 and got[0]["input_type"] == "text",
               f"{[(s['source_name'], s['total_passages']) for s in got]} · {times['자료함에 넣기(지문 1개)']}초")
            if got:
                saved = httpx.get(f"{settings.supabase_url}/rest/v1/user_passages", headers=head, timeout=30,
                                  params={"select": "passage_text,analysis,source_metadata,question_type,is_complete", "source_id": f"eq.{got[0]['id']}"}).json()
                ok("저장된 지문이 보낸 지문과 같고, 뚝딱의 분석과 유형 추천이 붙어 있다(뚝딱 웹으로 넣은 것과 같은 모양)",
                   len(saved) == 1 and saved[0]["passage_text"].strip() == fake.OWN_PASSAGE and bool(saved[0]["analysis"]) and "type_recommendations" in (saved[0]["source_metadata"] or {}),
                   f"분석 칸 {sorted((saved[0]['analysis'] or {}).keys())[:4]} · 메타 {sorted((saved[0]['source_metadata'] or {}).keys())}")
                after = httpx.post(f"{settings.supabase_url}/functions/v1/credit-balance", headers=head, json={}, timeout=30).json().get("balance")
                ok("넣는 데 크레딧이 나가지 않았다", after == balance, f"{balance} → {after}")
                page.screenshot(path=str(out / "6-registered.png"))
                with db.acting_as(user_id):
                    tukddak.delete_ext_source(got[0]["id"])
                ok("검증이 끝나 시험용 묶음을 지웠다(stage 의 자료함에 남지 않는다)", sources() == [])

            # ---------------------------------------------------------------- 사진 → 이걸로 만들기: 뚝딱에 있는 지문이면 그 원본으로
            new_chat(page)
            attach(page, "IMG_3021.jpg", "image/jpeg", photo)
            times["만들기 확인 카드까지"] = send(page, "21번 지문으로 변형문제 1문제만 만들어 줘")
            gen = page.locator(".card.approval").last
            ok("\"이걸로 변형문제 만들어 줘\": 뚝딱에 같은 지문이 있으면 자료함에 넣지 않고 그 모의고사 원본으로 만들기 확인 카드를 띄운다",
               "만들까요?" in gen.inner_text() and f"{label} 21번" in gen.inner_text() and "변형문제 1문항" in gen.inner_text(), gen.inner_text().replace("\n", " / ")[:240])
            page.screenshot(path=str(out / "7-make-card.png"))
            if args.generate and gen.count():
                started = time.time()
                gen.get_by_role("button", name="만들기").click()
                done = False
                for _ in range(120):
                    ts = [t for t in page.request.get(f"{BASE}/api/tasks").json() if t["kind"] == "generation"]
                    if ts and ts[0]["status"] not in ("queued", "running"):
                        done = ts[0]["status"] == "done"
                        break
                    time.sleep(3)
                times["변형문제 1문항 만들기"] = round(time.time() - started, 1)
                page.wait_for_timeout(4000)
                ok("'만들기'를 누르면 기존 만들기 흐름 그대로 뚝딱에서 만들어진다(변형문제 1문항)", done, f"{times['변형문제 1문항 만들기']}초")
                page.screenshot(path=str(out / "8-made.png"))

            # ---------------------------------------------------------------- 주소 → 해석본
            new_chat(page)
            times["주소의 글 해석본"] = send(page, f"{ARTICLE} 이 글 첫 문단만 해석해 줘", timeout=300000)
            tools = page.locator(".tool-lines").all_inner_texts()
            ok("주소를 주며 해석을 부탁하면 그 글을 자료로 받아 해석본 카드를 붙인다", any("주소의 글을 읽었어요" in t for t in tools) and page.locator(".work-card").count() == 1,
               f"{[t.replace(chr(10), ' ') for t in tools]} · {times['주소의 글 해석본']}초")
            page.screenshot(path=str(out / "9-url.png"))

            # ---------------------------------------------------------------- 읽지 못하는 형식
            new_chat(page)
            page.locator("input[data-attach='files']").set_input_files([{"name": "기말 대비.hwp", "mimeType": "application/octet-stream", "buffer": samples.old_hwp()}])
            bad = page.locator(".attach-chip[data-state='failed']")
            bad.wait_for(timeout=20000)
            ok("옛 한글 파일(.hwp)은 읽는 척하지 않고 무엇을 대신 보내면 되는지 알려 준다", "HWPX 나 PDF 로 바꿔서" in bad.inner_text(), bad.inner_text().replace("\n", " / "))
            b.close()
    finally:
        os.killpg(app.pid, 15)
    print("\n걸린 시간(초): " + ", ".join(f"{k} {v}" for k, v in times.items()))
    failed = [n for n, p, _ in results if not p]
    print(f"{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else "") + f" · 화면과 자료: {out}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    from app.config import settings as _settings

    if STAGE not in (_settings.supabase_url or ""):
        sys.exit("SUPABASE_URL 이 뚝딱 stage 가 아니에요. 이 확인은 stage 의 테스트 계정으로만 합니다.")
    main()
