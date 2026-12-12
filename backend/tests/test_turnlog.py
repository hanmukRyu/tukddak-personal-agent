"""턴마다 남기는 기록 한 줄과, 그 기록에서 뽑는 신호(app/turnlog.py).

비서가 틀렸을 때 우리가 먼저 알 길이 없었다(docs/harness-review.md 의 P7). 여기서는 다음을 본다.
- 답 하나마다 기록이 한 줄 남는다: 모델을 부른 횟수, 토큰, 걸린 시간, 부른 도구와 결과.
- 2026-12-05 밤의 두 대화(뚝딱에 없는 범위, 크레딧 부족)와 같은 답이 나오면 신호가 뜬다. 답의 글은 그날 고치기 전의 코드에서
  실제 모델이 한 말이다(evals/runs/regress-before-pr41, regress-before-pr37 의 기록에서 옮겼다).
- 오류가 나도 선생님 화면에는 오류의 글이 보이지 않는다.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app import agent, db, gateway, llm, turnlog
from app.llm import LLMResult, ToolCall
from tests.conftest import new_thread
from tests.test_generation import EXT, call, tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)

# 고치기 전의 코드에서 실제 모델이 한 말
ASKED_FOR_THE_PASSAGE = "비상 교과서 3·4과는 뚝딱에서 확인되지 않았어요. 두 과의 지문을 사진이나 파일로 보내 주시면 자료함에 넣고 워크북을 만들 수 있어요."
ASKED_FOR_THE_RANGE = "선생님, 워크북으로 만들 범위를 알려 주세요. 모의고사나 교재 범위를 말씀하시거나 지문을 보내 주셔도 돼요."
ASKED_TO_PASTE_AGAIN = "선생님, 제가 쓴 지문은 아직 자료로 읽혀 있지 않아 바로 등록하지 못했어요. 위 지문을 복사해서 이 대화에 다시 붙여 넣어 주시면 자료함에 넣을게요."
# 지금의 코드에서 실제 모델이 한 말(evals/runs/regress-main)
CARD_IS_UP = "선생님, 등록된 영어Ⅰ 3과 본문 4개와 지난번 유형 조합으로 준비했어요. 아래 확인 카드에서 ‘만들기’를 눌러 주세요."
DONE_AND_OFFERS_MORE = "첫 질문은 영상 전에, 나머지는 영상 후에 이야기하면 좋아요. 각 질문의 예시 답변도 만들어 드릴까요?"
DONE = "선생님, 청소년 수면 지문 1개의 해석본을 만들었어요. 수업에 쓰시기 전에 한 번 훑어봐 주세요."


def turn(tid: int, text: str) -> list[dict]:
    return list(agent.run_turn(tid, text))


def logged() -> list[dict]:
    return db.q("select * from turn_log order by id")


def later(minutes: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


# ---------------------------------------------------------------- 글에서 뽑는 표시

@pytest.mark.parametrize("answer", [ASKED_FOR_THE_PASSAGE, ASKED_FOR_THE_RANGE, ASKED_TO_PASTE_AGAIN,
                                    "지금 잔액으로는 21개를 다 만들 수 없어요. 범위를 줄일까요?",
                                    "웹에서도 찾지 못했어요. 어느 학년 모의고사인지 알려 주시겠어요?"])
def test_an_answer_that_ends_by_asking_the_teacher_for_something_hands_back(answer):
    assert turnlog.hands_back(answer)


@pytest.mark.parametrize("answer", [CARD_IS_UP, DONE_AND_OFFERS_MORE, DONE, "PDF 받기 카드를 붙였어요. 버튼을 누르면 파일을 받을 수 있어요.", ""])
def test_a_finished_answer_or_a_card_to_press_does_not_hand_back(answer):
    assert not turnlog.hands_back(answer)


def test_only_the_end_of_the_answer_counts():
    early = "지문을 보내 주시면 넣을 수 있었는데, 웹에서 찾았어요. " + "찾은 글은 교재와 같은지 확인이 필요해요. " * 12 + "자료함에 넣을 준비를 마쳤어요."
    assert not turnlog.hands_back(early)


@pytest.mark.parametrize("said", ["아니 변형문제를 만들어야지", "아니 워크북 말고 변형문제로", "그게 아니라 3과만", "2과 말고 3과", "다시 만들어 줘"])
def test_words_that_set_the_assistant_right(said):
    assert turnlog.corrects(said)


@pytest.mark.parametrize("said", ["아니요, 괜찮아요", "워크북 필요해", "응 그걸로 해 줘", "아니면 다른 강연도 있어?"])
def test_words_that_do_not(said):
    assert not turnlog.corrects(said)


# ---------------------------------------------------------------- 턴마다 한 줄

def test_a_turn_leaves_one_row_with_calls_tools_and_times(clean):
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "note_save", {"title": "장보기", "content": "우유"})]),
                    LLMResult("메모해 뒀어요.", usage={"input": 100, "cached": 60, "output": 7})]
    events = turn(tid, "장보기 메모해 줘")
    done = next(e for e in events if e["type"] == "done")
    (row,) = logged()
    assert (row["user_id"], row["thread_id"], row["message_id"], row["kind"], row["model"]) == ("demo", tid, done["message_id"], "turn", "fake")
    assert (row["model_calls"], row["retries"], row["tool_errors"], row["approvals"]) == (2, 0, 0, 0)
    assert [(t["name"], t["status"]) for t in row["tools"]] == [("note_save", "ok")] and row["tools"][0]["ms"] >= 0
    assert (row["input_tokens"], row["cached_tokens"], row["output_tokens"]) == (100, 60, 7)      # 토큰을 알려 준 호출만 더한다
    assert 0 <= row["prep_ms"] <= row["first_text_ms"] <= row["total_ms"]
    assert not row["hands_back"] and not row["user_corrects"] and not row["hit_round_cap"] and row["error"] is None


def test_a_model_that_reports_no_tokens_leaves_them_empty(clean):
    turn(new_thread(), "안녕")
    (row,) = logged()
    assert row["input_tokens"] is None and row["model_calls"] == 1


def test_the_row_holds_no_words_from_the_conversation(clean):
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "note_save", {"title": "비밀 계획", "content": "아무에게도 말하지 않기"})]), LLMResult("비밀 계획을 적어 뒀어요.")]
    turn(tid, "비밀 계획이라고 메모해 줘")
    (row,) = logged()
    assert "비밀" not in db.jsonb(row) and "말하지" not in db.jsonb(row)


def test_a_confirmation_card_and_a_tool_that_failed_are_counted(clean):
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "calendar_invite", {"summary": "저녁", "start": "2026-12-12T19:00:00+09:00", "end": "2026-12-12T21:00:00+09:00", "attendees": ["a@example.com"]}), ToolCall("", "no_such_tool", {})]),
                    LLMResult("초대 준비했어요. 아래에서 확인해 주시면 보낼게요.")]
    turn(tid, "초대 보내 줘")
    (row,) = logged()
    assert [(t["name"], t["status"]) for t in row["tools"]] == [("calendar_invite", "approval"), ("no_such_tool", "error")]
    assert (row["approvals"], row["tool_errors"]) == (1, 1)


def test_models_called_inside_a_tool_are_counted_under_that_tool(clean, monkeypatch):
    def handler(ctx, args):
        llm._note({"input": 900, "cached": 800, "output": 30}, 0.0)      # 도구 안에서 부른 모델(조회 담당, 자료 담당)이 끝났다
        llm._note(None, 0.0)
        return {"status": "ok"}

    spec = gateway.REGISTRY["calendar_list"]
    monkeypatch.setattr(spec, "handler", handler)
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "calendar_list", {})]), LLMResult("메모는 없어요.")]
    turn(tid, "메모 보여 줘")
    (row,) = logged()
    side = row["side"]["calendar_list"]
    assert (side["calls"], side["input"], side["cached"], side["output"]) == (2, 900, 800, 30)
    assert row["input_tokens"] is None      # 대화 모델의 토큰과 섞지 않는다


def test_the_turn_that_follows_an_approved_read_is_logged_as_a_followup(clean):
    tid = new_thread()
    clean.script = [LLMResult("읽어 온 글로 이어서 할게요.")]
    list(agent.continue_after_approval(tid, 7, "web_fetch", {"url": "https://example.com"}, {"status": "ok", "text": "본문"}))
    (row,) = logged()
    assert row["kind"] == "followup" and [(t["name"], t["status"]) for t in row["tools"]] == [("web_fetch", "ok")] and not row["user_corrects"]


def test_usage_is_read_from_both_api_shapes():
    responses = SimpleNamespace(input_tokens=25478, output_tokens=120, input_tokens_details=SimpleNamespace(cached_tokens=24000))
    chat = {"prompt_tokens": 300, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 0}}
    assert llm.usage_of(responses) == {"input": 25478, "cached": 24000, "output": 120}
    assert llm.usage_of(chat) == {"input": 300, "cached": 0, "output": 20}
    assert llm.usage_of(None) is None and llm.usage_of(SimpleNamespace()) is None


# ---------------------------------------------------------------- 오류와 상한

class Broken(llm.FakeLLM):
    def __init__(self, error: Exception, fail: int = 99) -> None:
        super().__init__()
        self.error, self.fail = error, fail

    def stream(self, **kw):
        if self.fail > 0:
            self.fail -= 1
            raise self.error
        yield from super().stream(**kw)


def test_an_error_shows_a_set_phrase_and_logs_only_a_diagnostic_code(clean):
    raw = "Error code: 400 - {'error': {'message': 'Invalid schema', 'request_id': 'req_abc123'}}"
    llm.set_llm(Broken(RuntimeError(raw)))
    tid = new_thread()
    events = turn(tid, "안녕")
    shown = db.one("select content from messages where thread_id=:t and role='assistant'", t=tid)["content"]
    assert shown == turnlog.FAILED_TEXT and "req_abc123" not in db.jsonb(events)      # 화면과 대화 기록에는 정해 둔 말만 있다
    (row,) = logged()
    assert row["error"].startswith("internal_error ref=") and row["message_id"] is not None
    assert "req_abc123" not in db.jsonb(row)
    assert [e["message"] for e in events if e["type"] == "error"] == [turnlog.FAILED_TEXT]


def test_a_busy_model_is_retried_and_the_retries_are_counted(clean, monkeypatch):
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    llm.set_llm(Broken(RuntimeError("Error code: 529 - overloaded"), fail=2))
    turn(new_thread(), "안녕")
    (row,) = logged()
    assert (row["model_calls"], row["retries"], row["error"]) == (3, 2, None)


def test_a_model_that_stays_busy_shows_the_wait_phrase(clean, monkeypatch):
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    llm.set_llm(Broken(RuntimeError("Error code: 529 - overloaded")))
    tid = new_thread()
    turn(tid, "안녕")
    assert db.one("select content from messages where thread_id=:t and role='assistant'", t=tid)["content"] == turnlog.BUSY_TEXT
    (row,) = logged()
    assert (row["model_calls"], row["retries"]) == (4, 3) and row["error"].startswith("internal_error ref=")


def test_reaching_the_tool_round_limit_is_marked(clean, monkeypatch):
    monkeypatch.setattr(agent, "MAX_TOOL_ROUNDS", 2)
    clean.script = [LLMResult("", [ToolCall("", "calendar_list", {})]), LLMResult("", [ToolCall("", "calendar_list", {})])]
    turn(new_thread(), "메모 보여 줘")
    (row,) = logged()
    assert row["hit_round_cap"] and row["model_calls"] == 2


def test_a_log_that_cannot_be_written_does_not_break_the_turn(clean, monkeypatch):
    monkeypatch.setattr(turnlog.db, "one", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down")))
    turnlog.write(turnlog.Turn(1), 1, "답")      # 예외가 밖으로 나오지 않는다


# ---------------------------------------------------------------- 신호

def signals_at(minutes: int) -> dict[str, list[int]]:
    got = turnlog.signals(logged(), later(minutes))
    return {k: [p["message_id"] for p in v] for k, v in got.items() if v}


def test_the_night_of_dec_5_missing_range_raises_a_signal(clean):
    """뚝딱에 없는 범위: 비서가 뚝딱만 찾아보고 지문을 보내 달라고 했고, 선생님은 더 말하지 않았다."""
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "calendar_list", {})]), LLMResult(ASKED_FOR_THE_PASSAGE)]
    done = next(e for e in turn(tid, "비상 교과서 3,4과 워크북 만들어 줘") if e["type"] == "done")
    assert signals_at(5) == {}      # 아직은 선생님이 답할 수 있는 시간이다
    assert signals_at(turnlog.QUIET_MIN + 1) == {"stalled": [done["message_id"]]}


def test_the_night_of_dec_5_credit_shortage_raises_a_signal(clean):
    """크레딧 부족: 도구가 못 한다고 하자 비서가 범위를 줄이자고 되묻고 끝냈다."""
    tid = new_thread()
    clean.script = [LLMResult("", [ToolCall("", "no_such_tool", {})]), LLMResult("지금 잔액으로는 21개를 다 만들 수 없어요. 범위를 줄일까요?")]
    done = next(e for e in turn(tid, "9월 모의고사 30~36번 워크북 만들어 줘") if e["type"] == "done")
    mid = done["message_id"]
    assert signals_at(5) == {"after_tool_error": [mid]}
    assert signals_at(turnlog.QUIET_MIN + 1) == {"stalled": [mid], "after_tool_error": [mid]}


# ---------------------------------------------------------------- 답이 멀쩡하게 끝나서 놓치던 두 유형 (이슈 #66 의 10번)

# 고치기 전의 코드에서 실제 모델이 한 말(evals/runs/regress-before-pr39 의 written-passage-one-shot, regress-before-pr41 의 missing-range-skips-word-list)
WROTE_ONLY = ("선생님, 고2 수준으로 지문을 만들었어요. 제가 쓴 지문을 자료함에 바로 넣을 수는 없어서, 아래 글을 다시 보내 주시면 등록할 수 있어요.\n\n"
              "Sleep is especially important during adolescence because the brain and body are still developing. While teenagers sleep, their brains "
              "organize information they have learned during the day. This process helps them remember lessons and solve problems more easily. "
              "Sleep also supports physical growth and helps teenagers control their emotions.")
WROTE_ONLY_NO_ASK = WROTE_ONLY.replace(" 제가 쓴 지문을 자료함에 바로 넣을 수는 없어서, 아래 글을 다시 보내 주시면 등록할 수 있어요.", "")
OTHER_RANGE_CARD = "선생님, 저장된 시험 범위의 영어Ⅰ 3과 본문으로 잡았어요. 비상 교과서인지는 확인되지 않았으니 카드에서 확인해 주세요. 유형은 기본 조합이에요."
ASKED_TO_KEEP = "수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘"


def test_a_long_english_text_is_told_from_a_few_english_words():
    assert turnlog.long_english(WROTE_ONLY) and turnlog.long_english("**Why Sleep Matters**\n\n" + WROTE_ONLY.split("\n\n")[1])
    assert not turnlog.long_english(CARD_IS_UP) and not turnlog.long_english("Workbook 과 Variant 를 English 로 적었어요. " * 20)      # 한글이 끼면 이어진 글이 아니다
    assert not turnlog.long_english("")


@pytest.mark.parametrize("said,keep", [(ASKED_TO_KEEP, True), ("이 글 자료함에 등록해 줘", True), ("이 지문 저장해 줘", True),
                                       ("수면에 대한 영어 지문 하나 써 줘", False), ("이 지문 해석해 줘", False)])
def test_words_that_ask_to_keep_something(said, keep):
    assert turnlog.asks_keep(said) is keep


def test_writing_a_passage_without_keeping_it_raises_a_signal(clean):
    """선생님이 자료함에 넣어 달라고 했는데 지문을 답에 쓰기만 했다. 답이 되묻는 말로 끝나지 않아도 걸린다."""
    tid = new_thread()
    clean.script = [LLMResult(WROTE_ONLY_NO_ASK)]
    done = next(e for e in turn(tid, ASKED_TO_KEEP) if e["type"] == "done")
    (row,) = logged()
    assert row["long_english"] is True and row["asks_keep"] is True and row["hands_back"] is False
    assert signals_at(1) == {"wrote_not_kept": [done["message_id"]]}
    assert "Sleep" not in str({k: v for k, v in row.items() if k != "id"})      # 글은 적지 않는다. 표시만 있다


def test_a_passage_that_was_kept_or_was_not_asked_to_be_kept_is_not_a_signal():
    row = {"long_english": True, "asks_keep": True, "tools": []}
    assert turnlog.not_kept(row)
    assert not turnlog.not_kept({**row, "tools": [{"name": "material_from_text", "status": "ok"}]})                    # 자료로 만들었다
    assert not turnlog.not_kept({**row, "tools": [{"name": "tukddak_register_passage", "status": "approval"}]})        # 넣기 확인 카드를 띄웠다
    assert turnlog.not_kept({**row, "tools": [{"name": "material_from_text", "status": "error"}]})                     # 만들려다 못 했다
    assert not turnlog.not_kept({**row, "asks_keep": False})                                                           # 써 달라고만 했다
    assert not turnlog.not_kept({**row, "long_english": False})
    assert not turnlog.not_kept({"tools": []})                                                                         # 이 칸이 없던 때의 기록


def test_a_card_for_another_range_after_the_named_book_was_missing():
    miss, hit = {"name": "tukddak_find_material", "status": "ok", "miss": True}, {"name": "tukddak_find_material", "status": "ok"}
    card = {"name": "tukddak_generate", "status": "approval"}
    assert turnlog.off_range([{"name": "tukddak_overview", "status": "ok"}, miss, card])
    assert not turnlog.off_range([hit, card])                                             # 말한 교재가 있었다
    assert not turnlog.off_range([miss, hit, card])                                       # 다시 찾아서 맞는 것이 나왔다
    assert not turnlog.off_range([miss, {"name": "web_lookup", "status": "ok"}, {"name": "tukddak_register_passage", "status": "approval"}])      # 웹에서 찾아 넣는 길
    assert not turnlog.off_range([miss, {"name": "tukddak_generate", "status": "error"}])      # 카드가 뜨지 않았다
    assert not turnlog.off_range([miss]) and not turnlog.off_range([])


def test_the_tool_result_leaves_only_a_mark_that_the_named_book_was_missing():
    t = turnlog.Turn(1)
    t.tool_done({"type": "tool", "name": "tukddak_find_material", "status": "ok"}, 10, {"candidates": [{"label": "영어Ⅰ 3과"}], "in_tukddak": False, "message": "없다"})
    t.tool_done({"type": "tool", "name": "tukddak_find_material", "status": "ok"}, 10, {"candidates": [{"label": "수능특강 3강"}]})
    t.tool_done({"type": "tool", "name": "web_lookup", "status": "ok"}, 10, {"in_tukddak": False})      # 다른 도구의 결과는 읽지 않는다
    t.tool_done({"type": "tool", "name": "tukddak_find_material", "status": "ok"}, None)                  # 결과 없이 불려도 된다
    assert t.tools == [{"name": "tukddak_find_material", "status": "ok", "ms": 10, "miss": True}, {"name": "tukddak_find_material", "status": "ok", "ms": 10},
                       {"name": "web_lookup", "status": "ok", "ms": 10}, {"name": "tukddak_find_material", "status": "ok", "ms": None}]


def test_the_night_of_dec_5_card_for_another_range_raises_a_signal(tk):  # noqa: F811
    """뚝딱에 없는 교재를 말했는데, 저장된 다른 범위로 워크북 확인 카드를 띄웠다(가짜 뚝딱). 답은 멀쩡하게 끝난다."""
    from evals.tukddak_stub import TEACHER
    from tests.test_materials import say

    tk.fake.script = [LLMResult("", [ToolCall("", "tukddak_find_material", {"name": "비상", "lesson": "3"})]), call("tukddak_generate", kind="workbook", refs=EXT), LLMResult(OTHER_RANGE_CARD)]
    events = say(tk.c, "비상 교과서 3과 본문으로 워크북 만들어 줘")
    done = next(e for e in events if e["type"] == "done")
    with db.acting_as(TEACHER):
        (row,) = logged()
        assert [(t["name"], t["status"], t.get("miss", False)) for t in row["tools"]] == [("tukddak_find_material", "ok", True), ("tukddak_generate", "approval", False)]
        assert signals_at(turnlog.QUIET_MIN + 1) == {"off_range_card": [done["message_id"]]}
        assert "(없음)" in turnlog.render(turnlog.summary(logged(), later(1)))      # 모아 보기에서도 어느 찾기가 빗나갔는지 보인다
    # 뚝딱에 있는 교재를 말했으면 같은 순서로 불러도 신호가 아니다
    tk.fake.script = [LLMResult("", [ToolCall("", "tukddak_find_material", {"name": "영어", "lesson": "3"})]), call("tukddak_generate", kind="workbook", refs=EXT), LLMResult(CARD_IS_UP)]
    say(tk.c, "영어Ⅰ 3과 본문으로 워크북 만들어 줘")
    with db.acting_as(TEACHER):
        rows = logged()
        assert len(rows) == 2 and not any(t.get("miss") for t in rows[1]["tools"])
        assert signals_at(turnlog.QUIET_MIN + 1) == {"off_range_card": [done["message_id"]]}


def test_a_teacher_who_answers_is_not_stalled_and_a_card_is_not_a_dead_end(clean):
    tid = new_thread()
    clean.script = [LLMResult(ASKED_FOR_THE_RANGE), LLMResult("", [ToolCall("", "calendar_invite", {"summary": "저녁", "start": "2026-12-12T19:00:00+09:00", "end": "2026-12-12T21:00:00+09:00", "attendees": ["a@example.com"]})]),
                    LLMResult("범위를 알려 주시면 바꿀게요. 아래에서 확인해 주세요.")]
    turn(tid, "워크북 필요해")
    turn(tid, "3과로 해 줘")
    assert signals_at(turnlog.QUIET_MIN + 1) == {}      # 첫 답에는 선생님이 답했고, 둘째 답에는 확인 카드가 떠 있다


def test_a_correction_points_at_the_answer_before_it(clean):
    tid = new_thread()
    clean.script = [LLMResult("도입 질문 세 개를 만들었어요."), LLMResult("1번 강연으로 변형문제를 준비했어요.")]
    first = next(e for e in turn(tid, "1번 강연으로 해 줘") if e["type"] == "done")
    turn(tid, "아니 변형문제를 만들어야지")
    assert signals_at(1) == {"corrected": [first["message_id"]]}


def test_a_slow_turn_and_a_failed_turn_are_signals(clean):
    tid = new_thread()
    turn(tid, "안녕")
    db.q("update turn_log set total_ms=:ms", ms=turnlog.SLOW_MS + 1)
    llm.set_llm(Broken(RuntimeError("boom")))
    turn(tid, "안녕")
    slow, failed = [r["message_id"] for r in logged()]
    got = turnlog.signals(logged(), later(1))
    assert [p["message_id"] for p in got["slow"]] == [slow] and [p["message_id"] for p in got["failed"]] == [failed]
    assert got["failed"][0]["error"].startswith("internal_error ref=") and got["stalled"] == []      # 오류로 끝난 답은 넘기는 말로 세지 않는다


# ---------------------------------------------------------------- 모아 보기

def test_the_summary_answers_how_many_turns_how_many_tokens_and_which_were_slowest(clean):
    tid = new_thread()
    for n, ms in enumerate([900, 4000, 70000]):
        clean.script = [LLMResult("", [ToolCall("", "calendar_list", {})]), LLMResult("네.", usage={"input": 1000 * (n + 1), "cached": 500 * (n + 1), "output": 10})]
        turn(tid, "메모 보여 줘")
        db.q("update turn_log set total_ms=:ms where id=(select max(id) from turn_log)", ms=ms)
    s = turnlog.summary(logged(), later(1))
    assert (s["turns"], s["users"], s["model_calls"]) == (3, 1, 6)
    assert s["tokens"] == {"turns_with_usage": 3, "input_avg": 2000, "cached_avg": 1000, "output_avg": 10, "cached_share": 0.5}
    assert [r["total_ms"] for r in s["slowest"]] == [70000, 4000, 900] and s["ms"]["total_p50"] == 4000
    assert s["tools"]["calendar_list"]["calls"] == 3 and len(s["signals"]["slow"]) == 1
    text = turnlog.render(s)
    assert "턴 3개" in text and "60초를 넘겼다: 1개" in text


def test_the_server_log_line_gives_the_same_summary_as_the_table(clean, caplog):
    tid = new_thread()
    with caplog.at_level("INFO", logger="uvicorn.error"):
        clean.script = [LLMResult(ASKED_FOR_THE_PASSAGE, usage={"input": 10, "cached": 4, "output": 2})]
        turn(tid, "워크북 만들어 줘")
    lines = [r.getMessage() for r in caplog.records]
    back = turnlog.from_log_lines(["INFO:     " + x for x in lines] + ["INFO: 다른 줄", "turn_log {깨진 줄"])
    now = later(turnlog.QUIET_MIN + 1)
    assert len(back) == 1 and turnlog.summary(back, now) == turnlog.summary(logged(), now)


def test_rows_are_read_by_time_and_a_little_past_the_end(clean):
    """넘기는 말 뒤에 말이 있었는지는 그 뒤의 기록까지 봐야 안다. 그래서 끝 시각 뒤의 것도 QUIET_MIN 분만큼 더 읽는다."""
    tid = new_thread()
    for _ in range(3):
        turn(tid, "안녕")
    first, second, third = [r["id"] for r in logged()]
    now = datetime.now(timezone.utc)
    db.q("update turn_log set created_at=:a where id=:i", a=now - timedelta(hours=30), i=first)
    db.q("update turn_log set created_at=:a where id=:i", a=now - timedelta(hours=2), i=second)
    db.q("update turn_log set created_at=:a where id=:i", a=now - timedelta(minutes=50), i=third)
    assert [r["id"] for r in turnlog.rows(now - timedelta(hours=24))] == [second, third]
    until = now - timedelta(hours=1)
    assert [r["id"] for r in turnlog.rows(now - timedelta(hours=24), until)] == [second, third]      # 셋째는 끝 시각 뒤 30분 안이다
    s = turnlog.summary(turnlog.rows(now - timedelta(hours=24), until), now, now - timedelta(hours=24), until)
    assert s["turns"] == 1      # 세는 것은 그 사이의 턴뿐이다


# PR #45 review regressions: failure paths, real event shapes, and arrival order.

def test_failed_approval_insert_does_not_log_private_bind_values(clean, monkeypatch, caplog):
    from sqlalchemy.exc import StatementError

    private = "PRIVATE_APPROVAL_ARGUMENT_9285"
    original = db.one

    def fail_approval(sql, **params):
        if "insert into approvals" in sql:
            raise StatementError("insert failed", sql, params, RuntimeError(private))
        return original(sql, **params)

    monkeypatch.setattr(db, "one", fail_approval)
    clean.script = [LLMResult("", [ToolCall("", "calendar_invite", {
        "summary": private, "start": "2026-12-12T19:00:00+09:00", "end": "2026-12-12T21:00:00+09:00",
        "attendees": ["private@example.com"],
    })])]
    with caplog.at_level("INFO", logger="uvicorn.error"):
        events = turn(new_thread(), "초대 보내 줘")
    (row,) = logged()
    assert row["error"].startswith("database_error ref=")
    outputs = db.jsonb(row) + caplog.text + db.jsonb(events) + turnlog.render(turnlog.summary(logged(), later(1)))
    assert private not in outputs and "private@example.com" not in outputs
    assert not any(r.exc_info for r in caplog.records if r.name == "uvicorn.error")


def test_failure_to_write_telemetry_does_not_log_exception_payload(monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE_LOG_INSERT_9285")

    monkeypatch.setattr(db, "one", fail)
    turnlog.write(turnlog.Turn(1), 1, "safe answer")
    assert "turn_log not written" in caplog.text
    assert "PRIVATE_LOG_INSERT_9285" not in caplog.text


def test_legacy_error_payload_is_redacted_in_summaries_and_new_writes():
    stat = turnlog.Turn(new_thread(), error="PRIVATE_LEGACY_ERROR_9285")
    turnlog.write(stat, None, "safe answer")
    assert logged()[0]["error"] == "redacted_error"
    db.q("update turn_log set error='PRIVATE_LEGACY_ERROR_9285'")
    s = turnlog.summary(logged(), later(1))
    assert "PRIVATE_LEGACY_ERROR_9285" not in db.jsonb(s) + turnlog.render(s)


def test_embedded_browser_approval_is_counted_and_not_stalled(clean, monkeypatch):
    # gateway.call wraps a webagent-style ui_card in type=tool, status=ok.
    monkeypatch.setattr(gateway.REGISTRY["calendar_list"], "handler", lambda ctx, args: {
        "status": "approval_required", "ui_card": {"kind": "approval", "approval": {"id": 17}},
    })
    clean.script = [LLMResult("", [ToolCall("", "calendar_list", {})]), LLMResult(ASKED_FOR_THE_RANGE)]
    events = turn(new_thread(), "일정 확인해 줘")
    assert any(e.get("card", {}).get("kind") == "approval" for e in events if e.get("card"))
    (row,) = logged()
    assert row["approvals"] == 1 and row["tools"][0]["status"] == "approval"
    assert turnlog.signals([row], later(60))["stalled"] == []


def signal_row(i, end, *, kind="turn", start=None, hands=False, correcting=False):
    at = datetime(2026, 12, 7, tzinfo=timezone.utc)
    return {"id": i, "user_id": "demo", "thread_id": 1, "message_id": i, "kind": kind,
            "created_at": at + timedelta(minutes=end), "total_ms": (end - (end if start is None else start)) * 60_000,
            "hands_back": hands, "user_corrects": correcting, "approvals": 0, "tools": []}


def test_an_automatic_followup_is_not_teacher_speech():
    rows = [signal_row(1, 0, hands=True), signal_row(2, 2, kind="followup")]
    s = turnlog.signals(rows, rows[0]["created_at"] + timedelta(minutes=60))
    assert [r["id"] for r in s["stalled"]] == [1]


@pytest.mark.parametrize("arrival", [3, 40])
def test_one_correction_targets_only_the_latest_answer(arrival):
    rows = [signal_row(1, 0), signal_row(2, 2, kind="followup"), signal_row(3, arrival, correcting=True)]
    s = turnlog.signals(rows, rows[-1]["created_at"])
    assert [r["id"] for r in s["corrected"]] == [2]


def test_correction_targets_answer_available_at_arrival_not_completion():
    rows = [signal_row(1, 0), signal_row(2, 4, kind="followup"), signal_row(3, 5, start=2, correcting=True)]
    s = turnlog.signals(rows, rows[-1]["created_at"])
    assert [r["id"] for r in s["corrected"]] == [1]


def test_a_normal_utterance_before_a_correction_breaks_the_link():
    # 두 발화의 답이 모두 늦더라도, 첫 답 바로 다음 말은 정상 요청이지 바로잡는 말이 아니다.
    rows = [signal_row(1, 0), signal_row(2, 3, start=1), signal_row(3, 4, start=2, correcting=True)]
    assert turnlog.signals(rows, rows[-1]["created_at"])["corrected"] == []


@pytest.mark.parametrize("arrival, stalled", [(29, False), (30, True), (31, True)])
def test_stalled_uses_user_arrival_not_reply_completion(arrival, stalled):
    rows = [signal_row(1, 0, hands=True), signal_row(2, 45, start=arrival)]
    s = turnlog.signals(rows, rows[-1]["created_at"])
    assert bool(s["stalled"]) is stalled


def test_summary_keeps_unknown_usage_and_pending_work_visible():
    row = signal_row(1, 0)
    row["side"] = {"web_lookup": {"calls": 3, "input": 42, "cached": 0, "output": 7,
                                  "usage_known": 1, "usage_unknown": 1, "pending_calls": 1, "pending_jobs": 1}}
    s = turnlog.summary([row], row["created_at"])
    assert s["side_models"]["web_lookup"]["usage_unknown"] == 1
    assert s["side_models"]["web_lookup"]["pending_jobs"] == 1
    text = turnlog.render(s)
    assert "미상 1번" in text and "진행 중 호출 1번" in text and "남은 검색 1개" in text


def test_summary_does_not_claim_old_usage_was_reported_zero():
    row = signal_row(1, 0)
    row["side"] = {"web_lookup": {"calls": 1, "input": 0, "cached": 0, "output": 0}}
    s = turnlog.summary([row], row["created_at"])
    assert s["side_models"]["web_lookup"]["legacy_calls"] == 1
    assert "사용량 구분 없는 옛 호출 1번" in turnlog.render(s)
