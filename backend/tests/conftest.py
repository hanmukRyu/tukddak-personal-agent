import os
import time

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql+psycopg://agent@localhost:55432/agent_test")
os.environ["DBOS_SYSTEM_DATABASE_URL"] = os.getenv("TEST_DBOS_URL", "postgresql://agent@localhost:55432/agent_test_dbos")
os.environ["LLM_PROVIDER"] = "fake"
os.environ["BROWSER_MODE"] = "fake"
os.environ["TASK_STEP_DELAY_SEC"] = "0"

import pytest  # noqa: E402
from dbos import DBOS  # noqa: E402

from app import db, llm  # noqa: E402
from app import tools  # noqa: E402,F401  (도구 등록)
from app import workflows  # noqa: E402,F401  (워크플로 등록)
from app.main import init_dbos  # noqa: E402

TABLES = ["messages", "threads", "memories", "tasks", "approvals", "side_effect_ledger", "proactive_cards",
          "notifications", "handoffs", "fake_calendar_events", "kv", "notes", "link_previews", "usage_profiles", "attachments", "material_works", "exam_setups",
          "starters", "starter_views", "starter_runs", "credit_orders", "turn_log"]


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
