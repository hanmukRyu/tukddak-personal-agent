"""첫 화면 담당: 선생님이 채팅에 들어왔을 때 인사와 함께 실을 부탁을 선생님의 기억에서 고르고, 선생님의 반응(눌렀다, 다른 것을 써서 보냈다, 보고 떠났다)으로 배운다.

앞쪽은 반응을 세는 규칙(starter.standing)을 시간 흐름을 흉내 내어 본다. 뒤쪽은 실제 표와 API 로 고르기, 내주기, 적기를 본다.
모델은 가짜다(대본을 주거나 규칙으로 답한다). 뚝딱은 흉내 서버(evals/tukddak_stub.py)가 맡는다.
"""

import dataclasses
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, db, generation, main, memory, segments, starter, steward, vault, workflows
from evals.tukddak_stub import NEWBIE, TEACHER, VETERAN, serve
from tests.conftest import wait_for

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=db.KST)


# ---------------------------------------------------------------- 반응을 세는 규칙 (표 없이, 기록만으로)

def view(day: float, outcome: str, types: list[str], asked: str | None = None, source: str = "agent") -> dict:
    at = T0 + timedelta(days=day)
    return {"shown": [{"id": i + 1, "type": t, "source": source, "key": f"{t}:{day}"} for i, t in enumerate(types)], "outcome": outcome,
            "asked_type": asked, "picked_id": 1 if outcome == "picked" else None, "seen_at": at, "decided_at": at + timedelta(minutes=1)}


def ignored(days: list[float], kind: str = "deadline") -> list[dict]:
    """그 날들에 제안을 보고도 다른 것을 써서 보냈다."""
    return [view(d, "typed_other", [kind]) for d in days]


def at(day: float) -> datetime:
    return T0 + timedelta(days=day, hours=1)


def test_one_or_two_ignores_change_nothing():
    for days in ([0], [0, 1]):
        s = starter.standing(ignored(days), at(days[-1]))["deadline"]
        assert s["state"] == "ok" and s["weight"] == 1.0, s
    assert starter.standing([], at(0))["variant"] == {**starter.standing([], at(0))["variant"], "state": "ok", "weight": 1.0, "misses": 0.0}


def test_repeated_ignores_recommend_less_and_then_rest():
    s = starter.standing(ignored([0, 1, 2]), at(2))["deadline"]
    assert s["state"] == "less" and s["weight"] == starter.LESS_WEIGHT and 2.8 < s["misses"] < 2.9      # 사흘째: 덜 권한다
    assert starter.standing(ignored([0, 1, 2, 3]), at(3))["deadline"]["state"] == "less"
    s = starter.standing(ignored([0, 1, 2, 3, 4]), at(4))["deadline"]
    assert s["state"] == "rest" and s["weight"] == 0.0 and s["rests"] == 1                                # 닷새째: 쉰다
    assert datetime.fromisoformat(s["rest_until"]) == T0 + timedelta(days=4 + starter.REST_DAYS, minutes=1)
    assert "쉰다" in s["why"]
    # 다른 유형은 그대로다
    assert starter.standing(ignored([0, 1, 2, 3, 4]), at(4))["variant"]["state"] == "ok"


def test_time_heals():
    assert starter.standing(ignored([0, 1, 2]), at(2))["deadline"]["state"] == "less"
    assert starter.standing(ignored([0, 1, 2]), at(12))["deadline"]["state"] == "ok"          # 열흘 동안 보이지 않았다: 점수가 2점 아래로 내려온다
    rested = ignored([0, 1, 2, 3, 4])
    assert starter.standing(rested, at(17))["deadline"]["state"] == "rest"                    # 14일을 채우기 전
    back = starter.standing(rested, at(18.1))["deadline"]
    assert back["state"] == "less" and 2.9 < back["misses"] <= starter.RETURN_AT              # 돌아오면 덜 권함에서 다시 시작한다
    assert starter.standing(rested, at(28))["deadline"]["state"] == "ok"                      # 그 뒤로 무시가 없으면 제자리로


def test_rest_gets_longer_when_it_comes_back_and_is_ignored_again():
    again = ignored([0, 1, 2, 3, 4]) + ignored([19, 20])
    s = starter.standing(again, at(20))["deadline"]
    assert s["state"] == "rest" and s["rests"] == 2
    assert datetime.fromisoformat(s["rest_until"]) == T0 + timedelta(days=20 + 2 * starter.REST_DAYS, minutes=1)


def test_a_pick_restores_the_type_and_adds_a_little():
    picked = ignored([0, 1, 2]) + [view(3, "picked", ["deadline", "schedule"], asked="deadline")]
    s = starter.standing(picked, at(3))
    assert s["deadline"]["state"] == "ok" and s["deadline"]["misses"] < 1 and s["deadline"]["weight"] == 1.1 and s["deadline"]["picks"] == 1
    assert s["schedule"]["misses"] == 0                                                       # 하나를 눌렀을 때 함께 보인 유형은 안 누른 것으로 세지 않는다
    resting = ignored([0, 1, 2, 3, 4]) + [view(6, "typed_other", [], asked="deadline")]       # 쉬는 유형의 일을 선생님이 직접 부탁했다
    assert starter.standing(resting, at(6))["deadline"]["state"] != "rest"


def test_many_views_on_one_day_count_once_and_leaving_counts_half():
    same_day = [view(0 + h / 24, "typed_other", ["goal"]) for h in range(6)]
    assert starter.standing(same_day, at(0.5))["goal"]["misses"] == pytest.approx(1.0, abs=0.04)
    left = [view(d, "open", ["goal"]) for d in (0, 1)]                                        # 보기만 하고 떠났다
    assert starter.standing(left, at(1))["goal"]["misses"] == pytest.approx(0.5 * 0.5 ** (1 / 14) + 0.5, abs=0.04)
    just_now = [view(0, "open", ["goal"])]
    assert starter.standing(just_now, T0 + timedelta(minutes=5))["goal"]["misses"] == 0       # 아직 보고 있는 중일 수 있다
    left_then_typed = [view(0, "open", ["goal"]), view(0.2, "typed_other", ["goal"])]         # 같은 날이면 가장 큰 것 한 번
    assert starter.standing(left_then_typed, at(0.5))["goal"]["misses"] == pytest.approx(1.0, abs=0.04)


def test_asking_for_the_same_kind_in_own_words_is_not_an_ignore():
    own = ignored([0, 1], "variant") + [view(2, "typed_same", ["variant", "schedule"], asked="variant")]
    s = starter.standing(own, at(2))
    assert s["variant"]["misses"] < 1 and s["variant"]["likes"] > 0                           # 유형은 맞았다(글이 안 맞았을 뿐이다)
    assert s["schedule"]["misses"] == 1.0                                                     # 함께 보이고 선택받지 못한 다른 유형은 무시로 센다


def test_default_lines_are_never_counted_as_ignored():
    intro = [view(d, "typed_other", ["schedule"], source="intro") for d in range(6)]
    assert starter.standing(intro, at(6))["schedule"]["misses"] == 0


def test_kind_of_reads_the_teachers_own_words():
    assert starter.kind_of("기말 범위로 변형문제 20문제 만들어 줘") == "variant"
    assert starter.kind_of("저장해 둔 범위로 워크북 만들어 줘") == "workbook"
    assert starter.kind_of("내일 오후 3시에 치과 잡아줘") == "schedule"
    assert starter.kind_of("안녕") is None
    assert starter.kind_of("생기부 초안 어떻게 쓸지 같이 봐 줘", [{"type": "goal", "text": "생기부 초안 어떻게 쓸지 정리해 줘"}]) == "goal"


# ---------------------------------------------------------------- 고르기, 내주기, 적기 (표와 API)

@pytest.fixture(name="on")
def turn_on(monkeypatch, clean):
    """첫 화면 담당을 켠다. 뒤에서 도는 고르기는 시작만 적어 두고, 테스트가 starter.run 을 직접 부른다(가짜 모델의 대본이 섞이지 않게).
    이 파일은 고르기와 반응 세기를 본다. 그래서 인사와 제안이 늘 뜨게 해 둔다(언제 뜨는지는 test_single_chat.py 가 본다)."""
    monkeypatch.setattr(starter, "ENABLED", True)
    monkeypatch.setattr(segments, "AWAY", timedelta(0))
    started: list[str] = []
    monkeypatch.setattr(workflows, "start_starters", lambda reason, force=False: started.append(reason))
    return SimpleNamespace(fake=clean, started=started, client=TestClient(main.app))


def clock(days: float = 0) -> None:
    db.q("update settings set time_offset_minutes=:m", m=int(days * 1440))


def cand(kind: str, text: str, basis: list[str], value: float = 0.9, key: str | None = None, hint: str = "", lead: str = "") -> dict:
    return {"type": kind, "text": text, "hint": hint, "lead": lead, "basis": basis, "reason": "시험용", "value": value, "key": key or f"{kind}:{text}"}


def pick_from(fake, cands: list[dict], reason: str = "test") -> dict:
    fake.json_responses.append({"starters": cands})
    out = starter.run(reason, force=True)
    assert not fake.json_responses, "모델을 부르지 않았어요"
    return out


def todo(text: str = "생활기록부 세특 초안을 써야 한다", days: int = 3) -> str:
    due = (db.now_kst().date() + timedelta(days=days)).isoformat()
    return f"mem:{memory.remember(text, 'todo', 'user_said', None, due=due)['id']}"


def known_teacher() -> list[str]:
    """새 선생님이 아니게 기억 몇 줄을 넣는다."""
    return [f"mem:{memory.remember(t, k, 'user_said', None)['id']}" for t, k in (
        ("한빛고등학교 2학년 영어를 가르친다", "profile"), ("아침 회의를 싫어한다", "preference"), ("올해 안에 10km 마라톤 완주가 목표다", "goal"))]


def event(summary: str = "학년 협의회", minutes: int = 1) -> int:
    """캘린더에 곧 시작하는 일정 하나를 넣는다(이번 주에 남은 일정이 있는 선생님)."""
    start = db.now() + timedelta(minutes=minutes)
    return db.one("insert into fake_calendar_events (user_id, summary, start_at, end_at) values (:u,:s,:a,:b) returning id",
                  u=db.uid(), s=summary, a=start, b=start + timedelta(hours=1))["id"]


SAMPLE = starter.SAMPLE[1]      # 아직 한마디도 안 한 선생님에게만 보이는, 한 번 눌러 볼 부탁
WEEK = ("이번 주 일정 좀 봐 줘", "다음 주 일정 좀 봐 줘")      # 일요일 자정 가까이에 돌리면 다음 주가 된다
BRIEFING = "매일 아침 8시에 그날 일정 브리핑 해 줘"


def items(client: TestClient) -> list[dict]:
    """맞춤 제안만. 빈자리에는 조건에 맞는 기본 문구(source='intro')가 놓이는데 그것은 따로 본다(tests/test_starter_state.py)."""
    return [i for i in client.get("/api/starters").json()["items"] if i["source"] != "intro"]


def say(client: TestClient, text: str, **first_screen) -> None:
    r = client.post("/api/chat", json={"text": text, "first_screen": first_screen})
    assert r.status_code == 200, r.text
    workflows.wait_for_extractions()      # 대화 뒤의 기억 정리가 끝난 다음에 대본을 넣는다


def see(client: TestClient) -> tuple[list[dict], int]:
    shown = items(client)
    return shown, client.post("/api/starters/seen", json={"ids": [i["id"] for i in shown]}).json()["view"]


def test_picks_from_memory_and_the_first_screen_only_reads(on):
    known_teacher()
    t = todo()
    out = pick_from(on.fake, [cand("deadline", "세특 초안 금요일까지 어떻게 나눠 쓸지 정리해 줘", [t], hint="3일 뒤 마감")])
    assert out["ran"] and out["kept"] == 1
    sent = json.loads(on.fake.seen_json_inputs[-1])
    assert any(e["id"] == t and "마감" in e["text"] and "3일 뒤" in e["text"] for e in sent["evidence"])      # 근거에 번호와 마감이 실려 간다
    assert "deadline" in sent["allowed_types"] and set(sent["resting_types"]) == {"variant", "workbook"}     # 뚝딱에 이어져 있지 않으면 자료 만들기는 싣지 않는다
    calls = len(on.fake.seen_json_inputs)
    got = on.client.get("/api/starters").json()
    assert [(i["type"], i["text"], i["hint"], i["source"]) for i in got["items"]] == [
        ("deadline", "세특 초안 금요일까지 어떻게 나눠 쓸지 정리해 줘", "3일 뒤 마감", "agent"),
        ("lookup", SAMPLE, "", "intro")]      # 빈자리에는 이 선생님이 지금 눌러도 되는 기본 문구만 놓는다(일정이 없어 일정 버튼은 없다)
    assert got["mode"] == "mixed" and len(on.fake.seen_json_inputs) == calls                              # 화면이 읽을 때는 모델을 부르지 않는다


def test_fewer_than_three_when_little_is_worth_it_and_never_more_than_three(on):
    refs = known_teacher()
    t = todo()
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t], value=0.9), cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]], value=0.4)])
    assert [i["type"] for i in items(on.client)] == ["deadline"]                              # 약한 제안으로 자리를 채우지 않는다
    event()
    pick_from(on.fake, [])
    got = on.client.get("/api/starters").json()                                               # 맞춤 제안이 없으면 조건에 맞는 기본 문구가 자리를 채운다
    assert got["mode"] == "intro" and not got["pending"] and [i["source"] for i in got["items"]] == ["intro"] * 3
    assert got["items"][0]["text"] in WEEK and [i["text"] for i in got["items"][1:]] == [BRIEFING, SAMPLE]
    many = [cand(k, f"{k} 관련해서 정리해 줘", [t], value=0.9 - i / 100) for i, k in enumerate(("deadline", "goal", "schedule", "prepare", "lookup"))]
    many.append(cand("deadline", "세특 말고 다른 마감도 정리해 줘", [t], value=0.95))
    pick_from(on.fake, many)
    assert [i["type"] for i in items(on.client)] == ["deadline", "goal", "schedule"]          # 유형마다 하나, 많아야 세 개
    dropped = {c["text"]: c["why"] for c in starter.why()["last_run"]["candidates"] if c["verdict"] == "dropped"}
    assert dropped["deadline 관련해서 정리해 줘"] == "같은 유형에서 점수가 더 높은 것이 있다" and "3개를 넘는다" in dropped["prepare 관련해서 정리해 줘"]


def test_candidates_without_grounds_or_beyond_what_the_assistant_can_do_are_dropped(on):
    known_teacher()
    t = todo()
    done = memory.remember("학부모 상담 일정표를 만들어야 한다", "todo", "user_said", None, due=(db.now_kst().date() + timedelta(days=2)).isoformat())
    memory.complete(done["id"])
    late = memory.remember("교과협의록을 내야 한다", "todo", "user_said", None, due=(db.now_kst().date() - timedelta(days=1)).isoformat())
    pick_from(on.fake, [
        cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [], key="a"),
        cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", ["mem:99999"], key="b"),
        cand("goal", "교과협의록 지금이라도 내는 법 알려 줘", [f"mem:{late['id']}"], key="c"),
        cand("schedule", "학부모 상담 일정표 만들어 줘", [f"mem:{done['id']}"], key="d"),
        cand("lookup", "세특 마감 연장되는지 교무실에 전화해 줘", [t], key="e"),
        cand("prepare", "세특 초안 쓰는 순서를 정리해 드릴까요?", [t], key="f"),
        cand("goal", "세특 초안 40명분 나눠 쓸 계획 세워 줘", [t], key="g"),
        cand("variant", "기말 범위로 변형문제 만들어 줘", [t], key="h"),
        cand("deadline", "세특 " + "초안 " * 30 + "정리해 줘", [t], key="i"),
        cand("deadline", "세특 초안 나눠 쓸 순서 잡아 줘", [t], key="j", hint="47일 뒤 마감"),
    ])
    by = {c["key"]: c for c in starter.run_log()["candidates"]}
    assert all("근거를 대지 못했다" in by[k]["why"] for k in "abcd")                          # 끝낸 일과 지난 마감은 근거에 들어가지 않는다
    assert "못 하는 일" in by["e"]["why"] and "비서의 말투" in by["f"]["why"] and "근거에 없는 숫자" in by["g"]["why"]
    assert "뚝딱에 이어져 있지 않다" in by["h"]["why"] and "길이" in by["i"]["why"]
    assert by["j"]["verdict"] == "kept" and by["j"]["hint"] == ""                             # 꼬리표의 숫자가 근거에 없으면 꼬리표만 뗀다
    assert [i["text"] for i in items(on.client)] == ["세특 초안 나눠 쓸 순서 잡아 줘"]


def test_served_but_never_seen_is_not_counted(on):
    known_teacher()
    t = todo(days=20)
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])
    for day in range(6):                                                                      # 엿새 동안 내려보내기만 했다(화면에 2초 넘게 뜬 적이 없다)
        clock(day)
        assert len(items(on.client)) == 1
        say(on.client, "안녕")                                                                 # 보였다는 기록 없이 다른 말을 보냈다
    assert db.q("select 1 as x from starter_views") == []
    assert starter.why()["standing"]["deadline"]["misses"] == 0
    assert db.one("select status from starters where source='agent'")["status"] == "ready"   # 여러 날이 지나도 내려가지 않는다


def test_ignoring_a_type_day_after_day_puts_it_to_rest_and_time_brings_it_back(on):
    refs = known_teacher()
    t = todo(days=40)
    for day in range(5):
        clock(day)
        pick_from(on.fake, [cand("deadline", f"세특 초안 {'월화수목금'[day]}요일 분량 정리해 줘", [t], key=f"deadline:{day}")])
        shown, v = see(on.client)
        assert [i["type"] for i in shown] == ["deadline"], day                                # 덜 권하는 동안에도 가치가 높으면 실린다(0.9 × 0.8)
        say(on.client, "오늘 급식 뭐야", view=v)                                               # 보고도 다른 것을 써서 보냈다
        assert db.one("select outcome from starter_views order by id desc limit 1")["outcome"] == "typed_other"
    st = starter.why()["standing"]["deadline"]
    assert st["state"] == "rest" and st["passes"] == 5
    out = pick_from(on.fake, [cand("deadline", "세특 초안 마감 전에 정리해 줘", [t], key="deadline:again"), cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]])])
    sent = json.loads(on.fake.seen_json_inputs[-1])
    assert "deadline" not in sent["allowed_types"] and "deadline" in sent["resting_types"]    # 쉬는 유형은 모델에게 쓰지 말라고 한다
    log = starter.run_log()
    assert "쉰다" in log["standing"]["_blocked"]["deadline"]                                  # 왜 빠졌는지 기록에 남는다
    assert "쉰다" in next(c["why"] for c in log["candidates"] if c["key"] == "deadline:again")
    assert out["kept"] == 1 and [i["type"] for i in items(on.client)] == ["goal"]

    clock(4 + starter.REST_DAYS + 0.1)                                                        # 쉬는 기간이 지났다
    assert starter.why()["standing"]["deadline"]["state"] == "less"
    pick_from(on.fake, [cand("deadline", "세특 초안 남은 분량 정리해 줘", [t], value=0.8, key="deadline:back")])
    assert items(on.client) == [] and "점수가 낮다" in starter.run_log()["candidates"][0]["why"]     # 돌아온 직후에는 웬만한 가치로는 실리지 않는다(0.8 × 0.8)
    pick_from(on.fake, [cand("deadline", "세특 초안 남은 분량 정리해 줘", [t], value=0.9, key="deadline:back")])
    shown, v = see(on.client)
    assert [i["type"] for i in shown] == ["deadline"]
    say(on.client, shown[0]["text"], view=v, picked=shown[0]["id"])                           # 이번에는 눌렀다
    st = starter.why()["standing"]["deadline"]
    assert st["state"] == "ok" and st["picks"] == 1 and st["weight"] > 1


def test_a_pick_is_recorded_and_the_same_thing_is_not_offered_again(on):
    refs = known_teacher()
    t = todo()
    c = cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])
    pick_from(on.fake, [c, cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]], value=0.8)])
    shown = items(on.client)
    say(on.client, shown[0]["text"], view=None, picked=shown[0]["id"])                        # 2초가 되기 전에 눌렀다
    v = db.one("select * from starter_views")
    assert v["outcome"] == "picked" and v["asked_type"] == "deadline" and [s["id"] for s in v["shown"]] == [shown[0]["id"]]
    assert db.one("select status from starters where id=:i", i=shown[0]["id"])["status"] == "picked"
    assert on.started[-1] == "picked"                                                         # 누르면 다음 것을 뒤에서 다시 고른다
    assert [i["type"] for i in items(on.client)] == ["goal"]                                  # 누른 것은 곧바로 첫 화면에서 빠진다
    assert starter.why()["standing"]["goal"]["misses"] == 0                                   # 함께 있던 것은 안 누른 것으로 세지 않는다
    pick_from(on.fake, [c])
    assert items(on.client) == [] and "이미 한 제안" in starter.run_log()["candidates"][0]["why"]


def test_typing_the_same_kind_of_request_blames_the_wording_not_the_type(on):
    refs = known_teacher()
    t = todo()
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t]), cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]], value=0.8)])
    shown, v = see(on.client)
    say(on.client, "이번 주 마감인 것만 뽑아서 알려 줘", view=v)                               # 버튼은 안 눌렀지만 같은 종류의 일을 직접 부탁했다
    row = db.one("select * from starter_views")
    assert row["outcome"] == "typed_same" and row["asked_type"] == "deadline"
    assert {r["type"]: r["status"] for r in db.q("select type, status from starters where source='agent'")} == {"deadline": "missed", "goal": "ready"}
    st = starter.why()["standing"]
    assert st["deadline"]["misses"] == 0 and st["deadline"]["likes"] == 0.5 and st["goal"]["misses"] == 1.0
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])        # 안 맞았던 글은 다시 싣지 않는다
    assert items(on.client) == []
    pick_from(on.fake, [cand("deadline", "이번 주 마감인 일만 뽑아 줘", [t], key="deadline:week")])
    assert [i["text"] for i in items(on.client)] == ["이번 주 마감인 일만 뽑아 줘"]             # 유형은 그대로 살아 있다


def test_the_same_suggestion_does_not_linger_for_days(on, monkeypatch):
    # 같은 날 재노출이라는 조건을 실제 실행 시각(자정 직전 등)과 분리한다.
    monkeypatch.setattr(db, "now", lambda: T0 + timedelta(minutes=db.time_offset_minutes()))
    known_teacher()
    t = todo(days=20)
    c = cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t], key="deadline:setuk")
    pick_from(on.fake, [c])
    see(on.client)
    clock(0.01)
    see(on.client)                                                                            # 같은 날 두 번 본 것은 하루다
    assert db.one("select status from starters where key='deadline:setuk'")["status"] == "ready"
    clock(1)
    pick_from(on.fake, [c])
    assert db.one("select score from starters where status='ready' and source='agent'")["score"] == pytest.approx(0.9 * starter.REPEAT_WEIGHT)     # 어제 보고 안 눌렀으면 조금 낮춘다
    see(on.client)                                                                            # 다른 날 또 보였다
    assert items(on.client)                                                                 # 두 번째 노출의 반응을 기다린다
    clock(1 + 11 / 1440)
    assert items(on.client) == [] and "worn" in on.started
    assert {r["status"] for r in db.q("select status from starters where key='deadline:setuk'")} == {"replaced", "worn"}
    pick_from(on.fake, [c, cand("deadline", "세특 초안을 어떻게 나눠 쓸지 정리해 줘", [t], key="deadline:other")])      # 같은 것도, 말만 바꾼 것도 싣지 않는다
    assert items(on.client) == [] and all("누르지 않았거나" in x["why"] for x in starter.run_log()["candidates"])


def test_a_starter_goes_away_when_its_grounds_do(on):
    known_teacher()
    t = todo(days=2)
    gym = memory.remember("금요일 체육대회 준비위원이다", "fact", "user_said", None)
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t]), cand("prepare", "체육대회 준비물 목록 정리해 줘", [f"mem:{gym['id']}"], value=0.8)])
    assert db.one("select expires_on from starters where type='deadline'")["expires_on"] == db.now_kst().date() + timedelta(days=2)
    assert len(items(on.client)) == 2
    on.client.delete(f"/api/memories/{gym['id']}")                                            # 그 기억을 지웠다
    assert items(on.client) == []                                                          # 공통 모델 입력을 사용한 개인화 결과는 다시 고른다
    assert db.q("select 1 as x from starters where type='prepare'") == []                     # 지운 기억에서 나온 글은 기록에도 남기지 않는다
    assert starter.run_log() is None and db.q("select 1 from starter_runs") == []
    assert "memory" in on.started
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])
    memory.complete(int(t[4:]))                                                               # 그 일을 끝냈다
    assert items(on.client) == []
    assert db.one("select status from starters where type='deadline' order by id desc limit 1")["status"] == "closed"
    late = todo("학부모 상담 일정표를 만들어야 한다", days=1)
    pick_from(on.fake, [cand("deadline", "학부모 상담 일정표 틀 잡아 줘", [late])])
    assert len(items(on.client)) == 1
    clock(2)                                                                                  # 마감이 지났다
    assert items(on.client) == []


def test_memory_off_shows_only_default_lines_and_records_nothing(on):
    known_teacher()
    event()
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [todo()])])
    db.q("update settings set memory_enabled=false")
    calls = len(on.fake.seen_json_inputs)
    got = on.client.get("/api/starters").json()
    assert got["mode"] == "intro" and not got["pending"] and all(i["id"] is None for i in got["items"])
    assert got["items"][0]["text"] in WEEK and [i["text"] for i in got["items"][1:]] == [BRIEFING, SAMPLE]      # 기억을 꺼도 기본 문구는 상태에 맞는 것만
    assert on.client.post("/api/starters/seen", json={"ids": [1]}).json() == {"view": None}
    say(on.client, "이번 주 일정 좀 봐 줘", view=None, picked=None)
    assert starter.run("tick")["why"] == "off" and not starter.stale()
    assert db.q("select 1 as x from starter_views") == [] and len(on.fake.seen_json_inputs) == calls
    assert starter.why()["status"] == "off"


def test_a_new_teacher_gets_default_lines_until_there_is_something_to_go_on(on):
    got = on.client.get("/api/starters").json()                                               # 기억도 일정도 없다
    assert got["mode"] == "intro" and got["pending"] and on.started == ["open"]
    assert [(i["type"], i["text"]) for i in got["items"]] == [("lookup", SAMPLE)] and all(i["id"] for i in got["items"])
    shown = got["items"]
    v = on.client.post("/api/starters/seen", json={"ids": [i["id"] for i in shown]}).json()["view"]
    say(on.client, "안녕하세요", view=v)                                                       # 기본 문구는 안 눌러도 유형의 무시 점수로 세지 않는다
    assert all(s["misses"] == 0 for s in starter.why()["standing"].values())
    assert on.client.get("/api/starters").json()["items"] == []                               # 한마디라도 한 선생님에게는 '한 번 눌러 볼 것'을 다시 보이지 않는다
    t = todo()
    event()
    pick_from(on.fake, [cand("deadline", "세특 쓸 시간 이번 주 일정에서 찾아 줘", [t])])
    got = on.client.get("/api/starters").json()
    assert got["mode"] == "mixed" and [(i["type"], i["source"]) for i in got["items"]] == [("deadline", "agent"), ("schedule", "intro"), ("routine", "intro")]
    known_teacher()                                                                           # 기억이 쌓여도 빈자리에는 조건에 맞는 기본 문구가 놓인다
    assert [i["source"] for i in on.client.get("/api/starters").json()["items"]] == ["agent", "intro", "intro"]


def test_two_teachers_get_different_starters_and_never_see_each_others(on):
    for who, what, kind, extra in (("teacher-a", "생활기록부 세특 초안을 써야 한다", "todo", {"due": (db.now_kst().date() + timedelta(days=3)).isoformat()}),
                                   ("teacher-b", "교내 영어 말하기 대회 심사를 맡았다", "episode", {"event_on": (db.now_kst().date() + timedelta(days=5)).isoformat()})):
        db.ensure_user(who)
        with db.acting_as(who):
            memory.remember(what, kind, "user_said", None, **extra)
            assert starter.run("login")["ran"]                                                # 대본 없이, 가짜 모델의 규칙이 근거에서 고른다
    with db.acting_as("teacher-a"):
        a = starter.serve()["items"]
    with db.acting_as("teacher-b"):
        b = starter.serve()["items"]
        assert starter.seen([a[0]["id"]]) is None                                             # 남의 제안은 보였다고 적을 수도 없다
        assert starter.first_message(a[0]["text"], None, a[0]["id"]) != "picked"                  # 남의 제안을 눌렀다고 해도 누른 것으로 적히지 않는다
    assert a[0]["type"] == "deadline" and "세특" in a[0]["text"] and a[0]["hint"].endswith("마감")
    assert b[0]["type"] == "prepare" and "말하기 대회" in b[0]["text"]
    assert {r["user_id"] for r in db.q("select user_id from starters where source='agent'")} == {"teacher-a", "teacher-b"}
    assert db.one("select status from starters where id=:i", i=a[0]["id"])["status"] == "ready"
    assert db.q("select 1 as x from starter_views where user_id='teacher-a'") == []


def card(category: str, prompt: str, status: str = "new", key: str = "k1", score: float = 0.8) -> int:
    return db.one("""insert into proactive_cards (user_id, category, title, body, suggested_prompt, score, status, dedupe_key, created_at, starter_revision)
                     values ('demo',:c,'제안이에요','근거예요',:p,:s,:st,:k,:n,:r) returning id""",
                  c=category, p=prompt, s=score, st=status, k=key, n=db.now(), r=starter.privacy_state()["starter_revision"])["id"]


def test_shares_one_suggestion_with_the_proactive_cards_instead_of_making_its_own(on):
    known_teacher()
    t = todo()
    cid = card("goal", "10km 완주 계획 다시 짜 줘")
    pick_from(on.fake, [cand("goal", "10km 완주 계획을 다시 짜 줘", [t], value=0.95), cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])
    assert "10km 완주 계획 다시 짜 줘" in json.loads(on.fake.seen_json_inputs[-1])["already"]
    got = items(on.client)
    assert [(i["type"], i["source"]) for i in got] == [("deadline", "agent"), ("goal", "card")]      # 같은 일은 카드의 것 하나만 싣는다(유형마다 하나)
    goal = next(i for i in got if i["source"] == "card")
    say(on.client, goal["text"], view=None, picked=goal["id"])
    assert db.one("select status from proactive_cards where id=:i", i=cid)["status"] == "accepted"    # 누르면 둘러보기의 그 카드도 닫힌다

    cid2 = card("preparation", "체육대회 준비물 목록 정리해 줘", key="k2")
    pick_from(on.fake, [])
    assert [i["text"] for i in items(on.client)] == ["체육대회 준비물 목록 정리해 줘"]
    assert on.client.post(f"/api/cards/{cid2}/dismiss").status_code == 200                    # 둘러보기에서 '괜찮아요'
    assert on.started[-1] == "card" and items(on.client) == []
    pick_from(on.fake, [cand("prepare", "체육대회 준비물 목록을 정리해 줘", [t])])              # 넘긴 제안과 같은 일을 다시 싣지 않는다
    assert items(on.client) == []


def test_a_category_the_teacher_stopped_is_not_offered_on_the_first_screen_either(on):
    refs = known_teacher()
    t = todo()
    cid = card("deadline", "세특 마감 챙겨 줘")
    assert on.client.post(f"/api/cards/{cid}/stop").status_code == 200                        # '이런 제안은 그만 받을게요'
    assert on.started[-1] == "card"
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t]), cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]], value=0.7)])
    assert "deadline" not in json.loads(on.fake.seen_json_inputs[-1])["allowed_types"]
    assert [i["type"] for i in items(on.client)] == ["goal"]
    assert "그만 받겠다고" in starter.run_log()["standing"]["_blocked"]["deadline"]


def test_does_not_call_the_model_again_when_nothing_changed(on):
    known_teacher()
    t = todo()
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])
    calls = len(on.fake.seen_json_inputs)
    assert starter.run("tick") == {"ran": False, "why": "same", "batch": starter.run_log()["batch"], "again": False}
    assert len(on.fake.seen_json_inputs) == calls and len(items(on.client)) == 1
    assert not starter.stale(by_age=False)
    starter.request("memory")
    assert starter.stale(by_age=False) and on.started[-1] == "memory"                         # 고를 일이 생겼다는 표시는 고를 때까지 남는다
    memory.remember("다음 주 수요일 공개 수업을 한다", "fact", "user_said", None)
    on.fake.json_responses.append({"starters": []})
    assert starter.run("memory")["ran"] and len(on.fake.seen_json_inputs) == calls + 1        # 기억이 달라졌으면 다시 고른다
    clock(1)
    assert starter.stale(by_age=False)                                                        # 날짜가 바뀌면 다시 고를 때다


def test_the_first_screen_does_not_wait_and_the_picking_runs_behind(monkeypatch, clean):
    monkeypatch.setattr(starter, "ENABLED", True)
    known_teacher()
    todo()
    client = TestClient(main.app)
    calls = len(clean.seen_json_inputs)
    got = client.get("/api/starters").json()
    assert got["mode"] == "intro" and got["pending"] and [i["text"] for i in got["items"]] == [SAMPLE]   # 아직 고른 것이 없어도 기다리지 않고 바로 답한다
    assert len(clean.seen_json_inputs) == calls or starter.run_log()                          # 답하는 길에서는 모델을 부르지 않는다(뒤에서 이미 돌기 시작했을 수는 있다)
    wait_for(lambda: starter.run_log())
    got = wait_for(lambda: (g := client.get("/api/starters").json())["items"][0]["source"] == "agent" and g)
    assert [i["type"] for i in got["items"]] == ["deadline", "lookup"] and not got["pending"]


# ---------------------------------------------------------------- 뚝딱에 이어진 선생님 (흉내 서버)

@pytest.fixture
def tk(monkeypatch, clean):
    server, world = serve(0)
    monkeypatch.setattr(starter, "ENABLED", True)
    monkeypatch.setattr(auth.cfg, "required", True)
    monkeypatch.setattr(auth.cfg, "supabase_url", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(auth.cfg, "supabase_key", "stub-key")
    monkeypatch.setattr(auth.cfg, "allowed_emails", ())
    monkeypatch.setattr(vault, "settings", dataclasses.replace(vault.settings, token_key=Fernet.generate_key().decode(), tukddak_dev_token=None))
    monkeypatch.setattr(generation, "POLL_SEC", 0.1)

    def login(user: str) -> TestClient:
        c, s = TestClient(main.app), world.issue(user)
        assert c.post("/api/auth/session", json={"access_token": s["access_token"], "refresh_token": s["refresh_token"]}).status_code == 200
        return c

    yield SimpleNamespace(world=world, fake=clean, login=login)
    server.shutdown()


def picked_for(c: TestClient, user: str) -> list[dict]:
    """실행 중 작업을 기다린 뒤 조회하여 마지막 작업 직후 온 dirty도 재개한다."""
    def finished():
        with db.acting_as(user):
            if starter.running():
                return False
        response = c.get("/api/starters")
        assert response.status_code == 200
        with db.acting_as(user):
            return not response.json()["pending"] and starter.run_log() and not starter.stale()

    wait_for(finished, timeout=20)
    return c.get("/api/starters").json()["items"]


def test_a_teacher_with_an_exam_coming_is_offered_the_material_and_a_tap_starts_it(tk):
    c = tk.login(TEACHER)                                                                     # 시험이 8일 남았고 저장해 둔 범위가 있다
    got = picked_for(c, TEACHER)
    assert (got[0]["type"], got[0]["text"], got[0]["hint"], got[0]["source"]) == ("variant", "뚝딱고등학교 2학년 시험 범위로 변형문제 만들어 줘", "시험 8일 전", "agent")
    # 빈자리: 범위와 크레딧을 확인한 워크북, 그리고 아직 한마디도 안 한 선생님이 눌러 볼 것 하나. 일정이 없어 일정 버튼은 없다
    assert [(i["type"], i["text"], i["source"]) for i in got[1:]] == [("workbook", "저장해 둔 범위로 워크북 만들어 줘", "intro"), ("lookup", SAMPLE, "intro")]
    with db.acting_as(TEACHER):
        sent = json.loads(next(x for x in tk.fake.seen_json_inputs if '"allowed_types"' in x))
        assert {"exam:뚝딱고등학교_2|2026-s2final", "range:뚝딱고등학교_2|2026-s2final", "credit"} <= {e["id"] for e in sent["evidence"]}
        assert db.one("select expires_on from starters where type='variant'")["expires_on"] == db.now_kst().date() + timedelta(days=8)
    r = c.post("/api/chat", json={"text": got[0]["text"], "first_screen": {"view": None, "picked": got[0]["id"]}})
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert any(e["type"] == "approval" and e["name"] == "tukddak_generate" for e in events)   # 누르면 비서가 그 범위로 확인 카드까지 띄운다
    assert tk.world.starts() == []                                                            # 확인 카드를 띄웠을 뿐 만들지는 않았다
    writes = [(m, p) for m, p, _ in tk.world.requests if m != "GET" and not p.endswith(("/credit-balance", "/data-query", "/auth/v1/token", "/auth/v1/user"))]
    assert writes == []                                                                       # 고르는 동안 뚝딱에는 읽기만 했다


def test_a_teacher_new_to_tukddak_gets_the_first_material_line(tk, monkeypatch):
    monkeypatch.setattr(steward, "ENABLED", True)
    c = tk.login(NEWBIE)                                                                      # 학교도, 만든 자료도 없다
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_folder", timeout=20)
    got = picked_for(c, NEWBIE)
    # 처음 온 선생님의 첫 화면은 자료 만들기가 맨 앞이다. 무엇으로 만들지 모르는 "모의고사 변형문제 5문항 만들어 줘"는 비서가 되물을 수밖에 없어 싣지 않고,
    # 재료를 분명히 가리키는 글로 놓는다(학년을 모르니 고2 의 가장 최근 모의고사). 그 옆이 학교 기출 한 부로 하는 학교 세팅이다. 뚝딱의 한마디는 붙지 않는다(소개하는 말이 먼저다)
    assert [(i["type"], i["text"], i["source"], i["lead"]) for i in got] == [
        ("variant", "2026년 9월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘", "intro", ""),
        ("workbook", "2026년 9월 고2 모의고사 20번으로 워크북 만들어 줘", "intro", ""),
        ("setup", "학교 기출 한 부로 우리 학교 세팅해 줘", "intro", "")]
    assert SAMPLE not in [i["text"] for i in got]                                             # 눌러 볼 것(찾아보기)은 자료를 만들 수 없을 때만 그 자리를 채운다


def test_a_new_teacher_without_credits_still_has_something_to_try(tk, monkeypatch):
    monkeypatch.setattr(steward, "ENABLED", True)
    tk.world.ledger.append({"id": "spent", "user_id": NEWBIE, "amount": -500, "type": "use", "reference_id": None, "description": "다 씀"})
    c = tk.login(NEWBIE)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "no_folder", timeout=20)
    got = picked_for(c, NEWBIE)                                                               # 크레딧이 없어 만들 수 없다. 눌러도 안 되는 자료 버튼은 놓지 않는다
    assert [(i["type"], i["text"]) for i in got] == [("setup", "학교 기출 한 부로 우리 학교 세팅해 줘"), ("lookup", SAMPLE)]


def test_no_material_starters_when_there_are_no_credits_to_make_them(tk):
    tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": -1240, "type": "use", "reference_id": None, "description": "다 씀"})
    c = tk.login(TEACHER)
    got = picked_for(c, TEACHER)
    assert all(i["type"] not in ("variant", "workbook") for i in got)
    with db.acting_as(TEACHER):
        assert "크레딧이 모자라" in starter.run_log()["standing"]["_blocked"]["workbook"]
        assert db.q("select 1 as x from starters where type in ('variant','workbook') and source='agent'") == []


def test_usage_habits_reach_the_agent_after_the_steward_has_analyzed(tk, monkeypatch):
    monkeypatch.setattr(steward, "ENABLED", True)
    c = tk.login(VETERAN)
    wait_for(lambda: c.get("/api/usage").json()["state"] == "history", timeout=20)
    with db.acting_as(VETERAN):
        wait_for(lambda: any("뚝딱 사용 습관" in x and '"allowed_types"' in x for x in tk.fake.seen_json_inputs), timeout=20)      # 정리가 끝나면 다시 고른다
        sent = json.loads([x for x in tk.fake.seen_json_inputs if '"allowed_types"' in x][-1])
    habits = [e["text"] for e in sent["evidence"] if e["about"].startswith("뚝딱 사용 습관")]
    assert any("한 번에 보통 20문항" in h for h in habits) and any("일요일 저녁" in h for h in habits)      # 평소 문항 수와 만드는 요일이 근거로 간다


def test_saved_external_range_checks_per_unit_cost_and_current_exemption(tk, monkeypatch):
    from app import tukddak

    # Two questions from this external-only range require 30 credits, not 10 (mock pricing).
    rng = next(r for r in tk.world.user_preferences if r["user_id"] == TEACHER and r["key"].startswith("home_seasons:ranges:"))
    rng["value"]["refs"] = [r for r in rng["value"]["refs"] if r.startswith("ext:")]
    tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": 25 - tk.world.balance(TEACHER),
                            "type": "use", "reference_id": None, "description": "시험용 소진"})
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        scope = "range:" + rng["key"].split("home_seasons:ranges:", 1)[1]
        ref = todo("변형문제 2문항을 만들기로 했다")
        c = cand("variant", "이번 시험 범위로 변형문제 2문항 만들어 줘", [scope, ref])
        assert pick_from(tk.fake, [c])["kept"] == 0
        assert "크레딧을 확인하지 못했다" in starter.run_log()["candidates"][0]["why"]
        assert all(i["type"] not in ("variant", "workbook") for i in items(client))
        balance = tukddak.balance
        monkeypatch.setattr(tukddak, "balance", lambda: {**balance(), "exempt": True})
        assert pick_from(tk.fake, [c])["kept"] == 1
        assert items(client)[0]["text"] == c["text"]
    assert tk.world.starts() == []


@pytest.mark.parametrize("balance,kind,text,wanted", [
    (10, "workbook", "이번 시험 범위로 단어장과 빈칸 채우기 워크북 만들어 줘", False),
    (20, "workbook", "이번 시험 범위로 단어장과 빈칸 채우기 워크북 만들어 줘", True),
    (10, "workbook", "이번 시험 범위로 단어장 워크북 만들어 줘", True),
    (10, "workbook", "이번 시험 범위로 이미지 주석 워크북 만들어 줘", False),
    (0, "variant", "이번 시험 범위로 변형문제 만들어 줘", True),
])
def test_saved_mock_range_prices_actual_workbook_sections_and_owned_originals(tk, monkeypatch, balance, kind, text, wanted):
    rng = next(r for r in tk.world.user_preferences if r["user_id"] == TEACHER and r["key"].startswith("home_seasons:ranges:"))
    rng["value"]["refs"] = ["q:2-2026-9-18"]
    monkeypatch.setattr(generation, "last_types", lambda: {"workbook_sections": ["vocab_test"]})
    tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": balance - tk.world.balance(TEACHER),
                            "type": "use", "reference_id": None, "description": "시험용 소진"})
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        scope = "range:" + rng["key"].split("home_seasons:ranges:", 1)[1]
        assert bool(pick_from(tk.fake, [cand(kind, text, [scope])])["kept"]) is wanted
    assert tk.world.starts() == []


@pytest.mark.parametrize("count,wanted", [(1, True), (20, False)])
def test_material_card_text_must_match_its_quoted_plan(tk, count, wanted):
    rng = next(r for r in tk.world.user_preferences if r["user_id"] == TEACHER and r["key"].startswith("home_seasons:ranges:"))
    rng["value"]["refs"] = [r for r in rng["value"]["refs"] if r.startswith("ext:")][:1]
    tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": 15 - tk.world.balance(TEACHER),
                            "type": "use", "reference_id": None, "description": "시험용 소진"})
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        selected, = generation.saved_ranges()
        plan = generation.plan({"kind": "variant", "refs": selected["refs"], "folder": selected["folder_key"], "count": 1})
        text = f"이번 시험 범위로 변형문제 {count}문항 만들어 줘"
        db.q("""insert into proactive_cards (user_id, category, title, body, suggested_prompt, score, dedupe_key, action, starter_revision)
                 values (:u, 'material', '제안이에요', '근거예요', :s, 0.8, 'plan', cast(:a as jsonb), :r)""",
             u=db.uid(), s=text, a=db.jsonb({"args": plan}), r=starter.privacy_state()["starter_revision"])
        assert bool(pick_from(tk.fake, [])["kept"]) is wanted
    assert tk.world.starts() == []


@pytest.mark.parametrize("count,balance,wanted", [(1, 5, False), (2, 20, True)])
def test_mixed_range_variant_suggestion_does_not_depend_on_lucky_sampling(tk, monkeypatch, count, balance, wanted):
    rng = next(r for r in tk.world.user_preferences if r["user_id"] == TEACHER and r["key"].startswith("home_seasons:ranges:"))
    rng["value"]["refs"] = ["q:2-2026-9-20", next(r for r in rng["value"]["refs"] if r.startswith("ext:"))]
    tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": balance - tk.world.balance(TEACHER),
                            "type": "use", "reference_id": None, "description": "시험용 소진"})
    actual_plan = generation.plan
    monkeypatch.setattr(generation, "plan", lambda args: actual_plan({**args, "_seed": 1}))
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        selected, = generation.saved_ranges()
        args = {"kind": "variant", "refs": selected["refs"], "folder": selected["folder_key"], "count": count}
        assert actual_plan({**args, "_seed": 1})["credits"] == balance
        if count == 1:
            with pytest.raises(generation.Refused) as error:
                actual_plan({**args, "_seed": 5})
            assert error.value.extra["needed"] == 15
        scope = f"range:{selected['key']}"
        c = cand("variant", f"이번 시험 범위로 변형문제 {count}문항 만들어 줘", [scope, todo(f"변형문제 {count}문항 만들기")])
        assert bool(pick_from(tk.fake, [c])["kept"]) is wanted
    assert tk.world.starts() == []


@pytest.mark.parametrize("kind,request_text,quote,balance", [
    ("variant", "변형문제", {"count": 2}, 15),
    ("workbook", "워크북", {"types": ["vocab_test", "fill_blank"]}, 10),
])
def test_copied_material_card_must_spell_out_linked_quantity_or_sections(tk, monkeypatch, kind, request_text, quote, balance):
    rng = next(r for r in tk.world.user_preferences if r["user_id"] == TEACHER and r["key"].startswith("home_seasons:ranges:"))
    rng["value"]["refs"] = [next(r for r in rng["value"]["refs"] if r.startswith("ext:"))]
    monkeypatch.setattr(generation, "last_types", lambda: {"variant_type_ids": [12], "workbook_sections": ["vocab_test"]})
    client = tk.login(TEACHER)
    picked_for(client, TEACHER)
    with db.acting_as(TEACHER):
        selected, = generation.saved_ranges()
        args = {"kind": kind, "refs": selected["refs"], "folder": selected["folder_key"]}
        linked = generation.plan({**args, **quote})
        tk.world.ledger.append({"id": "spent", "user_id": TEACHER, "amount": balance - tk.world.balance(TEACHER),
                                "type": "use", "reference_id": None, "description": "시험용 소진"})
        assert generation.plan(args)["credits"] == balance < linked["credits"]
        text = f"이번 시험 범위로 {request_text} 만들어 줘"
        db.q("""insert into proactive_cards (user_id, category, title, body, suggested_prompt, score, dedupe_key, action, starter_revision)
                 values (:u, 'material', '제안이에요', '근거예요', :s, 0.8, 'plan', cast(:a as jsonb), :r)""",
             u=db.uid(), s=text, a=db.jsonb({"args": linked}), r=starter.privacy_state()["starter_revision"])
        assert pick_from(tk.fake, [])["kept"] == 0
        scope = f"range:{selected['key']}"
        assert pick_from(tk.fake, [cand(kind, text, [scope])])["kept"] == 0  # 카드와 같은 글은 별도 추천하지 않는다
        db.q("delete from proactive_cards where user_id=:u and dedupe_key='plan'", u=db.uid())
        assert pick_from(tk.fake, [cand(kind, text, [scope])])["kept"] == 1  # 독립 후보는 검증된 기본값 사용 가능
    assert tk.world.starts() == []


def test_picked_for_does_not_requeue_an_active_worker(monkeypatch):
    """완료 대기용 100ms 폴링이 실행 중 작업의 dirty를 계속 갱신하지 않는다."""
    active = True
    calls = []

    class Client:
        def get(self, path):
            assert not active, "an active worker must finish before recovery GET"
            calls.append(path)
            return SimpleNamespace(status_code=200, json=lambda: {"pending": False, "items": []})

    def wait(fn, **_):
        nonlocal active
        assert not fn()
        active = False
        assert fn()

    monkeypatch.setattr(starter, "running", lambda: active)
    monkeypatch.setattr(starter, "run_log", lambda: {"batch": "done"})
    monkeypatch.setattr(starter, "stale", lambda: False)
    monkeypatch.setattr(__import__(__name__, fromlist=["wait_for"]), "wait_for", wait)
    assert picked_for(Client(), "demo") == []
    assert calls == ["/api/starters", "/api/starters"]


def test_the_top_suggestion_brings_its_own_greeting_and_a_bad_one_is_dropped(on):
    refs = known_teacher()
    t = todo()
    pick_from(on.fake, [cand("deadline", "세특 초안 쓸 시간 이번 주 일정에서 찾아 줘", [t], lead="세특 초안 마감이 3일 남았어요. 오늘 조금 나눠 써 둘까요?"),
                        cand("goal", "10km 완주 계획 다시 짜 줘", [refs[2]], value=0.8, lead="안녕하세요! 마라톤 7주 남았어요.")])
    got = items(on.client)
    assert got[0]["lead"] == "세특 초안 마감이 3일 남았어요. 오늘 조금 나눠 써 둘까요?"       # 근거에 있는 숫자만 쓴 한마디는 그대로 싣는다
    assert got[1]["lead"] == ""                                                               # 인사를 넣거나 근거에 없는 숫자를 쓴 한마디는 뗀다(제안은 남는다)
    # 근거(할 일의 마감 날짜)에 나올 수 없는 숫자로 본다. 9 로 보던 때에는 마감이 9일인 날(오늘이 6일, 16일, 26일)에만 이 테스트가 떨어졌다
    pick_from(on.fake, [cand("deadline", "세특 초안 쓸 시간 이번 주 일정에서 찾아 줘", [t], lead="마감이 47일 남았어요.")])
    assert items(on.client)[0]["lead"] == ""


def test_a_type_just_picked_is_not_offered_again_in_other_words(on):
    known_teacher()
    t = todo(days=20)
    pick_from(on.fake, [cand("deadline", "세특 초안 어떻게 나눠 쓸지 정리해 줘", [t])])
    shown = items(on.client)
    say(on.client, shown[0]["text"], view=None, picked=shown[0]["id"])
    pick_from(on.fake, [cand("deadline", "생활기록부 쓸 시간 이번 주에 잡아 줘", [t], key="deadline:other")])   # 같은 일을 말만 바꿨다
    assert items(on.client) == [] and "이미 한 제안" in starter.run_log()["candidates"][0]["why"]
    clock(starter.PICKED_AVOID_DAYS + 0.1)                                                     # 며칠 지나면 다시 권할 수 있다
    pick_from(on.fake, [cand("deadline", "생활기록부 쓸 시간 이번 주에 잡아 줘", [t], key="deadline:other")])
    assert [i["type"] for i in items(on.client)] == ["deadline"]
