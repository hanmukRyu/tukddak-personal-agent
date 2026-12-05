"""채팅의 순서: 선생님의 말은 서버에 닿은 때의 자리에 선다. 그 뒤에 끝난 일의 알림은 그 말 아래에 온다.

2026-12-05 stage 에서 있었던 일. 선생님이 자료함에 넣기를 승인하고("다 되면 여기서 알려 드릴게요") 곧바로 다른 것을 물었는데,
다 됐다는 알림이 그 질문 위에 끼어들어 선생님은 끝난 줄을 몰랐다.
- 선생님의 말은 받은 즉시 적히지 않았다. 어느 이야기인지 가리고(작은 모델, 최대 8초), 돌고 있는 기억 정리를 기다리고(최대 12초),
  보낸 자료를 다 읽은 뒤에야 번호를 받았다. 그 사이에 끝난 일의 알림이 더 앞 번호를 받았고, 화면은 번호순으로 그린다.
- 화면은 답을 받는 동안 채팅을 새로 읽지 않았다. 그래서 알림은 답이 끝난 뒤에야, 그것도 질문 위에 나타났다.
"""

import json
import time

from app import db, segments, starter, workflows
from tests.test_single_chat import chat  # noqa: F401


def finish_a_job(tid: int) -> None:
    """뒤에서 돌던 일이 지금 끝났다: 앱이 대화에 알림을 남긴다(자료함에 넣기가 끝났을 때 남는 두 줄)."""
    workflows.add_event_message(tid, "승인한 작업을 실행했어요: 뚝딱 자료함에 넣기: SBS NEWS", {"kind": "approval_done", "approval_id": 34, "ok": True, "done_text": "자료함에 넣었어요"})
    workflows.add_event_message(tid, "뚝딱 자료함에 'SBS NEWS' 묶음으로 지문 1개를 넣었어요.", {"kind": "registered", "headline": "뚝딱 자료함에 'SBS NEWS' 묶음으로 지문 1개를 넣었어요."})


def shown(client) -> list[tuple[str, str]]:
    return [(m["role"], m["meta"].get("kind") or m["content"][:12]) for m in client.get("/api/chat/messages").json()["messages"]]


def test_a_job_that_finishes_while_the_message_is_being_taken_in_lands_below_it(chat, monkeypatch):  # noqa: F811
    tid = chat.say("이 지문 자료함에 넣어 줘")["thread"]
    wait = workflows.wait_for_extractions

    def job_finishes_meanwhile(exclude_thread=None, timeout: float = 15.0) -> None:      # 선생님의 말을 받아 답을 준비하는 동안 일이 끝난다
        monkeypatch.setattr(workflows, "wait_for_extractions", wait)
        finish_a_job(tid)
        wait(exclude_thread, timeout)

    monkeypatch.setattr(workflows, "wait_for_extractions", job_finishes_meanwhile)
    said = chat.say("지금 미국 쪽 최근 정치 이슈가 어떻게 돼?", to=tid)
    assert shown(chat.client)[-4:] == [("user", "지금 미국 쪽 최근 정"), ("event", "approval_done"), ("event", "registered"), ("assistant", shown(chat.client)[-1][1])]
    # 모델에게는 선생님의 말이 맨 끝이다(끝이 알림이면 질문 대신 알림에 답한다)
    assert said["input"].rindex("자료함에 넣기: SBS NEWS") < said["input"].rindex("미국 쪽 최근 정치 이슈")
    # 화면은 그 말의 번호를 답이 시작될 때 받는다(답을 받는 동안 온 알림을 그 말 아래에 세우는 데 쓴다)
    mine = db.one("select id, created_at from messages where thread_id=:t and role='user' order by id desc limit 1", t=tid)
    assert said["events"][0]["message_id"] == mine["id"]
    done = db.one("select created_at from messages where thread_id=:t and meta->>'kind'='approval_done'", t=tid)
    assert mine["created_at"] <= done["created_at"]      # 적힌 때도 받은 때다


def test_a_job_that_finishes_while_the_story_is_being_picked_lands_below_too(chat, monkeypatch):  # noqa: F811
    tid = chat.say("이 지문 자료함에 넣어 줘")["thread"]
    route = segments.route

    def job_finishes_meanwhile(text: str, files: int = 0) -> dict:
        finish_a_job(tid)
        return route(text, files)

    monkeypatch.setattr(segments, "route", job_finishes_meanwhile)
    chat.say("지금 미국 쪽 최근 정치 이슈가 어떻게 돼?", to=tid)
    assert [k for _, k in shown(chat.client)[-4:-1]] == ["지금 미국 쪽 최근 정", "approval_done", "registered"]


def test_the_first_word_the_teacher_answered_still_stands_above_the_answer(chat, monkeypatch):  # noqa: F811
    """뚝딱이 먼저 건넨 한마디에 답했으면 그 한마디가 선생님의 답 위에 남는다(선생님의 말이 번호를 먼저 받아도 순서가 바뀌지 않는다)."""
    monkeypatch.setattr(starter, "ENABLED", True)
    db.ukv_set("starter:said", {"leads": {"7": {"text": "어제 만든 변형문제를 PDF 로 받아 둘까요?", "at": time.time()}}})
    r = chat.client.post("/api/chat", json={"text": "응, 받아 줘", "first_screen": {"lead": 7}})
    assert r.status_code == 200, r.text
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    rows = db.q("select role, meta from messages where thread_id=:t order by id", t=events[0]["thread_id"])
    assert [(m["role"], m["meta"].get("kind")) for m in rows][:3] == [("assistant", "welcome_lead"), ("user", None), ("assistant", None)]
