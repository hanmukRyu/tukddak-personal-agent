"""테스트: 다른 이야기에서 얻은 자료 번호는 원본의 현재 공개 범위를 따른다."""

import json

import pytest

from app import agent, db, gateway, materials, memory, segments, tukddak
from tests.conftest import new_thread
from tests.test_material_privacy import PASTED, message, outputs, ready_material


def _story_with_material():
    source = new_thread(tainted=True)
    attachment = ready_material(PASTED, kind="text")
    materials.attach([attachment], source)
    chip = materials.chip(materials.get(attachment))
    message(source, "user", PASTED, {"attachments": [chip], "pasted_attachment_id": attachment})
    message(source, "assistant", "자료를 받았어요.")
    return source, attachment, chip


def _recall(source, destination):
    message(destination, "user", "앞서 준 자료를 찾아 줘")
    result, _ = gateway.call(gateway.Ctx(thread_id=destination, call_id="chat-recall"), "chat_recall", {"story": source})
    encoded = json.dumps(result, ensure_ascii=False)
    saved = agent._saved_tool_output("chat_recall", "recall", result, encoded)
    message(destination, "assistant", "자료를 찾았어요.", {"items": [
        {"type": "function_call", "call_id": "recall", "name": "chat_recall", "arguments": json.dumps({"story": source})},
        saved,
    ]})
    return encoded


def _read(thread, attachment):
    args = {"attachment_ids": [attachment]}
    return gateway.call(gateway.Ctx(thread_id=thread, call_id="material-read"), "material_text", args)[0]


@pytest.mark.parametrize("closed", [False, True], ids=["private", "closed"])
def test_cached_recall_loses_access_when_source_visibility_changes(closed):
    source, attachment, chip = _story_with_material()
    destination = new_thread()
    pointer = f"자료 #{attachment}"
    assert pointer in _recall(source, destination)
    assert pointer in str(agent.history(destination))

    if closed:
        memory.forget([], "다른 이야기에서 참고하지 마", source)
    else:
        remembered = memory.remember("수요일마다 수업 준비를 한다", "fact", "user_said", source)
        assert memory.hard_delete(remembered["id"])
    assert not segments.story(source, destination)["found"]
    replay = outputs(agent.history(destination))["recall"]
    assert pointer not in str(replay) and "material_text" not in str(replay)
    assert _read(destination, attachment)["status"] == "error"

    assert _read(source, attachment)["status"] == ("error" if closed else "ok")  # 열린 비공개 이야기는 계속 읽는다.
    message(destination, "assistant", "제안한 자료", {"attachments": [chip]})
    assert _read(destination, attachment)["status"] == "error"  # 모델이 만든 메타는 사용자의 재첨부가 아니다.
    message(destination, "user", "이 자료를 다시 보낼게요.", {"attachments": [chip]})
    assert "violet submarine" in _read(destination, attachment)["materials"][0]["text"]
    assert pointer not in str(outputs(agent.history(destination))["recall"])  # 옛 출처는 여전히 비공개다.
    db.q("update threads set private=true, closed=true where id=:i", i=destination)
    assert _read(destination, attachment)["status"] == "error"


def test_deleted_source_attachment_drops_cached_read_instruction():
    source, attachment, _ = _story_with_material()
    destination = new_thread()
    assert f"자료 #{attachment}" in _recall(source, destination)
    assert materials.delete(attachment)

    replay = outputs(agent.history(destination))["recall"]
    assert f"자료 #{attachment}" not in str(replay) and "material_text" not in str(replay)
    assert _read(destination, attachment)["status"] == "error"


def test_previously_read_material_is_not_replayed_after_source_privacy_change():
    source, attachment, _ = _story_with_material()
    destination = new_thread()
    current = _read(destination, attachment)
    assert "violet submarine" in current["materials"][0]["text"]
    saved = agent._saved_tool_output("material_text", "read", current, json.dumps(current, ensure_ascii=False))
    message(destination, "assistant", "자료를 읽었어요.", {"items": [
        {"type": "function_call", "call_id": "read", "name": "material_text", "arguments": "{}"},
        saved,
    ]})

    assert "violet submarine" in str(outputs(agent.history(destination))["read"])
    db.q("update threads set private=true where id=:i", i=source)
    assert outputs(agent.history(destination))["read"]["status"] == "error"
    assert "violet submarine" not in str(agent.history(destination))


def test_legacy_recall_without_structured_material_refs_cannot_replay_pointer():
    source, attachment, _ = _story_with_material()
    destination = new_thread()
    result = segments.story(source, destination)
    assert f"자료 #{attachment}" in result["found"][0]["said"][0]
    result["found"][0].pop("attachment_ids", None)
    encoded = json.dumps(result, ensure_ascii=False)
    assert agent._recall_replay({"output": encoded}, destination)["found"] == []
    cut = encoded.index(f"자료 #{attachment}") + len(f"자료 #{attachment}")
    assert agent._recall_replay({"output": encoded[:cut]}, destination)["found"] == []


def test_long_recall_saves_no_partial_material_reference():
    result = {"status": "ok", "found": [{"said": ["a" * (agent.TOOL_OUTPUT_KEEP * 2)]}]}
    saved = agent._saved_tool_output("chat_recall", "long", result, json.dumps(result))
    assert json.loads(saved["output"])["found"] == []
    assert len(saved["output"]) < agent.TOOL_OUTPUT_KEEP


def test_registration_approved_after_source_is_hidden_never_sends_passage(monkeypatch):
    source, attachment, chip = _story_with_material()
    destination = new_thread()
    reading = materials._tidy({"kind": "passage", "items": [{"passage": PASTED}]})
    db.q("update attachments set reading=cast(:reading as jsonb) where id=:i", reading=reading, i=attachment)
    monkeypatch.setattr(tukddak, "balance", lambda: 1)
    monkeypatch.setattr(tukddak, "ext_by_text", lambda _: [])

    def unexpected_network(*_args):
        pytest.fail("비공개 이야기의 지문을 외부 서비스로 보내면 안 된다.")

    monkeypatch.setattr(tukddak, "analyze_passage", unexpected_network)
    plan = materials.register_plan(destination, {"attachment_ids": [attachment], "thread_id": source})
    assert plan["thread_id"] == destination  # 모델 인자가 승인 출처를 바꿀 수 없다.
    spec = gateway.REGISTRY["tukddak_register_passage"]
    card = gateway.create_approval(gateway.Ctx(thread_id=destination), spec, plan, "T2")

    db.q("update threads set private=true where id=:i", i=source)
    assert gateway.execute_approved(gateway.claim_approval(card["id"]))["status"] == "error"

    message(destination, "user", "이 자료를 다시 보낼게요.", {"attachments": [chip]})
    resent = materials.register_plan(destination, {"attachment_ids": [attachment]})
    new_card = gateway.create_approval(gateway.Ctx(thread_id=destination), spec, resent, "T2")
    assert PASTED[:40] in dict(new_card["rows"])["지문"]
    assert "violet submarine" in materials.register_passages(resent)[0]["text"]
