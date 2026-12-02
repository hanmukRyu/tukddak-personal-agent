"""뚝딱에서 만든 자료를 파일(PDF, 한글 .hwpx)로 받기: 결과 카드의 버튼, 대화에서 부탁하기, 남의 자료와 만료된 로그인, 실패했을 때의 말.

파일은 이 서버의 브라우저가 뚝딱 웹의 내보내기를 눌러 받아 온다(app/export.py). 뚝딱은 흉내 서버가 맡고, 그 서버가 가짜 뚝딱 웹 화면도 내준다
(evals/tukddak_web_stub.py). 앞쪽 테스트는 브라우저를 가짜로 바꿔 빠르게 보고, 뒤쪽(real_)은 진짜 Chromium 으로 그 화면을 열어 끝까지 본다.
실제 뚝딱 stage 에서 받은 파일을 뚝딱 웹에서 직접 내보낸 파일과 견준 결과는 README 에 있다.
"""

import dataclasses
import io
import json
import os
import re
import shutil
import subprocess
import zipfile

import pytest

from app import auth, db, export
from app.llm import LLMResult
from evals import tukddak_web_stub
from evals.tukddak_stub import OTHER, TEACHER
from tests.conftest import wait_for
from tests.test_generation import ask, call, finished, say, tk  # noqa: F401  (tk 는 fixture)


def chromium() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return os.path.exists(p.chromium.executable_path)
    except Exception:  # noqa: BLE001
        return False


def stream(r) -> list[dict]:
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


@pytest.fixture
def real(tk, monkeypatch):  # noqa: F811
    """변형문제 30문항을 다 만들어 둔 상태. 뚝딱 웹은 흉내 서버가 내주는 가짜 화면이다."""
    tk.world.item_sec = 0.02
    tk.c.post(f"/api/approvals/{ask(tk)['id']}/approve")
    tk.task = finished(tk)
    files = export.ExportFiles(export.KEEP_SEC)
    monkeypatch.setattr(export, "_files", files)
    monkeypatch.setattr(export, "settings", dataclasses.replace(export.settings, tukddak_web_url=auth.cfg.supabase_url))
    yield tk
    files.close()


@pytest.fixture
def made(real, monkeypatch):
    """같은 상태에서 브라우저만 가짜로 바꾼다(무엇을 열라고 했는지 적어 두고, 정해 둔 파일을 돌려준다)."""
    real.runs = []

    def run(url, sheet_id, token, fmt, step, options=None):
        real.runs.append({"url": url, "sheet": sheet_id, "token": token, "fmt": fmt, "options": options or {}})
        step("뚝딱 여는 중")
        step("문항 불러오는 중")
        if fmt == "pdf":
            return {"data": b"%PDF-1.7 (test)", "name": None, "pages": 7}
        return {"data": tukddak_web_stub.hwpx("변형 문제", ["1. 문제"]), "name": "뚝딱고등학교_2학년_대비_변형_문제.hwpx", "pages": None}

    monkeypatch.setattr(export, "_run", run)
    return real


# ---------------------------------------------------------------- 브라우저가 내보내는 요청을 가리는 규칙

def test_the_browser_may_read_but_never_writes_refreshes_or_logs_out():
    g = export._Guard("https://web.tukddak.example", "https://abc.supabase.co")
    api, web = "https://abc.supabase.co", "https://web.tukddak.example"
    for method, url in [("GET", f"{web}/worksheet?project=p&sheet=s"), ("GET", f"{web}/assets/main.js"), ("GET", f"{web}/fonts/Pretendard.woff2"),
                        ("GET", f"{api}/rest/v1/worksheet_sheet_items?sheet_id=eq.s"), ("GET", f"{api}/rest/v1/profiles"), ("GET", f"{api}/auth/v1/user"),
                        ("POST", f"{api}/rest/v1/rpc/get_sheet_item_counts"), ("POST", f"{api}/functions/v1/data-query"), ("POST", f"{api}/functions/v1/credit-balance"),
                        ("GET", f"{api}/storage/v1/object/public/hwpx-templates/v1/template.hwpx"), ("GET", "blob:https://web.tukddak.example/1"), ("GET", "data:image/png;base64,AA")]:
        assert g.allows(method, url), (method, url)
    for method, url in [("PATCH", f"{api}/rest/v1/worksheet_sheets?id=eq.s"),               # 화면 설정 저장
                        ("POST", f"{api}/rest/v1/user_preferences"),                         # '최근 자료' 표시
                        ("DELETE", f"{api}/rest/v1/user_preferences?key=eq.draft"),
                        ("POST", f"{api}/rest/v1/rpc/grant_welcome_credits"), ("POST", f"{api}/rest/v1/rpc/claim_comeback_credits"),
                        ("POST", f"{api}/functions/v1/track-event"),                         # 사용 기록(분석 이벤트)
                        ("POST", f"{api}/functions/v1/variant-generate-starter"),            # 크레딧이 나가는 일
                        ("POST", f"{api}/storage/v1/object/sheet-thumbnails/u/s.webp"),      # 홈 썸네일
                        ("POST", f"{api}/auth/v1/token?grant_type=refresh_token"),           # 로그인 갱신(서버가 보관한 갱신 토큰이 죽는다)
                        ("POST", f"{api}/auth/v1/logout"),                                   # 선생님의 모든 기기가 끊긴다
                        ("POST", f"{web}/anything"), ("GET", "https://us.i.posthog.com/array/x/config.js"), ("POST", "https://us.i.posthog.com/e/"),
                        ("GET", "https://evil.example/")]:
        assert not g.allows(method, url), (method, url)
    # 흉내 서버처럼 웹과 API 가 한 주소여도 같은 규칙이다
    one = export._Guard("http://127.0.0.1:9", "http://127.0.0.1:9")
    assert one.allows("GET", "http://127.0.0.1:9/worksheet") and one.allows("GET", "http://127.0.0.1:9/rest/v1/worksheet_sheets")
    assert not one.allows("POST", "http://127.0.0.1:9/auth/v1/token") and not one.allows("PATCH", "http://127.0.0.1:9/rest/v1/worksheet_sheets")


def test_the_browser_gets_the_access_token_only():
    token = "x." + __import__("base64").urlsafe_b64encode(json.dumps({"sub": "u-1", "email": "t@example.com", "exp": 4102444800}).encode()).decode().rstrip("=") + ".sig"
    js = export._init_js(token, "sheet-1", "https://web.tukddak.example", "https://abcd.supabase.co")
    assert '"sb-abcd-auth-token"' in js and token in js and "kept-on-server" in js and '"https://web.tukddak.example"' in js
    assert "u-1" in js and export.TITLE_SEEN_KEY in js and "sheet-1" in js


def test_a_hwpx_must_open_as_a_document():
    assert export.check_hwpx(tukddak_web_stub.hwpx("제목", ["하나", "둘"])) == {"sections": 1, "paragraphs": 3, "files": 6}

    def zipped(files: dict) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, body in files.items():
                z.writestr(name, body)
        return buf.getvalue()

    good = {"mimetype": "application/hwp+zip", "Contents/content.hpf": "<a/>", "Contents/header.xml": "<a/>", "Contents/section0.xml": '<s xmlns:hp="p"><hp:p/></s>'}
    assert export.check_hwpx(zipped(good))["paragraphs"] == 1
    for broken in (b"not a zip", zipped({**good, "mimetype": "text/plain"}), zipped({k: v for k, v in good.items() if k != "Contents/section0.xml"}),
                   zipped({**good, "Contents/section0.xml": "<s><unclosed></s>"}), zipped({**good, "Contents/section0.xml": "<s/>"})):
        with pytest.raises(export.ExportError) as e:
            export.check_hwpx(broken)
        assert e.value.code == "WEB"


# ---------------------------------------------------------------- 받기 버튼 (브라우저는 가짜)

def opaque_download_url(tid: int, fmt: str, url: str) -> bool:
    return bool(re.fullmatch(rf"/api/generations/{tid}/{fmt}\?download=[A-Za-z0-9_-]{{32}}", url))


def test_the_button_exports_from_tukddak_and_serves_the_file(made):
    tid = made.task["id"]
    events = stream(made.c.post(f"/api/generations/{tid}/pdf"))
    assert [e["step"] for e in events[:-1]] == ["뚝딱 여는 중", "문항 불러오는 중"]            # 만드는 동안 지금 하는 일이 흘러온다
    done = events[-1]
    assert done["done"] is True and opaque_download_url(tid, "pdf", done["url"]) and done["pages"] == 7 and done["name"].endswith(".pdf") and done["sec"] >= 0
    # 선생님의 뚝딱 로그인으로, 그 자료의 뚝딱 웹 주소를 열라고 했다
    [run] = made.runs
    out = made.task["outcome"]
    assert run["url"] == f"{auth.cfg.supabase_url}/worksheet?project={made.world.starts()[0]['projectId']}&sheet={out['sheet_id']}" and run["sheet"] == out["sheet_id"]
    assert export._claims(run["token"])["sub"] == TEACHER
    got = made.c.get(done["url"])
    assert got.status_code == 200 and got.headers["content-type"] == "application/pdf" and got.content == b"%PDF-1.7 (test)"
    assert got.headers["content-disposition"].startswith('attachment; filename="tukddak.pdf"') and "filename*=UTF-8''" in got.headers["content-disposition"]
    assert got.headers["cache-control"] == "private, no-store" and len(made.runs) == 1      # 받을 때는 다시 만들지 않는다
    # 다시 누르면 뚝딱에서 새로 내보낸다(그사이 뚝딱에서 고친 것이 담기게)
    second = stream(made.c.post(f"/api/generations/{tid}/pdf"))[-1]
    assert second["done"] and second["url"] != done["url"] and len(made.runs) == 2
    # 한글 파일: 이름은 뚝딱이 지은 그대로다
    hw = stream(made.c.post(f"/api/generations/{tid}/hwpx"))[-1]
    assert hw["done"] and opaque_download_url(tid, "hwpx", hw["url"]) and hw["name"] == "뚝딱고등학교_2학년_대비_변형_문제.hwpx" and hw["pages"] is None
    file = made.c.get(hw["url"])
    assert file.headers["content-type"] == "application/hwp+zip" and export.check_hwpx(file.content)["paragraphs"] == 2
    assert file.headers["content-disposition"].startswith('attachment; filename="tukddak.hwpx"') and "%EB%9A%9D%EB%94%B1" in file.headers["content-disposition"]
    assert [r["fmt"] for r in made.runs] == ["pdf", "pdf", "hwpx"]
    assert made.c.post(f"/api/generations/{tid}/docx").status_code == 422      # 그 밖의 형식은 없다


def test_this_file_only_settings_go_to_the_browser_and_are_kept_apart(made):
    tid = made.task["id"]
    # 설정의 내부 정규화와 HTTP 전송은 별개다.
    assert export.options_from({"cover": "1", "explanation_sheet": "0", "answer_sheet": "true", "toc": "maybe", "evil": "1", "header": False}) == {
        "cover": True, "answer_sheet": True, "explanation_sheet": False, "header": False}
    assert export.describe({"cover": True, "explanation_sheet": False}) == "표지 넣고 · 해설지 빼고" and export.describe({}) == ""
    done = stream(made.c.post(f"/api/generations/{tid}/pdf", json={"cover": True, "explanation_sheet": False}))[-1]
    assert done["done"] and opaque_download_url(tid, "pdf", done["url"])
    assert made.runs[-1]["options"] == {"cover": True, "explanation_sheet": False}
    assert made.c.get(done["url"]).status_code == 200 and len(made.runs) == 1          # 같은 설정으로 만든 파일을 내준다
    # GET 은 파일을 다시 만들지 않는다. 기본 설정으로 받으려면 새로 POST 한다.
    assert made.c.get(f"/api/generations/{tid}/pdf").status_code == 410 and len(made.runs) == 1
    plain = stream(made.c.post(f"/api/generations/{tid}/pdf"))[-1]
    assert plain["done"] and plain["url"] != done["url"] and len(made.runs) == 2 and made.runs[-1]["options"] == {}


def test_only_values_tukddak_accepts_get_through():
    got = export.options_from({"font_size": "11.2", "line_height": 1.4, "layout": "1단", "paper": "B4", "theme": "그린", "cover_design": "그래픽형", "binding": "양면",
                               "cover_title": "  기말 대비\n변형문제\n셋째 줄  ", "teacher_name": "김뚝딱\n둘째 줄", "header_right": "", "footer_text": "x" * 80, "binding_margin": "1"})
    assert got == {"binding_margin": True, "layout": "1단", "paper": "B4", "theme": "그린", "cover_design": "그래픽형", "binding": "양면", "font_size": 11.0, "line_height": 1.4,
                   "cover_title": "기말 대비\n변형문제", "teacher_name": "김뚝딱", "header_right": "", "footer_text": "x" * 60}      # 눈금에 맞추고, 줄 수와 길이를 자른다
    # 범위 밖의 숫자, 없는 이름, 엉뚱한 값은 버린다
    assert export.options_from({"font_size": 40, "line_height": "big", "layout": "3단", "paper": "<script>", "theme": 3, "cover_title": 5, "font_size ": 9}) == {}
    assert export.describe(got) == ("제본용 여백 넣고 · 1단 · B4 · 테마 색 그린 · 표지 디자인 그래픽형 · 제본 방식 양면 · 글자 크기 11 · 줄 간격 1.4 · "
                                    "표지 제목 '기말 대비 / 변형문제' · 선생님 이름 '김뚝딱' · 머리말 오른쪽 비우고 · 바닥글 문구 '" + "x" * 60 + "'")
    assert all(export.label(k) for k in (*export.SWITCHES, *export.TEXTS, *export.NUMBERS, *export.CHOICES)) and not export.known("format")


def test_text_number_and_choice_settings_are_not_in_the_address_or_logs(made, caplog):
    tid = made.task["id"]
    want = {"layout": "1단", "font_size": 11.0, "cover_title": "기말 대비\n변형문제", "header_right": "2학기 기말고사"}
    with caplog.at_level("INFO", logger="uvicorn.error"):
        done = stream(made.c.post(f"/api/generations/{tid}/pdf", json=want))[-1]
    assert done["done"] and made.runs[-1]["options"] == want
    assert opaque_download_url(tid, "pdf", done["url"])
    assert made.c.get(done["url"]).status_code == 200 and len(made.runs) == 1
    assert "기말 대비" not in caplog.text and "2학기 기말고사" not in caplog.text
    assert made.c.post(f"/api/generations/{tid}/pdf?cover=1").status_code == 422


def test_asking_for_a_title_or_a_size_puts_it_on_the_card(made):
    made.fake.script = [call("tukddak_export_file", cover_title="기말 대비", teacher_name="김뚝딱", layout="1단", font_size=11), LLMResult("카드를 붙였어요.")]
    [tool] = [e for e in say(made.c, "표지 제목은 기말 대비, 김뚝딱 선생님으로 1단에 글자 크기 11로 PDF 줘", made.thread) if e["type"] == "tool"]
    # 표지 제목을 말했으면 표지도 넣는다
    assert tool["card"]["options"] == {"cover": True, "layout": "1단", "font_size": 11.0, "cover_title": "기말 대비", "teacher_name": "김뚝딱"}
    assert tool["card"]["sub"] == "PDF · 표지 넣고 · 1단 · 글자 크기 11 · 표지 제목 '기말 대비' · 선생님 이름 '김뚝딱'"
    # 뚝딱이 받지 않는 값은 버리고 내보내지 않는다. 안 된다고 말한다
    made.fake.script = [call("tukddak_export_file", font_size=40, layout="3단"), LLMResult("글자 크기는 8에서 24 사이로 말씀해 주세요.")]
    [tool] = [e for e in say(made.c, "글자 크기 40에 3단으로 줘", made.thread) if e["type"] == "tool"]
    assert tool["status"] == "error" and tool["summary"] == "그렇게는 바꿀 수 없어요" and "card" not in tool
    # 한글 파일에 들어가지 않는 머리말은 조용히 버리지 않는다
    made.fake.script = [call("tukddak_export_file", format="hwpx", header_right="기말고사", font_size=11), LLMResult("머리말은 PDF에서 바꿀 수 있어요.")]
    [tool] = [e for e in say(made.c, "한글 파일로", made.thread) if e["type"] == "tool"]
    assert tool["status"] == "error" and tool["summary"] == "그렇게는 바꿀 수 없어요" and "card" not in tool
    made.fake.script = [call("tukddak_export_file", format="hwpx", layout="1단", font_size=11), LLMResult("카드를 붙였어요.")]
    [tool] = [e for e in say(made.c, "한글 파일로", made.thread) if e["type"] == "tool"]
    assert tool["card"]["options"] == {"layout": "1단", "font_size": 11.0}
    # 가짜 모델의 규칙(흐름 확인이 이 길로 간다)
    made.fake.script = []
    [tool] = [e for e in say(made.c, "1단으로 글자 크기 12로 PDF 로 줘", made.thread) if e["type"] == "tool"]
    assert tool["card"]["options"] == {"layout": "1단", "font_size": 12.0}


def test_hwpx_api_rejects_unavailable_overrides_before_starting_browser(made):
    tid = made.task["id"]
    path = f"/api/generations/{tid}/hwpx"
    for options, expected in (
        ({"paper": "B4"}, "A4로 고정"),
        ({"font_size": 18}, "8~14pt"),
        ({"header_right": "기말고사"}, "머리말 오른쪽"),
    ):
        response = made.c.post(path, json=options)
        assert response.status_code == 422 and expected in response.json()["detail"]
    assert made.runs == []
    done = stream(made.c.post(path, json={"font_size": 13.5, "layout": "1단"}))[-1]
    assert done["done"] and made.runs[-1]["options"] == {"font_size": 13.5, "layout": "1단"}


def test_another_teacher_cannot_get_the_files(made):
    tid = made.task["id"]
    done = stream(made.c.post(f"/api/generations/{tid}/pdf"))[-1]      # 주인이 만들어 둔 파일이 서버에 있어도
    assert done["done"]
    other = made.login(OTHER)
    assert other.get(done["url"]).status_code == 404
    assert made.c.get(done["url"].replace("/pdf?", "/hwpx?")).status_code == 410
    for fmt in ("pdf", "hwpx"):
        assert other.post(f"/api/generations/{tid}/{fmt}").status_code == 404 and other.get(f"/api/generations/{tid}/{fmt}").status_code == 404
    assert len(made.runs) == 1
    assert made.c.post("/api/generations/999999/pdf").status_code == 404 and made.c.get("/api/generations/999999/hwpx").status_code == 404


def test_a_download_from_a_previous_process_requires_retry_without_reexport(made):
    tid = made.task["id"]
    done = stream(made.c.post(f"/api/generations/{tid}/pdf", json={"teacher_name": "김뚝딱"}))[-1]
    assert done["done"]
    export.close_exports()      # 재시작/만료 뒤에는 이 파일이 더 이상 보관돼 있지 않다
    response = made.c.get(done["url"])
    assert response.status_code == 410 and "받기 버튼을 다시 눌러 주세요" in response.text
    assert response.headers["cache-control"] == "private, no-store"
    assert len(made.runs) == 1


def test_an_expired_tukddak_login_is_said_before_anything_starts(made):
    tid = made.task["id"]
    made.world.expire_tokens()      # 뚝딱이 그 로그인을 끊었다(다른 곳에서 로그아웃했다). 갱신도 되지 않는다
    made.world.revoke_refresh()
    r = made.c.post(f"/api/generations/{tid}/pdf")
    assert r.status_code == 409 and "뚝딱 로그인이 만료" in r.json()["detail"] and "다시 로그인" in r.json()["detail"]
    page = made.c.get(f"/api/generations/{tid}/hwpx")      # 주소로 바로 와도 같은 말을 화면에 보여 준다
    assert page.status_code == 409 and "뚝딱 로그인이 만료" in page.text and page.headers["content-type"].startswith("text/html")
    assert made.runs == []
    made.fake.script = [call("tukddak_export_file"), LLMResult("뚝딱 로그인이 만료됐어요. 다시 로그인해 주세요.")]
    [tool] = [e for e in say(made.c, "PDF 로 줘", made.thread) if e["type"] == "tool"]
    assert tool["status"] == "error" and tool["summary"] == "뚝딱 로그인이 만료됐어요" and "card" not in tool


def test_a_material_deleted_in_tukddak_is_said(made):
    made.world.worksheet_sheets[:] = [s for s in made.world.worksheet_sheets if s["id"] != made.task["outcome"]["sheet_id"]]
    r = made.c.post(f"/api/generations/{made.task['id']}/pdf")
    assert r.status_code == 404 and "뚝딱에서 이 자료를 찾지 못했어요" in r.json()["detail"] and made.runs == []


def test_a_failure_says_what_went_wrong(made, monkeypatch, caplog):
    tid = made.task["id"]

    def refuse(*a, **k):
        raise export.ExportError("WEB", "뚝딱의 자료 화면이 열리지 않았어요. 잠시 뒤에 다시 받아 주세요.")

    monkeypatch.setattr(export, "_run", refuse)
    [ev] = stream(made.c.post(f"/api/generations/{tid}/pdf"))
    assert ev == {"error": "뚝딱의 자료 화면이 열리지 않았어요. 잠시 뒤에 다시 받아 주세요.", "code": "WEB"}
    assert made.c.get(f"/api/generations/{tid}/pdf").status_code == 410      # 만들어 둔 것이 없으니 내줄 파일도 없다

    def crash(*a, **k):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(export, "_run", crash)
    [ev] = stream(made.c.post(f"/api/generations/{tid}/hwpx"))
    assert ev["code"] == "ERROR" and "secret" not in ev["error"] and "만들지 못했어요" in ev["error"]
    assert "RuntimeError" in caplog.text and "secret detail" not in caplog.text


def test_asking_in_chat_attaches_a_download_card(made):
    made.fake.script = [call("tukddak_export_file"), LLMResult("아래 카드에서 받으시면 돼요.")]
    events = say(made.c, "방금 만든 거 PDF 로 줘", made.thread)
    [tool] = [e for e in events if e["type"] == "tool"]
    assert tool["status"] == "ok" and tool["tier"] == "T0" and tool["summary"] == "PDF 받기 카드를 붙였어요"
    assert tool["card"] == {"kind": "file", "format": "pdf", "title": made.task["outcome"]["title"], "task_id": made.task["id"], "sub": "PDF · 뚝딱 인쇄본 그대로"}
    assert not [e for e in events if e["type"] == "approval"]      # 읽기라서 확인 카드가 없다
    assert made.runs == []                                          # 파일은 카드의 버튼을 누를 때 만든다
    made.fake.script = [call("tukddak_export_file", format="hwpx", task_id=made.task["id"]), LLMResult("한글 파일 카드를 붙였어요.")]
    [tool] = [e for e in say(made.c, "한글 파일로 줘", made.thread) if e["type"] == "tool"]
    assert tool["card"]["format"] == "hwpx" and tool["card"]["sub"] == "한글 파일(.hwpx) · 뚝딱에서 내보낸 그대로" and tool["summary"] == "한글 파일 받기 카드를 붙였어요"
    # 가짜 모델의 규칙으로도 같은 카드가 붙는다(흐름 확인이 이 길로 간다)
    made.fake.script = []
    assert [e["card"]["format"] for e in say(made.c, "한글 파일로 줘", made.thread) if e["type"] == "tool"] == ["hwpx"]
    assert [e["card"]["format"] for e in say(made.c, "PDF 로 줘", made.thread) if e["type"] == "tool"] == ["pdf"]
    [tool] = [e for e in say(made.c, "표지 빼고 해설지 넣어서 PDF 로 줘", made.thread) if e["type"] == "tool"]
    assert tool["card"]["options"] == {"cover": False, "explanation_sheet": True} and tool["card"]["sub"] == "PDF · 표지 빼고 · 해설지 넣고"


def test_asking_for_a_different_layout_puts_it_on_the_card(made):
    made.fake.script = [call("tukddak_export_file", format="pdf", cover=True, explanation_sheet=False), LLMResult("표지를 넣고 해설지는 뺀 PDF 카드를 붙였어요.")]
    [tool] = [e for e in say(made.c, "표지 넣고 해설지는 빼서 PDF 로 줘", made.thread) if e["type"] == "tool"]
    assert tool["status"] == "ok" and tool["card"]["options"] == {"cover": True, "explanation_sheet": False}
    assert tool["card"]["sub"] == "PDF · 표지 넣고 · 해설지 빼고" and made.runs == []
    # 그 카드의 설정은 요청 본문으로 보내고 브라우저까지 간다
    assert stream(made.c.post(f"/api/generations/{made.task['id']}/pdf", json=tool["card"]["options"]))[-1]["done"]
    assert made.runs[-1]["options"] == {"cover": True, "explanation_sheet": False}
    # 한글 파일에는 표지가 들어가지 않는다. 요청하지 않은 파일을 대신 내주지 않는다.
    made.fake.script = [call("tukddak_export_file", format="hwpx", cover=True, answer_sheet=False), LLMResult("표지는 PDF에서 받을 수 있어요.")]
    events = say(made.c, "표지 넣고 정답지 빼서 한글 파일로 줘", made.thread)
    [tool] = [e for e in events if e["type"] == "tool"]
    assert tool["status"] == "error" and tool["summary"] == "그렇게는 바꿀 수 없어요" and "card" not in tool
    # 말하지 않았으면 아무 설정도 붙지 않는다(뚝딱이 쓰는 그대로)
    made.fake.script = [call("tukddak_export_file"), LLMResult("카드를 붙였어요.")]
    [tool] = [e for e in say(made.c, "PDF 로 줘", made.thread) if e["type"] == "tool"]
    assert "options" not in tool["card"] and tool["card"]["sub"] == "PDF · 뚝딱 인쇄본 그대로"


def test_a_workbook_has_no_hwpx_because_tukddak_does_not_export_one(made):
    from app import generation

    made.world.item_sec = 0.02
    with db.acting_as(TEACHER):
        refs = generation.find_material({"name": "수능특강", "lesson": "3"})["candidates"][-1]["refs"]
    made.fake.script = [call("tukddak_generate", kind="workbook", refs=refs, types=["vocab_test", "fill_blank"]), LLMResult("아래에서 확인해 주세요.")]
    card = next(e["approval"] for e in say(made.c, "수능특강 3강 워크북 만들어 줘") if e["type"] == "approval")
    made.c.post(f"/api/approvals/{card['id']}/approve")
    book = wait_for(lambda: (t := made.c.get("/api/tasks").json()) and t[0]["input"]["kind"] == "workbook" and t[0]["status"] == "done" and t[0], timeout=30)
    r = made.c.post(f"/api/generations/{book['id']}/hwpx")
    assert r.status_code == 422 and r.json()["detail"] == "워크북은 아직 한글(.hwpx) 내보내기를 지원하지 않아요. PDF 로 받아 주세요." and made.runs == []
    assert stream(made.c.post(f"/api/generations/{book['id']}/pdf"))[-1]["done"]      # PDF 는 된다
    made.fake.script = [call("tukddak_export_file", format="hwpx", task_id=book["id"]), LLMResult("워크북은 한글 파일로 받을 수 없어요. PDF 로 받으시겠어요?")]
    [tool] = [e for e in say(made.c, "워크북 한글 파일로 줘") if e["type"] == "tool"]
    assert tool["status"] == "error" and tool["summary"] == "한글 파일로는 받을 수 없어요" and "card" not in tool


def test_nothing_to_export_is_said_not_invented(tk):  # noqa: F811
    tk.fake.script = [call("tukddak_export_file"), LLMResult("아직 받을 자료가 없어요.")]
    [tool] = [e for e in say(tk.c, "PDF 로 줘") if e["type"] == "tool"]
    assert tool["status"] == "error" and "card" not in tool and tool["summary"] == "받을 자료가 없어요"
    with db.acting_as(TEACHER):
        assert export.latest_task() is None


# ---------------------------------------------------------------- 진짜 브라우저로 (뚝딱 웹은 가짜 화면)

needs_chromium = pytest.mark.skipif(not chromium(), reason="Chromium 이 깔려 있지 않아요(playwright install chromium)")


@needs_chromium
def test_real_browser_presses_export_and_brings_back_both_files(real):
    tid = real.task["id"]
    real.world.web_ready_ms = 1500      # 화면이 준비되기 전에 누르게 된다. 뚝딱의 '준비 중' 안내를 보고 다시 눌러야 한다
    events = stream(real.c.post(f"/api/generations/{tid}/pdf"))
    done = events[-1]
    assert done.get("done"), events
    assert [e["step"] for e in events[:-1]] == ["뚝딱 여는 중", "문항 불러오는 중", "PDF 로 찍는 중"]
    pdf = real.c.get(done["url"]).content
    # 표지 1 + 문항 30개가 6개씩 5쪽 + 정답 1 + 해설 1 = 8쪽. 인쇄 화면이 A4 로 찍혔다
    assert pdf.startswith(b"%PDF") and done["pages"] == 8 and len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf)) == 8
    assert re.search(rb"/MediaBox\s*\[\s*0 0 59[45](\.\d+)? 84[12](\.\d+)?\s*\]", pdf)
    hw = stream(real.c.post(f"/api/generations/{tid}/hwpx"))[-1]
    assert hw.get("done"), hw
    file = real.c.get(hw["url"])
    # 제목 1 + 문항 30 + 정답 1 + 해설 1 = 33문단
    assert export.check_hwpx(file.content) == {"sections": 1, "paragraphs": 33, "files": 6} and hw["name"] == "뚝딱고등학교_2학년_대비_변형_문제.hwpx"
    # 화면이 보내려던 쓰기(설정 저장, 최근 자료, 환영 크레딧, 사용 기록, 썸네일, 로그인 갱신)는 하나도 뚝딱에 닿지 않았다
    assert real.world.web_requests and {m for m, _ in real.world.web_requests} == {"GET"}
    assert {p for _, p in real.world.web_requests} == {"/rest/v1/worksheet_sheets", "/rest/v1/worksheet_sheet_items",
                                                       "/rest/v1/projects", "/rest/v1/user_preferences", "/fake-web/hwpx"}
    assert not [r for r in real.world.requests if r[1] in ("/auth/v1/token", "/auth/v1/logout")]
    assert real.c.get(f"/api/generations/{tid}/items").status_code == 200      # 서버가 보관한 선생님의 로그인은 그대로 살아 있다


@needs_chromium
def test_real_browser_changes_the_design_switches_for_this_file_only(real):
    tid, sheet_id = real.task["id"], real.task["outcome"]["sheet_id"]
    sheet = next(s for s in real.world.worksheet_sheets if s["id"] == sheet_id)
    sheet["material_settings"] = {"view": {"coverEnabled": True, "showAnswerSheet": True, "showExplanationSheet": False}}      # 뚝딱에 저장돼 있는 설정
    real.world.web_ready_ms = 1200      # 저장된 설정은 문항과 함께 늦게 도착한다. 그 전에 스위치를 누르면 덮인다
    # 표지를 빼고 해설지를 넣는다: 문항 5쪽 + 정답 1쪽 + 해설 1쪽 = 7쪽 (그대로면 표지 1 + 5 + 정답 1 = 7쪽이라, 표지만 뺀 6쪽도 함께 본다)
    events = stream(real.c.post(f"/api/generations/{tid}/pdf", json={"cover": False}))
    assert events[-1].get("done") and events[-1]["pages"] == 6, events
    assert [e["step"] for e in events[:-1]] == ["뚝딱 여는 중", "문항 불러오는 중", "설정 바꾸는 중", "PDF 로 찍는 중"]
    done = stream(real.c.post(f"/api/generations/{tid}/pdf", json={"cover": False, "answer_sheet": False, "explanation_sheet": True}))[-1]
    assert done.get("done") and done["pages"] == 6 and opaque_download_url(tid, "pdf", done["url"])      # 5 + 해설 1
    assert stream(real.c.post(f"/api/generations/{tid}/pdf"))[-1]["pages"] == 7                                               # 말하지 않으면 저장된 대로
    # 한글 파일: 정답지를 빼면 정답 문단이 빠진다(32 → 31)
    hw = stream(real.c.post(f"/api/generations/{tid}/hwpx", json={"answer_sheet": False}))[-1]
    assert hw.get("done") and export.check_hwpx(real.c.get(hw["url"]).content)["paragraphs"] == 31
    # 뚝딱에 저장된 설정은 그대로다. 스위치를 바꿀 때 화면이 보내는 저장 요청도 뚝딱에 닿지 않았다
    assert sheet["material_settings"] == {"view": {"coverEnabled": True, "showAnswerSheet": True, "showExplanationSheet": False}}
    assert {m for m, _ in real.world.web_requests} == {"GET"}
    # 그 자료에 없는 설정을 바꾸라고 하면 다른 모양의 파일을 내주지 않고 까닭을 말한다
    with db.acting_as(TEACHER):
        t = export.target(tid)
        token = export._token()
    sheet["type"] = "workbook"      # 워크북의 설정 패널에는 '난이도'가 없다
    with pytest.raises(export.ExportError) as e:
        export._run(f"{auth.cfg.supabase_url}/worksheet?project={t['project_id']}&sheet={sheet_id}", sheet_id, token, "pdf", lambda s: None, {"difficulty": False})
    assert e.value.code == "UNSUPPORTED" and "'난이도' 설정이 없어서" in str(e.value)


def pdf_text(pdf: bytes, tmp_path) -> str | None:
    if not shutil.which("pdftotext"):
        return None
    (tmp_path / "x.pdf").write_bytes(pdf)
    return subprocess.run(["pdftotext", str(tmp_path / "x.pdf"), "-"], capture_output=True, text=True).stdout


@needs_chromium
def test_real_hwpx_preserves_the_explanations_when_answer_or_endnotes_are_changed(real):
    tid, sheet_id = real.task["id"], real.task["outcome"]["sheet_id"]
    sheet = next(s for s in real.world.worksheet_sheets if s["id"] == sheet_id)
    path = f"/api/generations/{tid}/hwpx"
    # The upstream default has answers and explanations on, endnotes off.
    failed = stream(real.c.post(path, json={"answer_sheet": False}))[-1]
    assert failed["code"] == "UNSUPPORTED" and "해설" in failed["error"] and "url" not in failed
    sheet["material_settings"] = {"view": {"showAnswerSheet": False, "showExplanationSheet": True, "hwpxAnswerEndnotes": True}}
    failed = stream(real.c.post(path, json={"hwpx_endnotes": False}))[-1]
    assert failed["code"] == "UNSUPPORTED" and "해설" in failed["error"] and "url" not in failed
    assert ("GET", "/fake-web/hwpx") not in real.world.web_requests

    # Switching back to the answer section or declining explanations explicitly is supported.
    done = stream(real.c.post(path, json={"hwpx_endnotes": False, "answer_sheet": True}))[-1]
    assert done["done"]
    data = real.c.get(done["url"]).content
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert "<hp:t>해설</hp:t>" in z.read("Contents/section0.xml").decode()
    done = stream(real.c.post(path, json={"hwpx_endnotes": False, "answer_sheet": False, "explanation_sheet": False}))[-1]
    assert done["done"] and export.check_hwpx(real.c.get(done["url"]).content)["paragraphs"] == 31


@needs_chromium
def test_real_hwpx_can_clear_dormant_endnotes_with_or_without_an_answer_section(real):
    tid, sheet_id = real.task["id"], real.task["outcome"]["sheet_id"]
    sheet = next(s for s in real.world.worksheet_sheets if s["id"] == sheet_id)
    saved = {"view": {"showAnswerSheet": False, "showExplanationSheet": False, "hwpxAnswerEndnotes": True}}
    sheet["material_settings"] = saved
    path = f"/api/generations/{tid}/hwpx"
    for answers, paragraphs in ((True, 32), (False, 31)):
        done = stream(real.c.post(path, json={"answer_sheet": answers, "hwpx_endnotes": False}))[-1]
        assert done.get("done"), done
        assert export.check_hwpx(real.c.get(done["url"]).content)["paragraphs"] == paragraphs
    assert sheet["material_settings"] == saved


@needs_chromium
def test_real_browser_types_and_picks_the_other_design_settings(real, tmp_path):
    tid, sheet_id = real.task["id"], real.task["outcome"]["sheet_id"]
    # 그대로면 표지 1 + 문항 5쪽(6개씩) + 정답·해설 2 = 8쪽. 1단이면 3개씩 10쪽이라 13쪽
    events = stream(real.c.post(f"/api/generations/{tid}/pdf", json={"layout": "1단", "cover_title": "기말 대비", "teacher_name": "김뚝딱", "cover_design": "그래픽형",
                                                                      "header_right": "2학기 기말고사", "footer_text": "뚝딱학원", "theme": "그린"}))
    assert events[-1].get("done") and events[-1]["pages"] == 13, events
    text = pdf_text(real.c.get(events[-1]["url"]).content, tmp_path)
    if text is not None:      # 적어 넣은 글자가 인쇄본에 들어갔다
        assert "기말 대비" in text and "그래픽형 김뚝딱" in text and "머리말 · 2학기 기말고사" in text and "뚝딱학원" in text
    # 글자가 12pt 면 한 쪽에 4개씩 내용 8쪽이라 총 11쪽. B4 용지는 크기도 달라진다
    done = stream(real.c.post(f"/api/generations/{tid}/pdf", json={"font_size": 12, "line_height": 1.4, "paper": "B4", "binding_margin": True}))[-1]
    pdf = real.c.get(done["url"]).content
    boxes = {tuple(round(float(x)) for x in m.split()) for m in re.findall(rb"/MediaBox\s*\[([^\]]+)\]", pdf)}
    assert done.get("done") and done["pages"] == 11 and boxes == {(0, 0, 729, 1032)}, boxes      # B4: 257 × 364mm = 728.5 × 1031.8pt
    # 실제 한글 렌더러에는 머리말·바닥글 문구가 매핑되지 않는다.
    hw = real.c.post(f"/api/generations/{tid}/hwpx", json={"header_right": "2학기 기말고사", "footer_text": "뚝딱학원"})
    assert hw.status_code == 422 and "머리말 오른쪽, 바닥글 문구" in hw.json()["detail"]
    assert {m for m, _ in real.world.web_requests} == {"GET"}      # 칸을 바꿀 때마다 화면이 보내는 저장은 뚝딱에 닿지 않았다
    # 안 되는 것은 까닭을 말한다: 표지를 빼면서 표지 제목을 달라고 하거나, 워크북의 판형을 바꾸라고 하거나
    with db.acting_as(TEACHER):
        t = export.target(tid)
        token = export._token()
    url = f"{auth.cfg.supabase_url}/worksheet?project={t['project_id']}&sheet={sheet_id}"
    with pytest.raises(export.ExportError) as e:
        export._run(url, sheet_id, token, "pdf", lambda s: None, {"cover": False, "cover_title": "기말 대비"})
    assert e.value.code == "UNSUPPORTED" and "표지를 넣어야 바꿀 수 있어요" in str(e.value)
    next(s for s in real.world.worksheet_sheets if s["id"] == sheet_id)["type"] = "workbook"
    with pytest.raises(export.ExportError) as e:
        export._run(url, sheet_id, token, "pdf", lambda s: None, {"layout": "1단"})
    assert e.value.code == "UNSUPPORTED" and "'단' 설정이 없어서" in str(e.value)


@needs_chromium
def test_real_browser_says_login_expired_when_tukddak_sends_it_to_the_login_page(real):
    with db.acting_as(TEACHER):
        t = export.target(real.task["id"])
    dead = real.world.issue(TEACHER, ttl=-10)["access_token"]      # 뚝딱이 받아 주지 않는 토큰
    with pytest.raises(export.ExportError) as e:
        export._run(f"{auth.cfg.supabase_url}/worksheet?project={t['project_id']}&sheet={t['sheet_id']}", t["sheet_id"], dead, "pdf", lambda s: None)
    assert e.value.code == "LOGIN"
