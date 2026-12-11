"""A forgotten note stays on the teacher's shelf, not in the model's context."""

import json

import pytest
from fastapi.testclient import TestClient

from app import agent, db, gateway, main, memory, segments, workflows
from app.llm import LLMResult, ToolCall
from tests.conftest import new_thread


def _tool(thread, name, call, **args):
    return gateway.call(gateway.Ctx(thread_id=thread, call_id=call), name, args)[0]


def _save(thread, call, title, content):
    return _tool(thread, "note_save", call, title=title, content=content)["note_id"]


def _record_tool(thread, name, call, **args):
    result, event = gateway.call(gateway.Ctx(thread_id=thread, call_id=call), name, args)
    assert result["status"] == "ok"
    db.q("insert into messages (thread_id, role, content, meta) values (:t, 'assistant', '메모를 확인했어요.', cast(:meta as jsonb))",
         t=thread, meta=db.jsonb({"tools": [event]}))
    return result


def test_forget_named_student_keeps_document_out_of_unrelated_model_context():
    name = "라온자료검증"
    title = f"{name} 학부모 피드백"
    content = "안녕하세요. 영어 발표를 끝까지 해냈어요."
    source, dest, request = new_thread(), new_thread(), new_thread()
    saved = _save(source, "feedback", title, content)
    # Legacy rows have no originating thread; the matching content still has to be hidden.
    body_only = db.one("insert into notes (user_id, title, content) values (:u, '발표 기록', :c) returning id",
                       u=db.uid(), c=f"{name}의 발표 기록")["id"]
    unrelated = _save(request, "unrelated", "수업 준비물", "종이, 연필")
    with db.acting_as("other-teacher"):
        db.ensure_user(db.uid())
        other_thread = db.one("insert into threads (user_id) values (:u) returning id", u=db.uid())["id"]
        other = _save(other_thread, "other-feedback", title, content)

    assert title in agent.build_prompt(dest, "내일 일정 알려 줘")[1]
    opened = _tool(dest, "note_get", "before-forget", note_id=saved)
    assert opened["note"]["content"] == content

    memory.forget([], "학생 이름", request, exact_terms=[name])

    _, situation, _ = agent.build_prompt(dest, "내일 일정 알려 줘")
    assert name not in situation
    assert f"[note:{body_only}]" not in situation
    assert "수업 준비물" in situation
    for nid in (saved, body_only):
        denied = _tool(dest, "note_get", f"get-hidden-{nid}", note_id=nid)
        assert denied["status"] == "error" and "note" not in denied
    assert _tool(dest, "note_save", "update-hidden", note_id=saved, title="새 제목", content="새 내용")["status"] == "error"
    assert _tool(dest, "note_get", "get-unrelated", note_id=unrelated)["status"] == "ok"

    retried, event = gateway.call(gateway.Ctx(thread_id=source, call_id="feedback"), "note_save",
                                  {"title": title, "content": content})
    assert retried["status"] == "error" and "note_id" not in retried and not event.get("card")
    assert name not in str(event)

    shelf = {n["id"]: n for n in main.notes()}
    assert (shelf[saved]["title"], shelf[saved]["content"]) == (title, content)
    assert not {"context_hidden", "source_thread_id"} & shelf[saved].keys()
    assert body_only in shelf and other not in shelf
    assert db.ukv_get("forget_requests") == ["학생 이름"]
    with db.acting_as("other-teacher"):
        assert _tool(other_thread, "note_get", "get-other", note_id=other)["note"]["title"] == title


@pytest.mark.parametrize("exact_term", [True, False], ids=["exact-term", "source-thread"])
def test_cached_note_read_is_not_replayed_after_forget(exact_term):
    name = "라온자료검증"
    source, dest, request = new_thread(), new_thread(), new_thread()
    args = {"title": f"{name} 학부모 피드백", "content": f"{name}의 발표 기록"}
    saved = _tool(source, "note_save", "feedback", **args)
    save_items = [
        {"type": "function_call", "call_id": "feedback", "name": "note_save", "arguments": db.jsonb(args)},
        agent._saved_tool_output("note_save", "feedback", saved, db.jsonb(saved)),
    ]
    saved_id = saved["note_id"]
    opened = _tool(dest, "note_get", "read-feedback", note_id=saved_id)
    items = [
        {"type": "function_call", "call_id": "read-feedback", "name": "note_get",
         "arguments": db.jsonb({"note_id": saved_id})},
        agent._saved_tool_output("note_get", "read-feedback", opened, db.jsonb(opened)),
    ]
    for thread, tool_items in ((source, save_items), (dest, items)):
        db.q("insert into messages (thread_id, role, content, meta) values (:t, 'assistant', '메모를 확인했어요.', cast(:meta as jsonb))",
             t=thread, meta=db.jsonb({"items": tool_items}))
    assert name in json.dumps(agent.history(dest), ensure_ascii=False)

    if exact_term:
        memory.forget([], f"학생 이름: {name}", request, exact_terms=[name])
        assert name not in str(db.ukv_get("forget_requests"))
    else:
        memory.forget([], "다른 이야기에서 참고하지 마", source)

    assert name not in json.dumps(agent.history(dest), ensure_ascii=False)
    assert name not in json.dumps(agent.history(source), ensure_ascii=False)


def test_forget_thread_hides_its_notes_and_prevents_a_late_save():
    source, unrelated = new_thread(), new_thread()
    saved = _save(source, "feedback", "발표 의견서", "정해진 시간을 다 채웠어요.")
    kept = _save(unrelated, "unrelated", "수업 준비물", "종이, 연필")

    memory.forget([], "다른 이야기에서 참고하지 마", source)

    assert "발표 의견서" not in agent.build_prompt(unrelated)[1]
    assert _tool(unrelated, "note_get", "get-source", note_id=saved)["status"] == "error"
    assert _tool(unrelated, "note_get", "get-kept", note_id=kept)["status"] == "ok"
    late = _tool(source, "note_save", "late-save", title="늦게 도착한 발표 의견서", content="새로 기억시키지 않는다.")
    assert late["status"] == "error"
    assert sorted(n["id"] for n in main.notes()) == [saved, kept]


@pytest.mark.parametrize("forgotten", ["first_writer", "last_writer", "reader"])
def test_forget_thread_follows_note_writes_but_not_reads(forgotten):
    author, editor, reader, dest = (new_thread() for _ in range(4))
    saved = _record_tool(author, "note_save", "initial", title="수업 초안", content="초안")["note_id"]
    title, body = "라온수정검증 피드백", "발표를 끝까지 해냈어요."
    # The latest write is visible before its assistant receipt is persisted.
    assert _tool(editor, "note_save", "revision", note_id=saved, title=title, content=body)["status"] == "ok"
    _record_tool(reader, "note_get", "read", note_id=saved)
    assert title in agent.build_prompt(dest)[1]

    threads = {"first_writer": author, "last_writer": editor, "reader": reader}
    memory.forget([], "다른 이야기에서 참고하지 마", threads[forgotten])

    assert (title in agent.build_prompt(dest)[1]) is (forgotten == "reader")
    looked_up = _tool(dest, "note_get", "after-forget", note_id=saved)
    assert looked_up["status"] == ("ok" if forgotten == "reader" else "error")
    assert main.notes()[0]["content"] == body


def test_forget_thread_uses_saved_receipt_for_legacy_note_without_source():
    source, dest = new_thread(), new_thread()
    title = "예전 항목"
    saved = _record_tool(source, "note_save", "legacy-save", title=title, content="예전 본문")["note_id"]
    db.q("update notes set source_thread_id=null where id=:i", i=saved)
    assert title in agent.build_prompt(dest)[1]

    memory.forget([], "다른 이야기에서 참고하지 마", source)

    assert title not in agent.build_prompt(dest)[1]
    assert _tool(dest, "note_get", "after-forget", note_id=saved)["status"] == "error"
    assert main.notes()[0]["title"] == title


def test_forget_thread_also_closes_stories_that_displayed_its_note():
    source, reader, unrelated = new_thread(), new_thread(), new_thread()
    text = "문장 끝을 천천히 읽는 연습을 했어요."
    saved = _save(source, "feedback", "발표 의견서", text)
    result, event = gateway.call(gateway.Ctx(thread_id=reader, call_id="open"), "note_get", {"note_id": saved})
    assert result["note"]["content"] == text
    db.q("insert into messages (thread_id, role, content, meta) values (:t, 'assistant', :c, cast(:meta as jsonb))",
         t=reader, c=text, meta=db.jsonb({"tools": [event]}))
    assert text in segments.recent_block(segments.recent(unrelated))
    assert segments.story(reader, unrelated)["found"]

    memory.forget([], "다른 이야기에서 참고하지 마", source)

    assert text not in segments.recent_block(segments.recent(unrelated))
    assert not segments.story(reader, unrelated)["found"]
    assert main.notes()[0]["content"] == text


def test_forget_short_term_requests_clarification_without_hiding_anything():
    source, dest = new_thread(), new_thread()
    matched = _save(source, "feedback", "봄 학생 기록", "발표를 끝까지 해냈어요.")
    kept = _save(dest, "unrelated", "봄 학기 준비물", "종이, 연필")

    out = _tool(source, "memory_forget", "unclear", what="학생 이름", exact_terms=["봄"])

    assert out["status"] == "error" and out.get("message")
    assert not db.one("select closed from threads where id=:t", t=source)["closed"]
    assert db.ukv_get("forget_requests", []) == []
    assert _tool(dest, "note_get", "still-matched", note_id=matched)["status"] == "ok"
    assert _tool(dest, "note_get", "still-kept", note_id=kept)["status"] == "ok"


def test_closed_thread_cannot_be_reopened_for_model_input(clean, monkeypatch):
    source = new_thread()
    _save(source, "feedback", "학생 기록", "발표를 끝까지 해냈어요.")
    memory.forget([], "다른 이야기에서 참고하지 마", source)
    model_calls = []
    stream = clean.stream

    def observe(**kwargs):
        model_calls.append(True)
        return stream(**kwargs)

    monkeypatch.setattr(clean, "stream", observe)
    monkeypatch.setattr(workflows, "start_extract", lambda *a: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *a: None)
    client = TestClient(main.app)
    assert client.post("/api/chat", json={"thread_id": source, "text": "다시 이어서"}).status_code == 409
    with pytest.raises(agent.ClosedThread):
        list(agent.run_turn(source, "다시 이어서"))
    with pytest.raises(agent.ClosedThread):
        list(agent.continue_after_approval(source, 1, "note_get", {"note_id": 1}, {"status": "ok"}))
    assert not model_calls


def test_forget_fences_in_flight_answer_before_it_can_enter_recent_context(clean, monkeypatch):
    source, reader, dest = new_thread(), new_thread(), new_thread()
    body = "연습해서 발표를 끝까지 해냈어요."
    saved = _save(source, "feedback", "학생 기록", body)
    clean.script = [LLMResult("", [ToolCall("", "note_get", {"note_id": saved})]), LLMResult(body)]
    monkeypatch.setattr(workflows, "start_extract", lambda *a: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *a: None)
    turn = agent.run_turn(reader, "지난 메모를 읽어 줘")
    assert next(event for event in turn if event["type"] == "text")
    assert body in json.dumps(clean.seen_inputs[-1], ensure_ascii=False)

    memory.forget([], "다른 이야기에서 참고하지 마", source)
    list(turn)

    assert body not in segments.recent_block(segments.recent(dest))
    assert not segments.story(reader, dest)["found"]


def test_forget_cascades_to_notes_saved_before_reader_replies():
    source, first_writer, next_writer, dest = (new_thread() for _ in range(4))
    original = _save(source, "feedback", "라온연쇄검증 피드백", "발표를 완주했어요.")

    def derive(thread, from_note, title):
        # The user message exists, but the assistant has not persisted a reply or tool card yet.
        db.q("insert into messages (thread_id, role, content) values (:t,'user','이 내용으로 새 메모를 만들어 줘')", t=thread)
        out, _ = gateway.call(gateway.Ctx(thread_id=thread, call_id="derive", note_context_ids={from_note}),
                              "note_save", {"title": title, "content": "준비한 내용을 끝까지 전했어요."})
        assert out["status"] == "ok"
        return out["note_id"]

    first = derive(first_writer, original, "발표 정리")
    second = derive(next_writer, first, "나중에 참고할 기록")
    kept = _save(first_writer, "independent", "장보기 목록", "우유, 두부")
    assert "나중에 참고할 기록" in agent.build_prompt(dest)[1]

    memory.forget([], "다른 이야기에서 참고하지 마", source)

    for name, nid in (("source", original), ("first", first), ("second", second)):
        assert _tool(dest, "note_get", f"get-{name}", note_id=nid)["status"] == "error"
        assert f"[note:{nid}]" not in agent.build_prompt(dest)[1]
    assert _tool(dest, "note_get", "get-independent", note_id=kept)["note"]["title"] == "장보기 목록"
    assert {n["id"] for n in main.notes()} == {original, first, second, kept}
    assert all(db.one("select closed from threads where id=:t", t=t)["closed"] for t in (first_writer, next_writer))


def test_forget_matches_note_terms_literally_and_case_insensitively():
    source, request, dest = new_thread(), new_thread(), new_thread()
    matched = _save(source, "literal", "학생 기록", "검증 문자: Ra_on%77")
    kept = _save(source, "nearby", "다른 기록", "검증 문자: RaXonY77")

    memory.forget([], "학생 기록의 검증 문자", request, exact_terms=["ra_on%77"])

    assert _tool(dest, "note_get", "get-literal", note_id=matched)["status"] == "error"
    assert _tool(dest, "note_get", "get-nearby", note_id=kept)["status"] == "ok"


def test_forget_closes_reader_that_only_used_the_note_index(clean, monkeypatch):
    source, reader, dest = new_thread(), new_thread(), new_thread()
    title = "라온색인검증 발표 피드백"
    nid = _save(source, "feedback", title, "발표를 끝까지 해냈어요.")
    monkeypatch.setattr(workflows, "start_extract", lambda *a: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *a: None)
    clean.script = [LLMResult(f"저장된 메모는 {title}예요.")]
    done = list(agent.run_turn(reader, "저장된 메모 제목 알려 줘"))[-1]
    msg = db.one("select meta from messages where id=:i", i=done["message_id"])
    assert msg["meta"]["note_context_ids"] == [nid]
    memory.forget([], "이 이야기는 다른 대화에서 참고하지 마", source)
    assert db.one("select closed from threads where id=:i", i=reader)["closed"]
    assert title not in segments.recent_block(segments.recent(dest))
    assert not segments.story(reader, dest)["found"]


def test_note_marker_in_user_owned_title_is_not_a_dependency(clean, monkeypatch):
    source, reader = new_thread(), new_thread()
    nid = _save(source, "feedback", "문자 그대로 [note:999999]", "표기 방법을 적었어요.")
    monkeypatch.setattr(workflows, "start_extract", lambda *a: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *a: None)
    clean.script = [LLMResult("알겠어요.")]
    done = list(agent.run_turn(reader, "안녕"))[-1]
    assert not db.one("select closed from threads where id=:i", i=reader)["closed"]
    msg = db.one("select meta from messages where id=:i", i=done["message_id"])
    assert msg["meta"]["note_context_ids"] == [nid]


def test_persona_prompt_refresh_accumulates_new_note_dependencies(clean, monkeypatch):
    source, reader = new_thread(), new_thread()
    saved = []
    spec = gateway.REGISTRY["persona_update"]
    original = spec.handler
    def change(ctx, args):
        saved.append(_save(source, "new-feedback", "새로 들어온 학생 메모", "발표 기록"))
        return original(ctx, args)
    monkeypatch.setattr(spec, "handler", change)
    monkeypatch.setattr(workflows, "start_extract", lambda *a: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *a: None)
    clean.script = [LLMResult("", [ToolCall("", "persona_update", {"name": "도담"})]), LLMResult("새로 들어온 학생 메모가 있어요.")]
    done = list(agent.run_turn(reader, "이름을 도담으로 바꿔 줘"))[-1]
    msg = db.one("select meta from messages where id=:i", i=done["message_id"])
    assert saved and msg["meta"]["note_context_ids"] == saved
    memory.forget([], "이 이야기는 다른 대화에서 참고하지 마", source)
    assert db.one("select closed from threads where id=:i", i=reader)["closed"]
