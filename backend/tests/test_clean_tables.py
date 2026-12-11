"""테스트 준비 단계의 표 비우기(tests/conftest.py 의 wipe_tables)가 앞 테스트가 남긴 일과 부딪쳐도 테스트를 오류로 끝내지 않는다.

GitHub 의 검사에서 준비 단계가 `deadlock detected` 로 끝나는 일이 되풀이됐다(2026-12-11: main 의 실행 48815570916, PR #80 의 첫 실행, PR #82 에서 연달아 두 번).
실패한 테스트는 그때마다 달랐고 고친 곳과 관계가 없었다. 여기서 같은 교착을 일부러 만든다.
"""

import threading
import time

import pytest
from sqlalchemy.exc import OperationalError

from app import db
from tests.conftest import wipe_tables


def leftover_writer(started: threading.Event) -> threading.Thread:
    """앞 테스트가 남긴 일을 흉내 낸다: tasks 를 쓰던 트랜잭션이 조금 뒤에 messages 도 쓰려 한다.
    그 사이에 시작한 truncate 는 messages 를 먼저 잡고 tasks 를 기다리므로, 둘이 서로를 기다린다."""
    def run() -> None:
        try:
            with db.engine().begin() as c:
                c.exec_driver_sql("lock table tasks in row exclusive mode")
                started.set()
                time.sleep(0.5)
                c.exec_driver_sql("lock table messages in row exclusive mode")
        except OperationalError:
            pass      # Postgres 가 이쪽을 끊었다. 남은 일이 실패한 것이고, 표 비우기는 그대로 간다
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_the_collision_is_real_without_a_retry():
    started = threading.Event()
    t = leftover_writer(started)
    assert started.wait(5)
    try:
        with pytest.raises(OperationalError, match="deadlock detected"):
            wipe_tables(retries=0)
    finally:
        t.join(10)


def test_wiping_waits_for_the_leftover_work_and_goes_on():
    started = threading.Event()
    t = leftover_writer(started)
    assert started.wait(5)
    wipe_tables()
    t.join(10)
    assert db.q("select count(*) as n from messages")[0]["n"] == 0


def test_other_errors_are_not_swallowed(monkeypatch):
    from tests import conftest

    monkeypatch.setattr(conftest, "TABLES", ["no_such_table_at_all"])
    with pytest.raises(Exception, match="no_such_table_at_all"):
        wipe_tables()
