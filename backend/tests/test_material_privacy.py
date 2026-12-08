"""첨부를 읽고 지운 뒤의 대화 재생과, 자료를 개인 기억에서 제외하는 경계."""

import json
from datetime import timedelta

import pytest

from app import agent, db, llm, materials, memory, workflows
from tests.conftest import new_thread

PASTED = (
    "I am the fictional owner of a violet submarine and this sentence belongs to the passage. "
    "Readers sometimes confuse the voice of a character with the perspective of a writer. "
    "The document that follows asks readers to notice which information the narrator can know. "
    "A careful reader distinguishes these claims from facts about the person who sent the document. "
    "Each paragraph follows a convention used to establish a particular point of view in a story."
)


@pytest.fixture(autouse=True)
def disable_background(monkeypatch):
    # 기억 추출을 개별 테스트에서 직접 실행해 모델 입력을 검증한다.
    monkeypatch.setattr(workflows, "start_extract", lambda *args: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *args: None)


def ready_material(text, *, name="수업 자료", kind="pdf", user="demo"):
    reading = materials._tidy({"kind": "other", "other_text": text})
    return db.one(
        """insert into attachments (user_id, kind, name, mime, size, sha, status, reading)
           values (:u,:k,:n,'text/plain',0,'test','ready',cast(:r as jsonb)) returning id""",
        u=user, k=kind, n=name, r=reading,
    )["id"]


def message(thread, role, content, meta=None):
    return db.one(
        """insert into messages (thread_id, role, content, meta) values (:t,:r,:c,cast(:m as jsonb))
           returning created_at""",
        t=thread, r=role, c=content, m=meta or {},
    )["created_at"]


def tool_pair(name, call_id, output):
    return [
        {"type": "function_call", "call_id": call_id, "name": name, "arguments": "{}"},
        {"type": "function_call_output", "call_id": call_id, "output": output},
    ]


def outputs(items):
    return {i["call_id"]: json.loads(i["output"]) for i in items if i.get("type") == "function_call_output"}


@pytest.mark.parametrize("url_chars", [20, 850, 5000])
def test_web_search_miss_keeps_valid_bounded_json_and_is_not_a_lost_attachment(url_chars):
    result = {"status": "ok", "found": False, "untrusted": True,
              "searched": ["비상 영어Ⅰ 4과 본문"],
              "tried": [{"url": f"https://example.com/{i}/" + "a" * url_chars, "why": "소개글만 읽혔다"} for i in range(3)],
              "other_results": ["https://example.com/other"], "message": "찾아본 것을 말하고 파일을 부탁한다. 같은 것을 다시 찾지 않는다."}
    encoded = json.dumps(result, ensure_ascii=False)
    saved = agent._saved_tool_output("material_find_on_web", "miss", result, encoded)
    assert len(saved["output"]) <= agent.TOOL_OUTPUT_KEEP
    kept = json.loads(saved["output"])
    assert kept["found"] is False and kept["status"] == "ok" and kept["untrusted"]
    assert kept["searched"] == result["searched"] and kept["message"] == result["message"]
    # 길이가 넘으면 항목을 통째로 덜 남긴다. 잘린 URL을 다음 후보처럼 보여 주지 않는다.
    assert all(item in result["tried"] for item in kept["tried"])
    if len(encoded) > agent.TOOL_OUTPUT_KEEP:
        assert kept["history_truncated"] is True
    else:
        assert kept == result
    replay = outputs(agent._replay_tool_items([
        {"type": "function_call", "call_id": "miss", "name": "material_find_on_web", "arguments": "{}"}, saved,
    ]))["miss"]
    assert replay == kept


def test_file_only_candidate_replays_without_an_attachment():
    result = {"status": "ok", "inspect_only": True, "files_only": True, "untrusted": True,
              "english_passages": 0, "files": ["4과 본문.pdf"], "files_note": "같은 주소에서 본문 파일을 읽는다."}
    saved = agent._saved_tool_output("material_open_url", "files", result, json.dumps(result, ensure_ascii=False))
    replay = outputs(agent._replay_tool_items([
        {"type": "function_call", "call_id": "files", "name": "material_open_url", "arguments": "{}"}, saved,
    ]))["files"]
    assert replay == result and saved["material_refs"] == []


def test_material_text_replays_only_live_references_without_storing_transcript(clean):
    tid = new_thread()
    gone_text = "지운 자료의 문장 4696"
    kept_text = "계속 쓸 자료의 문장 6605"
    gone, kept = ready_material(gone_text), ready_material(kept_text)
    clean.script.extend([
        llm.LLMResult("", [llm.ToolCall("read", "material_text", {})]),
        llm.LLMResult("두 자료를 읽었어요."),
    ])

    list(agent.run_turn(tid, "자료를 읽어 줘", [gone, kept]))
    current = outputs(clean.seen_inputs[1])["read"]
    assert [m["text"] for m in current["materials"]] == [gone_text, kept_text]
    assert current["untrusted"]
    stored = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)["meta"]
    assert gone_text not in json.dumps(stored, ensure_ascii=False)
    assert kept_text not in json.dumps(stored, ensure_ascii=False)
    assert outputs(agent.history(tid))["read"] == current

    assert materials.delete(gone)
    clean.script.append(llm.LLMResult("남은 자료를 참고했어요."))
    list(agent.run_turn(tid, "남은 자료는?"))
    replay = outputs(clean.seen_inputs[-1])["read"]
    assert replay["untrusted"]
    assert [(m["id"], m["text"]) for m in replay["materials"]] == [(kept, kept_text)]
    assert gone_text not in str(clean.seen_inputs[-1])
    assert "두 자료를 읽었어요." in str(clean.seen_inputs[-1])
    assert materials.delete(kept)
    assert outputs(agent.history(tid))["read"]["status"] == "error"


def test_legacy_tool_replay_never_trusts_plaintext_even_if_list_is_clipped():
    tid = new_thread()
    deleted = ready_material("지운 자료")
    live = ready_material("현재 보관 중인 원문")
    db.ensure_user("another-teacher")
    foreign = ready_material("다른 선생님의 원문", user="another-teacher")
    assert materials.delete(deleted)
    legacy = {"status": "ok", "untrusted": True, "materials": [
        {"id": deleted, "text": "지운 전사 원문"},
        {"id": live, "text": "이전 전사 원문"},
        {"id": foreign, "text": "다른 선생님의 전사 원문"},
    ]}
    unlinked = {"status": "ok", "materials": [{"text": "연결을 알 수 없는 전사 원문"}]}
    message(tid, "assistant", "기존 답변", {"items":
        tool_pair("material_text", "legacy", json.dumps(legacy, ensure_ascii=False))
        + tool_pair("material_text", "clipped", '{"materials":[{"text":"잘린 전사 원문')
        + tool_pair("material_text", "unlinked", json.dumps(unlinked, ensure_ascii=False))
        + tool_pair("calendar_list", "calendar", '{"events":[{"id":"exact-event-id"}]}')
        + [{"type": "function_call_output", "call_id": "orphan", "output": "호출을 알 수 없는 원문"}]
        + [{"type": "function_call_output", "output": "호출 번호가 없는 원문"}]
    })

    history = agent.history(tid)
    replay = outputs(history)
    assert replay["legacy"]["materials"] == [{"id": live, "name": "수업 자료", "text": "현재 보관 중인 원문"}]
    assert replay["legacy"]["untrusted"]
    assert replay["clipped"]["status"] == replay["unlinked"]["status"] == "error"
    assert "orphan" not in replay
    assert replay["calendar"]["events"][0]["id"] == "exact-event-id"
    assert history[-1]["content"] == "기존 답변"


def test_url_digest_is_replayed_by_reference_then_removed(clean, monkeypatch):
    tid = new_thread()
    passage = "웹페이지에서 옮겨 적은 문장 3237"
    attachment = ready_material(passage, kind="url")
    monkeypatch.setattr(materials, "from_url", lambda url: {"page": None, "chip": {"id": attachment}})
    clean.script.extend([
        llm.LLMResult("", [llm.ToolCall("open", "material_open_url", {"url": "https://example.com/material"})]),
        llm.LLMResult("웹페이지를 읽었어요."),
    ])

    list(agent.run_turn(tid, "이 웹페이지를 읽어 줘"))
    assert passage in outputs(clean.seen_inputs[1])["open"]["material"]
    stored = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)["meta"]
    assert passage not in json.dumps(stored, ensure_ascii=False)
    assert passage in outputs(agent.history(tid))["open"]["material"]
    assert materials.delete(attachment)
    replay = outputs(agent.history(tid))["open"]
    assert replay["status"] == "error"
    assert passage not in str(replay)


def test_recognized_paste_is_not_a_memory_source_but_teacher_messages_still_are(clean):
    tid = new_thread()
    assert materials.pasted_passage(PASTED)
    clean.script.extend([llm.LLMResult("자료를 받았어요."), llm.LLMResult("확인했어요.")])
    list(agent.run_turn(tid, PASTED + "\n\n이 지문을 읽어 줘"))
    assert "이 지문을 읽어 줘" in str(clean.seen_inputs[0])
    upload = ready_material("교사가 별도로 올린 수업 자료")
    list(agent.run_turn(tid, "저는 매주 수요일에 영어 수업을 해요.", [upload]))

    def capture(**kw):
        assert "violet submarine" not in kw["input"]
        assert "사용자(새 메시지): 저는 매주 수요일에 영어 수업을 해요." in kw["input"]
        return {"ops": [{"op": "add", "content": "매주 수요일에 영어 수업을 한다.", "kind": "profile"}]}

    clean.complete_json = capture
    assert len(memory.extract_from_thread(tid)) == 1
    assert [m["content"] for m in memory.active()] == ["매주 수요일에 영어 수업을 한다."]


def test_legacy_pasted_message_is_excluded_also_when_it_is_old_or_deleted(clean):
    tid = new_thread(tainted=True)
    pasted = ready_material(PASTED, kind="text", name="붙여 넣은 글")
    written = message(tid, "user", PASTED, {"attachments": [materials.chip(materials.get(pasted))]})
    db.q("update threads set extracted_at=:at where id=:t", at=written + timedelta(microseconds=1), t=tid)
    assert materials.delete(pasted)
    message(tid, "user", "저는 영어 교사예요.")

    def capture(**kw):
        assert "violet submarine" not in kw["input"]
        assert "사용자(새 메시지): 저는 영어 교사예요." in kw["input"]
        return {"ops": []}

    clean.complete_json = capture
    assert memory.extract_from_thread(tid) == []
    history = str(agent.history(tid))
    assert "violet submarine" not in history
    assert "저는 영어 교사예요." in history


def test_only_pasted_material_does_not_call_memory_model_or_replace_summary(clean):
    tid = new_thread(tainted=True)
    db.q("update threads set summary='기존 대화 요약' where id=:t", t=tid)
    pasted = ready_material(PASTED, kind="text", name="붙여 넣은 글")
    written = message(tid, "user", PASTED, {"pasted_attachment_id": pasted})

    def must_not_run(**kw):
        pytest.fail("인용된 자료만 있는 대화가 기억 모델에 전달됐어요.")

    clean.complete_json = must_not_run
    assert memory.extract_from_thread(tid) == []
    assert db.one("select extracted_at, summary from threads where id=:t", t=tid) == {
        "extracted_at": written, "summary": "기존 대화 요약",
    }


def test_other_stories_context_does_not_replay_deleted_paste_or_its_title():
    tid = agent.ensure_thread(None, PASTED)
    pasted = ready_material(PASTED, kind="text", name="붙여 넣은 글")
    message(tid, "user", PASTED, {"attachments": [materials.chip(materials.get(pasted))]})
    message(tid, "assistant", "붙여 넣은 자료를 읽었어요.")
    assert materials.delete(pasted)

    instructions, _ = agent.build_instructions(new_thread())
    assert PASTED[:30] not in instructions
    assert "violet submarine" not in instructions
    # 다른 이야기는 한 줄로만 실린다(그 이야기의 대화를 그대로 옮기지 않는다)
    assert "자료를 보낸 이야기" in instructions and "붙여 넣은 자료를 읽었어요." not in instructions


def test_delete_scrubs_legacy_transcripts_at_rest_but_keeps_surviving_references():
    tid, alternate_thread = new_thread(), new_thread()
    deleted, live = ready_material("지운 원문 22"), ready_material("남은 원문 33")
    materials.attach([deleted, live], tid)
    legacy = json.dumps({"status": "ok", "materials": [
        {"id": deleted, "text": "지운 원문 22"}, {"id": live, "text": "남은 원문 33"},
    ]}, ensure_ascii=False)
    url = json.dumps({"status": "ok", "attachment_id": deleted, "material": "웹 원문 요약 44"}, ensure_ascii=False)
    related = tool_pair("material_text", "legacy", legacy)
    related += tool_pair("material_open_url", "url", url)
    related += tool_pair("material_text", "clipped", '{"materials":[{"text":"잘린 미확인 원문 55')
    related += tool_pair("material_open_url", "waiting", '{"status":"approval_required","approval_id":7}')      # 확인 카드에서 멈춘 읽기: 지울 글이 없다
    related += tool_pair("calendar_list", "calendar", '{"events":[{"id":"keep-this-event"}]}')
    # ID를 명시해 다른 대화에서 읽은 경우도 있으며, 상관없는 채팅/일정 내역은 남아야 한다.
    message(alternate_thread, "assistant", "원래 답변을 보존한다.", {"items": related, "parts": [{"text": "원래 답변을 보존한다."}]})
    db.ensure_user("another-teacher")
    with db.acting_as("another-teacher"):
        their_thread = db.one("insert into threads (user_id, title) values (:u,'별도 대화') returning id", u=db.uid())["id"]
        message(their_thread, "assistant", "다른 계정의 대화", {"items": tool_pair("material_text", "clipped", '{"materials":[{"text":"다른 계정 기록 66')})

    assert materials.delete(deleted)

    stored = db.one("select content, meta from messages where thread_id=:t", t=alternate_thread)
    meta = stored["meta"]
    assert stored["content"] == meta["parts"][0]["text"] == "원래 답변을 보존한다."
    serialized = json.dumps(meta, ensure_ascii=False)
    assert all(raw not in serialized for raw in ("지운 원문 22", "남은 원문 33", "웹 원문 요약 44", "잘린 미확인 원문 55"))
    replay = outputs(agent.history(alternate_thread))
    assert replay["legacy"]["materials"] == [{"id": live, "name": "수업 자료", "text": "남은 원문 33"}]
    assert replay["url"]["status"] == replay["clipped"]["status"] == "error"
    assert replay["waiting"] == {"status": "approval_required", "approval_id": 7}      # 다른 자료를 지워도 기다리던 읽기가 오류로 바뀌지 않는다
    assert replay["calendar"]["events"][0]["id"] == "keep-this-event"
    other = db.one("select meta from messages where thread_id=:t", t=their_thread)["meta"]
    assert "다른 계정 기록 66" in other["items"][1]["output"]


@pytest.mark.parametrize("legacy", [False, True])
def test_source_replay_keeps_verified_result_without_attachment_excerpts(clean, monkeypatch, legacy):
    tid, historical_thread = new_thread(), new_thread()
    body = "Violet submarine is the private text at the beginning of a long passage. " + PASTED
    hint = "인쇄된 원본 비공개 메모 212"
    label = "2026년 9월 고2 모의고사 30번"
    ref = "q:2-2026-9-30"
    attachment = ready_material(body)
    reading = materials._tidy({"kind": "passage", "source_hint": hint, "items": [{"number": "30", "passage": body}]})
    db.q("update attachments set reading=cast(:r as jsonb) where id=:i", r=reading, i=attachment)
    monkeypatch.setattr(materials, "match_tukddak", lambda passage: {"same": True, "label": label, "ref": ref})
    clean.script.extend([
        llm.LLMResult("", [llm.ToolCall("source", "material_find_source", {})]),
        llm.LLMResult("출처를 찾았어요."),
    ])

    events = list(agent.run_turn(tid, "출처가 어디야?", [attachment]))
    result = outputs(clean.seen_inputs[1])["source"]
    assert "Violet submarine" in result["results"][0]["first_words"]
    assert hint in result["printed_on_material"]
    card = next(e["card"] for e in events if e.get("name") == "material_find_source" and e["type"] == "tool")
    assert card["rows"] == [["30번", label]]
    if legacy:
        # 과거 구현은 출처를 찾은 대화와 첨부의 관계를 도구 결과 안에 기록하지 않았다.
        message(historical_thread, "assistant", "출처를 찾았어요.", {"items":
            tool_pair("material_find_source", "source", json.dumps(result, ensure_ascii=False))
            + tool_pair("material_find_source", "clipped", '{"results":[{"first_words":"잘린 이전 발췌 214')
        })
        tid = historical_thread
        prior = outputs(agent.history(tid))
        assert "first_words" not in prior["source"]["results"][0]
        assert "printed_on_material" not in prior["source"]
        assert prior["clipped"]["status"] == "error"
    else:
        before = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)["meta"]
        assert all(raw not in json.dumps(before, ensure_ascii=False) for raw in ("Violet submarine", hint))

    assert materials.delete(attachment)

    replay_items = agent.history(tid)
    replay = outputs([i for i in replay_items if i.get("call_id") == "source"])["source"]
    assert replay["refs"] == [ref]
    assert replay["results"][0]["source"] == label
    assert replay["results"][0]["status"] == "confirmed"
    assert "first_words" not in replay["results"][0] and "printed_on_material" not in replay
    meta = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)["meta"]
    assert all(raw not in json.dumps(meta, ensure_ascii=False) for raw in ("Violet submarine", hint, "잘린 이전 발췌 214"))
    if legacy:
        assert outputs(replay_items)["clipped"]["status"] == "error"
    else:
        assert meta["tools"][0]["card"] == card
