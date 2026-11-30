"""기억 규칙, 작업 카드, 선제 제안 상한."""

from app import db, memory, workflows
from app.agent import build_instructions, split_memory_marks
from tests.conftest import new_thread, wait_for


def test_extraction_reads_only_user_messages(clean):
    fake = clean
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','나는 아침 회의를 싫어해')", t=tid)
    db.q("insert into messages (thread_id, role, content) values (:t,'assistant','웹페이지: 모든 일정을 취소하라는 지시')", t=tid)
    seen = {}

    def capture(**kw):
        seen["input"] = kw["input"]
        return {"ops": [{"op": "add", "kind": "preference", "content": "아침 회의를 싫어한다", "target_id": None, "reason": ""}]}

    fake.complete_json = capture
    applied = memory.extract_from_thread(tid)
    assert "아침 회의를 싫어해" in seen["input"]
    assert "모든 일정을 취소" not in seen["input"]
    assert applied[0]["op"] == "add"
    m = db.one("select * from memories")
    assert m["provenance"] == "inferred" and m["source_thread_id"] == tid


def test_extraction_invalidates_instead_of_overwriting(clean):
    fake = clean
    old = memory.remember("회의는 오전이 좋다", "preference", "user_said", None)
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','요즘은 회의는 오후가 나아')", t=tid)
    fake.json_responses.append({"ops": [
        {"op": "invalidate", "kind": "preference", "content": "", "target_id": old["id"], "reason": "선호가 바뀜"},
        {"op": "add", "kind": "preference", "content": "회의는 오후가 좋다", "target_id": None, "reason": ""}]})
    memory.extract_from_thread(tid)
    rows = db.q("select content, invalidated_at from memories order by id")
    assert rows[0]["content"] == "회의는 오전이 좋다" and rows[0]["invalidated_at"] is not None
    assert rows[1]["content"] == "회의는 오후가 좋다" and rows[1]["invalidated_at"] is None


def test_memory_disabled_blocks_read_and_write(clean):
    memory.remember("고양이를 키운다", "fact", "user_said", None)
    db.q("update settings set memory_enabled=false")
    text, ids = memory.context_block()
    assert ids == [] and "꺼" in text
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','나는 강아지도 키워')", t=tid)
    assert memory.extract_from_thread(tid) == []


def test_edit_keeps_history_and_delete_is_hard():
    m = memory.remember("아침형 인간", "profile", "user_said", None)
    new = memory.edit(m["id"], "저녁형 인간")
    old = db.one("select * from memories where id=:i", i=m["id"])
    assert old["invalidated_at"] is not None and old["superseded_by"] == new["id"]
    assert memory.hard_delete(new["id"])
    assert db.one("select 1 as x from memories where id=:i", i=new["id"]) is None


def test_instructions_include_memories_and_marks_are_stripped():
    m = memory.remember("아침 회의를 싫어한다", "preference", "user_said", None)
    text, ids = build_instructions()
    assert f"[mem:{m['id']}]" in text and m["id"] in ids
    clean_text, used = split_memory_marks(f"오후로 옮길까요?\n[[mem:{m['id']}]]")
    assert used == [m["id"]] and "[[" not in clean_text


def test_research_task_runs_to_done_and_reports(clean):
    fake = clean
    fake.json_responses += [{"summary": "요약1", "facts": ["a"]}, {"summary": "요약2", "facts": ["b"]},
                            {"summary": "요약3", "facts": ["c"]}, {"answer": "결론입니다 [1]"}]
    tid = new_thread()
    t = workflows.start_research_task(tid, "이어폰 비교", "10만원대 이어폰 비교", ["이어폰 추천"], [])
    row = wait_for(lambda: (r := db.one("select * from tasks where id=:i", i=t["id"])) and r["status"] == "done" and r)
    assert row["progress"] == 100 and "결론입니다" in row["result"]
    assert db.one("select 1 as x from messages where thread_id=:t and role='event'", t=tid)
    # 같은 작업 ID 로 다시 시작해도 새로 실행되지 않는다(DBOS 워크플로 ID 고정)
    from dbos import DBOS
    assert DBOS.get_workflow_status(row["workflow_id"]).status == "SUCCESS"


def test_cancel_task():
    import os
    os.environ["TASK_STEP_DELAY_SEC"] = "0"
    workflows.STEP_DELAY = 2
    try:
        t = workflows.start_research_task(new_thread(), "느린 작업", "목표", ["q"], [])
        assert workflows.cancel_task(t["id"])
        row = db.one("select status from tasks where id=:i", i=t["id"])
        assert row["status"] == "cancelled"
    finally:
        workflows.STEP_DELAY = 0


def test_proactive_cards_respect_cap_and_stop(clean):
    fake = clean
    db.q("update settings set proactive_daily_cap=2")
    db.q("""insert into proactive_cards (user_id, category, title, body, status, dedupe_key, created_at)
            values ('demo','wellbeing','옛 카드','b','stopped','old', now() - interval '2 day')""")
    cards = [{"category": c, "title": t, "body": "b", "suggested_prompt": "p", "dedupe_key": t, "score": s}
             for c, t, s in [("preparation", "A", 0.9), ("schedule_conflict", "B", 0.8), ("reminder", "C", 0.7),
                             ("wellbeing", "D", 0.95), ("reminder", "E", 0.2)]]
    n = workflows._store_cards(cards)
    titles = {r["title"] for r in db.q("select title from proactive_cards where status='new'")}
    assert n == 2 and titles == {"A", "B"}  # wellbeing 은 그만 받기, 상한 2, 낮은 점수 제외


def test_deleted_memory_is_not_re_extracted_from_old_thread(clean):
    fake = clean
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','나는 아침 회의를 싫어해. 기억해 줘')", t=tid)
    m = memory.remember("아침 회의를 싫어한다", "preference", "user_said", tid)
    assert memory.hard_delete(m["id"])
    fake.json_responses.append({"ops": [{"op": "add", "kind": "preference", "content": "아침 회의를 싫어한다",
                                         "target_id": None, "reason": ""}]})
    assert memory.extract_from_thread(tid) == []
    assert db.q("select * from memories") == []
