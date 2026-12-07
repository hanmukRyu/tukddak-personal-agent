import os
import re
import time
from pathlib import Path


def _own_test_db() -> str:
    """이 작업 폴더만의 테스트 DB 를 (없으면 만들어) 이름을 돌려준다.

    테스트는 시작할 때마다 표를 비운다. 여러 세션이 같은 컴퓨터에서 같은 DB(예전의 agent_test)로 돌리면 서로의 자료를 지워 둘 다 깨진다.
    그래서 이름을 폴더 이름에서 만든다(.worktrees/pr-checks → agent_test_pr_checks). 지울 때는 scripts/worktree.sh rm 이 함께 지운다.
    """
    import psycopg

    name = "agent_test_" + re.sub(r"[^a-z0-9]+", "_", Path(__file__).resolve().parents[2].name.lower()).strip("_")[:40]
    with psycopg.connect("postgresql://agent@localhost:55432/postgres", autocommit=True) as c:
        if not c.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
            c.execute(f'create database "{name}"')
    return name


# 따로 정해 주지 않으면(TEST_DATABASE_URL, TEST_DBOS_URL) 이 폴더만의 DB 를 쓴다.
_db = os.getenv("TEST_DATABASE_URL") or f"postgresql+psycopg://agent@localhost:55432/{_own_test_db()}"
os.environ["DATABASE_URL"] = _db
os.environ["DBOS_SYSTEM_DATABASE_URL"] = os.getenv("TEST_DBOS_URL") or _db.replace("postgresql+psycopg://", "postgresql://") + "_dbos"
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
          "starters", "starter_views", "starter_runs", "credit_orders", "turn_log"]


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


@pytest.fixture(autouse=True)
def clean():
    with db.engine().begin() as c:
        c.exec_driver_sql("truncate " + ", ".join(TABLES) + " restart identity cascade")
        c.exec_driver_sql("alter table audit_log disable trigger audit_log_no_update")
        c.exec_driver_sql("truncate audit_log restart identity")
        c.exec_driver_sql("alter table audit_log enable trigger audit_log_no_update")
    db.q("delete from settings where user_id <> 'demo'")    # 로그인 테스트가 만든 사용자
    db.q("delete from routines where user_id <> 'demo'")
    db.q("delete from connections")
    db.q("delete from site_logins")
    db.ensure_user("demo")
    from app import main, starter, steward

    main._known_users.clear()
    steward.ENABLED = False      # 뚝딱 담당(사용 기록 정리)은 그것을 보는 테스트에서만 켠다. 다른 테스트의 대화와 제안에 섞이지 않게
    starter.ENABLED = False      # 첫 화면 담당도 그것을 보는 테스트에서만 켠다(다른 테스트가 세는 모델 호출에 섞이지 않게)
    db.q("update settings set memory_enabled=true, time_offset_minutes=0, proactive_daily_cap=3, starter_revision=0")
    fake = llm.FakeLLM()
    llm.set_llm(fake)
    yield fake


def new_thread(tainted: bool = False) -> int:
    return db.one("insert into threads (user_id, title, tainted) values ('demo','t',:t) returning id", t=tainted)["id"]


def wait_for(fn, timeout: float = 10.0):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.1)
    raise AssertionError("시간 안에 조건이 만족되지 않았어요")
