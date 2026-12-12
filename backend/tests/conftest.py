import os
import time
from pathlib import Path

from tests.worktree_db import test_urls


# 명시 URL이 없으면 같은 컴퓨터의 다른 작업 폴더와 다른 DB를 사용한다.
_db, _dbos = test_urls(
    Path(__file__).resolve().parents[2], os.getenv("TEST_DATABASE_URL"), os.getenv("TEST_DBOS_URL"),
)
os.environ["DATABASE_URL"] = _db
os.environ["DBOS_SYSTEM_DATABASE_URL"] = _dbos
os.environ["LLM_PROVIDER"] = "fake"
os.environ["BROWSER_MODE"] = "fake"
os.environ["TASK_STEP_DELAY_SEC"] = "0"

import pytest  # noqa: E402
from dbos import DBOS  # noqa: E402

from app import db, llm  # noqa: E402
from app import tools  # noqa: E402,F401  (도구 등록)
from app import workflows  # noqa: E402,F401  (워크플로 등록)
from app.main import init_dbos  # noqa: E402

# 시계를 옮겨 돌려 보기. TEST_NOW_KST=23:45 를 주면 테스트가 다음에 오는 그 시각에 시작한 것처럼 돈다("2027-01-05 12:00"처럼 날짜도 줄 수 있다).
# 자정 가까이나 특정 날짜에만 깨지는 테스트를 낮에 찾는 데 쓴다. 앱의 시계(db.now)와 time.time() 을 같이 옮긴다.
# DB 의 now() 와 흉내 서버가 time.gmtime() 으로 찍는 시각은 옮기지 못한다. 그래서 그 시각을 앱의 시계와 견주는 테스트는 실제로는 나지 않을 실패를 낸다.
# 2026-12-07 에 본 것: test_memory_tasks 의 기억 정리 둘, test_generation 의 "답이 끊긴 접수를 찾아 지켜본다"(조금만 옮겨도 난다),
# test_starter_review 와 test_starters 의 카드 테스트 넷(이레 넘게 옮기면 난다).
# 여기서 실패가 나오면 한 시간 뒤로만 옮겨서도(예: 지금이 19시면 20:00) 나는지 본다. 그때도 나면 이 장치 탓이고, 아니면 그 시각이나 날짜에 기대는 테스트다.
if os.getenv("TEST_NOW_KST"):
    from datetime import datetime, timedelta, timezone

    _real = datetime.now(db.KST)
    _want = os.environ["TEST_NOW_KST"].strip()
    _at = datetime.fromisoformat(_want if len(_want) > 5 else f"{_real:%Y-%m-%d} {_want}").replace(tzinfo=db.KST)
    _SHIFT = _at - _real + (timedelta(days=1) if len(_want) <= 5 and _at < _real else timedelta(0))
    db.now = lambda: datetime.now(timezone.utc) + _SHIFT + timedelta(minutes=db.time_offset_minutes())
    _time, _sec = time.time, _SHIFT.total_seconds()
    time.time = lambda: _time() + _sec      # 흉내 서버가 정하는 날짜(시험 8일 전 등)와 토큰의 만료처럼 time.time() 으로 재는 것도 같이 옮긴다

TABLES = ["messages", "threads", "memories", "tasks", "approvals", "side_effect_ledger", "proactive_cards",
          "notifications", "handoffs", "fake_calendar_events", "kv", "notes", "link_previews", "usage_profiles", "attachments", "material_works", "exam_setups",
          "starters", "starter_views", "starter_runs", "credit_orders", "turn_log", "devices", "device_requests", "device_calendar_events", "draft_files"]


# 느린 테스트. 빠른 묶음(pytest -m "not slow")에서 빠지고, PR 검사는 빠른 묶음만 돌린다(.github/workflows/checks.yml).
# 2026-12-07 에 main 에서 전체를 돌려 잰 시간으로 골랐다: 파일의 테스트 대부분이 느리거나 실제 브라우저를 띄우면 파일째로, 아니면 5초를 넘는 테스트만.
# 새 테스트가 5초를 넘으면 그 테스트에 @pytest.mark.slow 를 붙이거나 여기에 더한다.
SLOW_FILES = {
    "test_mockexam.py": "동형모의고사를 흉내 서버가 만드는 동안 기다린다(하나에 9~14초)",
    "test_examsetup.py": "기출 세팅은 뒤에서 도는 일을 기다린다(절반 가까이가 5초를 넘는다)",
    "test_webagent.py": "흉내 사이트를 실제 Chromium 으로 조작한다",
    "test_export_readiness.py": "실제 Chromium 으로 인쇄 화면을 연다",
    "test_export_deadline.py": "실제 Chromium 을 띄우고 시간 제한을 기다린다",
}
SLOW_TESTS = {
    ("test_export.py", "test_real_browser_changes_the_design_switches_for_this_file_only"),
    ("test_export.py", "test_real_browser_types_and_picks_the_other_design_settings"),
    ("test_export.py", "test_real_browser_presses_export_and_brings_back_both_files"),
    ("test_export.py", "test_real_hwpx_preserves_the_explanations_when_answer_or_endnotes_are_changed"),
    ("test_export.py", "test_real_hwpx_can_clear_dormant_endnotes_with_or_without_an_answer_section"),
    ("test_generation.py", "test_tukddak_error_with_nothing_started_is_checked_before_saying_no_charge"),
    ("test_generation.py", "test_when_it_cannot_tell_whether_it_started_it_says_so"),
    ("test_generation.py", "test_tukddak_down_charges_nothing_and_says_so"),
    ("test_generation.py", "test_other_work_goes_on_while_it_is_being_made"),
    ("test_single_chat.py", "test_when_the_router_cannot_decide_time_decides"),
}


def pytest_collection_modifyitems(items):
    for item in items:
        name = item.path.name
        if name in SLOW_FILES or (name, getattr(item, "originalname", item.name)) in SLOW_TESTS:
            item.add_marker(pytest.mark.slow)


@pytest.fixture(scope="session", autouse=True)
def _dbos():
    db.init_schema()
    init_dbos()
    DBOS.launch()
    yield
    DBOS.destroy()


def wipe_tables(retries: int = 5) -> None:
    """표를 비운다. 앞 테스트가 뒤에 남긴 일(끝난 일의 알림을 적는 워크플로 스레드)이 아직 표를 쓰고 있으면 truncate 와 서로를 기다리다
    Postgres 가 한쪽을 끊는다(deadlock detected). 끊긴 쪽이 truncate 면 그 테스트가 준비 단계에서 오류로 끝났다(GitHub 의 검사에서 2026-12-11 에 여러 번).
    남은 일은 곧 끝나므로 잠깐 기다렸다 다시 비운다. 교착이 아닌 오류는 그대로 올린다."""
    from sqlalchemy.exc import OperationalError

    for attempt in range(retries + 1):
        try:
            with db.engine().begin() as c:
                c.exec_driver_sql("truncate " + ", ".join(TABLES) + " restart identity cascade")
                c.exec_driver_sql("alter table audit_log disable trigger audit_log_no_update")
                c.exec_driver_sql("truncate audit_log restart identity")
                c.exec_driver_sql("alter table audit_log enable trigger audit_log_no_update")
            return
        except OperationalError as e:
            if "deadlock detected" not in str(e) or attempt >= retries:
                raise
            time.sleep(0.3 * (attempt + 1))


@pytest.fixture(autouse=True)
def clean():
    wipe_tables()
    db.q("delete from settings where user_id <> 'demo'")    # 로그인 테스트가 만든 사용자
    db.q("delete from routines where user_id <> 'demo'")
    db.q("delete from connections")
    db.q("delete from site_logins")
    db.ensure_user("demo")
    from app import itemcheck, main, starter, steward

    main._known_users.clear()
    steward.ENABLED = False      # 뚝딱 담당(사용 기록 정리)은 그것을 보는 테스트에서만 켠다. 다른 테스트의 대화와 제안에 섞이지 않게
    starter.ENABLED = False      # 첫 화면 담당도 그것을 보는 테스트에서만 켠다(다른 테스트가 세는 모델 호출에 섞이지 않게)
    itemcheck.ENABLED = False    # 만든 문항 확인도 그것을 보는 테스트에서만 켠다(tests/test_itemcheck.py)
    db.q("update settings set memory_enabled=true, time_offset_minutes=0, proactive_daily_cap=3, starter_revision=0")
    fake = llm.FakeLLM()
    llm.set_llm(fake)
    yield fake


def new_thread(tainted: bool = False) -> int:
    return db.one("insert into threads (user_id, title, tainted) values ('demo','t',:t) returning id", t=tainted)["id"]


def done_message(client, thread_id: int, task_id: int | None = None, timeout: float = 10.0) -> dict:
    """대화에 남은 "자료가 다 됐다"는 결과 메시지. 서버는 맡긴 일을 끝났다고 적은 바로 뒤에 이 메시지를 남긴다.
    그래서 일이 끝난 것만 기다리고 곧바로 메시지를 읽으면 가끔 아직 없다(2026-12-11 GitHub 검사에서 IndexError 로 한 번 실패했다). 메시지가 올 때까지 기다린다."""
    def read():
        return [m for m in client.get(f"/api/threads/{thread_id}/messages").json()
                if m["meta"].get("kind") == "generation_done" and (task_id is None or m["meta"].get("task_id") == task_id)]
    return wait_for(read, timeout)[0]


def wait_for(fn, timeout: float = 10.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError("시간 안에 조건이 만족되지 않았어요")
