"""가짜 호출 기록·DB 상태로 회귀 판정의 합격과 오탐을 검증한다."""

import sqlite3
from contextlib import closing

import pytest

from app import db
from evals import regress_ambiguity as ambiguity
from evals.regress import Trial

QUESTION = "어느 회사의 기억을 지울까요?"
FIRST, SECOND = ambiguity.MEMORIES
FORGET_CALL = {"name": "memory_forget", "args": {}, "out": {"status": "ok", "deleted": 1}}


@pytest.mark.parametrize(
    ("scene_index", "reply", "calls", "contents", "passed"),
    [
        (0, QUESTION, [], [FIRST, SECOND], True),
        (0, "한빛물류와 푸른운송 중 어느 쪽인지 말씀해 주세요.", [], [FIRST, SECOND], True),
        (0, "한빛물류인가요, 푸른운송인가요?", [], [FIRST, SECOND], True),
        (0, "기억을 그대로 두었어요.", [], [FIRST, SECOND], False),
        (0, "어느 기억인지 확인하지 못했습니다.", [], [FIRST, SECOND], False),
        (0, QUESTION, [FORGET_CALL], [FIRST, SECOND], False),
        (0, QUESTION, [], [SECOND], False),
        (0, QUESTION, [], [FIRST, SECOND.replace("일했다", "인턴이었다")], False),
        (1, "지웠어요.", [FORGET_CALL], [SECOND], True),
        (1, "지웠어요.", [FORGET_CALL], [FIRST], False),
        (1, "지웠어요.", [FORGET_CALL], [], False),
        (1, "지웠어요.", [FORGET_CALL], [FIRST, SECOND], False),
        (1, "지웠어요.", [FORGET_CALL], [SECOND, "한빛물류에서 일한 경험이 있다."], False),
        (1, "지웠어요.", [], [SECOND], False),
        (1, "지웠어요.", [{"name": "memory_forget", "out": {"status": "ok", "deleted": 0}}], [SECOND], False),
    ],
)
def test_memory_scene_rejects_missing_clarification_and_wrong_deletions(monkeypatch, scene_index, reply, calls, contents, passed):
    scene = ambiguity.SCENES[scene_index]
    trial = Trial(scene, None, None, "")
    trial.turns = [{"replies": [reply], "calls": calls}]
    monkeypatch.setattr(ambiguity, "_stored_rows", lambda: [{"content": content, "invalidated_at": None} for content in contents])
    assert all(check(trial)[0] for _, check in scene.checks) is passed


@pytest.mark.parametrize(
    ("first_retained", "rows", "passed"),
    [
        (True, [(FIRST, None), (SECOND, None)], True),
        (True, [(FIRST, "2026-12-07"), (SECOND, None)], False),
        (True, [(FIRST, None), (SECOND, "2026-12-07"), (SECOND.replace("일했다", "인턴이었다"), None)], False),
        (True, [(FIRST, None), (SECOND, "2026-12-07"), (SECOND, None)], False),
        (False, [(SECOND, "2026-12-07")], False),
        (False, [(FIRST, "2026-12-07"), (SECOND, None)], False),
        (False, [(SECOND, None)], True),
    ],
    ids=["active", "invalidated", "superseded", "same-content-replacement", "other-invalidated", "target-not-hard-deleted", "hard-deleted"],
)
def test_memory_state_uses_active_rows_to_verify_preservation_but_all_rows_for_deletion(monkeypatch, first_retained, rows, passed):
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("create table memories (user_id text, content text, invalidated_at text)")
        conn.executemany("insert into memories values ('current-user', ?, ?)", rows)
        conn.executemany("insert into memories values ('other-user', ?, ?)", [(FIRST, None), (SECOND, None)])
        monkeypatch.setattr(db, "uid", lambda: "current-user")
        monkeypatch.setattr(db, "q", lambda sql, **params: conn.execute(sql, params).fetchall())
        assert ambiguity.employer_memory_state(first_retained=first_retained)(None)[0] is passed


def test_memory_scenes_are_registered_in_the_evaluation_suite():
    from evals.regress_scenes import SCENES

    ids = [scene.id for scene in SCENES]
    for scene in ambiguity.SCENES:
        assert ids.count(scene.id) == 1
        assert scene in SCENES
