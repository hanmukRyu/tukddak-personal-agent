"""다른 이야기에서 준 자료를 다시 읽는 길.

붙여 넣은 지문과 보낸 자료의 내용은 대화를 옮겨 적는 곳(다른 이야기의 최근 대화, chat_recall)에 싣지 않는다. 지운 자료가 되살아나지 않게 하고,
자료 안의 글이 신뢰 표시 없이 다른 이야기로 건너가지 않게 하려는 것이다. 그 대신 자료의 번호를 적는다. 번호가 없으면 비서는 그 자료를 읽을 길이 없다
(material_text 는 번호를 주지 않으면 지금 이야기의 자료만 찾는다). 2026-12-11 stage: 다른 이야기에서 "처음에 준 지문의 첫 문장"을 묻자 확인할 수 없다며 다시 보내 달라고 했다.
"""

import pytest

from app import db, gateway, materials, segments, workflows
from tests.conftest import new_thread
from tests.test_material_privacy import PASTED, message, ready_material


@pytest.fixture(autouse=True)
def disable_background(monkeypatch):
    monkeypatch.setattr(workflows, "start_extract", lambda *args: None)
    monkeypatch.setattr(workflows, "start_previews", lambda *args: None)


def pasted_story() -> tuple[int, int]:
    """지문을 붙여 넣고 답을 받은 이야기. (이야기, 자료 번호)"""
    tid = new_thread(tainted=True)
    att = ready_material(PASTED, kind="text", name="붙여 넣은 글")
    materials.attach([att], tid)
    message(tid, "user", PASTED, {"attachments": [materials.chip(materials.get(att))], "pasted_attachment_id": att})
    message(tid, "assistant", "수업 계획안을 만들었어요.")
    return tid, att


def test_story_points_to_the_pasted_material_by_number():
    tid, att = pasted_story()
    said = "\n".join(segments.story(tid, new_thread())["found"][0]["said"])
    assert f"자료 #{att}" in said and "material_text" in said
    assert "violet submarine" not in said      # 내용은 싣지 않는다


def test_recall_by_words_points_to_the_pasted_material_by_number():
    tid, att = pasted_story()
    found = segments.recall("violet submarine 지문", new_thread())["found"]
    said = "\n".join(line for f in found for line in f["said"])
    assert f"자료 #{att}" in said and "violet submarine" not in said


def test_recent_talk_points_to_the_pasted_material_by_number():
    tid, att = pasted_story()
    block = segments.recent_block(segments.recent(new_thread()))
    assert f"자료 #{att}" in block and "violet submarine" not in block


def test_sent_file_is_pointed_to_by_number():
    tid = new_thread(tainted=True)
    att = ready_material("남은 원문 33")
    materials.attach([att], tid)
    message(tid, "user", "이 자료로 워크시트 만들어 줘", {"attachments": [materials.chip(materials.get(att))]})
    message(tid, "assistant", "워크시트를 만들었어요.")
    other = new_thread()
    said = "\n".join(segments.story(tid, other)["found"][0]["said"])
    block = segments.recent_block(segments.recent(other))
    assert f"자료 #{att}" in said and "이 자료로 워크시트 만들어 줘" in said and "남은 원문 33" not in said
    assert f"자료 #{att}" in block and "남은 원문 33" not in block


def test_deleted_material_is_not_pointed_to():
    tid, att = pasted_story()
    assert materials.delete(att)
    other = new_thread()
    said = "\n".join(segments.story(tid, other)["found"][0]["said"])
    block = segments.recent_block(segments.recent(other))
    assert "자료 #" not in said and "자료 #" not in block and "material_text" not in said + block
    assert "violet submarine" not in said and "violet submarine" not in block


def test_router_input_keeps_no_material_numbers():
    tid, att = pasted_story()
    row = db.one("select id, thread_id, role, content, meta from messages where thread_id=:t and role='user'", t=tid)
    assert segments._speaker(row, True) == "선생님: (지문을 붙여 넣음)"


def test_material_text_reads_another_storys_material_by_number():
    tid, att = pasted_story()
    here = new_thread()
    missing, _ = gateway.call(gateway.Ctx(thread_id=here, call_id="a"), "material_text", {})
    assert missing["status"] == "error"      # 번호를 주지 않으면 지금 이야기의 자료만 찾는다
    out, _ = gateway.call(gateway.Ctx(thread_id=here, call_id="b"), "material_text", {"attachment_ids": [att]})
    assert out["status"] == "ok" and out["untrusted"] is True
    assert "violet submarine" in out["materials"][0]["text"]


@pytest.mark.parametrize("clip", [segments.RECALL_LINE, segments.STORY_LINE])
@pytest.mark.parametrize("extra", [0, 100])
def test_recall_never_clips_material_ids(monkeypatch, clip, extra):
    reference = "자료 #12345, #67890 · 내용은 material_text 의 attachment_ids 에 이 번호를 넣어 읽는다"
    monkeypatch.setattr(segments, "_sent", lambda *args, **kwargs: reference)
    row = {"id": 1, "role": "user", "content": "가" * (clip - 14 + extra), "meta": {}, "created_at": db.now()}
    line = segments._recall_line(row, clip)
    assert reference in line
    assert "가" * min(len(row["content"]), clip) in line


def test_recent_batches_lightweight_material_lookup_once(monkeypatch):
    tid, att = pasted_story()
    for _ in range(9):
        message(tid, "user", PASTED, {"pasted_attachment_id": att})
    other = new_thread()
    original, queries = db.q, []

    def tracked(sql, **params):
        if "from attachments" in sql.lower():
            queries.append(sql)
        return original(sql, **params)

    monkeypatch.setattr(db, "q", tracked)
    block = segments.recent_block(segments.recent(other))
    assert f"자료 #{att}" in block
    assert len(queries) == 1
    assert "reading" not in queries[0].lower()
