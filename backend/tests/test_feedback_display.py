"""A student draft shown to the teacher is the same Markdown saved to the note."""

import json

import pytest
from fastapi.testclient import TestClient

from app import db, gateway, main, memory, workflows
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
    assert _parts(msg) == [note["content"], FOLLOWUP]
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


def test_finishes_another_tool_queued_in_the_same_response_before_ending(client, clean):
    card = ToolCall("", "show_card", {
        "title": "수업 순서", "blocks": [{"type": "note", "text": "짝 발표 뒤에 전체 발표"}],
    })
    unused = LLMResult(REWRITE)
    events, _, msg = _turn(client, clean, new_thread(), LLMResult("", [_save(), card]), unused)

    assert [(e["name"], e["status"]) for e in events if e["type"] == "tool"] == [("note_save", "ok"), ("show_card", "ok")]
    assert [p["tool"] for p in msg["meta"]["parts"] if "tool" in p] == [0, 1]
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
