"""시험일까지의 날짜는 호스트 시간대가 아니라 앱과 같은 한국 날짜로 센다."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import time

import pytest

from evals import tukddak_stub


@pytest.mark.parametrize("host_zone", ["UTC", "Asia/Seoul", "America/New_York"])
@pytest.mark.parametrize(("instant", "exam_day"), [
    ("2026-12-07T14:59:00+00:00", "2026-12-15"),
    ("2026-12-07T15:01:00+00:00", "2026-12-16"),
    ("2026-11-01T05:30:00+00:00", "2026-11-09"),
])
def test_exam_is_eight_korean_calendar_days_away(monkeypatch, host_zone, instant, exam_day):
    # 전역 시계/TZ는 바꾸지 않는다. 흉내 서버가 보는 시계만 고정한다.
    clock = SimpleNamespace(
        time=lambda: datetime.fromisoformat(instant).timestamp(),
        localtime=lambda stamp: datetime.fromtimestamp(stamp, ZoneInfo(host_zone)).timetuple(),
        strftime=time.strftime, gmtime=time.gmtime,
    )
    monkeypatch.setattr(tukddak_stub, "time", clock)
    world = tukddak_stub.World()
    season = next(p for p in world.user_preferences if p["key"] == "home_seasons:seasons:뚝딱고등학교_2|2026-s2final")
    assert season["value"]["examDate"] == exam_day
