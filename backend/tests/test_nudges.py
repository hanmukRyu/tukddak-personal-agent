"""챙길 일(app/nudges.py): 선생님의 뚝딱 사용 상태에서 찾아 첫 화면에서 먼저 건네는 권유.

권유마다 세 가지를 본다. 그 상태일 때 뜬다, 그 상태가 아니면(이미 했으면) 뜨지 않는다, 누른 뒤의 일이 실제로 된다(도구가 뚝딱에 적는다).
그리고 여럿일 때의 차례, 쉬는 규칙, 기억을 껐을 때, 선생님마다 따로인지, 뚝딱이 건넨 한마디에 답하면 그 말이 대화에 남는지를 본다.
뚝딱은 흉내 서버다. 비서가 버튼을 받고 실제로 그 도구를 부르는지는 실제 모델 평가(evals/starter_eval.py)가 본다.
"""

import json
import time
from datetime import date, timedelta

import pytest

from app import db, gateway, generation, nudges, starter, steward, workflows
from evals.tukddak_stub import NEWBIE, OTHER, TEACHER, VETERAN
from tests.conftest import wait_for
from tests.test_starters import clock, tk  # noqa: F401 (tk: fixture)

SCHOOL = "뚝딱에 우리 학교 폴더 만들어 줘"
EXAM_OTHER = "다른고등학교 1학년 2학기 기말고사 날짜 등록할게"
RECEIVE = "지난번에 만든 변형문제 PDF로 받을게"
SEASON_KEY = "home_seasons:seasons:다른고등학교_1|2026-s2final"


@pytest.fixture
def account(tk, monkeypatch):  # noqa: F811
    """뚝딱에 이어진 선생님들. 시험철은 2학기 기말로 세운다(테스트를 돌리는 날짜에 따라 달라지지 않게)."""
    monkeypatch.setattr(steward, "ENABLED", True)
    monkeypatch.setattr(generation, "calendar_season", lambda today: "2026-s2final")
    monkeypatch.setattr(generation, "EXAM_ASK_UNTIL", {})
    yield tk
    db.q("update settings set time_offset_minutes=0")


def say(c, user: str, text: str, **first_screen) -> None:
    r = c.post("/api/chat", json={"text": text, "first_screen": first_screen})
    assert r.status_code == 200, r.text
    with db.acting_as(user):
        workflows.wait_for_extractions()


def used(tk, user: str, state: str):  # noqa: F811
    """로그인해 한마디 해 본 선생님(첫 화면의 소개를 이미 지났다). 뒤에서 고르기까지 끝낸다."""
    c = tk.login(user)
    wait_for(lambda: c.get("/api/usage").json()["state"] == state, timeout=20)
    say(c, user, "안녕하세요")
    picked_for_user(user)
    return c


def picked_for_user(user: str) -> None:
    with db.acting_as(user):
        wait_for(lambda: not starter.running(), timeout=20)
        starter.run("test", force=True)


def shown(user: str) -> list[dict]:
    with db.acting_as(user):
        return starter.serve()["items"]


def keys(user: str) -> list[str]:
    """지금 화면에 뜨는 챙길 일의 이름(차례대로)."""
    with db.acting_as(user):
        texts = [i["text"] for i in starter.serve()["items"]]
        return [x["nudge"] for x in starter.why()["default_lines"] if x.get("nudge") and x["shown"] and x["text"] in texts]


def call(user: str, tool: str, args: dict) -> dict:
    with db.acting_as(user):
        tid = db.one("insert into threads (user_id, title, created_at, updated_at) values (:u,'t',:n,:n) returning id", u=user, n=db.now())["id"]
        out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id=f"c{time.time_ns()}"), tool, args)
        return out


def made(user: str, kind: str = "variant", days_ago: float = 1, sheet: str = "sheet-1") -> int:
    """이 앱에서 자료 하나를 만들어 둔 것으로 한다(받은 기록은 이틀 전부터 적고 있었다)."""
    with db.acting_as(user):
        db.ukv_set("export:since", time.time() - 2 * 86400)
        at = db.now() - timedelta(days=days_ago)
        return db.one("""insert into tasks (user_id, title, kind, input, status, outcome, created_at, updated_at)
                         values (:u,'2학년 변형문제 20문항','generation','{}','done',cast(:o as jsonb),:a,:a) returning id""",
                      u=user, o=db.jsonb({"sheet_id": sheet, "kind": kind}), a=at)["id"]


# ---------------------------------------------------------------- 권유마다: 그 상태일 때 뜨고, 하고 나면 사라진다

def test_a_teacher_without_a_school_folder_is_offered_to_set_one_and_setting_it_ends_the_offer(account):
    used(account, NEWBIE, "no_folder")
    first = next(i for i in shown(NEWBIE) if i["text"] == SCHOOL)
    assert (first["type"], first["text"], first["source"]) == ("setup", SCHOOL, "intro")
    assert "학교와 학년을 알려 주시면" in first["lead"]                                          # 여쭙는 말은 버튼이 아니라 뚝딱이 건네는 한마디에 있다
    out = call(NEWBIE, "tukddak_set_school", {"school": "한빛고", "grade": 2})
    assert out["status"] == "ok"
    with db.acting_as(NEWBIE):
        wait_for(lambda: steward.profile()["state"] != "no_folder", timeout=20)                # 뚝딱 담당이 달라진 폴더를 다시 정리한다
    picked_for_user(NEWBIE)
    assert keys(NEWBIE) == ["exam_date"]                                                       # 학교는 끝났다. 이제 그 폴더의 시험일을 여쭌다
    assert SCHOOL not in [i["text"] for i in shown(NEWBIE)]


def test_a_folder_without_an_exam_date_is_asked_for_one_and_the_date_goes_to_tukddak(account):
    account.world.user_preferences.append({"user_id": OTHER, "key": SEASON_KEY, "updated_at": "2026-11-01T00:00:00Z", "value": {"name": "기말"}})
    used(account, OTHER, "no_sheets")
    first = shown(OTHER)[0]
    assert (first["type"], first["text"]) == ("setup", EXAM_OTHER) and "언제예요" in first["lead"]
    day = (db.now_kst().date() + timedelta(days=10)).isoformat()
    assert call(OTHER, "tukddak_set_exam_date", {})["status"] == "error"                       # 날짜 없이는 적지 않는다(비서가 한 번 여쭌다)
    out = call(OTHER, "tukddak_set_exam_date", {"date": day})
    assert (out["status"], out["folder"], out["season"], out["days_left"]) == ("ok", "다른고등학교 1학년", "2학기 기말고사", 10)
    row = next(r for r in account.world.user_preferences if r["user_id"] == OTHER and r["key"] == SEASON_KEY)
    assert row["value"] == {"name": "기말", "examDate": day, "skipped": False}                  # 뚝딱 웹이 쓰는 모양 그대로, 철의 이름은 지우지 않는다
    writes = [p for m, p, _ in account.world.requests if m == "POST" and p.startswith("/rest/v1/")]
    assert writes == ["/rest/v1/user_preferences"]
    picked_for_user(OTHER)
    assert "exam_date" not in keys(OTHER)
    with db.acting_as(OTHER):
        assert [(e["exam_date"], e["days_left"]) for e in generation.exam_dates()] == [(day, 10)]      # 이제 남은 날에 맞춰 챙길 수 있다


def test_a_teacher_who_does_not_know_the_date_yet_is_not_asked_again(account):
    used(account, OTHER, "no_sheets")
    assert keys(OTHER) == ["exam_date"]
    assert call(OTHER, "tukddak_set_exam_date", {"unknown": True})["status"] == "ok"
    row = next(r for r in account.world.user_preferences if r["user_id"] == OTHER and r["key"] == SEASON_KEY)
    assert row["value"] == {"examDate": None, "skipped": True}                                 # 뚝딱 웹의 '아직 몰라요'와 같은 값이다
    picked_for_user(OTHER)
    assert "exam_date" not in keys(OTHER)


def test_exam_dates_are_asked_only_in_an_exam_season_and_only_for_the_right_folder(tk, monkeypatch):  # noqa: F811
    account = tk
    monkeypatch.setattr(steward, "ENABLED", True)
    season = generation.calendar_season
    assert [season(date(2026, *md)) for md in ((2, 28), (3, 1), (4, 30), (5, 1), (7, 31), (8, 1), (10, 14), (10, 15), (12, 31))] == [
        "2026-winter", "2026-s1mid", "2026-s1mid", "2026-s1final", "2026-s1final", "2026-s2mid", "2026-s2mid", "2026-s2final", "2026-s2final"]
    c = account.login(VETERAN)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "history", timeout=20)
    with db.acting_as(VETERAN):
        monkeypatch.setattr(generation, "calendar_season", lambda today: "2026-s2final")
        monkeypatch.setattr(generation, "EXAM_ASK_UNTIL", {})
        assert [(m["folder"], m["season"]) for m in generation.exam_date_missing()] == [("한빛고등학교 2학년", "2학기 기말고사"), ("한빛고등학교 1학년", "2학기 기말고사")]
        assert call(VETERAN, "tukddak_set_exam_date", {"date": (db.now_kst().date() + timedelta(days=5)).isoformat()})["status"] == "choose"      # 폴더가 둘이면 어느 폴더인지 여쭌다
        assert call(VETERAN, "tukddak_set_exam_date", {"date": (db.now_kst().date() + timedelta(days=5)).isoformat(), "folder": "한빛고등학교 1학년"})["status"] == "ok"
        assert [m["folder"] for m in generation.exam_date_missing()] == ["한빛고등학교 2학년"]
        monkeypatch.setattr(generation, "calendar_season", lambda today: "2027-winter")       # 방학에는 시험일을 여쭙지 않는다
        assert generation.exam_date_missing() == []
        monkeypatch.setattr(generation, "calendar_season", lambda today: "2026-s2final")
        monkeypatch.setattr(generation, "EXAM_ASK_UNTIL", {"s2final": (1, 1)})                # 기말이 이미 끝났을 때도 여쭙지 않는다
        assert generation.exam_date_missing() == []


def test_a_material_made_here_and_not_received_is_brought_up_until_it_is_received(account):
    used(account, TEACHER, "no_sheets")
    assert "receive" not in keys(TEACHER)
    task = made(TEACHER)
    got = shown(TEACHER)
    item = next(i for i in got if i["type"] == "receive")                                      # 기억에서 고른 맞춤 제안이 앞에 서고, 챙길 일은 그 뒤의 빈자리에 선다
    assert (item["text"], item["hint"], item["source"]) == (RECEIVE, "어제 만든 자료", "intro") and len(got) <= starter.MAX_SHOWN
    assert item["lead"] == "어제 만드신 변형문제, 여기서는 아직 파일로 받지 않으셨어요. 잊으신 건 아닌지 해서요."
    assert keys(TEACHER)[0] == "receive"                                                       # 챙길 일 가운데서는 방금 한 일의 마무리가 가장 먼저다
    with db.acting_as(TEACHER):
        nudges.received(task)                                                                  # 받기 버튼을 눌러 파일이 만들어졌다(export.make 가 적는다)
    assert "receive" not in keys(TEACHER)


def test_a_material_is_not_brought_up_when_it_is_old_or_was_opened_on_the_tukddak_web(account):
    used(account, TEACHER, "no_sheets")
    made(TEACHER, days_ago=nudges.RECEIVE_DAYS + 1)
    assert "receive" not in keys(TEACHER)                                                      # 일주일이 넘은 자료는 필요 없었던 것으로 본다
    made(TEACHER, sheet="sheet-2")
    assert keys(TEACHER)[0] == "receive"
    account.world.user_preferences.append({"user_id": TEACHER, "key": "home_seasons:opened:sheet-2", "updated_at": "2026-12-02T00:00:00Z", "value": "2026-12-02T00:00:00Z"})
    picked_for_user(TEACHER)
    assert "receive" not in keys(TEACHER)                                                      # 뚝딱 웹에서 열어 봤다. 거기서 처리한 것으로 본다
    with db.acting_as(TEACHER):
        db.ukv_set("export:since", None)
        assert nudges.receive() == [] and db.ukv_get("export:since")                           # 받은 기록을 적기 전에 만든 자료는 받았는지 모른다. 권하지 않는다


def test_materials_a_teacher_has_never_made_are_offered_only_with_a_button_that_was_checked():
    hello = time.time() - 10 * 86400
    ready = [("variant", "등록해 둔 '3과 본문' 지문으로 변형문제 5문항 만들어 줘")]
    new = {"state": "no_sheets", "data": {"made": 0, "sheets": 0, "kinds": {}}, "announced": {"start": hello}}
    assert [n["key"] for n in nudges.from_account(new, ready)] == ["first_material"]
    assert nudges.from_account(new, ready)[0]["text"] == ready[0][1]                           # 범위와 크레딧을 확인한 그 버튼에 한마디를 붙일 뿐이다
    assert nudges.from_account(new, []) == []                                                  # 지금 만들 수 있는 것이 없으면 권하지 않는다
    assert nudges.from_account({**new, "announced": {"start": time.time()}}, ready) == []      # 뚝딱 담당의 첫인사가 방금 같은 것을 권했다
    both = [("variant", "이번 시험 범위로 변형문제 20문제 만들어 줘"), ("workbook", "저장해 둔 범위로 워크북 만들어 줘")]
    only_variants = {"state": "history", "data": {"made": 6, "kinds": {"variant": 6}}, "announced": {}}
    got = nudges.from_account(only_variants, both)
    assert [(n["key"], n["type"], n["text"]) for n in got] == [("try_workbook", "workbook", both[1][1])] and "변형문제는 6번" in got[0]["lead"]
    only_workbooks = {"state": "few", "data": {"made": 2, "kinds": {"workbook": 2}}, "announced": {}}
    assert [n["key"] for n in nudges.from_account(only_workbooks, both)] == ["try_variant"]
    assert nudges.from_account({"state": "history", "data": {"made": 8, "kinds": {"variant": 6, "workbook": 2, "mock": 1}}, "announced": {}}, both) == []
    assert nudges.from_account({"state": "history", "data": {"made": 8}, "announced": {}}, both) == []      # 종류별 수를 모르는 예전 기록으로는 권하지 않는다
    # 동형모의고사만 만든 선생님에게 '만든 자료가 없다'고 하지 않는다(변형문제와 워크북은 0개지만 폴더에 문제지가 있다)
    assert nudges.from_account({"state": "few", "data": {"made": 0, "sheets": 3, "kinds": {"mock": 3}}, "announced": {"start": hello}}, ready) == []
    # 저장해 둔 범위의 버튼이 아니면(첫 자료의 재료) '같은 범위로'라고 하지 않는다
    few = nudges.from_account({"state": "few", "data": {"made": 2, "sheets": 2, "kinds": {"workbook": 2}}, "announced": {}}, ready)
    assert [n["key"] for n in few] == ["try_variant"] and "같은 범위" not in few[0]["lead"] and "가볍게 하나 만들어 볼까요?" in few[0]["lead"]
    assert "같은 범위로" in got[0]["lead"]
    # 변형문제와 워크북을 함께 만든 문제지는 둘 다 만든 것으로 센다
    assert steward._kinds([{"type": "both"}] * 6 + [{"type": None}, {"type": "mock"}]) == {"variant": 7, "workbook": 6, "mock": 1}


def test_a_teacher_who_has_made_nothing_gets_the_first_material_with_a_word_from_tukddak(account):
    account.world.original_exams.append({"exam_id": "2026-06-g1", "year": 2026, "month": 6, "grade": 1, "organization": "부산광역시교육청"})
    account.world.original_questions += [{**q, "question_id": f"g1-{q['number']}", "exam_id": "2026-06-g1"} for q in account.world.original_questions if 20 <= q["number"] <= 24]
    used(account, OTHER, "no_sheets")
    assert keys(OTHER) == ["exam_date"]                                                        # 첫인사가 방금 같은 자료를 권했다. 한마디로 되풀이하지 않는다
    with db.acting_as(OTHER):
        db.q("update usage_profiles set announced = jsonb_set(announced, '{start}', to_jsonb(cast(:t as float8))) where user_id=:u",
             t=time.time() - (nudges.HELLO_WAIT_DAYS + 1) * 86400, u=OTHER)
    picked_for_user(OTHER)
    assert keys(OTHER) == ["exam_date", "first_material"]
    item = next(i for i in shown(OTHER) if i["type"] == "variant")
    assert item["text"] == "2026년 6월 고1 모의고사 20~24번으로 변형문제 5문항 만들어 줘" and "아직 만든 자료가 없네요" in item["lead"]
    made(OTHER)                                                                                # 그 뒤에 이 앱에서 자료를 만들었다(뚝딱 담당은 아직 사용 기록을 다시 정리하지 않았다)
    assert "first_material" not in keys(OTHER)                                                 # 방금 만든 선생님에게 '아직 만든 자료가 없네요'라고 하지 않는다
    assert all("아직 만든 자료가 없네요" not in i["lead"] for i in shown(OTHER))


def test_an_offer_steps_aside_when_a_personal_suggestion_already_covers_the_same_kind(account):
    used(account, TEACHER, "no_sheets")                                                        # 시험이 8일 남아, 모델이 그 범위의 변형문제를 이미 골랐다
    with db.acting_as(TEACHER):
        db.q("update usage_profiles set announced = jsonb_set(announced, '{start}', to_jsonb(cast(:t as float8))) where user_id=:u", t=0.0, u=TEACHER)
    picked_for_user(TEACHER)
    got = shown(TEACHER)
    assert [i["type"] for i in got].count("variant") == 1 and got[0]["source"] != "intro"      # 같은 종류를 두 번 권하지 않는다. 맞춤 제안이 먼저다


# ---------------------------------------------------------------- 차례, 쉼, 기억을 껐을 때, 선생님마다 따로

def test_several_things_come_in_order_and_tukddak_speaks_of_only_the_first(account):
    used(account, OTHER, "no_sheets")
    made(OTHER)
    got = shown(OTHER)
    assert [i["text"] for i in got][:2] == [RECEIVE, EXAM_OTHER] and len(got) <= starter.MAX_SHOWN
    with db.acting_as(OTHER):
        assert db.ukv_get("starter:said")["leads"] == {str(got[0]["id"]): {"text": got[0]["lead"], "at": db.ukv_get("starter:said")["leads"][str(got[0]["id"])]["at"]}}      # 건네는 한마디는 맨 앞의 것 하나다
    assert nudges.ORDER.index("receive") < nudges.ORDER.index("exam_date") < nudges.ORDER.index("school") < nudges.ORDER.index("first_material")


def test_a_tapped_offer_rests_and_one_passed_over_on_two_days_rests_for_long(account):
    c = used(account, NEWBIE, "no_folder")

    def visit(days: float, text: str | None = None, pick: bool = False) -> list[str]:
        clock(days)
        got = c.get("/api/starters").json()["items"]
        if got and (text or pick):
            view = c.post("/api/starters/seen", json={"ids": [i["id"] for i in got]}).json()["view"]
            mine = next((i for i in got if i["text"] == SCHOOL), got[0])      # 학교 폴더 권유를 누른다(그 앞에 기출로 학교 세팅 권유가 함께 떠 있다)
            say(c, NEWBIE, text or mine["text"], view=view, **({"picked": mine["id"]} if pick else {}))
        return [i["text"] for i in got]

    assert SCHOOL in visit(1, pick=True)                                                       # 눌렀다
    assert SCHOOL not in visit(2)                                                              # 누른 권유는 사흘 쉰다
    assert SCHOOL in visit(6, text="오늘 날씨 어때")                                            # 다시 떴고, 다른 말을 했다
    assert SCHOOL in visit(7, text="점심 뭐 먹지")                                              # 이튿날에도 지나쳤다
    assert SCHOOL not in visit(8) and SCHOOL not in visit(30)                                  # 한 번 권하면 되는 것은 두 달 쉰다(평소의 14일이 아니다)
    with db.acting_as(NEWBIE):
        line = next(x for x in starter.why()["default_lines"] if x.get("nudge") == "school")
        assert not line["shown"] and f"{nudges.REST_ONCE_DAYS}일 쉰다" in line["why"]
    assert SCHOOL in visit(7 + nudges.REST_ONCE_DAYS + 1)


def test_memory_off_gets_no_offers_because_they_could_not_be_rested(account):
    used(account, NEWBIE, "no_folder")
    assert keys(NEWBIE) == ["exam_setup", "school"]
    with db.acting_as(NEWBIE):
        db.q("update settings set memory_enabled=false where user_id=:u", u=NEWBIE)
        got = starter.serve()["items"]
    assert not {SCHOOL, nudges.EXAM_SETUP} & {i["text"] for i in got} and all(not i["lead"] for i in got)


def test_each_teacher_gets_offers_from_their_own_account_and_their_own_records(account):
    used(account, NEWBIE, "no_folder")
    used(account, OTHER, "no_sheets")
    task = made(OTHER)
    assert keys(NEWBIE) == ["exam_setup", "school"] and keys(OTHER)[:2] == ["receive", "exam_date"]          # 다른 선생님이 만든 자료나 폴더가 섞이지 않는다
    with db.acting_as(NEWBIE):
        nudges.received(task)                                                                  # 다른 선생님 쪽에 적힌 기록은
    assert keys(OTHER)[0] == "receive"                                                         # 이 선생님의 권유를 지우지 않는다


# ---------------------------------------------------------------- 뚝딱이 건넨 한마디에 답하면 그 말이 대화에 남는다

def talk(user: str) -> list[tuple[str, str]]:
    with db.acting_as(user):
        return [(r["role"], r["content"]) for r in db.q("""select m.role, m.content from messages m join threads t on t.id=m.thread_id
                                                          where t.user_id=:u and m.role in ('user','assistant') order by m.id""", u=user)]


def test_an_answer_to_what_tukddak_said_is_kept_with_what_it_said(account):
    c = used(account, NEWBIE, "no_folder")
    clock(0.2)
    got = c.get("/api/starters").json()
    lead = got["items"][0]["lead"]
    assert got["welcome"] == "back" and lead
    shown_lead = got["items"][0]["id"]
    r = c.post("/api/chat", json={"text": "한빛고 2학년이에요", "first_screen": {"view": None, "lead": shown_lead}})
    assert r.status_code == 200
    said = talk(NEWBIE)
    at = said.index(("user", "한빛고 2학년이에요"))
    assert said[at - 1] == ("assistant", lead)                                                 # 비서는 무엇에 대한 답인지 안다
    r = c.post("/api/chat", json={"text": "고마워요", "first_screen": {"view": None, "lead": shown_lead}})
    assert [x for x in talk(NEWBIE) if x == ("assistant", lead)] == [("assistant", lead)]      # 한 번만 남긴다


def test_what_tukddak_said_is_not_kept_when_the_teacher_taps_something_else(account):
    c = used(account, OTHER, "no_sheets")
    made(OTHER)
    clock(0.2)
    got = c.get("/api/starters").json()["items"]
    assert got[0]["lead"] and got[1]["text"] == EXAM_OTHER
    c.post("/api/chat", json={"text": got[1]["text"], "first_screen": {"view": None, "picked": got[1]["id"], "lead": got[0]["id"]}})
    assert ("assistant", got[0]["lead"]) not in talk(OTHER)                                    # 받지 않은 자료 이야기는 시험일 부탁과 관계없다


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것

def test_an_exam_date_is_written_under_the_season_the_exam_belongs_to():
    """방학에 다음 학기 중간고사 날짜를 말하면 그 중간고사의 철에 적는다(방학 철에 적으면 학기가 시작됐을 때 날짜가 없는 것으로 보인다)."""
    pick = generation._exam_season_for
    assert pick("f", date(2026, 12, 3), date(2026, 12, 13), {}) == "2026-s2final"             # 지금 철의 시험
    assert pick("f", date(2027, 1, 15), date(2027, 4, 25), {}) == "2027-s1mid"                # 겨울방학에 말한 1학기 중간고사
    assert pick("f", date(2026, 12, 28), date(2027, 4, 25), {}) == "2027-s1mid"               # 기말이 끝난 뒤에 말한 다음 시험
    assert pick("f", date(2026, 10, 5), date(2026, 10, 20), {}) == "2026-s2mid"               # 철의 끝을 조금 넘겨 치르는 중간고사는 지금 철의 시험이다
    assert pick("f", date(2026, 10, 5), date(2026, 12, 10), {}) == "2026-s2final"             # 지금 철을 한참 넘긴 날짜는 그 날짜의 철이다
    assert pick("f", date(2027, 1, 15), date(2027, 2, 10), {}) is None                        # 방학의 날짜는 시험 날짜로 적지 않는다
    assert pick("f", date(2027, 1, 15), None, {}) is None and pick("f", date(2026, 12, 3), None, {}) == "2026-s2final"      # '아직 몰라'는 여쭙는 철에만 적는다
    manual = {"f": {"key": "2026-xabc", "calendarKey": "2026-s2final"}}                        # 선생님이 따로 만든 철을 보고 있을 때
    assert pick("f", date(2026, 12, 3), date(2026, 12, 13), manual) == "2026-s2final"


def test_what_tukddak_said_yesterday_and_says_again_today_is_still_kept(account):
    c = used(account, NEWBIE, "no_folder")
    clock(0.2)
    lead_id = c.get("/api/starters").json()["items"][0]["id"]
    with db.acting_as(NEWBIE):
        said = db.ukv_get("starter:said")
        said["leads"][str(lead_id)]["at"] -= starter.SAID_KEEP_SEC + 60                        # 어제 처음 건넨 한마디다
        db.ukv_set("starter:said", said)
    lead = c.get("/api/starters").json()["items"][0]["lead"]                                   # 오늘 같은 한마디를 다시 건넸다
    c.post("/api/chat", json={"text": "한빛고 2학년이에요", "first_screen": {"view": None, "lead": lead_id}})
    assert ("assistant", lead) in talk(NEWBIE)


def test_the_lead_kept_is_the_one_the_screen_was_showing(account):
    """뒤에서 새로 고른 것이 도착해도 화면은 선생님이 쓰는 중이면 보던 것을 그대로 둔다. 대화에 남기는 것은 화면이 보여 주던 한마디다."""
    used(account, OTHER, "no_sheets")
    with db.acting_as(OTHER):
        first = starter.serve()["items"][0]                                                    # 화면이 받아 보여 준 것: 시험일을 여쭙는 한마디
    made(OTHER)
    with db.acting_as(OTHER):
        newer = starter.serve()["items"][0]                                                    # 그 뒤에 서버가 내준 것: 받지 않은 자료의 한마디
        assert newer["lead"] != first["lead"] and newer["id"] != first["id"]
        assert starter.said(None, first["id"]) == first["lead"]
        starter.serve()
        assert starter.said(None, None) is None                                                # 화면이 한마디를 보여 주지 않았으면 남기지 않는다


def test_what_tukddak_said_is_dropped_when_memory_is_turned_off_or_wiped(account):
    used(account, NEWBIE, "no_folder")
    with db.acting_as(NEWBIE):
        lead_id = starter.serve()["items"][0]["id"]
        db.q("update settings set memory_enabled=false where user_id=:u", u=NEWBIE)
        assert starter.said(None, lead_id) is None                                             # 기억을 끈 뒤에는 앞서 건넨 한마디를 대화에 남기지 않는다
        db.q("update settings set memory_enabled=true where user_id=:u", u=NEWBIE)
        starter.serve()
        assert db.ukv_get("starter:said")
        db.q("update settings set memory_enabled=false where user_id=:u", u=NEWBIE)
        starter.serve()
        assert db.ukv_get("starter:said") is None                                              # 기억을 끈 채 화면을 열면 남아 있던 것을 지운다
        db.q("update settings set memory_enabled=true where user_id=:u", u=NEWBIE)
        starter.serve()
        with db.transaction():
            starter.revoke_personal()
        assert db.ukv_get("starter:said") is None                                              # 기억을 지우면 함께 지운다


def test_a_new_material_is_brought_up_even_if_the_last_one_was_passed_over(account):
    c = used(account, TEACHER, "no_sheets")
    first = made(TEACHER, sheet="sheet-a")
    for day in (1, 2):                                                                         # 앞 자료의 권유를 이틀 내리 지나쳤다
        clock(day)
        got = c.get("/api/starters").json()["items"]
        view = c.post("/api/starters/seen", json={"ids": [i["id"] for i in got]}).json()["view"]
        say(c, TEACHER, "오늘 날씨 어때", view=view)
    clock(3)
    with db.acting_as(TEACHER):
        db.q("update tasks set updated_at=:n where id=:i", n=db.now() - timedelta(hours=3), i=first)      # (시계를 민 만큼 앞 자료도 최근 것으로 둔다)
        assert "receive" not in keys(TEACHER)                                                  # 앞 자료의 권유는 쉰다
        db.q("""insert into tasks (user_id, title, kind, input, status, outcome, created_at, updated_at)
                values (:u,'새 변형문제','generation','{}','done',cast(:o as jsonb),:a,:a)""",
             u=TEACHER, o=db.jsonb({"sheet_id": "sheet-b", "kind": "variant"}), a=db.now() - timedelta(hours=2))
        assert keys(TEACHER)[0] == "receive"                                                   # 새로 만든 자료는 따로 센다


def test_dealing_with_it_on_the_tukddak_web_ends_the_offer_the_same_day(account):
    """선생님이 뚝딱 웹에서 자료를 열거나 시험일을 적으면, 같은 날 뒤에서 다시 고를 때 권유가 사라진다(근거가 그대로라고 건너뛰지 않는다)."""
    used(account, OTHER, "no_sheets")
    made(OTHER, sheet="sheet-9")
    assert keys(OTHER)[:2] == ["receive", "exam_date"]
    account.world.user_preferences += [
        {"user_id": OTHER, "key": "home_seasons:opened:sheet-9", "updated_at": "2026-12-03T00:00:00Z", "value": "2026-12-03T00:00:00Z"},
        {"user_id": OTHER, "key": SEASON_KEY, "updated_at": "2026-12-03T00:00:00Z", "value": {"examDate": None, "skipped": True}}]
    with db.acting_as(OTHER):
        wait_for(lambda: not starter.running(), timeout=20)
        starter.run("open")                                                                    # 억지로 다시 고르지 않고, 평소처럼
    assert keys(OTHER) == []


# ---------------------------------------------------------------- 처음 쓰는 선생님: 기출 한 부로 학교 세팅 (app/examsetup.py)

def test_a_teacher_with_no_folder_and_no_records_is_offered_the_exam_setup_first(account):
    used(account, NEWBIE, "no_folder")
    assert keys(NEWBIE)[:2] == ["exam_setup", "school"]                                        # 학교 폴더만 만드는 권유보다 앞에, 그 옆에 놓인다
    first = shown(NEWBIE)[0]
    assert (first["type"], first["text"], first["source"]) == ("setup", nudges.EXAM_SETUP, "intro")
    assert first["lead"] == "학교 기출 한 부만 보내 주시면 폴더를 잡고 그 시험의 유형과 난이도를 기억해 둘게요." and len(first["lead"]) <= starter.LEAD_MAX
    # 누르면 진행된다: 기출이 아직 없으니 도구가 '보내 달라고 안내하라'고 답한다(비서는 되묻지 않고 그대로 안내한다)
    out = call(NEWBIE, "tukddak_exam_setup", {})
    assert out["status"] == "error" and "사진이나 PDF 로 보내 달라고" in out["message"]


def test_the_exam_setup_is_on_the_very_first_screen_without_a_word_from_tukddak(account):
    c = account.login(NEWBIE)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_folder", timeout=20)
    picked_for_user(NEWBIE)
    items = shown(NEWBIE)
    mine = next(i for i in items if i["text"] == nudges.EXAM_SETUP)                            # 아직 한마디도 안 한 선생님에게도 버튼은 놓인다
    assert mine["lead"] == "" and SCHOOL not in [i["text"] for i in items]                     # 소개하는 말이 먼저다. 없는 것을 짚는 권유는 여전히 건네지 않는다


# ---------------------------------------------------------------- 처음 온 선생님의 첫 버튼: 자료 만들기가 먼저다

FIRST_VARIANT = "2026년 9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘"
FIRST_WORKBOOK = "2026년 9월 고2 모의고사 20번으로 워크북 만들어 줘"


def test_a_brand_new_teacher_is_first_offered_materials_to_make(account):
    c = account.login(NEWBIE)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_folder", timeout=20)
    picked_for_user(NEWBIE)
    # 학교도 만든 자료도 없는 선생님: 변형문제와 워크북을 만들어 보는 버튼이 맨 앞이고, 기출로 하는 학교 세팅이 그 뒤다. 찾아보기(TED) 버튼은 밀려난다
    assert [(i["type"], i["text"]) for i in shown(NEWBIE)] == [("variant", FIRST_VARIANT), ("workbook", FIRST_WORKBOOK), ("setup", nudges.EXAM_SETUP)]
    with db.acting_as(NEWBIE):                                                                 # 누르면 진행된다: 학교가 없어도 계획이 서고 크레딧이 된다
        variant = generation.plan({"kind": "variant", "refs": [f"q:2-2026-9-{n}" for n in range(20, 25)], "count": 5})
        workbook = generation.plan({"kind": "workbook", "refs": ["q:2-2026-9-20"]})
    assert (variant["total"], variant["credits"]) == (5, 25) and (workbook["total"], workbook["credits"]) == (3, 30)


def test_the_first_materials_do_not_wait_for_the_usage_records(account, monkeypatch):
    monkeypatch.setattr(steward, "ENABLED", False)                                             # 뚝딱 담당이 아직 사용 기록을 정리하지 않았다(또는 꺼져 있다)
    account.login(NEWBIE)
    picked_for_user(NEWBIE)
    with db.acting_as(NEWBIE):
        assert steward.profile() is None
    assert [i["text"] for i in shown(NEWBIE)] == [FIRST_VARIANT, FIRST_WORKBOOK, starter.SAMPLE[1]]      # 챙길 일은 기록을 정리한 뒤에 온다. 그 자리는 기본 문구가 채운다


def test_the_exam_setup_is_not_offered_once_there_is_a_folder_a_record_or_a_setup(account):
    used(account, OTHER, "no_sheets")                                                          # 폴더가 있는 선생님
    assert "exam_setup" not in keys(OTHER)
    used(account, VETERAN, "history")                                                          # 만들어 온 선생님
    assert "exam_setup" not in keys(VETERAN)
    used(account, NEWBIE, "no_folder")
    assert "exam_setup" in keys(NEWBIE)
    with db.acting_as(NEWBIE):                                                                 # 기출 분석이 돌고 있으면 곧바로 거둔다(뒤에서 다시 고르기 전이라도)
        tid = db.one("""insert into tasks (user_id, title, kind, input, status) values (:u,'한빛고등학교 2학년 · 기말고사','exam_setup','{}','running') returning id""",
                     u=NEWBIE)["id"]
    assert "exam_setup" not in keys(NEWBIE)
    with db.acting_as(NEWBIE):
        db.q("delete from tasks where id=:i", i=tid)
    assert "exam_setup" in keys(NEWBIE)
    made(NEWBIE)                                                                               # 여기서 자료를 만들었다. 이제 처음 쓰는 선생님이 아니다
    assert "exam_setup" not in keys(NEWBIE)


# ---------------------------------------------------------------- 뚝딱에서 자료를 만들어 온 선생님: 비서를 처음 열었어도 처음 온 선생님이 아니다

EXAM_VET = "한빛고등학교 2학년 2학기 기말고사 날짜 등록할게"
USUAL = ("variant", "한빛고등학교 2학년 시험 범위로 변형문제 20문항 만들어 줘", "늘 만드시던 20문항")
SAME_RANGE_WORKBOOK = ("workbook", "한빛고등학교 2학년 시험 범위로 워크북 만들어 줘", "")


def first_visit(tk, user: str = VETERAN, state: str = "history"):  # noqa: F811
    """로그인만 하고 비서에게는 아직 한마디도 안 한 선생님. 뒤에서 고르기까지 끝낸다."""
    c = tk.login(user)
    wait_for(lambda: c.get("/api/usage").json()["state"] == state, timeout=20)
    picked_for_user(user)
    return c


def buttons(user: str) -> list[tuple[str, str, str]]:
    return [(i["type"], i["text"], i["hint"]) for i in shown(user)]


def test_a_teacher_with_usage_records_gets_the_exam_date_and_the_usual_material_on_the_first_visit(account):
    c = first_visit(account)
    got = c.get("/api/starters").json()
    assert got["welcome"] == "first"                                                           # 비서에게는 아직 한마디도 안 했다
    # 그래도 처음 온 선생님이 아니다: 시험일을 여쭙고, 자료 버튼은 그 선생님의 학교와 저장해 둔 범위, 한 번에 보통 만드는 20문항으로 쓴다
    assert [(i["type"], i["text"], i["hint"]) for i in got["items"]] == [("setup", EXAM_VET, "시험 준비"), USUAL, SAME_RANGE_WORKBOOK]
    assert got["items"][0]["lead"] == "한빛고등학교 2학년 2학기 기말고사가 언제예요? 알려 주시면 남은 날에 맞춰 챙길게요."
    assert all(len(i["text"]) <= starter.TEXT_MAX and len(i["hint"]) <= starter.HINT_MAX for i in got["items"])
    with db.acting_as(VETERAN):
        assert steward.usual_count() == 20                                                     # 변형문제 작업 9건의 가운데 값
        why = {x["text"]: x for x in starter.why()["default_lines"]}
        assert not why[starter.SAMPLE[1]]["shown"] and "뚝딱에서 자료를 만들어 왔거나" in why[starter.SAMPLE[1]]["why"]      # 눌러 볼 견본(TED)은 싣지 않는다
    # 누르면 진행된다: 비서가 그 범위로, 20문항으로, 그 학교의 유형과 난이도로 확인 카드까지 띄운다
    r = c.post("/api/chat", json={"text": USUAL[1], "first_screen": {"view": None, "picked": got["items"][1]["id"]}})
    asked = next(e for e in (json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")) if e["type"] == "approval")
    rows = dict(asked["approval"]["rows"])
    assert asked["name"] == "tukddak_generate" and rows["자료"] == "변형문제 20문항" and rows["넣을 곳"] == "한빛고등학교 2학년"
    assert account.world.starts() == []                                                        # 확인 카드를 띄웠을 뿐 만들지는 않았다


def test_the_question_count_falls_back_to_five_when_the_usual_count_is_not_known(account):
    mine = [t for t in account.world.background_tasks if t["user_id"] == VETERAN and t["task_type"] == "VARIATION_VARIANT"]
    for t in mine[2:]:                                                                         # 변형문제 작업이 두 건뿐이다. "한 번에 보통"을 말할 수 없다
        account.world.background_tasks.remove(t)
    first_visit(account)
    with db.acting_as(VETERAN):
        assert steward.usual_count() is None
    assert buttons(VETERAN) == [("setup", EXAM_VET, "시험 준비"), ("variant", "한빛고등학교 2학년 시험 범위로 변형문제 5문항 만들어 줘", ""), SAME_RANGE_WORKBOOK]
    assert steward.usual_count({"state": "few", "data": {"variant_size": 20}}) is None        # 사용 기록이 쌓인 선생님의 것만 쓴다


def test_without_a_saved_range_the_material_is_the_registered_passage_with_the_usual_count(account):
    account.world.user_preferences[:] = [r for r in account.world.user_preferences
                                         if not (r["user_id"] == VETERAN and r["key"].startswith("home_seasons:ranges:"))]
    first_visit(account)
    # 재료는 막 쓰기 시작한 선생님과 같은 규칙(등록해 둔 지문)이고, 문항 수만 그 선생님의 것이다. 세 자리를 정해 둔 글로 채우지 않는다
    assert buttons(VETERAN) == [("setup", EXAM_VET, "시험 준비"), ("variant", "등록해 둔 '한빛 2학년 기말 지문' 지문으로 변형문제 20문항 만들어 줘", "늘 만드시던 20문항")]


def test_with_memory_off_the_usage_records_do_not_shape_the_first_screen(account):
    db.ensure_user(VETERAN)
    db.q("update settings set memory_enabled=false where user_id=:u", u=VETERAN)
    account.login(VETERAN)
    picked_for_user(VETERAN)                                                                   # 고르지 않고, 지금 만들 수 있는 것만 확인해 둔다
    got = shown(VETERAN)
    # 기억을 끈 선생님은 예전 그대로다: 사용 기록으로 맞추지 않고, 챙길 일을 건네지 않고, 한마디도 안 했으면 눌러 볼 견본이 선다
    assert [i["text"] for i in got] == ["이번 시험 범위로 변형문제 20문제 만들어 줘", "저장해 둔 범위로 워크북 만들어 줘", starter.SAMPLE[1]]
    assert all(i["hint"] == "" and i["lead"] == "" for i in got)


def test_with_several_saved_ranges_the_button_points_at_this_seasons_range_of_the_folder_used_last(account, monkeypatch):
    monkeypatch.setattr(generation, "folders", lambda: [{"key": "새솔고등학교_1"}, {"key": "한빛고등학교_2"}])      # 최근에 쓴 폴더부터
    monkeypatch.setattr(generation, "_pref_map", lambda prefix: {})                                               # 미리 시작해 둔 철이 없다

    def rng(folder: str, season: str) -> dict:
        return {"key": f"{folder}|{season}", "folder_key": folder, "folder": generation._folder_label(folder), "season": generation._season_label(season)}

    a_now, a_old, b_now = rng("한빛고등학교_2", "2026-s2final"), rng("한빛고등학교_2", "2026-s2mid"), rng("새솔고등학교_1", "2026-s2final")
    with db.acting_as(VETERAN):
        assert starter._offered_range([]) is None and starter._offered_range([a_old]) == a_old     # 하나뿐이면 그것이다
        assert starter._offered_range([a_now, a_old, b_now]) == b_now                               # 이번 철의 범위 가운데, 최근에 쓴 폴더의 것
        assert starter._offered_range([a_now, a_old]) == a_now
        assert starter._offered_range([a_old, rng("새솔고등학교_1", "2026-s2mid")]) is None          # 이번 철의 범위가 없다. 지난 시험의 범위로 권하지 않는다
        # 선생님이 그 폴더에서 다음 철을 미리 시작해 두었으면 그 철의 범위다(뚝딱 홈과 시험일 권유가 보는 철과 같다)
        a_next = rng("한빛고등학교_2", "2026-xnext")
        monkeypatch.setattr(generation, "_pref_map", lambda prefix: {"한빛고등학교_2": {"key": "2026-xnext", "calendarKey": "2026-s2final"}})
        assert starter._offered_range([a_now, a_next]) == a_next
        monkeypatch.setattr(generation, "_pref_map", lambda prefix: {"한빛고등학교_2": {"key": "2026-xnext", "calendarKey": "2026-s2mid"}})
        assert starter._offered_range([a_now, a_next]) == a_now                                    # 달력의 철이 넘어갔으면 미리 시작한 철은 지난 것이다

        def down() -> list:
            raise generation.NotConnected()

        monkeypatch.setattr(generation, "folders", down)                                           # 뚝딱을 읽지 못했다. 권하지 않을 뿐, 고르기를 멈추지 않는다
        assert starter._offered_range([a_now, a_old]) is None
    # 버튼의 글은 맞춤 제안의 글과 같은 모양이다(그 글로 범위와 수량을 읽어 요금을 확인한다)
    assert starter._range_scope(b_now, [a_now, a_old, b_now]) == "새솔고등학교 1학년 시험 범위"
    assert starter._range_scope(a_now, [a_now, a_old, b_now]) == "한빛고등학교 2학년 2026년 2학기 기말고사 시험 범위"
    text = f"{starter._range_scope(a_now, [a_now, a_old, b_now])}로 변형문제 20문항 만들어 줘"
    assert starter._material_request(text, "variant", a_now, [a_now, a_old, b_now]) == (20, ()) and len(text) <= starter.TEXT_MAX


def test_fewer_questions_than_passages_is_offered_when_the_worst_pick_is_still_affordable(monkeypatch):
    """한 번에 만드는 수가 범위의 지문 수보다 적으면 지문을 골라 쓴다. 어느 지문이 뽑혀도 되는 잔액이면 권하고, 아니면 권하지 않는다."""
    from app import generation, starter

    rng = {"key": "한빛고등학교_2|2026-s2final", "folder_key": "한빛고등학교_2", "refs": []}

    def offered(refs: list[str], balance: int, exempt: bool = False, total: int = 6) -> bool:
        monkeypatch.setattr(generation, "plan", lambda a: {"total": total, "refs": refs, "exempt": exempt, "balance": balance})
        return starter._material_range_cost(rng, "variant", total, {})

    mock = [f"q:2-2026-9-{n}" for n in range(20, 30)]      # 모의고사 지문 10개(문항당 5크레딧)
    assert offered(mock, balance=30)
    assert not offered(mock, balance=29)
    mixed = mock + ["s:101"]                               # 등록한 지문이 섞였다(문항당 15크레딧까지)
    assert offered(mixed, balance=90)
    assert not offered(mixed, balance=89)
    assert offered(mixed, balance=0, exempt=True)          # 크레딧이 차감되지 않는 계정
    assert offered(mock[:6], balance=0)                    # 지문마다 하나씩이면 고르지 않는다. 비용은 계획이 이미 확인했다


def test_the_workbook_is_still_offered_when_the_usual_count_does_not_fit_the_balance(monkeypatch):
    """변형문제와 워크북의 계획은 따로 확인한다. 늘 만드시던 수로는 잔액이 모자라도 지문 하나짜리 워크북은 권한다."""
    src = {"refs": ["q:2-2026-9-20", "q:2-2026-9-21"], "base": {}, "variant": "모의고사로 변형문제 20문항 만들어 줘", "workbook": "모의고사 20번으로 워크북 만들어 줘"}
    monkeypatch.setattr(steward, "_first_source", lambda p, count=5: src)

    def plan(a: dict) -> dict:
        if a["kind"] == "variant" and a["count"] > 5:
            raise generation.Refused("크레딧이 모자라다")
        return {}

    monkeypatch.setattr(generation, "plan", plan)
    assert steward.first_buttons({}, 20) == [("workbook", src["workbook"])]
    assert steward.first_buttons({}, 5) == [("variant", src["variant"]), ("workbook", src["workbook"])]
