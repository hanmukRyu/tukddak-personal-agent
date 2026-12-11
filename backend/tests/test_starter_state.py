"""첫 화면의 버튼은 누르면 일이 진행되어야 한다: 선생님의 상태별로 무엇이 뜨고 무엇이 뜨지 않는지 본다.

일정이 없는 선생님에게 "이번 주 일정 좀 봐 줘"가 떠서, 누르면 "등록된 일정이 없어요"만 돌아오던 일에서 나온 테스트다.
같은 종류(누르면 빈 답이나 되묻기로 끝나는 것)를 세 길 모두에서 막는지 본다: 정해 둔 기본 문구, 모델이 쓴 맞춤 제안, 둘러보기에서 옮겨 온 제안.
그리고 기본 문구도 눌렀거나 여러 날 안 눌렸으면 쉬는지, 한 시간 뒤에 돌아온 선생님에게 같은 것이 되풀이되지 않는지 본다.
모델은 가짜다. 실제 모델로 눌러 본 결과는 evals/starter_eval.py 가 남긴다(evals/runs/starter-grounded-*).
"""

import json
import time
import uuid
from datetime import datetime, timedelta

import pytest

from app import db, memory, segments, starter, steward
from evals.tukddak_stub import OTHER, TEACHER
from tests.conftest import wait_for
from tests.test_starters import BRIEFING, SAMPLE, cand, card, clock, items, known_teacher, pick_from, picked_for, say, tk, todo, turn_on  # noqa: F401 (on, tk: fixture)

TUE = datetime(2026, 12, 1, 9, 0, tzinfo=db.KST)      # 화요일 아침. 이번 주는 12/6(일)까지, 다음 주는 12/7(월)~12/13(일)
THIS_WEEK, NEXT_WEEK = "이번 주 일정 좀 봐 줘", "다음 주 일정 좀 봐 줘"


@pytest.fixture
def tuesday(on, monkeypatch):
    """시계를 화요일 아침에 세운다(이번 주와 다음 주를 가르는 날이 테스트를 돌리는 요일에 따라 달라지지 않게)."""
    assert TUE.weekday() == 1
    db.q("update routines set enabled=false, last_run_date=null where user_id='demo'")
    monkeypatch.setattr(db, "now", lambda: TUE + timedelta(minutes=db.time_offset_minutes()))
    yield on
    db.q("update routines set enabled=false, last_run_date=null where user_id='demo'")      # 아침 브리핑을 켠 테스트가 다음 테스트에 남지 않게


def event(summary: str, days: float, hour: int = 15) -> int:
    """화요일 0시에서 days 일 뒤 hour 시에 한 시간짜리 일정을 넣는다."""
    start = TUE.replace(hour=0) + timedelta(days=days, hours=hour)
    return db.one("insert into fake_calendar_events (user_id, summary, start_at, end_at) values (:u,:s,:a,:b) returning id",
                  u=db.uid(), s=summary, a=start, b=start + timedelta(hours=1))["id"]


def counts(cal: dict | None = None) -> tuple[int, int]:
    cal = cal or starter.calendar_counts()
    return cal["this_week"], cal["next_week"]


def shown(client) -> list[str]:
    """화면에 뜬 버튼의 글 전부. 뜬 것 가운데 눌러도 빈 답으로 끝날 것이 하나도 없어야 한다."""
    got = client.get("/api/starters").json()["items"]
    state = {"calendar": starter.calendar_counts(), "briefing_on": starter._briefing_on()}
    assert not [i["text"] for i in got if starter.dead_end(i["text"], state)], got
    assert len(got) <= starter.MAX_SHOWN
    return [i["text"] for i in got]


def lines(client) -> dict[str, dict]:
    return {x["text"]: x for x in client.get("/api/starters/why").json()["default_lines"]}


def see_and(client, text: str | None = None, pick: str | None = None) -> None:
    """뜬 버튼이 2초 넘게 보였다. 그 뒤 하나를 누르거나(pick) 다른 말을 써서 보낸다(text)."""
    got = client.get("/api/starters").json()["items"]
    view = client.post("/api/starters/seen", json={"ids": [i["id"] for i in got]}).json()["view"]
    if pick:
        say(client, pick, view=view, picked=next(i["id"] for i in got if i["text"] == pick))
    elif text:
        say(client, text, view=view)


# ---------------------------------------------------------------- 정해 둔 기본 문구는 상태가 맞을 때만 뜬다

def test_a_teacher_with_no_events_is_never_offered_to_look_at_the_schedule(tuesday):
    assert shown(tuesday.client) == [SAMPLE]                                                   # 아직 한마디도 안 한 선생님: 눌러 볼 것 하나뿐이다
    known_teacher()
    say(tuesday.client, "안녕하세요")
    pick_from(tuesday.fake, [])
    got = tuesday.client.get("/api/starters").json()
    assert got["welcome"] == "back" and got["items"] == [] and got["mode"] == "intro"       # 오래 쓴 선생님도 같다. 빈자리를 빈 답이 나올 버튼으로 채우지 않는다
    why = lines(tuesday.client)
    assert not why[THIS_WEEK]["shown"] and "일정 0개" in why[THIS_WEEK]["why"]
    assert not why[BRIEFING]["shown"] and "브리핑할 것이 없다" in why[BRIEFING]["why"]           # 일정이 없으면 아침마다 "오늘 일정 없어요"가 올 뿐이다
    assert not why[SAMPLE]["shown"]


def test_events_this_week_bring_the_schedule_and_briefing_lines(tuesday):
    known_teacher()
    say(tuesday.client, "안녕하세요")
    event("학년 협의회", days=1)                                                               # 수요일
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    assert "일정 1개" in lines(tuesday.client)[THIS_WEEK]["why"]
    db.q("update routines set enabled=true where user_id=:u and kind='morning_briefing'", u=db.uid())
    assert shown(tuesday.client) == [THIS_WEEK]                                                # 아침 브리핑을 이미 켰으면 켜 달라는 버튼은 없다
    assert "이미 켜져" in lines(tuesday.client)[BRIEFING]["why"]


def test_the_schedule_line_follows_where_the_events_are(tuesday):
    known_teacher()
    say(tuesday.client, "안녕하세요")
    event("치과", days=0, hour=8)                                                              # 오늘 아침 8시. 지금은 9시라 이미 끝났다
    assert shown(tuesday.client) == []                                                         # 지나간 일정만 있는 주는 볼 것이 없다
    nxt = event("교과협의회", days=7)                                                          # 다음 주 화요일
    assert shown(tuesday.client) == [NEXT_WEEK, BRIEFING]                                      # 이번 주에 남은 것이 없으면 다음 주를 권한다
    event("학부모 상담", days=4)                                                               # 이번 주 토요일
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    clock(5.6)                                                                                 # 일요일 밤 11시: 이번 주에 남은 일정이 없다
    assert db.now_kst().weekday() == 6 and shown(tuesday.client) == [NEXT_WEEK, BRIEFING]
    db.q("delete from fake_calendar_events where id=:i", i=nxt)
    assert shown(tuesday.client) == []


def test_memory_off_still_only_gets_lines_that_fit(tuesday):
    known_teacher()
    say(tuesday.client, "안녕하세요")
    db.q("update settings set memory_enabled=false")
    assert shown(tuesday.client) == []                                                         # 기억을 꺼도 일정이 없는 선생님에게 일정 버튼을 띄우지 않는다
    event("학년 협의회", days=1)
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]


def test_coming_back_after_an_hour_gets_lines_for_the_state_then(tuesday, monkeypatch):
    monkeypatch.setattr(segments, "AWAY", timedelta(minutes=60))
    known_teacher()
    eid = event("학년 협의회", days=1)
    say(tuesday.client, "안녕하세요")
    assert tuesday.client.get("/api/starters").json()["welcome"] is None                       # 이야기하는 중
    clock(61 / 1440)
    got = tuesday.client.get("/api/starters").json()
    assert got["welcome"] == "back" and shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    db.q("delete from fake_calendar_events where id=:i", i=eid)                                # 그사이 일정을 지웠다
    assert tuesday.client.get("/api/starters").json()["welcome"] == "back" and shown(tuesday.client) == []


def test_two_teachers_get_lines_for_their_own_calendars(tuesday):
    for who in ("teacher-a", "teacher-b"):
        db.ensure_user(who)
    with db.acting_as("teacher-a"):
        event("학년 협의회", days=1)
        assert [i["text"] for i in starter.serve()["items"]] == [THIS_WEEK, BRIEFING, SAMPLE]
    with db.acting_as("teacher-b"):                                                            # 다른 선생님의 일정이 근거로 섞이지 않는다
        assert [i["text"] for i in starter.serve()["items"]] == [SAMPLE]
        assert counts() == (0, 0)


def test_a_calendar_the_screen_cannot_read_at_once_goes_by_what_was_checked_behind(tuesday, monkeypatch):
    """구글 캘린더처럼 네트워크로 읽는 캘린더: 화면은 기다리지 않으므로, 뒤에서 고를 때 세어 둔 것을 쓰고 그것이 오래됐으면 모르는 것으로 둔다."""
    from app import calendar

    class Remote:
        name, is_fake, calls = "구글 캘린더", False, 0

        def list(self, start, end):
            Remote.calls += 1
            at = TUE + timedelta(days=1)
            return [{"id": "g-1", "summary": "학년 협의회", "start": at.isoformat(), "end": (at + timedelta(hours=1)).isoformat()}] if start < at < end else []

    monkeypatch.setattr(calendar, "get_calendar", lambda: Remote())
    monkeypatch.setattr(starter, "request", lambda reason: None)
    known_teacher()
    say(tuesday.client, "안녕하세요")
    assert shown_without_reading(tuesday.client, Remote) == []                                 # 아직 뒤에서 확인한 적이 없다. 모르면 띄우지 않는다
    pick_from(tuesday.fake, [])                                                                # 뒤에서 고를 때 캘린더를 읽어 세어 둔다
    assert counts(starter.run_log()["standing"]["_calendar"]) == (1, 0)
    assert shown_without_reading(tuesday.client, Remote) == [THIS_WEEK, BRIEFING]
    clock(1.3)                                                                                 # 수요일 오후: 세어 둔 일정(수요일 아침)이 이미 끝났다
    assert shown_without_reading(tuesday.client, Remote) == []                                 # 센 뒤로 시간이 흐른 만큼 고쳐 읽는다
    assert "남은 일정 0개" in lines(tuesday.client)[THIS_WEEK]["why"]
    clock(6.5)                                                                                 # 다음 주 월요일: '이번 주'와 '다음 주'가 가리키는 주가 달라졌다
    assert shown_without_reading(tuesday.client, Remote) == [] and "모른다" in lines(tuesday.client)[THIS_WEEK]["why"]
    clock(0)
    assert shown_without_reading(tuesday.client, Remote) == [THIS_WEEK, BRIEFING]
    ran = db.ukv_get("starter:ran")
    db.ukv_set("starter:ran", {**ran, "at": time.time() - starter.CHECK_FRESH_SEC - 60})      # 세어 둔 지 하루가 넘었다
    assert shown_without_reading(tuesday.client, Remote) == []
    assert "모른다" in lines(tuesday.client)[THIS_WEEK]["why"]


def shown_without_reading(client, remote) -> list[str]:
    """화면이 읽을 때 뜬 버튼의 글. 그동안 원격 캘린더를 읽지 않았어야 한다."""
    calls = remote.calls
    got = [i["text"] for i in client.get("/api/starters").json()["items"]]
    assert remote.calls == calls
    return got


# ---------------------------------------------------------------- 기본 문구도 반응에 따라 쉰다

def test_a_tapped_default_line_does_not_come_right_back(tuesday):
    known_teacher()
    for day in (1, 4, 8):
        event("협의회", days=day)                                                              # 수요일, 토요일, 다음 주 수요일
    say(tuesday.client, "안녕하세요")
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    see_and(tuesday.client, pick=THIS_WEEK)
    row = db.one("select status from starters where text=:t", t=THIS_WEEK)
    assert row["status"] == "ready"                                                            # 기본 문구의 행은 고치지 않는다. 쉬는지는 화면 기록에서 센다
    assert shown(tuesday.client) == [BRIEFING]                                                 # 방금 누른 것을 돌아올 때마다 다시 띄우지 않는다
    assert "최근에 눌렀다" in lines(tuesday.client)[THIS_WEEK]["why"]
    clock(1)
    assert shown(tuesday.client) == [BRIEFING]
    clock(starter.PICKED_AVOID_DAYS + 0.1)                                                     # 금요일: 사흘이 지났고 토요일 일정이 남아 있다
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    assert starter.why()["standing"]["schedule"]["misses"] == 0                                # 쉬는 것은 그 줄이지 일정이라는 유형이 아니다


def test_a_default_line_ignored_on_two_days_retires_for_two_weeks(tuesday):
    known_teacher()
    for day in (1, 2, 4, 9, 16, 17):
        event("협의회", days=day)
    say(tuesday.client, "안녕하세요")
    see_and(tuesday.client, text="오늘 급식 뭐야")                                              # 첫날: 보고도 다른 말을 써서 보냈다
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]                                      # 하루 안 눌렀다고 내리지 않는다
    clock(1)
    see_and(tuesday.client, text="내일 날씨 어때")                                              # 둘째 날도
    assert shown(tuesday.client) == []
    assert "눌리지 않았다" in lines(tuesday.client)[THIS_WEEK]["why"] and "눌리지 않았다" in lines(tuesday.client)[BRIEFING]["why"]
    assert all(s["misses"] == 0 for s in starter.why()["standing"].values())                   # 기본 문구가 안 눌린 것으로 맞춤 제안의 유형이 내려가지 않는다
    clock(8)
    assert shown(tuesday.client) == []                                                         # 한 주가 지나도 쉰다
    clock(starter.AVOID_DAYS + 1.1)                                                            # 두 주가 지나면 돌아온다(그 주에 일정이 있으니)
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]


def test_seen_for_a_moment_or_alongside_a_tap_does_not_retire_a_line(tuesday):
    known_teacher()
    for day in (1, 2, 4):
        event("협의회", days=day)
    say(tuesday.client, "안녕하세요")
    for day in (0, 1):
        clock(day)
        tuesday.client.get("/api/starters")                                                    # 내려보내기만 했다(2초 넘게 뜬 적이 없다)
        say(tuesday.client, "오늘 급식 뭐야")
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]
    assert db.q("select 1 as x from starter_views") == []


# ---------------------------------------------------------------- 모델이 쓴 맞춤 제안과 옮겨 온 제안도 같은 검사를 받는다

def test_a_schedule_view_written_by_the_model_is_dropped_when_the_calendar_is_empty(tuesday):
    known_teacher()
    t = todo()
    say(tuesday.client, "안녕하세요")
    view = cand("schedule", "이번 주 일정 정리해서 알려 줘", [t], key="view")
    slot = cand("deadline", "세특 초안 쓸 시간 이번 주 일정에서 찾아 줘", [t], value=0.8, key="slot")
    pick_from(tuesday.fake, [view, slot])
    sent = json.loads(tuesday.fake.seen_json_inputs[-1])
    assert sent["state"] == {"calendar": "이번 주에 남은 일정 0개, 다음 주 일정 0개", "morning_briefing": "꺼져 있다"}      # 모델에게도 캘린더가 비어 있다고 알린다
    by = {c["key"]: c for c in starter.run_log()["candidates"]}
    assert by["view"]["verdict"] == "dropped" and "눌러도 일이 진행되지 않는다" in by["view"]["why"] and "일정이 하나도 없는데" in by["view"]["why"]
    assert by["slot"]["verdict"] == "kept"                                                     # 시간을 찾아 잡아 달라는 부탁은 일정이 없어도 된다
    assert shown(tuesday.client) == ["세특 초안 쓸 시간 이번 주 일정에서 찾아 줘"]
    event("학년 협의회", days=1)
    pick_from(tuesday.fake, [view, slot])                                                      # 일정이 생기면 같은 후보가 실린다
    assert shown(tuesday.client)[:2] == ["이번 주 일정 정리해서 알려 줘", "세특 초안 쓸 시간 이번 주 일정에서 찾아 줘"]


def test_asking_to_turn_on_a_briefing_that_is_already_on_is_dropped(tuesday):
    known_teacher()
    t = todo()
    event("학년 협의회", days=1)
    db.q("update routines set enabled=true where user_id=:u and kind='morning_briefing'", u=db.uid())
    pick_from(tuesday.fake, [cand("schedule", "매일 아침 그날 일정 브리핑 해 줘", [t])])
    assert "이미 켜져 있다" in starter.run_log()["candidates"][0]["why"]
    assert json.loads(tuesday.fake.seen_json_inputs[-1])["state"]["morning_briefing"] == "이미 켜져 있다"


def test_a_suggestion_is_withdrawn_as_soon_as_its_event_is_gone(tuesday):
    known_teacher()
    t = todo()
    say(tuesday.client, "안녕하세요")
    eid = event("학부모 상담", days=1)
    pick_from(tuesday.fake, [cand("prepare", "학부모 상담 때 물어볼 것 목록 만들어 줘", [f"event:{eid}"], key="prep"),
                             cand("schedule", "이번 주 일정 겹치는 데 있는지 봐 줘", [t], value=0.8, key="view")])
    assert shown(tuesday.client)[:2] == ["학부모 상담 때 물어볼 것 목록 만들어 줘", "이번 주 일정 겹치는 데 있는지 봐 줘"]
    assert tuesday.client.post(f"/api/calendar/events/{eid}/undo").json() == {"ok": True}      # 그 일정을 지웠다
    assert tuesday.started[-1] == "calendar"                                                   # 일정이 달라지면 뒤에서 다시 고른다
    assert shown(tuesday.client) == []                                                         # 다시 고르기를 기다리지 않고 화면에서 곧바로 내린다
    status = {r["key"]: r["status"] for r in db.q("select key, status from starters where source='agent'")}
    assert status == {"prep": "closed", "view": "ready"}                                       # 근거가 사라진 것은 닫고, 상태 때문에 못 싣는 것은 일정이 돌아오면 다시 싣는다
    event("교과협의회", days=2)
    assert shown(tuesday.client) == ["이번 주 일정 겹치는 데 있는지 봐 줘", BRIEFING]


def test_an_event_that_has_ended_no_longer_grounds_a_suggestion(tuesday):
    known_teacher()
    say(tuesday.client, "안녕하세요")
    eid = event("학부모 상담", days=0, hour=11)                                                # 오늘 11시
    pick_from(tuesday.fake, [cand("prepare", "학부모 상담 때 물어볼 것 목록 만들어 줘", [f"event:{eid}"])])
    assert len(items(tuesday.client)) == 1
    clock(4 / 24)                                                                              # 오후 1시: 상담이 끝났다
    assert items(tuesday.client) == []


def test_a_card_moved_from_explore_is_checked_against_the_state_too(tuesday):
    known_teacher()
    say(tuesday.client, "안녕하세요")
    card("schedule_conflict", "이번 주 겹치는 일정 정리해 줘")                                  # 카드를 만든 뒤에 일정이 모두 사라졌다
    pick_from(tuesday.fake, [])
    c = starter.run_log()["candidates"][0]
    assert c["source"] == "card" and c["verdict"] == "dropped" and "눌러도 일이 진행되지 않는다" in c["why"]
    assert shown(tuesday.client) == []


# ---------------------------------------------------------------- 자료 만들기: 확인한 것만, 확인한 지 오래되지 않은 것만

def test_what_the_model_wrote_about_a_saved_range_is_rewritten_into_a_form_that_can_be_priced(tk):  # noqa: F811 (tk: fixture)
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        scope = "range:뚝딱고등학교_2|2026-s2final"
        ref = todo("기말 대비 변형문제를 20문항 만들기로 했다")
        pick_from(tk.fake, [cand("variant", "뚝딱고 2학년 기말 범위로 어법 변형문제 20문항 만들어 줘", [scope, ref, "exam:뚝딱고등학교_2|2026-s2final"], hint="시험 8일 전", key="v"),
                            cand("workbook", "뚝딱고 2학년 9월 모의고사와 영어Ⅰ 3과로 단어장과 빈칸 워크북 만들어 줘", [scope], value=0.8, key="w")])
        by = {c["key"]: c for c in starter.run_log()["candidates"]}
        assert (by["v"]["verdict"], by["v"]["text"]) == ("kept", "뚝딱고등학교 2학년 시험 범위로 변형문제 20문항 만들어 줘")
        assert by["v"]["rewritten_from"] == "뚝딱고 2학년 기말 범위로 어법 변형문제 20문항 만들어 줘" and by["v"]["hint"] == "시험 8일 전"
        assert (by["w"]["verdict"], by["w"]["text"]) == ("kept", "뚝딱고등학교 2학년 시험 범위로 단어장, 빈칸 채우기 워크북 만들어 줘")      # 닮은 글이어도 변형문제와 워크북은 다른 일이다
        got = items(client)
        assert [i["text"] for i in got] == [by["v"]["text"], by["w"]["text"]]
        pick_from(tk.fake, [cand("workbook", "뚝딱고 2학년 기말 범위로 웹툰 워크북 만들어 줘", [scope], key="x")])      # 무엇을 만들지 가릴 수 없는 글은 고쳐 쓰지 않고 뺀다
        assert starter.run_log()["candidates"][0]["verdict"] == "dropped"
    r = client.post("/api/chat", json={"text": got[0]["text"], "first_screen": {"view": None, "picked": got[0]["id"]}})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert any(e["type"] == "approval" and e["name"] == "tukddak_generate" for e in events)   # 다시 쓴 글을 누르면 확인 카드까지 간다
    assert tk.world.starts() == []


def test_material_buttons_are_not_served_from_a_check_made_long_ago(tk, monkeypatch):  # noqa: F811 (tk: fixture)
    client = tk.login(TEACHER)
    got = picked_for(client, TEACHER)
    assert [i["type"] for i in got][:2] == ["variant", "workbook"]
    monkeypatch.setattr(starter, "request", lambda reason: None)                               # 뒤에서 다시 확인하기 전의 화면을 본다
    with db.acting_as(TEACHER):
        ran = db.ukv_get("starter:ran")
        db.ukv_set("starter:ran", {**ran, "at": time.time() - starter.CHECK_FRESH_SEC - 60})  # 범위와 크레딧을 확인한 지 하루가 넘었다
        served = starter.serve()
        assert served["pending"] and not [i for i in served["items"] if i["type"] in ("variant", "workbook")]      # 그사이 크레딧을 썼을 수 있다. 다시 확인하기 전에는 싣지 않는다
        db.ukv_set("starter:ran", ran)
        assert [i["type"] for i in starter.serve()["items"]][:2] == ["variant", "workbook"]


def test_a_teacher_with_a_folder_but_nothing_else_gets_a_first_material_that_names_its_source(tk, monkeypatch):  # noqa: F811 (tk: fixture)
    monkeypatch.setattr(steward, "ENABLED", True)
    c = tk.login(OTHER)                                                                        # 1학년 폴더만 있다. 등록한 지문도, 저장한 범위도 없다
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_sheets", timeout=20)
    assert not [i for i in picked_for(c, OTHER) if i["type"] == "variant"]                    # 뚝딱에 그 학년의 모의고사가 없다. 만들 재료가 없으면 권하지 않는다
    tk.world.original_exams.append({"exam_id": "2026-06-g1", "year": 2026, "month": 6, "grade": 1, "organization": "부산광역시교육청"})
    tk.world.original_questions += [{**q, "question_id": str(uuid.uuid4()), "exam_id": "2026-06-g1"} for q in tk.world.original_questions if 20 <= q["number"] <= 24]
    with db.acting_as(OTHER):
        assert starter.run("test", force=True)["ran"]
        first = next(i for i in starter.serve()["items"] if i["type"] == "variant")
        assert (first["source"], first["text"]) == ("intro", "2026년 6월 고1 모의고사 20~24번으로 변형문제 5문항 만들어 줘")      # 어느 모의고사인지까지 적는다(비서가 되묻지 않게)
        args, _, ask = steward.first_material(steward.profile())
        assert ask == first["text"] and args["total"] == 5                                     # 뚝딱 담당의 첫인사가 준비한 것과 같은 자료다


def test_memory_on_its_own_does_not_ground_a_schedule_view(tuesday):
    """기억에 일정 이야기가 있어도 캘린더가 비어 있으면 일정을 보여 달라는 제안은 싣지 않는다."""
    say(tuesday.client, "안녕하세요")
    m = memory.remember("다음 주에 학부모 상담 주간이 있다", "fact", "user_said", None)
    pick_from(tuesday.fake, [cand("schedule", "다음 주 상담 일정 좀 보여 줘", [f"mem:{m['id']}"])])
    assert starter.run_log()["candidates"][0]["verdict"] == "dropped" and shown(tuesday.client) == []


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것

def test_a_schedule_view_names_a_week_that_has_events(tuesday):
    """다음 주에만 일정이 있는데 '이번 주 일정'을 보여 달라는 글은 빈 답으로 끝난다. 글이 가리키는 주에 일정이 있어야 싣는다."""
    known_teacher()
    t = todo()
    event("학부모 상담", days=8)
    say(tuesday.client, "안녕하세요")
    pick_from(tuesday.fake, [cand("schedule", "이번 주 일정 겹치는 것 정리해 줘", [t], key="this"),
                             cand("schedule", "다음 주 일정 정리해서 알려 줘", [t], value=0.8, key="next")])
    by = {c["key"]: c for c in starter.run_log()["candidates"]}
    assert by["this"]["verdict"] == "dropped" and "이번 주에 남은 일정이 없는데" in by["this"]["why"]
    assert by["next"]["verdict"] == "kept"
    state = {"calendar": {"this_week": 2, "next_week": 0}}
    assert starter.dead_end("다음 주 일정 좀 봐 줘", state) and not starter.dead_end("이번 주 일정 좀 봐 줘", state)
    assert not starter.dead_end("이번 주와 다음 주 일정 한꺼번에 보여 줘", state)                # 두 주를 함께 말하면 한쪽에만 있어도 보여 줄 것이 있다


def test_asking_to_find_or_book_time_is_not_a_schedule_view():
    """캘린더가 비어 있어도 시간을 찾거나 일정을 넣어 달라는 부탁은 일이 진행된다. '찾아봐 줘'의 '봐'를 '보여 달라'로 읽지 않는다."""
    empty = {"calendar": {"this_week": 0, "next_week": 0}}
    for text in ("세특 쓸 시간 일정에서 찾아봐 줘", "상담 일정 잡고 알려 줘", "금요일 오후 일정에 운동 넣어 줘", "이번 주 일정에서 빈 시간 알려 줘"):
        assert starter.dead_end(text, empty) is None, text
    for text in ("이번 주 일정 좀 봐 줘", "다음 주 일정 정리해서 알려 줘", "오늘 일정 브리핑 해 줘", "겹치는 일정 찾아 줘"):
        assert starter.dead_end(text, empty), text


def test_a_rewritten_material_request_reads_only_what_the_text_says_about_the_material():
    rng = {"folder": "한빛고등학교 2학년", "season": "기말"}
    scope = "한빛고등학교 2학년 시험 범위로"

    def variant(text: str) -> str | None:
        return starter._material_text(text, "variant", rng, [rng])

    def workbook(text: str) -> str | None:
        return starter._material_text(text, "workbook", rng, [rng])

    assert variant("기말 범위 지문 12개로 변형문제 20문항 만들어 줘") == f"{scope} 변형문제 20문항 만들어 줘"      # 12 는 지문 수다
    assert variant("지문 8개로 변형문제 만들어 줘") == f"{scope} 변형문제 만들어 줘"
    assert variant("기말 범위로 20문제짜리 변형문제 만들어 줘") == f"{scope} 변형문제 20문항 만들어 줘"
    assert variant("기말 범위로 변형문제 15개 만들어 줘") == f"{scope} 변형문제 15문항 만들어 줘"
    assert workbook("한빛고 2학년 기말 범위로 복습용 워크북 만들어 줘") == f"{scope} 워크북 만들어 줘"              # 쓰임새를 말했을 뿐 유형을 고른 것이 아니다
    assert workbook("새로 저장한 범위로 워크북 만들어 줘") == f"{scope} 워크북 만들어 줘"                          # '새로'에서 끊어 읽지 않는다
    assert workbook("새로 저장한 범위로 단어장과 빈칸 워크북 만들어 줘") == f"{scope} 단어장, 빈칸 채우기 워크북 만들어 줘"
    assert workbook("기말 범위로 웹툰 워크북 만들어 줘") is None and workbook("기말 범위로 어법 워크북 만들어 줘") is None


def test_a_default_line_tapped_before_it_counted_as_seen_still_rests(tuesday):
    """뜬 지 2초가 안 돼 '보였다'에 들지 못한 줄을 눌러도, 누른 줄은 쉰다."""
    known_teacher()
    event("학년 협의회", days=1)
    say(tuesday.client, "안녕하세요")
    got = tuesday.client.get("/api/starters").json()["items"]
    assert [i["text"] for i in got] == [THIS_WEEK, BRIEFING]
    view = tuesday.client.post("/api/starters/seen", json={"ids": [got[1]["id"]]}).json()["view"]      # 브리핑 줄만 '보였다'에 들었다
    say(tuesday.client, THIS_WEEK, view=view, picked=got[0]["id"])
    clock(0.1)
    assert THIS_WEEK not in shown(tuesday.client) and "최근에 눌렀다" in lines(tuesday.client)[THIS_WEEK]["why"]


def test_wiping_memory_also_removes_default_lines_that_name_the_teachers_material(tuesday):
    known_teacher()
    event("학년 협의회", days=1)
    say(tuesday.client, "안녕하세요")
    shown(tuesday.client)
    db.q("""insert into starters (user_id, batch, source, type, text, key, created_at)
            values ('demo','intro','intro','variant','등록해 둔 ''김ΟΟ 내신 프린트'' 지문으로 변형문제 5문항 만들어 줘','intro:x',:n)""", n=db.now())
    with db.transaction():
        starter.revoke_personal()
    assert db.q("select 1 as x from starters where user_id='demo'") == []
    assert shown(tuesday.client) == [THIS_WEEK, BRIEFING]                                      # 다음에 열면 지금 상태로 다시 만든다


def test_approving_a_calendar_change_starts_a_new_pick(clean, monkeypatch):
    """승인한 일정 삭제는 DBOS 단계 안에서 돈다. 거기서는 표시만 해 두고, 승인 워크플로가 고르기를 시작한다(단계 안에서 워크플로를 시작하면 실패한다)."""
    from app import gateway, workflows

    monkeypatch.setattr(starter, "ENABLED", True)
    known_teacher()
    start = db.now() + timedelta(days=1)
    eid = db.one("insert into fake_calendar_events (user_id, summary, start_at, end_at) values ('demo','학년 협의회',:a,:b) returning id",
                 a=start, b=start + timedelta(hours=1))["id"]
    tid = db.one("insert into threads (user_id, title, created_at, updated_at) values ('demo','t',:n,:n) returning id", n=db.now())["id"]
    out, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="c1"), "calendar_cancel_event", {"event_id": str(eid)})
    assert out["status"] == "approval_required" and starter.run_log() is None
    workflows.approve(out["approval_id"])
    wait_for(lambda: starter.run_log() is not None and not starter.running(), timeout=20)     # 승인 워크플로가 시작한 고르기가 끝났다
    assert db.q("select 1 as x from fake_calendar_events where id=:i", i=eid) == []
    assert starter.run_log()["reason"] == "calendar" and not starter.stale(by_age=False)


def test_memory_off_still_gets_material_lines_from_a_check_that_reads_no_memory(tk, monkeypatch):  # noqa: F811 (tk: fixture)
    """기억을 끄면 고르지도 세지도 않는다. 그래도 뚝딱의 범위와 크레딧은 뒤에서 확인해 두어, 자료를 만들자는 기본 문구가 하루 뒤에 사라지지 않게 한다."""
    client = tk.login(TEACHER)
    assert [i["type"] for i in picked_for(client, TEACHER)][:2] == ["variant", "workbook"]
    with db.acting_as(TEACHER):
        with db.transaction():
            starter.revoke_personal()                                                          # 기억을 지웠다: 골라 둔 것도 확인해 둔 것도 없다
        db.q("update settings set memory_enabled=false where user_id=:u", u=TEACHER)
        calls = len(tk.fake.seen_json_inputs)
    first = client.get("/api/starters").json()
    assert first["pending"] and not [i for i in first["items"] if i["type"] in ("variant", "workbook")]      # 아직 확인한 것이 없다. 뒤에서 확인을 시작한다
    with db.acting_as(TEACHER):
        wait_for(lambda: db.ukv_get("starter:checked") is not None and not starter.running(), timeout=20)
        served = starter.serve()
        assert not served["pending"] and [i["type"] for i in served["items"]][:2] == ["variant", "workbook"]
        assert all(i["id"] is None for i in served["items"])                                   # 기억을 끈 동안에는 화면에 뜬 것을 적어 두지 않는다
        assert starter.run_log() is None and len(tk.fake.seen_json_inputs) == calls            # 고르지 않았고 모델도 부르지 않았다
        checked = db.ukv_get("starter:checked")
        db.ukv_set("starter:checked", {**checked, "at": time.time() - starter.CHECK_FRESH_SEC - 60})
        monkeypatch.setattr(starter, "_start", lambda reason: None)
        served = starter.serve()                                                               # 확인한 지 하루가 넘었으면 다시 확인할 때까지 싣지 않는다
        assert served["pending"] and not [i for i in served["items"] if i["type"] in ("variant", "workbook")]
        with db.transaction():
            starter.revoke_personal()
        assert db.ukv_get("starter:checked") is None


def test_a_teacher_with_registered_passages_is_offered_those_passages_first(tk, monkeypatch):  # noqa: F811 (tk: fixture)
    """등록해 둔 지문이 있으면 첫 자료는 그 지문으로 권한다(뚝딱 담당의 첫인사가 준비한 것과 같다). 모의고사로 바꿔 권하지 않는다."""
    monkeypatch.setattr(steward, "ENABLED", True)
    src = str(uuid.uuid4())
    tk.world.user_passage_sources.append({"id": src, "user_id": OTHER, "source_name": "1학년 내신 프린트", "total_passages": 4, "deleted_at": None,
                                          "created_at": "2026-11-25T00:00:00Z"})
    tk.world.user_passages += [{**x, "id": str(uuid.uuid4()), "user_id": OTHER, "source_id": src} for x in tk.world.user_passages[:4]]
    c = tk.login(OTHER)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_sheets", timeout=20)
    picked_for(c, OTHER)
    with db.acting_as(OTHER):
        assert starter.run("test", force=True)["ran"]
        first = next(i for i in starter.serve()["items"] if i["type"] == "variant")
        assert (first["source"], first["text"]) == ("intro", "등록해 둔 '1학년 내신 프린트' 지문으로 변형문제 5문항 만들어 줘")


# ---------------------------------------------------------------- 둘러보기도 같은 줄을 쓴다(이슈 #66 의 9번)
def offered(client) -> list[str]:
    return [o["text"] for o in client.get("/api/explore/offers").json()["items"]]


def test_explore_offers_the_lines_of_the_first_screen_and_only_those_that_fit(tuesday):
    """둘러보기의 권유는 첫 화면의 기본 문구와 같은 줄, 같은 조건이다. 일정이 없는 선생님에게 일정을 보자고 하지 않는다."""
    assert offered(tuesday.client) == [SAMPLE]                                                 # 아직 한마디도 안 한 선생님: 눌러 볼 것 하나
    known_teacher()
    say(tuesday.client, "안녕하세요")
    assert offered(tuesday.client) == []                                                       # 일정도 뚝딱 연결도 없는 선생님에게는 권할 것이 없다
    event("학년 협의회", days=1)
    got = tuesday.client.get("/api/explore/offers").json()["items"]
    assert [o["text"] for o in got] == [THIS_WEEK, BRIEFING]
    assert all(o["body"] and set(o) == {"type", "text", "body", "hint"} for o in got)          # 누르면 무슨 일이 일어나는지 한 줄이 붙는다
    clock(1)                                                                                   # 하루 뒤(인사를 다시 띄울 만큼 지났다)
    assert offered(tuesday.client) == shown(tuesday.client)                                    # 첫 화면과 같은 것을 권한다
    db.q("update settings set memory_enabled=false")
    assert offered(tuesday.client) == [THIS_WEEK, BRIEFING]                                    # 기억을 꺼도 지금 상태에 맞는 줄은 그대로다


def test_explore_offers_only_read_and_leave_no_trace(tuesday):
    """둘러보기는 선생님이 찾아 들어오는 곳이다. 거기에 놓였다는 것으로 줄을 만들거나 '보였다'로 세지 않고, 뒤에서 다시 고르게 하지도 않는다."""
    known_teacher()
    say(tuesday.client, "안녕하세요")
    event("학년 협의회", days=1)
    before = (db.one("select count(*) as n from starters")["n"], db.one("select count(*) as n from starter_views")["n"], starter.run_log())
    for _ in range(3):
        assert offered(tuesday.client) == [THIS_WEEK, BRIEFING]
    assert (db.one("select count(*) as n from starters")["n"], db.one("select count(*) as n from starter_views")["n"], starter.run_log()) == before
    assert db.ukv_get("starter:said") is None


def test_explore_does_not_offer_what_the_teacher_just_tapped_or_asked_to_stop(tuesday):
    known_teacher()
    for day in (1, 4, 8):
        event("협의회", days=day)
    say(tuesday.client, "안녕하세요")
    see_and(tuesday.client, pick=THIS_WEEK)
    assert offered(tuesday.client) == [BRIEFING]                                               # 첫 화면에서 방금 누른 줄은 둘러보기에서도 쉰다
    clock(starter.PICKED_AVOID_DAYS + 0.1)
    assert offered(tuesday.client) == [THIS_WEEK, BRIEFING]
    card("schedule_conflict", "일정 겹침 봐 줘", status="stopped")                               # 일정 제안은 그만 받기로 했다
    assert offered(tuesday.client) == [BRIEFING]


def test_explore_offers_a_tukddak_teacher_the_materials_checked_behind(tk):  # noqa: F811 (tk: fixture)
    """뚝딱을 쓰는 선생님: 범위와 크레딧을 확인해 둔 자료 만들기가 둘러보기에도 놓인다. 일반 생활의 예시보다 앞에 놓을 것이 이것이다."""
    client = tk.login(TEACHER)
    first = picked_for(client, TEACHER)
    got = client.get("/api/explore/offers").json()["items"]
    assert [o["type"] for o in got][:2] == ["variant", "workbook"]
    lines_on_first_screen = {i["text"] for i in first if i["source"] == "intro"}
    assert lines_on_first_screen <= {o["text"] for o in got}                                   # 첫 화면의 세 자리에 든 줄은 둘러보기에도 있다
    assert "확인 카드" in got[0]["body"] and len(got) <= starter.EXPLORE_ROOM
