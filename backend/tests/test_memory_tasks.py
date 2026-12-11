"""기억 규칙, 작업 카드, 선제 제안 상한."""

import pytest

from app import db, memory, workflows
from app.agent import build_instructions, split_memory_marks
from tests.conftest import new_thread, wait_for


def test_extraction_reads_only_user_messages(clean):
    fake = clean
    tid = new_thread(tainted=True)   # 웹 내용을 읽은 대화: 비서의 말은 추출 재료에서 뺀다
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


def test_assistant_lines_are_context_only_in_clean_threads(clean):
    fake = clean
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'assistant','누구랑 가세요?')", t=tid)
    db.q("insert into messages (thread_id, role, content) values (:t,'user','응, 혼자 가')", t=tid)
    seen = {}
    fake.complete_json = lambda **kw: seen.update(kw) or {"ops": [], "summary": "여행 얘기"}
    memory.extract_from_thread(tid)
    assert "비서(재료 아님" in seen["input"] and "사용자(새 메시지): 응, 혼자 가" in seen["input"]
    assert db.one("select summary from threads where id=:t", t=tid)["summary"] == "여행 얘기"


def test_structured_memories_todo_person_followup():
    from datetime import timedelta

    today = db.now_kst().date()
    t1 = memory.remember("분기 보고서를 내야 한다", "todo", "user_said", None, due=(today + timedelta(days=2)).isoformat())
    memory.remember("세금 신고를 해야 한다", "todo", "user_said", None, due=(today + timedelta(days=9)).isoformat())
    memory.remember("채식주의자다", "person", "user_said", None, person="지수")
    ep = memory.remember("감바스를 만들어 보기로 했다", "episode", "inferred", None, follow_up_on=(today - timedelta(days=1)).isoformat())
    text, ids = memory.context_block()
    assert text.index("분기 보고서") < text.index("세금 신고")            # 마감순
    assert "지수: 채식주의자다" in text and "되물어 볼 일" in text and set(ids) >= {t1["id"], ep["id"]}
    # 끝낸 할 일은 남은 일에서 빠지고, 되물은 일은 다시 묻지 않는다
    memory.complete(t1["id"])
    memory.touch([ep["id"]])
    text, _ = memory.context_block()
    assert "최근에 끝낸 할 일" in text and "되물어 볼 일" not in text
    open_part = text.split("## 최근에 끝낸 할 일")[0]
    assert "분기 보고서" not in open_part.split("## 할 일")[1]


def test_forget_deletes_and_blocks_re_extraction(clean):
    fake = clean
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','전 회사는 한빛소프트였어')", t=tid)
    m = memory.remember("전 회사는 한빛소프트였다", "profile", "inferred", tid)
    assert memory.forget([m["id"]], "전 회사 이름", tid) == 1
    assert db.q("select * from memories") == []
    assert db.one("select private from threads where id=:t", t=tid)["private"] is True
    seen = {}
    db.q("insert into messages (thread_id, role, content) values (:t,'user','그건 잊어 줘')", t=tid)
    fake.complete_json = lambda **kw: seen.update(kw) or {"ops": [], "summary": ""}
    assert memory.extract_from_thread(tid) == []
    assert not seen

    other = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','새 학기 준비를 시작했어')", t=other)
    memory.extract_from_thread(other)
    assert "잊기로 한 것: 전 회사 이름" in seen["input"]
    assert "한빛소프트" not in seen["input"]


@pytest.mark.parametrize("close_source", [True, False], ids=["closed-source", "changed-account-revision"])
def test_forget_during_extraction_discards_all_returned_writes(clean, close_source):
    source, request = new_thread(), new_thread()
    secret = "라온추출검증"
    text = f"{secret} 학생은 발표를 마쳤어" if close_source else "발표 준비를 시작했어"
    db.q("insert into messages (thread_id, role, content) values (:t,'user',:c)", t=source, c=text)
    db.q("update threads set summary='기존 요약', notes='기존 메모', keywords='[\"기존\"]' where id=:t", t=source)
    memory.remember(f"{secret} 학생 기록", "fact", "inferred", None)
    todo = memory.remember("수업 준비물을 사야 한다", "todo", "inferred", None)
    kept = memory.remember("조용한 곳을 좋아한다", "preference", "inferred", None)
    seen = []

    def complete_json(**kwargs):
        assert not db.in_transaction()
        assert secret in kwargs["input"]
        seen.append(True)
        memory.forget([], "학생 이름", request, exact_terms=[secret])
        return {
            "ops": [{"op": "add", "kind": "fact", "content": f"{secret} 학생은 발표를 마쳤다"},
                    {"op": "complete", "target_id": todo["id"]},
                    {"op": "invalidate", "target_id": kept["id"], "reason": "테스트"}],
            "summary": secret, "notes": secret, "keywords": [secret],
        }

    clean.complete_json = complete_json
    assert memory.extract_from_thread(source) == []
    assert seen == [True]
    assert db.one("select closed, extracted_at, summary, notes, keywords from threads where id=:t", t=source) == {
        "closed": close_source, "extracted_at": None, "summary": "기존 요약", "notes": "기존 메모", "keywords": ["기존"],
    }
    remaining = {m["id"]: m for m in memory.active()}
    assert set(remaining) == {todo["id"], kept["id"]}
    assert remaining[todo["id"]]["meta"]["status"] == "open"


def test_private_open_thread_still_extracts_new_messages(clean):
    tid = new_thread()
    db.q("update threads set private=true where id=:t", t=tid)
    db.q("insert into messages (thread_id, role, content) values (:t,'user','다음 주에 시험 감독을 해')", t=tid)
    clean.json_responses.append({"ops": [{"op": "add", "kind": "fact", "content": "다음 주에 시험 감독을 한다"}],
                                 "summary": "시험 감독", "notes": "맥락에 남기지 않을 메모", "keywords": ["감독"]})

    assert [op["op"] for op in memory.extract_from_thread(tid)] == ["add"]
    th = db.one("select closed, extracted_at, notes, keywords from threads where id=:t", t=tid)
    assert not th["closed"] and th["extracted_at"] and th["notes"] is None and th["keywords"] == []


def test_history_replays_tool_results_into_next_turn():
    from app.agent import history, run_turn

    tid = new_thread()
    list(run_turn(tid, "내일 오후 3시에 치과 잡아줘"))
    db.q("insert into messages (thread_id, role, content) values (:t,'user','그거 한 시간 뒤로 옮겨 줘')", t=tid)
    items = history(tid)
    kinds = [i.get("type") or i.get("role") for i in items]
    assert kinds == ["user", "function_call", "function_call_output", "assistant", "user"]
    assert '"id"' in items[2]["output"]   # 일정 id 가 다음 턴에 그대로 보인다


def test_deleted_memory_leaves_no_trace_in_cross_thread_context():
    from app.agent import build_instructions

    src = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','나는 아침 회의를 싫어해')", t=src)
    m = memory.remember("아침 회의를 싫어한다", "preference", "user_said", src)
    used = new_thread()
    db.q("insert into messages (thread_id, role, content, meta) values (:t,'assistant','아침 회의를 싫어하시니 오후로 옮길까요?', cast(:m as jsonb))",
         t=used, m={"used_memories": [{"id": m["id"], "content": m["content"]}]})
    other = new_thread()
    assert "아침 회의" in build_instructions(other)[0]
    assert memory.hard_delete(m["id"])
    assert "아침 회의" not in build_instructions(other)[0]


def test_extraction_cannot_invalidate_a_memory_the_user_just_saved(clean):
    fake = clean
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content, created_at) values (:t,'user','나는 아침 회의를 싫어해. 기억해 줘', :n)", t=tid, n=db.now())
    m = memory.remember("아침 회의를 싫어한다", "preference", "user_said", tid)
    fake.json_responses.append({"ops": [{"op": "invalidate", "kind": "preference", "content": "", "target_id": m["id"], "reason": "중복"}], "summary": ""})
    memory.extract_from_thread(tid)
    assert db.one("select invalidated_at from memories where id=:i", i=m["id"])["invalidated_at"] is None


def test_forget_rewrites_only_the_forgotten_part_and_scrubs_exact_terms():
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','전 회사는 한빛소프트였어')", t=tid)
    mixed = memory.remember("작년에 한빛소프트에서 나와 이직했다", "fact", "inferred", tid)
    stray = memory.remember("한빛소프트 시절 상사와 사이가 나빴다", "fact", "inferred", tid)
    db.q("update threads set summary='한빛소프트 퇴사 이야기' where id=:t", t=tid)
    memory.forget([], "전 회사 이름", tid, rewrites=[{"memory_id": mixed["id"], "content": "작년에 이직했다"}], exact_terms=["한빛소프트"])
    rows = db.q("select content, invalidated_at from memories")     # 무효 줄을 포함해 어디에도 이름이 남지 않는다
    assert [r["content"] for r in rows] == ["작년에 이직했다"] and stray["id"]
    th = db.one("select summary, private from threads where id=:t", t=tid)
    assert th["summary"] is None and th["private"] is True
    saved = db.ukv_get("forget_requests")
    assert saved == ["전 회사 이름"] and "한빛소프트" not in str(saved)        # 무엇을 잊는지 설명만 남고, 지운 낱말은 남지 않는다


def test_similar_inferred_memory_is_not_duplicated_and_upcoming_events_surface():
    from datetime import timedelta

    a = memory.remember("이사 준비로 바쁘며 12월 둘째 주에 짐을 정리해야 한다", "fact", "inferred", None)
    b = memory.remember("이사 준비로 정신이 없으며 12월 둘째 주에 짐을 정리해야 한다", "fact", "inferred", None)
    assert a["id"] == b["id"]
    soon = (db.now_kst().date() + timedelta(days=3)).isoformat()
    memory.remember("대학 동기 현우의 결혼식이 있다", "episode", "inferred", None, event_on=soon)
    text, _ = memory.context_block()
    assert "다가오는 일" in text and "3일 뒤" in text


def test_routine_enabled_after_its_time_waits_until_tomorrow():
    """낮에 '매일 아침 8시'를 켜면 오늘은 건너뛰고 내일 아침에 처음 보낸다. 켜자마자 보내지 않는다."""
    from datetime import timedelta

    started = []
    orig = workflows.start_briefing
    workflows.start_briefing = lambda key: started.append(key)
    try:
        db.q("update routines set enabled=false, last_run_date=null, time_of_day='08:00'")
        db.q("update settings set time_offset_minutes=0")
        now = db.now_kst()
        noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
        db.q("update settings set time_offset_minutes=:o", o=int((noon - now).total_seconds() // 60))
        r = workflows.set_routine(time_of_day="08:00", enabled=True)
        assert r["first_run"] == "내일"
        workflows.scheduler_tick()
        assert started == []                                   # 오늘 정오에는 보내지 않는다
        db.q("update settings set time_offset_minutes = time_offset_minutes + :m", m=int(timedelta(hours=20, minutes=1).total_seconds() // 60))
        workflows.scheduler_tick()
        assert len(started) == 1                               # 내일 08:01 에 보낸다
        # 시각이 아직 안 지났으면 오늘 보낸다
        db.q("update routines set enabled=false")
        assert workflows.set_routine(time_of_day="23:59", enabled=True)["first_run"] == "오늘"
    finally:
        workflows.start_briefing = orig
        db.q("update settings set time_offset_minutes=0")
        db.q("update routines set enabled=false, last_run_date=null, time_of_day='08:00'")
