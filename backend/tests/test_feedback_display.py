"""A student draft shown to the teacher is the same Markdown saved to the note."""

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import agent, db, gateway, main, memory, starter, workflows
from app.llm import LLMResult, ToolCall
from tests.conftest import new_thread

TITLE = "라온 발표 피드백"
BODY = "### 발표 피드백\n\n- **잘한 점:** 근거를 들었어요.\n- 다음에는 한 문장으로 정리해 보세요."
FOLLOWUP = "선생님, 발표에서 특별히 강조한 기준도 있을까요?"
REWRITE = "대본 두 번째 응답: 원문을 바꾸면 안 돼요."
EXPLANATION = "그 메모를 열 수 없어 수정하지 못했어요."


@pytest.fixture
def client(monkeypatch):
    # The turn itself is real; don't let async extraction or previews affect the script.
    monkeypatch.setattr(workflows, "start_extract", lambda *_: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *_: None)
    return TestClient(main.app)


def _save(*, call_id="", **changes):
    return ToolCall(call_id, "note_save", {"title": TITLE, "content": BODY, "show_content": True, **changes})


def _turn(client, clean, tid, *script):
    clean.script = list(script)
    response = client.post("/api/chat", json={"text": "발표 피드백을 써 줘", "thread_id": tid})
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert not any(e["type"] == "error" for e in events), events
    done = events[-1]
    assert done["type"] == "done"
    msg = db.one("select content, meta from messages where id=:i and role='assistant'", i=done["message_id"])
    return events, done, msg


def _deltas(events):
    return [e["delta"] for e in events if e["type"] == "text"]


def _parts(msg):
    return [p["text"] for p in msg["meta"]["parts"] if "text" in p]


def _notes(client):
    return client.get("/api/notes").json()


def _seed_note(tid, body, call_id="seed"):
    ctx = gateway.Ctx(thread_id=tid, call_id=call_id)
    out, _ = gateway.call(ctx, "note_save", {"title": TITLE, "content": body})
    assert out["status"] == "ok"
    return out["note_id"]


@pytest.mark.parametrize("update", [False, True], ids=["create", "update"])
def test_displays_the_exact_persisted_markdown_after_a_successful_save(client, clean, update):
    tid = new_thread()
    note_id = _seed_note(tid, "수정 전 본문") if update else None
    call = _save(**({"note_id": note_id} if update else {}))

    events, done, msg = _turn(client, clean, tid, LLMResult("", [call]), LLMResult(REWRITE))

    (note,) = _notes(client)
    if update:
        assert note["id"] == note_id
    assert note["content"] == BODY
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == note["content"]
    assert _parts(msg) == [note["content"]]


def test_keeps_teacher_followup_in_the_reply_but_not_the_note(client, clean):
    events, done, msg = _turn(client, clean, new_thread(),
                              LLMResult("", [_save(teacher_followup=FOLLOWUP)]), LLMResult(REWRITE))

    (note,) = _notes(client)
    assert (note["title"], note["content"]) == (TITLE, BODY)
    parent, teacher = [p for p in msg["meta"]["parts"] if "text" in p]
    assert parent == {"text": note["content"], "audience": "parent", "note_id": note["id"]}
    assert teacher == {"text": FOLLOWUP, "audience": "teacher"}
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == f"{BODY}\n\n{FOLLOWUP}"


def test_successful_display_does_not_call_the_model_again(client, clean):
    unused = LLMResult(REWRITE)
    _turn(client, clean, new_thread(), LLMResult("", [_save()]), unused)

    assert clean.script == [unused]


@pytest.mark.parametrize("explicit_false", [False, True], ids=["omitted", "false"])
def test_ordinary_save_keeps_the_model_reply_instead_of_displaying_note_body(client, clean, explicit_false):
    call = ToolCall("", "note_save", {"title": "장보기", "content": "- 우유  \n",
                                     **({"show_content": False} if explicit_false else {})})
    events, done, msg = _turn(client, clean, new_thread(),
                              LLMResult("", [call]), LLMResult("메모해 뒀어요."))

    (note,) = _notes(client)
    assert note["content"] == "- 우유  \n"
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == "메모해 뒀어요."
    assert _parts(msg) == ["메모해 뒀어요."]


def _plain_save(**changes):
    return ToolCall("", "note_save", {"title": TITLE, "content": BODY, **changes})


def test_followup_without_the_display_flag_still_displays_the_saved_draft(client, clean):
    # 2026-12-12 main 을 다시 잰 기록: 피드백을 쓴 12번 가운데 3번, 모델이 show_content 없이 teacher_followup 만 붙여 불렀고 답이 비었다.
    unused = LLMResult(REWRITE)
    events, done, msg = _turn(client, clean, new_thread(), LLMResult("", [_plain_save(teacher_followup=FOLLOWUP)]), unused)

    (note,) = _notes(client)
    assert note["content"] == BODY
    parent, teacher = [p for p in msg["meta"]["parts"] if "text" in p]
    assert parent == {"text": BODY, "audience": "parent", "note_id": note["id"]}
    assert teacher == {"text": FOLLOWUP, "audience": "teacher"}
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == f"{BODY}\n\n{FOLLOWUP}"
    assert clean.script == [unused]
    saved_call = next(i for i in msg["meta"]["items"] if i.get("type") == "function_call")
    assert json.loads(saved_call["arguments"])["show_content"] is True      # 다음 턴의 모델이 읽는 기록에도 보여 준 호출로 남는다


def test_explicit_no_display_with_a_followup_is_not_overridden(client, clean):
    events, done, msg = _turn(client, clean, new_thread(),
                              LLMResult("", [_plain_save(show_content=False, teacher_followup=FOLLOWUP)]), LLMResult("메모해 뒀어요."))

    assert done["text"] == msg["content"] == "메모해 뒀어요."


@pytest.mark.parametrize("silence", ["", "[[mem:123]]"], ids=["empty", "control-only"])
def test_silent_reply_after_a_save_displays_the_saved_note_instead_of_nothing(client, clean, silence):
    # 같은 기록의 나머지 1번: 표시도 덧붙이는 말도 없이 저장한 뒤 모델이 아무 글도 쓰지 않았다. 저장된 메시지는 "(응답 없음)"이었다.
    events, done, msg = _turn(client, clean, new_thread(), LLMResult("", [_plain_save()]), LLMResult(silence))

    (note,) = _notes(client)
    assert done["text"] == msg["content"] == note["content"] == BODY
    assert "".join(_deltas(events)) == silence + BODY
    assert [p for p in msg["meta"]["parts"] if "text" in p] == [{"text": BODY, "audience": "parent", "note_id": note["id"]}]


def test_silent_reply_displays_the_latest_saved_body_once_per_note(client, clean):
    tid = new_thread()
    first = ToolCall("first", "note_save", {"title": TITLE, "content": "처음 쓴 본문"})
    events, done, msg = _turn(client, clean, tid, LLMResult("", [first]), LLMResult(""))
    note_id = _notes(client)[0]["id"]
    edit = ToolCall("edit", "note_save", {"title": TITLE, "content": "고치는 중인 본문", "note_id": note_id})
    again = ToolCall("again", "note_save", {"title": TITLE, "content": BODY, "note_id": note_id})

    events, done, msg = _turn(client, clean, tid, LLMResult("", [edit]), LLMResult("", [again]), LLMResult(""))

    assert done["text"] == msg["content"] == BODY
    assert _parts(msg) == [BODY]


@pytest.mark.parametrize("unavailable", ["deleted", "hidden"])
def test_silent_reply_does_not_display_a_note_that_is_no_longer_available(client, clean, monkeypatch, unavailable):
    model = clean.stream
    rounds = []

    def stream(**kwargs):
        rounds.append(1)
        if len(rounds) == 2:      # 저장은 끝났고, 모델이 아무 말 없이 답을 마치기 직전
            (note,) = db.q("select id from notes where user_id=:u", u=db.uid())
            db.q("delete from notes where id=:i" if unavailable == "deleted" else "update notes set context_hidden=true where id=:i", i=note["id"])
        yield from model(**kwargs)

    monkeypatch.setattr(clean, "stream", stream)
    events, done, _ = _turn(client, clean, new_thread(), LLMResult("", [_plain_save()]), LLMResult(""))

    assert BODY not in "".join(_deltas(events)) and BODY not in done["text"]


def test_silent_reply_does_not_display_a_note_saved_with_display_turned_off(client, clean):
    events, done, _ = _turn(client, clean, new_thread(),
                            LLMResult("", [_plain_save(show_content=False, teacher_followup=FOLLOWUP)]), LLMResult(""))

    assert BODY not in "".join(_deltas(events)) and BODY not in done["text"]
    assert FOLLOWUP not in done["text"]


def test_silent_reply_does_not_display_a_note_whose_last_save_turned_display_off(client, clean):
    tid = new_thread()
    note_id = _seed_note(tid, "수정 전 본문")
    first = ToolCall("first", "note_save", {"title": TITLE, "content": "먼저 고친 본문", "note_id": note_id})
    off = ToolCall("off", "note_save", {"title": TITLE, "content": BODY, "note_id": note_id, "show_content": False})
    events, done, _ = _turn(client, clean, tid, LLMResult("", [first]), LLMResult("", [off]), LLMResult(""))

    assert _notes(client)[0]["content"] == BODY
    assert BODY not in "".join(_deltas(events)) and BODY not in done["text"]


def test_silent_reply_after_a_failed_save_does_not_display_the_unsaved_draft(client, clean):
    events, done, msg = _turn(client, clean, new_thread(), LLMResult("", [_plain_save(note_id=999999)]), LLMResult(""))

    assert _notes(client) == []
    assert BODY not in done["text"] and BODY not in msg["content"]


@pytest.mark.parametrize("target", ["missing", "foreign", "hidden"])
def test_failed_update_does_not_display_an_unsaved_draft_and_allows_an_explanation(client, clean, target):
    tid = new_thread()
    if target == "foreign":
        with db.acting_as("other-teacher"):
            db.ensure_user(db.uid())
            other = db.one("insert into threads (user_id) values (:u) returning id", u=db.uid())
            note_id = _seed_note(other["id"], "기존 본문")
    elif target == "hidden":
        note_id = _seed_note(tid, "기존 본문")
        db.q("update notes set context_hidden=true where id=:i", i=note_id)
    else:
        note_id = 999999

    events, done, msg = _turn(client, clean, tid,
                              LLMResult("", [_save(note_id=note_id, teacher_followup=FOLLOWUP)]), LLMResult(EXPLANATION))

    tool = next(e for e in events if e["type"] == "tool" and e["name"] == "note_save")
    assert tool["status"] == "error" and not tool.get("card")
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == EXPLANATION
    assert _parts(msg) == [EXPLANATION]
    if target != "missing":
        assert db.one("select content from notes where id=:i", i=note_id)["content"] == "기존 본문"


def _model_tool_output(clean, round_index, call_id):
    assert len(clean.seen_inputs) > round_index, "the model stopped before reading the tool results"
    (out,) = [item for item in clean.seen_inputs[round_index]
              if item.get("type") == "function_call_output" and item["call_id"] == call_id]
    return json.loads(out["output"])


@pytest.mark.parametrize("feedback_first", [True, False], ids=["feedback-first", "calendar-first"])
def test_mixed_batch_defers_feedback_but_executes_the_other_write_once(client, clean, feedback_first):
    add = ToolCall("add-event", "calendar_add_event", {
        "summary": "발표 연습", "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00",
    })
    original = _save(call_id="defer-note", content="함께 호출해서 저장되지 않을 본문")
    batch = [original, add] if feedback_first else [add, original]
    unused = LLMResult(REWRITE)
    events, done, _ = _turn(client, clean, new_thread(), LLMResult("", batch),
                            LLMResult("", [_save(call_id="retry-note")]), unused)

    assert [e["status"] for e in events if e.get("name") == add.name and e["type"] == "tool"] == ["ok"]
    (event,) = db.q("select summary from fake_calendar_events where user_id=:u", u=db.uid())
    assert event["summary"] == "발표 연습"
    add_output = _model_tool_output(clean, 1, add.call_id)
    assert add_output["status"] == "ok" and add_output["event"]["summary"] == event["summary"]
    deferred = _model_tool_output(clean, 1, original.call_id)
    assert deferred["status"] == "error" and "마지막" in deferred["message"]
    (note,) = _notes(client)
    assert note["content"] == done["text"] == BODY
    assert clean.script == [unused]


def test_mixed_batch_lets_the_model_relay_result_only_calendar_data_before_the_draft(client, clean):
    title = "합창 발표 연습"
    list_events = ToolCall("list-events", "calendar_list", {"start_date": "2030-01-02", "end_date": "2030-01-03"})
    db.q("""insert into fake_calendar_events (user_id, summary, start_at, end_at)
            values (:u,:s,'2030-01-02T15:00:00+09:00','2030-01-02T16:00:00+09:00')""", u=db.uid(), s=title)
    relay = f"1월 2일 오후 3시에 {title} 일정이 있어요."
    unused = LLMResult(REWRITE)
    events, done, msg = _turn(client, clean, new_thread(), LLMResult("", [_save(), list_events]),
                              LLMResult(relay, [_save()]), unused)

    listed = next(e for e in events if e["type"] == "tool" and e["name"] == list_events.name)
    assert listed["status"] == "ok" and title not in str(listed)
    listing = _model_tool_output(clean, 1, list_events.call_id)
    assert listing["status"] == "ok" and [event["summary"] for event in listing["events"]] == [title]
    assert "".join(_deltas(events)) == done["text"] == f"{relay}\n\n{BODY}"
    assert _parts(msg) == [relay, BODY]
    assert clean.script == [unused]


def test_partly_failed_display_batch_can_be_repaired_using_the_successful_note_id(client, clean):
    tid = new_thread()
    note_id = _seed_note(tid, "수정 전 피드백")
    good = _save(call_id="first-save", note_id=note_id, content="먼저 저장했지만 아직 보여 주면 안 되는 본문")
    bad = _save(call_id="missing-note", note_id=999999)
    retry = _save(call_id="repair-note", note_id=note_id)
    unused = LLMResult(REWRITE)
    explanation = "다른 메모는 찾지 못했어요."
    events, done, msg = _turn(client, clean, tid, LLMResult("", [good, bad]),
                              LLMResult(explanation, [retry]), unused)

    assert _model_tool_output(clean, 1, good.call_id)["note_id"] == note_id
    assert _model_tool_output(clean, 1, bad.call_id)["status"] == "error"
    (note,) = _notes(client)
    assert (note["id"], note["content"]) == (note_id, BODY)
    assert "".join(_deltas(events)) == done["text"] == f"{explanation}\n\n{BODY}"
    assert _parts(msg) == [explanation, BODY]
    assert clean.script == [unused]


def test_keeps_a_model_preamble_separate_from_the_canonical_draft(client, clean):
    preamble = "발표에서 관찰한 행동을 중심으로 적었어요."
    events, done, msg = _turn(client, clean, new_thread(),
                              LLMResult(preamble, [_save()]), LLMResult(REWRITE))

    assert "".join(_deltas(events)) == f"{preamble}\n\n{BODY}"
    assert _parts(msg) == [preamble, BODY]
    assert done["text"] == msg["content"] == f"{preamble}\n\n{BODY}"


def test_normalizes_control_markers_before_storing_and_displaying_the_draft(client, clean):
    tid = new_thread()
    remembered = memory.remember("발표 피드백은 영어 수업용이에요", "profile", "user_said", tid)
    mark = f"[[mem:{remembered['id']}]]"
    events, done, msg = _turn(client, clean, tid,
                              LLMResult("", [_save(content=f"{BODY}{mark}  \n", teacher_followup=f"{FOLLOWUP}{mark}  \n")]),
                              LLMResult(REWRITE))

    (note,) = _notes(client)
    assert note["content"] == BODY
    assert _parts(msg) == [BODY, FOLLOWUP]
    assert "".join(_deltas(events)) == done["text"] == f"{BODY}\n\n{FOLLOWUP}"
    assert done["used_memories"] == []


def test_deduplicated_call_displays_persisted_body_instead_of_the_retry_arguments(client, clean):
    tid = new_thread()
    prior = _save(call_id="retry")
    saved, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id=prior.call_id), prior.name, prior.arguments)
    assert saved["status"] == "ok"
    latest_body = f"{BODY}\n- 발표 시간도 지켰어요."
    updated, _ = gateway.call(gateway.Ctx(thread_id=tid, call_id="edit"), prior.name,
                              {"title": TITLE, "content": latest_body, "note_id": saved["note_id"]})
    assert updated["status"] == "ok"
    retry = _save(call_id="retry", content="실제로 저장하지 않은 재시도 본문")
    events, done, msg = _turn(client, clean, tid, LLMResult("", [retry]), LLMResult(REWRITE))

    (note,) = _notes(client)
    assert (note["id"], note["content"]) == (saved["note_id"], latest_body)
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == note["content"]
    assert _parts(msg) == [note["content"]]


@pytest.mark.parametrize("unavailable", ["deleted", "hidden"])
def test_deduplicated_call_does_not_display_an_unavailable_note(client, clean, unavailable):
    tid = new_thread()
    # Create the prior successful result with the same display flags as the retry.
    prior = _save(call_id="retry")
    ctx = gateway.Ctx(thread_id=tid, call_id=prior.call_id)
    saved, _ = gateway.call(ctx, prior.name, prior.arguments)
    assert saved["status"] == "ok"
    if unavailable == "deleted":
        db.q("delete from notes where id=:i", i=saved["note_id"])
    else:
        db.q("update notes set context_hidden=true where id=:i", i=saved["note_id"])

    retry = _save(call_id="retry", content="실제로 저장하지 않은 재시도 본문", teacher_followup=FOLLOWUP)
    events, done, msg = _turn(client, clean, tid, LLMResult("", [retry]), LLMResult(EXPLANATION))

    tool = next(e for e in events if e["type"] == "tool" and e["name"] == "note_save")
    assert tool["status"] == "error" and not tool.get("card")
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == EXPLANATION
    assert _parts(msg) == [EXPLANATION]


@pytest.mark.parametrize("invalid", [
    pytest.param({"teacher_followup": ["문자열이 아님"]}, id="non-string-followup"),
    pytest.param({"content": "  \n"}, id="whitespace-only"),
    pytest.param({"content": "[[mem:123]]  \n"}, id="control-only"),
])
def test_invalid_display_fields_cannot_create_a_note_and_the_model_can_explain(client, clean, invalid):
    explanation = "피드백에 넣을 본문을 확인하지 못했어요."
    events, done, msg = _turn(client, clean, new_thread(),
                              LLMResult("", [_save(**invalid)]), LLMResult(explanation))

    tool = next(e for e in events if e["type"] == "tool" and e["name"] == "note_save")
    assert tool["status"] == "error" and not tool.get("card")
    assert _notes(client) == []
    assert "".join(_deltas(events)) == done["text"] == msg["content"] == explanation


@pytest.mark.parametrize("update", [False, True], ids=["create", "update"])
@pytest.mark.parametrize("observed", ["index", "body"])
def test_forget_while_model_is_using_note_context_blocks_a_derivative_save(client, clean, monkeypatch, update, observed):
    source, reader, target = new_thread(), new_thread(), new_thread()
    original = _save(title="잊기로 한 평가 기록", content="반론을 차분하게 들은 학생")
    original_id = gateway.call(gateway.Ctx(thread_id=source, call_id="source-save"),
                               original.name, original.arguments)[0]["note_id"]
    target_id = _seed_note(target, "건드리지 말아야 할 기존 본문") if update else None
    derivative = "상대 의견을 존중하는 모습이 인상 깊었어요."
    if observed == "index":
        evidence = original.arguments["title"]
        script = []
    else:
        evidence = original.arguments["content"]
        script = [LLMResult("", [ToolCall("", "note_get", {"note_id": original_id})])]
    script += [LLMResult("", [_save(content=derivative, **({"note_id": target_id} if update else {}))]),
               LLMResult(EXPLANATION)]
    model = clean.stream
    during_stream = []

    def stream_after_forget(**kwargs):
        if not during_stream and evidence in json.dumps(kwargs["input"], ensure_ascii=False):
            # The model has its input, but its assistant receipt has not been written.
            memory.forget([], "이 이야기를 다른 대화에서 참고하지 마", source)
            reader_closed = db.one("select closed from threads where id=:i", i=reader)["closed"]
            source_hidden = db.one("select context_hidden from notes where id=:i", i=original_id)["context_hidden"]
            during_stream.append((source_hidden, reader_closed))
        yield from model(**kwargs)

    monkeypatch.setattr(clean, "stream", stream_after_forget)
    events, done, _ = _turn(client, clean, reader, *script)

    assert during_stream == [(True, False)]
    # The text is a paraphrase, not a term the forget operation could match against a later write.
    assert {n["id"]: n["content"] for n in _notes(client)} == {
        original_id: original.arguments["content"],
        **({target_id: "건드리지 말아야 할 기존 본문"} if update else {}),
    }
    save = next(e for e in events if e["type"] == "tool" and e["name"] == "note_save")
    assert save["status"] == "error" and not save.get("card")
    assert derivative not in "".join(_deltas(events)) and derivative not in done["text"]
    assert sum(evidence in json.dumps(items, ensure_ascii=False) for items in clean.seen_inputs) == 1


def test_reader_closed_during_its_turn_does_not_dispatch_memory_extraction(client, clean, monkeypatch):
    source, reader = new_thread(), new_thread()
    _seed_note(source, BODY)
    model = clean.stream
    dispatched = []

    def stream_after_forget(**kwargs):
        memory.forget([], "이 이야기를 다른 대화에서 참고하지 마", source)
        yield from model(**kwargs)

    monkeypatch.setattr(clean, "stream", stream_after_forget)
    monkeypatch.setattr(workflows, "start_extract", lambda *args: dispatched.append(args))
    _turn(client, clean, reader, LLMResult("확인했어요."))

    assert db.one("select closed from threads where id=:i", i=reader)["closed"]
    assert dispatched == []


def test_forget_between_history_collection_and_model_start_keeps_stale_recent_notes_out_of_input(client, clean, monkeypatch):
    source, reader = new_thread(), new_thread()
    evidence = "근거를 들었어요."
    _turn(client, clean, source, LLMResult("", [_save()]), LLMResult(REWRITE))
    clean.seen_inputs.clear()
    read_history = agent.history_window
    collected_stale_input = []

    def read_then_forget(thread_id, **kwargs):
        items, cut = read_history(thread_id, **kwargs)
        if thread_id == reader and not collected_stale_input:
            collected_stale_input.append(any(evidence in str(item.get("content", "")) for item in items))
            memory.forget([], "이 이야기를 다른 대화에서 참고하지 마", source)
        return items, cut

    monkeypatch.setattr(agent, "history_window", read_then_forget)
    _turn(client, clean, reader, LLMResult("확인했어요."))

    assert collected_stale_input == [True]
    assert not any(evidence in str(item.get("content", "")) for items in clean.seen_inputs for item in items)


def test_forget_during_model_backoff_does_not_retry_with_old_note_context(clean, monkeypatch):
    source, reader = new_thread(), new_thread()
    note_id = _seed_note(source, BODY)
    model = clean.stream
    attempts = []
    hidden_during_backoff = []

    def timeout_then_reply(**kwargs):
        attempts.append(kwargs["input"])
        if len(attempts) == 1:
            raise TimeoutError("model timed out")
        yield from model(**kwargs)

    def forget_during_backoff(_seconds):
        memory.forget([], "이 이야기는 다른 대화에서 참고하지 마", source)
        hidden_during_backoff.append(db.one("select context_hidden from notes where id=:i", i=note_id)["context_hidden"])

    clean.script = [LLMResult("확인했어요.")]
    monkeypatch.setattr(clean, "stream", timeout_then_reply)
    monkeypatch.setattr(agent, "time", SimpleNamespace(monotonic=agent.time.monotonic, sleep=forget_during_backoff))
    monkeypatch.setattr(workflows, "start_extract", lambda *_: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *_: None)
    list(agent.run_turn(reader, "지난 메모를 확인해 줘"))

    assert TITLE in json.dumps(attempts[0], ensure_ascii=False)
    assert hidden_during_backoff == [True]
    assert len(attempts) == 1, "the model received the old prompt again after forget committed"


@pytest.mark.usefixtures("client")
def test_finishing_a_stale_turn_does_not_invalidate_a_fresh_turn(clean):
    source, stale_reader, fresh_reader = new_thread(), new_thread(), new_thread()
    _seed_note(source, BODY)
    clean.script = [LLMResult("오래된 답변"), LLMResult("새로운 답변")]

    stale = agent.run_turn(stale_reader, "지난 메모를 알려 줘")
    assert next(e for e in stale if e["type"] == "text")
    memory.forget([], "이 이야기는 다른 대화에서 참고하지 마", source)
    revision_after_forget = starter.privacy_state()["starter_revision"]

    fresh = agent.run_turn(fresh_reader, "오늘 새 수업을 준비해 줘")
    assert next(e for e in fresh if e["type"] == "text")
    assert list(stale)[-1]["type"] == "done"
    revision_after_stale = starter.privacy_state()["starter_revision"]
    assert list(fresh)[-1]["type"] == "done"

    stale_thread = db.one("select closed from threads where id=:i", i=stale_reader)
    fresh_thread = db.one("select closed from threads where id=:i", i=fresh_reader)
    assert stale_thread["closed"] and not fresh_thread["closed"]
    assert revision_after_stale == revision_after_forget


@pytest.mark.parametrize("input_path", ["own-history", "recent-cross-thread", "chat-recall"])
def test_forgetting_a_note_hides_derivatives_written_from_history_without_deleting_them(client, clean, input_path):
    source, writer, unrelated = new_thread(), new_thread(), new_thread()
    source_body = "반론을 끝까지 차분히 들었어요."
    source_title = "토론 참여 관찰 기록"
    _turn(client, clean, source, LLMResult("", [_save(title=source_title, content=source_body)]), LLMResult(REWRITE))
    (original,) = _notes(client)
    if input_path != "recent-cross-thread":
        # With the source beyond the recent window, only the selected input path can expose its text.
        db.q("update messages set created_at=:n where thread_id=:t", n=db.now() - timedelta(days=1), t=source)
    if input_path == "own-history":
        _turn(client, clean, writer, LLMResult("", [ToolCall("", "note_get", {"note_id": original["id"]})]),
              LLMResult("평가 기록을 확인했어요."))

    db.q("update notes set updated_at=:n where id=:i", n=db.now() - timedelta(days=1), i=original["id"])
    db.q("""insert into notes (user_id, title, content, updated_at)
            select :u, '다른 수업 메모 ' || i, '수업 준비물', :n from generate_series(1, 12) i""", u=db.uid(), n=db.now())
    clean.seen_inputs.clear()
    write_script = []
    if input_path == "chat-recall":
        write_script.append(LLMResult("", [ToolCall("", "chat_recall", {"story": source})]))
    derived_body = "다른 사람의 의견을 존중하는 태도가 돋보였어요."
    write_script += [LLMResult("", [_save(content=derived_body)]), LLMResult(REWRITE)]

    _, done, _ = _turn(client, clean, writer, *write_script)

    last_input = clean.seen_inputs[-1]
    assert f"[note:{original['id']}]" not in last_input[0]["content"]
    assert source_body in json.dumps(last_input, ensure_ascii=False)
    (derived,) = [n for n in _notes(client) if n["title"] == TITLE]
    assert done["text"] == derived["content"] == derived_body
    assert f"[note:{derived['id']}]" in agent.build_prompt(unrelated)[1]

    memory.forget([], "이 이야기는 다른 대화에서 참고하지 마", source)

    probe = ToolCall("lookup-derived", "note_get", {"note_id": derived["id"]})
    result, _ = gateway.call(gateway.Ctx(thread_id=unrelated, call_id=probe.call_id), probe.name, probe.arguments)
    assert result["status"] == "error"
    assert f"[note:{derived['id']}]" not in agent.build_prompt(unrelated)[1]
    shelf = {n["id"]: n["content"] for n in _notes(client)}
    assert shelf[original["id"]] == source_body and shelf[derived["id"]] == derived_body
