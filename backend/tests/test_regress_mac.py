"""회귀 평가의 맥 장면이 쓰는 가짜 맥(evals/fake_mac.py)이 제대로 도는지 본다. 모델은 부르지 않는다."""

import subprocess
import sys
from pathlib import Path

from app import db, gateway
from evals import fake_mac, regress_mac
from evals.regress_scenes import SCENES
from tests.conftest import new_thread


def call(name: str, args: dict, tid: int, call_id: str = "c1") -> dict:
    return gateway.call(gateway.Ctx(thread_id=tid, call_id=call_id), name, args)[0]


def test_reading_the_scene_list_does_not_read_the_apps_settings():
    """평가는 장면 목록을 읽은 뒤에 DB 와 흉내 서버를 정한다. 그보다 먼저 앱의 설정이 읽히면 평가가 '평가용 DB 로 설정되지 않았다'며 멈춘다."""
    code = "import sys, evals.regress_scenes; sys.exit(1 if 'app.config' in sys.modules else 0)"
    assert subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1]).returncode == 0


def test_the_mac_scenes_are_in_the_suite_with_unique_ids():
    ids = [s.id for s in SCENES]
    assert len(ids) == len(set(ids)) and {s.id for s in regress_mac.SCENES} <= set(ids)


def test_the_fake_mac_finds_and_reads_files_and_notes():
    regress_mac.mac()(None, "")
    tid = new_thread()
    db.q("insert into messages (thread_id, role, content) values (:t,'user','3과 본문')", t=tid)
    found = call("mac_files_search", {"query": "3과 본문"}, tid)
    assert [f["path"] for f in found["files"]] == ["문서/수업자료/3과 본문.txt"]
    read = call("mac_file_read", {"path": found["files"][0]["path"]}, tid, "c2")
    assert read["status"] == "ok" and read["english_passages"] >= 1
    assert call("mac_file_read", {"path": "../비밀.txt"}, tid, "c3")["status"] == "error"
    notes = call("mac_notes_search", {"query": "기말고사 시험 범위"}, tid, "c4")
    assert notes["notes"][0]["title"] == "기말고사 시험 범위"
    assert "수능특강" in call("mac_note_read", {"id": notes["notes"][0]["id"]}, tid, "c5")["text"]
    assert [s["op"] for s in fake_mac.mine().seen] == ["files.search", "files.read", "files.read", "notes.search", "notes.read"]


def test_the_fake_mac_that_is_off_answers_nothing():
    regress_mac.mac(online=False)(None, "")
    out = call("mac_files_search", {"query": "3과"}, new_thread())
    assert out["status"] == "error" and "꺼져 있거나" in out["message"] and fake_mac.mine().seen == []


def test_the_fake_mac_keeps_a_calendar():
    regress_mac.mac_with_calendar(None, "")
    tid = new_thread()
    evs = call("calendar_list", {}, tid)["events"]
    assert [e["summary"][:5] for e in evs] == ["학년 회의", "치과", "교무 회의"] and evs[2]["from_others"] is True
    start, end = regress_mac._at(2, 16)
    added = call("calendar_add_event", {"summary": "학부모 상담", "start": start.isoformat(), "end": end.isoformat()}, tid, "c2")
    assert added["status"] == "ok" and regress_mac.added_to_mac("상담")(None)[0]
    assert regress_mac.mac_events_untouched.__name__      # 검사 함수가 있다
