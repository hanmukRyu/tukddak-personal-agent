"""선생님이 보낸 자료(사진, PDF, 한글 파일, 붙여 넣은 지문)를 실제 브라우저(휴대폰 크기)로 처음부터 끝까지 확인한다.

뚝딱 대신 흉내 서버(evals/tukddak_stub.py)를, 모델 대신 가짜(규칙)를 쓴다. 그래서 여기서 보는 것은 읽는 솜씨나 의도 읽기의 정확도가 아니라 흐름이다:
올리기 → 올리는 중·읽는 중 표시 → 보내기 → (말이 없으면 고르기 카드) → 일 → 결과 카드, 그리고 뚝딱에 쓰는 일은 확인 카드를 눌러야만 일어나는지.
가짜 모델은 사진을 읽지 못해서 파일 이름에 따라 정해 둔 내용으로 읽는다(app/materials_fake.py). 실제 모델로 읽고 의도를 맞히는지는
scripts/material_stage_check.py 와 evals/intent_eval.py 가 본다.

    .venv/bin/python scripts/material_flow_check.py        # 화면은 frontend/dist 를 쓴다(먼저 npm run build)
화면은 docs/demo/materials/ 에 남는다.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PA_CHECK_PORT", "8793")
os.environ.setdefault("PA_CHECK_STUB_PORT", "8794")

from app import materials_fake as fake  # noqa: E402
from evals import material_samples as samples  # noqa: E402
from evals.tukddak_stub import TEACHER, serve  # noqa: E402
from scripts import generation_flow_check as base  # noqa: E402
from scripts.generation_flow_check import BASE, STUB, login, new_story, ok, results, start_app, wait_done  # noqa: E402

SHOTS = ROOT.parent / "docs" / "demo" / "materials"
EXAM = [{"number": "30", "instruction": fake.SAMPLE_INSTRUCTION, "passage": fake.SAMPLE_PASSAGE, "choices": fake.SAMPLE_CHOICES}]
OWN = [{"passage": fake.OWN_PASSAGE}]


def shot(page: Page, name: str) -> None:
    page.wait_for_timeout(400)
    page.screenshot(path=str(SHOTS / name))


def new_chat(page: Page) -> None:
    new_story(page)


def mine(page: Page):
    """선생님이 마지막으로 보낸 말(보낸 자료가 붙는 자리). 채팅은 하나라 앞 이야기의 것도 화면에 있어서, 방금 것으로 좁혀 본다."""
    return page.locator(".msg.user").last


def answer(page: Page):
    """마지막 답."""
    return page.locator(".msg.assistant").last


def attach(page: Page, files: list[tuple[str, str, bytes]], wait: bool = True) -> None:
    """파일을 고른다(화면의 '사진·파일 고르기'가 여는 입력에 넣는다). wait 면 다 읽을 때까지 기다린다."""
    page.locator("input[data-attach='files']").set_input_files([{"name": n, "mimeType": m, "buffer": b} for n, m, b in files])
    page.locator(".attach-chip").nth(len(files) - 1).wait_for()
    if wait:
        page.wait_for_function("(n) => document.querySelectorAll('.attach-chip[data-state=ready], .attach-chip[data-state=failed]').length >= n", arg=len(files), timeout=60000)


def send(page: Page, text: str = "") -> None:
    if text:
        page.locator("textarea").fill(text)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=8000)
    page.locator(".composer[data-busy='0']").wait_for(timeout=90000)
    page.wait_for_timeout(700)


def last(page: Page) -> str:
    return page.locator(".msg.assistant").last.inner_text()


def photo(name: str, blocks=EXAM, title: str = "2026학년도 9월 고2 전국연합학력평가") -> tuple[str, str, bytes]:
    return (name, "image/jpeg", samples.photo(blocks, title=title, underline="an evergreen tree"))


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    pdf = samples.text_pdf(EXAM, title="영어 영역")      # 브라우저로 찍는 PDF 라서 화면용 브라우저를 열기 전에 만들어 둔다
    stub, world = serve(STUB)
    app = start_app(FAKE_READ_SEC="1.2")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR", has_touch=True, is_mobile=True)
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
            page = ctx.new_page()
            login(page, "teacher@example.com")

            # ---------------------------------------------------------------- 올리기: 버튼, 올리는 중, 읽는 중, 읽은 결과
            ok("첫 화면이 사진·파일·주소를 보낼 수 있다고 알려 준다", "사진, PDF, 한글 파일, 주소를 보내 주시면" in page.locator(".welcome").inner_text())
            page.get_by_role("button", name="사진이나 파일 보내기").click()
            menu = page.locator(".attach-menu")
            ok("올리기 버튼을 누르면 '사진 찍기'와 '사진·파일 고르기'가 나온다", menu.inner_text().split("\n")[:2] == ["사진 찍기", "사진·파일 고르기"], menu.inner_text())
            ok("사진 찍기는 휴대폰의 뒤쪽 카메라를 연다", page.locator("input[data-attach='camera']").get_attribute("capture") == "environment")
            shot(page, "1-attach-menu.png")
            attach(page, [photo("시험지.jpg")], wait=False)
            chip = page.locator(".attach-chip").first
            page.wait_for_function("() => /읽는 중|올리는 중/.test(document.querySelector('.attach-chip small')?.innerText || '')", timeout=8000)
            seen = chip.locator("small").inner_text()
            ok("올리는 동안과 읽는 동안 지금 무엇을 하는지 칩에 보인다", "읽는 중" in seen or "올리는 중" in seen, seen)
            shot(page, "2-reading.png")
            page.locator(".attach-chip[data-state='ready']").wait_for(timeout=30000)
            ok("다 읽으면 무엇이 들어 있는지 한 줄로 보인다", chip.locator("small").inner_text() == "문제 1개 (30번)", chip.inner_text())
            ok("글을 쓰지 않아도 자료만으로 보낼 수 있다", page.locator(".send").is_enabled())
            shot(page, "3-read.png")

            # ---------------------------------------------------------------- 말 없이 보내면: 짐작하지 않고 고르게 한다
            send(page)
            card = page.locator(".choices-card").last
            labels = card.locator("button").all_inner_texts()
            ok("자료만 보내면 할 수 있는 일을 고르는 카드가 나온다", labels == ["문제 풀기", "해석본 만들기", "뚝딱 자료함에 넣기", "출처 찾기", "변형문제 만들기", "워크북 만들기"], str(labels))
            ok("보낸 사진이 내 말풍선 자리에 보인다", mine(page).locator(".sent-thumb img").count() == 1)
            ok("풀이나 해석을 짐작으로 먼저 하지 않았다", answer(page).locator(".work-card").count() == 0)
            ok("자료의 글이 섞인 이야기라고 알린다", "보내 주신 자료에서 읽은 내용이 섞여 있어요" in page.locator(".msgs").inner_text())
            shot(page, "4-choices.png")
            card.locator("button[data-choice='solve']").click()
            page.locator(".composer[data-busy='1']").wait_for(timeout=8000)
            page.locator(".composer[data-busy='0']").wait_for(timeout=60000)
            work = page.locator(".work-card").last
            ok("선택지를 누르면 그 일이 바로 된다(문제 풀기 → 정답과 풀이 카드)", "정답과 풀이" in work.inner_text() and "30번 ②" in work.inner_text(), work.inner_text())
            work.get_by_role("button", name="풀이 보기").click()
            text = work.locator(".work-text").inner_text()
            ok("풀이를 펼치면 문항별 정답과 근거가 보이고, 뚝딱에 같은 문항이 있으면 공식 정답이라고 적힌다", "2026년 9월 고2 모의고사 30번의 공식 정답이에요" in text, text[:200])
            shot(page, "5-solved.png")

            # ---------------------------------------------------------------- 해석본: 말로 부탁하면 바로
            new_chat(page)
            attach(page, [photo("본문 지문.jpg", OWN, "Unit 3. Why Examples Stick")])
            send(page, "해석본 만들어 줘")
            work = page.locator(".work-card").last
            ok("\"해석본 만들어 줘\"는 되묻지 않고 해석본 카드를 붙인다", "해석본" in work.inner_text() and "지문 1개 · 4문장" in work.inner_text() and answer(page).locator(".choices-card").count() == 0, work.inner_text())
            work.get_by_role("button", name="해석본 보기").click()
            ok("해석본은 문장마다 원문과 해석이 짝지어 있다", work.locator(".work-text").inner_text().startswith("(1) Teachers who collect short reflections"))
            work.get_by_role("button", name="복사").click()
            page.wait_for_timeout(300)
            copied = page.evaluate("navigator.clipboard.readText()")
            ok("복사를 누르면 해석본 전체가 복사된다", copied.startswith("(1) Teachers who collect") and "(4)" in copied and "<b>" not in copied, copied[:80])
            shot(page, "6-translated.png")

            # ---------------------------------------------------------------- 출처: 글자층이 있는 PDF
            new_chat(page)
            attach(page, [("9월 모의고사.pdf", "application/pdf", pdf)])
            ok("PDF 도 읽고 나면 무엇이 들어 있는지 보인다", page.locator(".attach-chip small").inner_text().startswith("문제 1개"), page.locator(".attach-chip").inner_text())
            send(page, "이거 출처가 어디야?")
            src_card = page.locator(".done-card").last
            ok("출처는 뚝딱의 지문과 맞춰 본 것을 카드로 보여 준다", "출처를 찾았어요" in src_card.inner_text() and "2026년 9월 고2 모의고사 30번" in src_card.inner_text(), src_card.inner_text())
            ok("PDF 는 첫 쪽 그림과 함께 보낸 자리에 남는다", mine(page).locator(".sent-thumb img").count() == 1)
            shot(page, "7-source.png")

            # ---------------------------------------------------------------- 자료함에 넣기: 한글 파일, 확인 카드를 눌러야만
            new_chat(page)
            attach(page, [("3과 본문.hwpx", "application/octet-stream", samples.hwpx(["Unit 3", fake.OWN_PASSAGE]))])
            ok("한글 파일(.hwpx)도 읽는다", page.locator(".attach-chip small").inner_text() == "영어 지문 1개", page.locator(".attach-chip").inner_text())
            before = len(world.user_passage_sources)
            send(page, "이거 뚝딱 자료함에 넣어 줘")
            appr = page.locator(".card.approval").last
            ok("자료함에 넣기는 확인 카드를 띄운다(묶음 이름, 지문, 크레딧이 들지 않는다는 것)",
               "뚝딱 자료함에 넣을까요?" in appr.inner_text() and "들지 않아요" in appr.inner_text() and "3과 본문" in appr.inner_text(), appr.inner_text())
            ok("버튼을 누르기 전에는 뚝딱에 아무것도 쓰지 않는다", len(world.user_passage_sources) == before and not [r for r in world.requests if "/passage/" in r[1]])
            ok("한글 파일은 파일 이름과 함께 보낸 자리에 남는다", "3과 본문.hwpx" in mine(page).locator(".sent-file").inner_text())
            shot(page, "8-register-card.png")
            appr.get_by_role("button", name="넣기").click()
            page.wait_for_function("() => document.body.innerText.includes('묶음으로 지문 1개를 넣었어요')", timeout=30000)
            src = world.user_passage_sources[-1]
            ok("'넣기'를 누르면 뚝딱 자료함에 그 선생님의 묶음으로 들어간다", src["user_id"] == TEACHER and src["source_name"] == "3과 본문" and
               [p["passage_text"] for p in world.user_passages if p["source_id"] == src["id"]] == [fake.OWN_PASSAGE], str(src))
            ok("넣는 데 크레딧이 나가지 않았다", world.balance() == 1240, str(world.balance()))
            shot(page, "9-registered.png")

            # ---------------------------------------------------------------- 이걸로 만들기: 뚝딱에 없는 지문은 넣고 나서 만들기 카드, 있는 지문은 바로
            new_chat(page)
            attach(page, [photo("새 본문 지문.jpg", [{"passage": fake.OWN_PASSAGE.replace("Teachers", "Coaches").replace("lesson", "practice")}], "Reading 5")])
            # (가짜 모델은 사진을 이름으로 읽는다: '지문'이 든 이름은 정해 둔 지문 하나다. 위에서 이미 넣은 지문이라 여기서는 이미 있다고 나온다)
            send(page, "이걸로 변형문제 3문제 만들어 줘")
            gen = page.locator(".card.approval").last
            ok("이미 자료함에 있는 지문이면 다시 넣지 않고 그 지문으로 만들기 카드를 띄운다", "45크레딧으로 만들까요?" in gen.inner_text() and "3과 본문" in gen.inner_text(), gen.inner_text())
            shot(page, "10-make-from-registered.png")
            new_chat(page)
            attach(page, [photo("시험지.jpg")])
            send(page, "이걸로 변형문제 3문제 만들어 줘")
            gen = page.locator(".card.approval").last
            ok("뚝딱에 있는 모의고사 지문이면 자료함에 넣지 않고 그 원본으로 만든다(크레딧도 모의고사 단가)",
               "15크레딧으로 만들까요?" in gen.inner_text() and "2026년 9월 고2 모의고사 30번" in gen.inner_text(), gen.inner_text())
            gen.get_by_role("button", name="만들기").click()
            t = wait_done(page, 1)
            ok("확인 카드의 '만들기'를 누르면 기존 만들기 흐름 그대로 진행되고 결과 카드가 온다", t["status"] == "done" and page.locator(".gen-result, .result-card, .card").count() > 0, str(t.get("status")))
            shot(page, "11-made-from-photo.png")

            # ---------------------------------------------------------------- 뚝딱에 없는 새 지문: 넣기 → 이어서 만들기 카드
            world.user_passage_sources[:] = [s for s in world.user_passage_sources if s["id"] != src["id"]]      # 위에서 넣은 묶음을 치우고 처음 보는 지문으로 만든다
            world.user_passages[:] = [x for x in world.user_passages if x["source_id"] != src["id"]]
            new_chat(page)
            attach(page, [photo("본문 지문.jpg", OWN, "Unit 3. Why Examples Stick")])
            send(page, "이걸로 변형문제 3문제 만들어 줘")
            reg = page.locator(".card.approval").last
            ok("뚝딱에 없는 지문으로 만들어 달라면 먼저 자료함에 넣는 확인 카드가 뜨고, 그다음에 만들기 카드를 띄운다고 적혀 있다",
               "뚝딱 자료함에 넣을까요?" in reg.inner_text() and "변형문제 만들기 확인 카드를 띄워요" in reg.inner_text(), reg.inner_text())
            balance = world.balance()
            reg.get_by_role("button", name="넣기").click()
            page.wait_for_function("() => document.body.innerText.includes('이어서 변형문제를 만들 내용이에요')", timeout=30000)
            page.wait_for_timeout(3500)
            gen = page.locator(".card.approval").last
            ok("넣고 나면 크레딧이 적힌 만들기 확인 카드가 이어서 뜬다(누르기 전에는 차감이 없다)",
               "45크레딧으로 만들까요?" in gen.inner_text() and world.balance() == balance, gen.inner_text())
            shot(page, "12-register-then-make.png")

            # ---------------------------------------------------------------- 여러 장, 못 읽는 파일, 수업 자료가 아닌 것
            new_chat(page)
            attach(page, [photo("1쪽 시험지.jpg"), photo("2쪽 시험지.jpg")])
            ok("여러 장을 한 번에 올리면 장마다 칩이 생긴다", page.locator(".attach-chip[data-state='ready']").count() == 2)
            send(page, "풀어 줘")
            ok("여러 장의 문항을 한 번에 푼다", "2문항" in page.locator(".work-card").last.inner_text(), page.locator(".work-card").last.inner_text())
            ok("보낸 사진이 장마다 보인다", mine(page).locator(".sent-thumb").count() == 2)
            new_chat(page)
            attach(page, [("기말 대비.hwp", "application/octet-stream", samples.old_hwp())])
            bad = page.locator(".attach-chip[data-state='failed']")
            ok("옛 한글 파일(.hwp)은 읽는 척하지 않고, 무엇을 대신 보내면 되는지 칩에 적는다", "HWPX 나 PDF 로 바꿔서" in bad.inner_text() and "화면을 찍어서" in bad.inner_text(), bad.inner_text())
            ok("읽지 못한 파일만 있으면 보내기 버튼이 눌리지 않는다", page.locator(".send").is_disabled())
            shot(page, "13-old-hwp.png")
            bad.get_by_role("button", name="기말 대비.hwp 빼기").click()
            ok("칩의 ×로 뺄 수 있다", page.locator(".attach-chip").count() == 0)
            attach(page, [photo("학부모 상담 공지.jpg", [{"passage": "학부모 상담 주간 안내\n12월 9일(수) 15시부터 2학년 교무실에서 진행합니다."}], "가정통신문")])
            ok("영어 수업 자료가 아니면 그렇다고 칩에 보인다", page.locator(".attach-chip small").inner_text() == "영어 지문이나 문제는 없어요", page.locator(".attach-chip").inner_text())
            send(page)
            ok("수업 자료가 아닌 것에는 풀이·해석 선택지를 내밀지 않는다", answer(page).locator(".choices-card").count() == 0 and "영어 수업 자료는 아니네요" in last(page), last(page))

            # ---------------------------------------------------------------- 붙여 넣은 지문
            new_chat(page)
            page.locator("textarea").fill(fake.OWN_PASSAGE)
            send(page)
            ok("영어 지문을 통째로 붙여 넣으면 자료로 받아 고르게 한다(문제가 없으니 '문제 풀기'는 없다)",
               page.locator(".choices-card").last.locator("button").all_inner_texts()[:2] == ["해석본 만들기", "뚝딱 자료함에 넣기"], page.locator(".choices-card").last.inner_text())

            # ---------------------------------------------------------------- 지우기
            new_chat(page)
            attach(page, [photo("시험지.jpg")])
            send(page, "풀어 줘")
            mine(page).locator(".sent-thumb").first.click()
            sheet = page.locator(".file-sheet")
            ok("보낸 자료를 누르면 크게 보이고, 원본이 일주일 뒤에 지워진다는 것과 지우기 버튼이 있다", "일주일 뒤에 지워져요" in sheet.inner_text() and "자료 지우기" in sheet.inner_text(), sheet.inner_text())
            shot(page, "14-file-sheet.png")
            att_id = page.evaluate("() => Number(document.querySelector('.file-sheet img').src.split('/').at(-2))")
            sheet.get_by_role("button", name="자료 지우기").click()
            sheet.get_by_role("button", name="지우기", exact=True).click()
            page.locator(".sent-file.gone").wait_for(timeout=10000)
            ok("지우면 대화에는 '지운 자료'로만 남고 그림은 더 내주지 않는다", page.request.get(f"{BASE}/api/attachments/{att_id}/preview").status == 404)

            # ---------------------------------------------------------------- 뚝딱 로그인이 끝났을 때, 다른 선생님
            new_chat(page)
            attach(page, [photo("본문 지문.jpg", OWN, "Unit 3")])
            world.expire_tokens()
            world.revoke_refresh()
            send(page, "자료함에 넣어 줘")
            ok("뚝딱 로그인이 끝났으면 자료함에 넣지 못하는 까닭을 말한다", "로그인이 만료" in last(page) and answer(page).locator(".card.approval.pending").count() == 0, last(page))
            world.refresh_ok = True
            work_id = page.request.get(f"{BASE}/api/threads").json()
            other = b.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR").new_page()
            login(other, "other@example.com")
            ok("다른 선생님은 이 선생님이 올린 자료와 그 결과를 볼 수 없다",
               all(other.request.get(f"{BASE}{path}").status == 404 for path in (f"/api/attachments/{att_id}", f"/api/attachments/{att_id}/preview", "/api/works/1"))
               and other.request.get(f"{BASE}/api/threads").json() == [] and len(work_id) > 0)
            b.close()
    finally:
        os.killpg(app.pid, 15)
        stub.shutdown()
    failed = [n for n, p, _ in results if not p]
    print(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    _ = (base, time)
    main()
