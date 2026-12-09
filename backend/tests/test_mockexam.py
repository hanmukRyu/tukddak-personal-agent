"""대화에서 동형모의고사 만들기: 부탁 → 확인 카드 → '만들기' → 진행 → 문제지 묶기와 환불 → 결과.
뚝딱과 생성 서버는 흉내 서버(evals/tukddak_stub.py)가 맡는다. 뚝딱 웹에서는 브라우저가 하는 뒤처리(묶기, 환불, 닫기)를 이 서버가 한다."""

import json
import uuid

from app import db, examsetup, mockexam, workflows
from app.llm import LLMResult
from evals import tukddak_stub as stub
from evals.tukddak_stub import TEACHER
from tests.conftest import wait_for
from tests.test_examsetup import events_of, run_setup
from tests.test_export import needs_chromium
from tests.test_generation import call, finished, say, tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)

DDUK = "뚝딱고등학교_2학년_2026학년도_1학기_기말고사_영어_기출.jpg"      # 폴더와 저장해 둔 시험 범위가 이미 있는 학교
FOLDER = "뚝딱고등학교_2"
DDUK_MID = "뚝딱고등학교_2학년_2026학년도_1학기_중간고사_영어_기출.jpg"      # 같은 학교의 다른 기출


def ready(tk) -> dict:  # noqa: F811
    """기출 한 부를 분석해 기억해 둔 선생님."""
    task = run_setup(tk, DDUK)
    assert task["status"] == "done", task
    return task


def ask(tk, text: str = "동형모의고사 만들어 줘", **args) -> dict:  # noqa: F811
    """동형모의고사를 부탁한다. 확인 카드가 떴으면 그 카드를, 아니면 화면에 간 것 전부를 돌려준다."""
    tk.fake.script = [call("tukddak_mock_exam", **args), LLMResult("기억해 둔 기출과 저장해 두신 범위로 잡았어요. 맞으면 ‘만들기’만 눌러 주세요.")]
    events = say(tk.c, text, getattr(tk, "thread", None))
    tk.thread = next(e["thread_id"] for e in events if e["type"] == "thread")
    return next((e["approval"] for e in events if e["type"] == "approval"), None) or {"events": events}


def told(tk) -> dict:  # noqa: F811
    return json.loads(tk.fake.seen_inputs[-1][-1]["output"])


def tool_event(out: dict) -> dict:
    return next(e for e in out["events"] if e["type"] == "tool" and e["name"] == "tukddak_mock_exam")


def made(tk) -> dict:  # noqa: F811
    return wait_for(lambda: (t := [x for x in tk.c.get("/api/tasks").json() if x["kind"] == "generation"]) and t[0]["status"] not in ("queued", "running") and t[0],
                    timeout=40)


def running(tk) -> dict:  # noqa: F811
    return wait_for(lambda: (t := [x for x in tk.c.get("/api/tasks").json() if x["kind"] == "generation"]) and t[0], timeout=20)


def mock_task(tk) -> dict:  # noqa: F811
    return next(t for t in tk.world.background_tasks if t["task_type"] == "SCHOOL_EXAM_MOCK")


def posts(tk, tail: str) -> list[dict]:  # noqa: F811
    return [b for m, p, b in tk.world.requests if m == "POST" and p.endswith(tail)]


def money(tk, charge: str) -> tuple[int, int]:  # noqa: F811
    rows = [r for r in tk.world.ledger if r["id"] == charge or r["reference_id"] == charge]
    return -sum(r["amount"] for r in rows if r["type"] == "use"), sum(r["amount"] for r in rows if r["type"] == "refund")


# ---------------------------------------------------------------- 유형별 문항 수

def test_types_are_split_by_share_and_always_add_up():
    profile = stub.exam_profile(stub.EXAM_TYPES)
    for total in (1, 3, 9, 30, 60):
        rows = mockexam.type_rows(profile, total)
        assert sum(r["count"] for r in rows) == total and all(r["count"] == r["suggested"] for r in rows)
    rows = mockexam.type_rows(profile, 30)
    assert [r["observed"] for r in rows] == sorted((r["observed"] for r in rows), reverse=True)      # 기출에 많이 나온 유형부터
    assert rows[0]["count"] >= rows[-1]["count"] and len(rows) == len([t for t in stub.EXAM_TYPES if t[2] > 0])      # 0문항으로 떨어진 유형도 줄로 남는다
    assert mockexam.distribute([0.5, 0.3, 0.2], 30) == [15, 9, 6] and mockexam.distribute([1, 1, 1], 2) == [1, 1, 0] and mockexam.distribute([], 5) == []


def test_school_only_types_go_last_and_get_a_name():
    profile = {"type_entries": [{"type_id": "imitation:ab12", "type_label_ko": "", "observed_count": 5, "share": 0.5},
                                {"type_id": "blank", "type_label_ko": "빈칸", "observed_count": 3, "share": 0.3},
                                {"type_id": "gone", "type_label_ko": "없음", "observed_count": 0, "share": 0.2}]}
    rows = mockexam.type_rows(profile, 8)
    assert [(r["type_id"], r["label"], r["count"]) for r in rows] == [("blank", "빈칸", 3), ("imitation:ab12", "우리 학교만의 유형 1", 5)]


# ---------------------------------------------------------------- 부탁 → 확인 카드

def test_asking_shows_one_card_filled_by_the_server_and_charges_nothing(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, credits=1, total=2)      # 모델이 크레딧이나 문항 수를 지어내 넣어도 받지 않는다
    rows = dict(card["rows"])
    assert card["tool"] == "tukddak_mock_exam" and card["title"] == "600크레딧으로 만들까요?" and card["labels"] == ["바꾸기", "만들기"] and card["tier"] == "T3"
    assert rows["자료"] == "동형모의고사 30문항" and rows["학교"] == "뚝딱고등학교 2학년"
    assert rows["기출"].startswith("2026학년도 1학기 기말고사\n") and rows["기출"].endswith("에 올림")      # 어느 기출인지와 뚝딱에 올린 날
    assert rows["범위"] == "2026년 9월 고2 모의고사 20-24번\n영어Ⅰ 3과 본문 · 지문 4개\n저장해 두신 2학기 기말고사 범위"
    assert rows["유형"].endswith("\n기출 비중대로") and rows["난이도"] == "기출 수준" and rows["크레딧"] == "600 (남는 크레딧 640)"
    assert card["note"] == "보통 20~45분 걸려요. 못 만든 문항은 자동으로 환불돼요."
    form = card["form"]
    assert sum(t["count"] for t in form["types"]) == 30 and form["difficulty"] == "기출 수준" and form["rate"] == 20 and form["balance"] == 1240
    assert "저장해 둔 범위" in told(tk)["prepared"] and told(tk)["status"] == "approval_required"
    # 버튼을 누르기 전에는 뚝딱에 접수도 차감도 없다
    assert posts(tk, "prepare_school_exam_mock_task") == [] and tk.world.balance() == 1240 and not [t for t in tk.c.get("/api/tasks").json() if t["kind"] == "generation"]


def test_a_spoken_count_is_kept_and_more_than_thirty_takes_longer(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, count=45)
    assert dict(card["rows"])["자료"] == "동형모의고사 45문항" and card["title"] == "900크레딧으로 만들까요?"
    assert card["note"] == "보통 40~60분 걸려요. 못 만든 문항은 자동으로 환불돼요."
    out = ask(tk, count=61)
    assert tool_event(out)["summary"] == "한 번에 60문항까지 만들어요" and told(tk)["status"] == "error"


def test_without_exams_it_asks_for_one_and_continues_after_the_analysis(tk):  # noqa: F811
    out = ask(tk)
    ev = tool_event(out)
    assert ev["status"] == "asked" and ev["summary"] == "학교 기출이 아직 없어요" and "tukddak_exam_setup" in told(tk)["message"]
    assert not tk.c.get("/api/approvals").json() and tk.world.balance() == 1240
    # 기출을 올려 분석이 끝나면, 다시 부탁하지 않아도 확인 카드가 이어진다
    assert run_setup(tk, DDUK)["status"] == "done"
    [done] = events_of(tk, "exam_setup_done")
    assert done["meta"]["card"]["options"] == [] and "확인 카드를 앱이 바로 이어서 띄운다" in done["content"]
    [nxt] = wait_for(lambda: events_of(tk, "approval_next"), timeout=10)
    card = nxt["meta"]["approval"]
    assert card["tool"] == "tukddak_mock_exam" and card["status"] == "pending" and card["title"] == "600크레딧으로 만들까요?"
    assert nxt["meta"]["headline"] == "부탁하신 동형모의고사는 저장해 두신 범위와 이 기출의 비중대로 잡았어요. 맞으면 ‘만들기’만 눌러 주세요."
    assert posts(tk, "prepare_school_exam_mock_task") == [] and tk.world.balance() == 1240      # 띄우기만 했다
    # 부탁은 한 번만 잇는다
    with db.acting_as(TEACHER):
        assert mockexam.wish_for(FOLDER) is None


def test_without_a_wish_the_next_steps_offer_the_mock_exam(tk):  # noqa: F811
    ready(tk)
    [done] = events_of(tk, "exam_setup_done")
    option = next(o for o in done["meta"]["card"]["options"] if o["key"] == "mock")
    assert option["label"] == "이 기출로 동형모의고사 만들기" and option["sub"] == "저장해 두신 2학기 기말고사 범위로 30문항 · 600크레딧"
    assert not events_of(tk, "approval_next")


def test_without_a_saved_range_it_asks_only_for_the_range(tk):  # noqa: F811
    ready(tk)
    tk.world.user_preferences = [p for p in tk.world.user_preferences if not p["key"].startswith("home_seasons:ranges:")]
    ev = tool_event(ask(tk))
    assert ev["status"] == "asked" and ev["summary"] == "시험 범위만 알려 주세요" and "기출은 준비돼 있다" in told(tk)["message"]
    # 범위를 말하면 그 범위로 잡는다
    card = ask(tk, "영어Ⅰ 3과 본문으로 해 줘", refs=[f"ext:{stub.EXT_SOURCE}:{i}" for i in range(4)], count=3)
    assert dict(card["rows"])["범위"] == "영어Ⅰ 3과 본문 · 지문 4개" and "말씀하신 범위" in told(tk)["prepared"]


def test_short_of_credits_offers_charging_here_when_it_is_on(tk, monkeypatch):  # noqa: F811
    """이 앱에서 충전할 수 있으면 "충전은 PC 의 뚝딱에서"라고 하지 않는다. 고르면 충전 카드가 뜨는 말("크레딧 충전해 줘")이 나간다."""
    import dataclasses

    from app import credits

    monkeypatch.setattr(credits, "settings", dataclasses.replace(credits.settings, toss_client_key="live_gck_stub", toss_secret_key=None))
    ready(tk)
    tk.world.ledger.append({"id": str(uuid.uuid4()), "user_id": TEACHER, "amount": -1050, "type": "use", "reference_id": None, "description": "시험용"})      # 잔액 190
    ev = tool_event(ask(tk))
    assert [(o["label"], o["sub"], o["prompt"]) for o in ev["card"]["options"]][1] == ("크레딧 충전하기", "충전하신 뒤 30문항으로 다시 말씀해 주세요", "크레딧 충전해 줘")
    assert "PC 의 뚝딱" not in json.dumps(ev["card"], ensure_ascii=False)


def test_short_of_credits_shows_what_the_balance_can_make(tk):  # noqa: F811
    ready(tk)
    tk.world.ledger.append({"id": str(uuid.uuid4()), "user_id": TEACHER, "amount": -1050, "type": "use", "reference_id": None, "description": "시험용"})      # 잔액 190
    out = ask(tk)
    ev = tool_event(out)
    assert ev["card"]["kind"] == "choices" and ev["card"]["title"] == "어떻게 할까요?"
    assert [(o["label"], o["sub"]) for o in ev["card"]["options"]] == [("9문항으로 줄여 만들기", "180크레딧 · 기출 비중대로 9문항"),
                                                                        ("크레딧을 채운 뒤 30문항 만들기", "충전은 PC 의 뚝딱에서 해요. 채우신 뒤 말씀해 주세요")]
    assert "30문항에는 600크레딧이 필요한데 지금 잔액은 190크레딧이에요. 9문항까지는 만들 수 있어요." in told(tk)["message"]
    assert not [a for a in tk.c.get("/api/approvals").json() if a["tool"] == "tukddak_mock_exam"]
    assert posts(tk, "prepare_school_exam_mock_task") == [] and tk.world.balance() == 190
    # 줄여 만들기를 고르면 그 문항 수로 확인 카드가 뜬다
    card = ask(tk, "뚝딱고등학교 2학년 동형모의고사 9문항으로 줄여서 만들어 줘", count=9)
    assert card["title"] == "180크레딧으로 만들까요?" and dict(card["rows"])["크레딧"] == "180 (남는 크레딧 10)"


def test_weak_or_old_evidence_is_told_on_the_card_and_does_not_block(tk):  # noqa: F811
    tk.world.exam_types = stub.EXAM_TYPES_SMALL      # 유형마다 한두 문항뿐인 기출
    ready(tk)
    card = ask(tk, count=3)
    assert dict(card["rows"])["알림"].startswith("기출이 적어서 유형마다 근거가 한두 문항뿐이에요.") and card["status"] == "pending"


# ---------------------------------------------------------------- 주문서에서 고치기

def test_fixing_counts_on_the_card_reissues_it_with_new_credits(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, count=6)
    types = [{"type_id": t["type_id"], "count": t["count"]} for t in card["form"]["types"]]
    types[0]["count"] += 2
    r = tk.c.post(f"/api/approvals/{card['id']}/mock-fix", json={"types": types, "difficulty": "더 어렵게"})
    assert r.status_code == 200, r.text
    new = r.json()["approval"]
    rows = dict(new["rows"])
    assert rows["자료"] == "동형모의고사 8문항" and rows["유형"].endswith("\n선생님이 고친 값") and rows["난이도"] == "더 어렵게" and new["title"] == "160크레딧으로 만들까요?"
    by_id = {a["id"]: a for a in tk.c.get("/api/approvals").json()}
    assert by_id[card["id"]]["status"] == "rejected" and by_id[new["id"]]["status"] == "pending"
    assert events_of(tk, "approval_next")[-1]["meta"]["headline"] == "고친 대로 다시 적었어요. 맞으면 ‘만들기’만 눌러 주세요."
    # 한 번에 60문항을 넘길 수 없고, 0문항으로는 만들 수 없다
    over = [{**t, "count": 30} for t in types]
    assert tk.c.post(f"/api/approvals/{new['id']}/mock-fix", json={"types": over}).status_code == 400
    assert tk.c.post(f"/api/approvals/{new['id']}/mock-fix", json={"types": [{**t, "count": 0} for t in types]}).status_code == 400
    assert {a["id"]: a for a in tk.c.get("/api/approvals").json()}[new["id"]]["status"] == "pending"      # 못 고쳤으면 앞의 카드는 그대로다
    # 고친 값은 그대로 접수된다
    assert tk.c.post(f"/api/approvals/{new['id']}/approve").json() == {"ok": True}
    task = made(tk)
    sent = posts(tk, "/school-exam/mock-generate")[0]
    assert sent["target_count"] == 8 and sent["teacher_constraints"]["difficulty_dist"] == {"중": 1, "상": 2}
    assert sum(t["count"] for t in sent["teacher_constraints"]["requested_types"]) == 8 and task["outcome"]["made"] == 8


def test_closing_the_card_says_nothing_was_charged(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, count=3)
    assert tk.c.post(f"/api/approvals/{card['id']}/reject").json() == {"ok": True}
    assert "만든 것도 차감된 것도 없어요" in events_of(tk, "approval_changed")[-1]["content"] and tk.world.balance() == 1240


# ---------------------------------------------------------------- 만들기: 접수 → 진행 → 묶기와 환불 → 결과

def test_making_three_goes_all_the_way_and_the_money_matches(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, count=3, request="어법은 관계사 위주로")
    assert dict(card["rows"])["요청"] == "어법은 관계사 위주로\n반영되지 않을 수 있어요"
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "done" and (o["kind"], o["made"], o["missing"], o["charged"], o["refunded"], o["net"], o["balance"]) == ("mock", 3, 0, 60, 0, 60, 1180)
    assert o["headline"] == "동형모의고사 3문항 다 만들었어요." and o["first"]["no"] == 1 and o["first"]["choices"] and o["closed_by"] == "agent"
    # 접수: 차감과 작업 기록 → 생성 서버 → 접수 확정. 본문은 뚝딱 웹과 같은 모양이다
    [prep] = posts(tk, "prepare_school_exam_mock_task")
    [sent] = posts(tk, "/school-exam/mock-generate")
    assert prep["p_target_count"] == 3 and prep["p_task_name"] == "뚝딱고등학교 2학년 · 동형모의고사" and prep["p_metadata"]["dispatch_request"]["mock_exam_id"] == prep["p_mock_exam_id"]
    assert prep["p_metadata"]["schoolGrade"] == "2" and prep["p_metadata"]["schoolName"] == "뚝딱고등학교" and prep["p_metadata"]["instructions"] == "어법은 관계사 위주로"
    assert [p["title"] for p in prep["p_metadata"]["input_passages"]][0].startswith("2026년 9월 고2 모의고사")
    assert list(sent)[:1] == ["mock_exam_id"] and sent["grade"] == "고2" and sent["school_grade"] == "2" and sent["exam_kind"] == "기말" and sent["instructions"] == "어법은 관계사 위주로"
    assert len(sent["extraction_ids"]) == 1 and sent["profile_document"]["type_entries"] and "difficulty_dist" not in sent["teacher_constraints"]
    assert len(sent["passages"]) == 9 and sent["passages"][0]["cost_source_type"] == "mock_exam" and sent["passages"][0]["source"]["source_question_number"] == 20
    assert sent["passages"][-1]["cost_source_type"] == "external_passage" and sent["passages"][-1]["source"] == {"source_organization": "영어Ⅰ 3과 본문 4번"}
    assert len(posts(tk, "mark_school_exam_mock_task_dispatched")) == 1
    # 뒤처리: 묶고 → 실린 수로 환불을 부르고 → 닫는다. 원장과 작업 기록이 맞는다
    bt = mock_task(tk)
    assert bt["status"] == "done" and bt["completed_count"] == 3 and bt["completed_at"] and money(tk, bt["metadata"]["charge_id"]) == (60, 0)
    assert [b["p_actual_units"] for b in posts(tk, "refund_generation_credits")] == [3]
    order = [p.rsplit("/", 1)[-1] for m, p, _ in tk.world.requests if p.endswith(("school-mock-assemble", "refund_generation_credits"))]
    assert order[:2] == ["school-mock-assemble", "refund_generation_credits"]
    # 문제지는 회차마다 새 자료에 담긴다. 문항 보기와 파일 받기가 그 자료를 연다
    proj = next(p for p in tk.world.projects if p.get("source_mock_exam_id"))
    assert task["input"]["project_id"] == proj["id"] and o["url"].endswith(f"/worksheet?project={proj['id']}&sheet={o['sheet_id']}")
    items = tk.c.get(f"/api/generations/{task['id']}/items").json()
    assert len(items["items"]) == 3 and items["items"][0]["answer"] == "2"
    # 대화에는 시작 알림과 결과 카드가 남는다
    assert events_of(tk, "approval_done")[-1]["meta"]["done_text"] == "만들기 시작했어요. 보통 20~45분 걸려요. 앱을 닫으셔도 계속 만들고, 다 되면 여기에 알려 드릴게요."
    [done] = events_of(tk, "generation_done")
    assert done["meta"]["material"] == "mock" and done["meta"]["status"] == "done" and done["meta"]["task_id"] == task["id"]
    steps = [s["text"] for s in task["steps"]]
    assert steps[0] == "뚝딱에 맡겼어요" and steps[-1] == "다 만들었어요" and any(s.startswith("3문항 중") for s in steps)


def test_a_shortfall_refunds_only_what_was_not_made_and_does_not_ask_for_more(tk):  # noqa: F811
    ready(tk)
    tk.world.mock_deliver = 2
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "done" and (o["made"], o["missing"], o["charged"], o["refunded"], o["balance"]) == (2, 1, 60, 20, 1200)
    assert o["headline"] == "동형모의고사 2문항 완성했어요. 1문항은 만들지 못했고, 20크레딧은 돌려드렸어요."
    assert len(o["reasons"]) == 1 and o["reasons"][0].startswith("못 만든 유형: ") and "1문항(이 범위의 지문으로는 낼 수 없었어요)" in o["reasons"][0]
    bt = mock_task(tk)
    assert bt["status"] == "done" and bt["completed_count"] == 2 and money(tk, bt["metadata"]["charge_id"]) == (60, 20)
    assert "빠진 문항을 더 만들지는 묻지 않는다" in events_of(tk, "generation_done")[0]["content"]


def test_when_nothing_is_made_everything_is_refunded(tk):  # noqa: F811
    ready(tk)
    tk.world.mock_deliver = 0
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "failed" and (o["made"], o["charged"], o["refunded"], o["balance"], o["sheet_id"]) == (0, 60, 60, 1240, None)
    assert o["headline"].startswith("이번에는 만들지 못했어요. 쓴 60크레딧은 모두 돌려드렸어요.")
    assert mock_task(tk)["status"] == "error" and not [p for p in tk.world.projects if p.get("source_mock_exam_id")]


def test_stopping_keeps_what_was_made_and_refunds_the_rest(tk):  # noqa: F811
    ready(tk)
    tk.world.mock_item_sec = 0.6
    card = ask(tk, count=6)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = wait_for(lambda: (t := running(tk)) and any("문항 중 2문항" in s["text"] for s in t["steps"]) and t, timeout=20)
    assert task["status"] == "running" and mock_task(tk)["completed_count"] >= 1      # 뚝딱 웹의 작업 목록에도 같은 수가 보인다
    assert tk.c.post(f"/api/tasks/{task['id']}/cancel").json() == {"ok": True}
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "cancelled" and o["cancelled"] and 2 <= o["made"] < 6 and o["refunded"] == (6 - o["made"]) * 20 and o["balance"] == 1240 - o["made"] * 20
    assert o["headline"] == f"그만뒀어요. 그때까지 만든 {o['made']}문항은 뚝딱에 남아 있고, {o['refunded']}크레딧은 돌려드렸어요."
    bt = mock_task(tk)
    assert bt["status"] == "done" and bt["completed_count"] == o["made"] and bt["metadata"]["cancelled_at"] and bt["metadata"]["charge_id"]
    assert len(tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]) == o["made"]
    tk.world.mock_paper = {"status": "succeeded", "page_count": 3, "pdf_url": "https://example.com/paper.pdf"}      # 그만해도 생성 서버는 끝까지 만들고 양식 PDF 도 만든다
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json() == {"status": "none"} and o["school_paper"] is False      # 값을 치르지 않은 문항이 실린 PDF 는 주지 않는다


def test_stopping_before_the_first_question_refunds_everything(tk):  # noqa: F811
    ready(tk)
    tk.world.mock_item_sec = 30
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = wait_for(lambda: (t := running(tk)) and t["steps"][-1]["text"] == "뚝딱이 받아서 준비하는 중" and t, timeout=20)
    assert task["progress"] == 3
    assert tk.c.post(f"/api/tasks/{task['id']}/cancel").json() == {"ok": True}
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "cancelled" and (o["made"], o["refunded"], o["balance"]) == (0, 60, 1240)
    assert o["headline"] == "그만뒀어요. 만들어진 문항은 없고, 쓴 60크레딧은 모두 돌려드렸어요." and mock_task(tk)["status"] == "error"
    assert posts(tk, "cancel_school_exam_mock_task") and not posts(tk, "school-mock-assemble")


def test_if_the_web_settled_first_nothing_is_done_twice(tk, monkeypatch):  # noqa: F811
    """선생님이 뚝딱 웹을 열어 두어 브라우저가 먼저 묶고 환불하고 닫았다. 비서는 다시 묶지도 환불하지도 않고 그 결과를 읽는다."""
    from app import generation

    ready(tk)
    tk.world.mock_deliver = 2
    monkeypatch.setattr(generation, "POLL_SEC", 1.5)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    running(tk)
    mid = wait_for(lambda: tk.world.school_exam_mock_exams and (tk.world.advance_mocks() or tk.world.school_exam_mock_exams[0]["status"] == "failed")
                   and tk.world.school_exam_mock_exams[0]["mock_exam_id"], timeout=10)
    tk.world.web_settles(mid)
    task = made(tk)
    o = task["outcome"]
    assert task["status"] == "done" and o["closed_by"] == "web" and (o["made"], o["charged"], o["refunded"], o["balance"]) == (2, 60, 20, 1200)
    assert len([p for p in tk.world.projects if p.get("source_mock_exam_id") == mid]) == 1      # 자료는 하나뿐이다
    assert posts(tk, "refund_generation_credits") == []                                         # 환불은 뚝딱 웹이 한 번 했다
    assert money(tk, mock_task(tk)["metadata"]["charge_id"]) == (60, 20)


def test_a_lost_dispatch_is_sent_again_without_charging_twice(tk, monkeypatch):  # noqa: F811
    ready(tk)
    tk.world.mock_lose_dispatch = 1
    monkeypatch.setattr(mockexam, "REDISPATCH_SEC", 0.3)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    assert task["status"] == "done" and task["outcome"]["made"] == 3 and task["outcome"]["charged"] == 60
    assert len(posts(tk, "/school-exam/mock-generate")) == 2 and len(posts(tk, "prepare_school_exam_mock_task")) == 1
    assert posts(tk, "/school-exam/mock-generate")[0] == posts(tk, "/school-exam/mock-generate")[1]      # 접수 때 적어 둔 요청 그대로다


def test_a_clear_rejection_refunds_at_once_and_starts_nothing(tk):  # noqa: F811
    ready(tk)
    tk.world.mock_reject = 422
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    failed = wait_for(lambda: events_of(tk, "approval_failed"), timeout=20)[0]
    assert "차감된 크레딧은 모두 돌려드렸어요" in failed["meta"]["reason"]
    assert tk.world.balance() == 1240 and mock_task(tk)["status"] == "error" and not [t for t in tk.c.get("/api/tasks").json() if t["kind"] == "generation"]


def test_a_failed_refund_is_tried_again_and_the_task_closes_once(tk, monkeypatch):  # noqa: F811
    ready(tk)
    tk.world.mock_deliver, tk.world.mock_refund_down = 2, 1
    monkeypatch.setattr(mockexam, "SETTLE_WAIT_SEC", 0.2)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    assert task["status"] == "done" and task["outcome"]["refunded"] == 20 and mock_task(tk)["status"] == "done"
    assert len([p for p in tk.world.projects if p.get("source_mock_exam_id")]) == 1 and money(tk, mock_task(tk)["metadata"]["charge_id"]) == (60, 20)


def test_a_busy_assembler_is_waited_for(tk, monkeypatch):  # noqa: F811
    ready(tk)
    tk.world.mock_assemble_fail = ["ASSEMBLE_IN_PROGRESS", "MOCK_NOT_READY"]
    monkeypatch.setattr(mockexam, "ASSEMBLE_WAIT_SEC", 0.1)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    assert task["status"] == "done" and task["outcome"]["made"] == 3 and len(posts(tk, "school-mock-assemble")) == 3


def test_the_school_paper_button_shows_only_when_the_pdf_exists(tk):  # noqa: F811
    ready(tk)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json() == {"status": "none"}      # 그 기능이 꺼져 있다(운영)
    tk.world.mock_paper = {"status": "running", "page_count": None, "pdf_url": None}
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json() == {"status": "waiting"}
    tk.world.mock_paper = {"status": "succeeded", "page_count": 8, "pdf_url": "https://example.com/paper.pdf"}
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json() == {"status": "ready", "url": "https://example.com/paper.pdf", "pages": 8}


# ---------------------------------------------------------------- 선생님이 뚝딱에 올려 둔 기출

def web_only(tk) -> dict:  # noqa: F811
    """비서의 기억에는 없고 뚝딱에만 기출이 있는 선생님(뚝딱 웹에서 올려 둔 경우). 그 기출의 기록을 돌려준다."""
    ready(tk)
    assert tk.c.delete(f"/api/exam-setups/{tk.c.get('/api/exam-setups').json()[0]['id']}").status_code == 200
    return tk.world.school_exam_extractions[0]


def analyses(tk) -> list[dict]:  # noqa: F811
    return posts(tk, "/school-exam/profile/start")


def test_exams_uploaded_on_the_web_are_shown_first_and_nothing_is_analysed_until_the_teacher_picks(tk):  # noqa: F811
    web_only(tk)
    before = len(analyses(tk))
    out = ask(tk)
    ev = tool_event(out)
    assert ev["status"] == "asked" and ev["summary"] == "어느 기출로 할지 여쭤볼게요" and told(tk)["need"] == "pick"
    assert "기출 1부를 뚝딱에서 찾았다" in told(tk)["message"] and "아직 분석하지 않았" in told(tk)["message"]
    card = ev["card"]
    assert card["kind"] == "choices" and card["title"] == "어느 기출로 할까요?" and len(card["items"]) == 1
    assert [(o["key"], o["label"]) for o in card["options"]] == [("use", "이 기출로 분석하기"), ("new", "새 기출 보내기")]
    # 고르기 전에는 분석을 맡기지 않고, 작업 카드도 기억도 없다
    assert len(analyses(tk)) == before and tk.c.get("/api/exam-setups").json() == []
    assert not [t for t in tk.c.get("/api/tasks").json() if t["kind"] == "exam_setup" and t["status"] == "running"]
    # 같은 부탁을 다시 해도 같은 카드다
    assert tool_event(ask(tk))["summary"] == "어느 기출로 할지 여쭤볼게요" and len(analyses(tk)) == before
    # '이 기출로 분석하기'를 고르면 그때 분석하고, 끝나면 확인 카드가 이어진다
    out = ask(tk, "이 기출로 분석해 줘", uploaded="use")
    ev = tool_event(out)
    assert ev["status"] == "asked" and ev["summary"] == "뚝딱에 올려 두신 기출을 분석하고 있어요" and "지금 분석을 맡겼다" in told(tk)["message"]
    assert len(analyses(tk)) == before + 1
    wait_for(lambda: tk.c.get("/api/exam-setups").json(), timeout=30)      # 분석이 끝나면 그 결과를 기억한다
    [nxt] = wait_for(lambda: events_of(tk, "approval_next"), timeout=10)
    assert nxt["meta"]["approval"]["tool"] == "tukddak_mock_exam" and nxt["meta"]["approval"]["title"] == "600크레딧으로 만들까요?"
    assert len(tk.world.school_exam_extractions) == 1 and tk.world.balance() == 1240      # 기출을 다시 올리지 않았다


def test_the_card_tells_what_the_paper_says_and_what_it_could_not_read(tk):  # noqa: F811
    row = web_only(tk)
    [item] = tool_event(ask(tk))["card"]["items"]
    # 학기와 시험 종류를 못 읽었으면 '기말'로 채우지 않는다. 시험지에 적힌 학교가 폴더와 다르면 알린다(흉내 서버의 시험지에는 한빛고라고 적혀 있다)
    assert item["title"] == "학기·시험 종류를 읽지 못했어요" and item["dim"] is True and item["warn"] == "시험지에 적힌 학교는 한빛고예요"
    total = sum(n for _, _, n, _ in tk.world.exam_types)
    assert item["sub"].startswith(f"{total}문항 · ") and item["sub"].endswith("에 올림")
    row["result"]["exam_meta"] = {"school_name": "뚝딱고등학교", "grade": 2, "year": 2026, "semester": 1, "exam_type": "기말", "subject": "영어 I",
                                  "declared_question_count": 28}
    row["created_at"] = "2026-11-26T02:24:41+00:00"
    [item] = tool_event(ask(tk))["card"]["items"]
    assert item == {"title": "2026학년도 1학기 기말고사", "sub": "28문항 · 영어 I · 11월 26일에 올림"}


def test_saying_yes_before_the_card_was_shown_still_shows_the_card(tk):  # noqa: F811
    """모델이 처음부터 uploaded 를 넣어 불러도, 선생님이 카드를 본 적이 없으면 분석하지 않는다."""
    web_only(tk)
    before = len(analyses(tk))
    ev = tool_event(ask(tk, uploaded="use"))
    assert ev["summary"] == "어느 기출로 할지 여쭤볼게요" and ev["card"]["kind"] == "choices" and len(analyses(tk)) == before


def test_choosing_to_send_a_new_exam_leaves_the_uploaded_one_out_for_good(tk):  # noqa: F811
    old = web_only(tk)
    before = len(analyses(tk))
    ask(tk)
    out = ask(tk, "그 기출 말고 새 기출을 보낼게", uploaded="skip")
    assert tool_event(out)["summary"] == "새 기출을 보내 주세요" and told(tk)["need"] == "exams" and len(analyses(tk)) == before
    # 새 기출을 보내 분석이 끝나면, 올려 둔 것은 빼고 새 기출만으로 확인 카드가 이어진다
    assert run_setup(tk, DDUK_MID)["status"] == "done"
    [nxt] = wait_for(lambda: events_of(tk, "approval_next"), timeout=10)
    basis = dict(nxt["meta"]["approval"]["rows"])["기출"]
    assert basis.startswith("2026학년도 1학기 중간고사") and "올려 두신" not in basis and "외 1부" not in basis
    with db.acting_as(TEACHER):
        ex = mockexam.exams_for(next(f for f in mockexam.generation.folders() if f["key"] == FOLDER))
    assert old["id"] not in ex["ids"] and len(ex["ids"]) == 1


def test_sending_a_new_exam_without_answering_the_card_also_leaves_the_uploaded_one_out(tk):  # noqa: F811
    """카드를 누르지 않고 새 기출을 바로 보낸 경우에도, 보여 드린 기출을 다시 끌어오지 않는다."""
    old = web_only(tk)
    ask(tk)
    assert run_setup(tk, DDUK_MID)["status"] == "done"
    [nxt] = wait_for(lambda: events_of(tk, "approval_next"), timeout=10)
    assert nxt["meta"]["approval"]["tool"] == "tukddak_mock_exam"
    with db.acting_as(TEACHER):
        ex = mockexam.exams_for(next(f for f in mockexam.generation.folders() if f["key"] == FOLDER))
    assert old["id"] not in ex["ids"] and len(ex["ids"]) == 1


def test_exams_already_analysed_on_the_web_go_to_the_card_after_one_yes_and_are_not_asked_again(tk, monkeypatch):  # noqa: F811
    """뚝딱 웹에서 이미 분석해 둔 기출이면 고른 뒤 바로 확인 카드가 뜬다. 그 뒤로는 같은 기출을 다시 묻지 않는다."""
    row = web_only(tk)
    profile = stub.exam_profile(stub.EXAM_TYPES)
    monkeypatch.setattr(mockexam.tukddak, "exam_profile_start", lambda ids, *a, **k: {"status": "succeeded", "result": {"profile": profile, "profile_id": "pf-web"}})
    assert tool_event(ask(tk))["summary"] == "어느 기출로 할지 여쭤볼게요"
    card = ask(tk, "이 기출로 분석해 줘", uploaded="use")
    assert card["tool"] == "tukddak_mock_exam" and "뚝딱에 올려 두신 기출이에요" in dict(card["rows"])["기출"]
    tk.c.post(f"/api/approvals/{card['id']}/reject")
    again = ask(tk)
    assert again["tool"] == "tukddak_mock_exam" and "뚝딱에 올려 두신 기출이에요" in dict(again["rows"])["기출"] and tk.c.get("/api/exam-setups").json() == []
    assert row["id"] == tk.world.school_exam_extractions[0]["id"] and len(tk.world.school_exam_extractions) == 1


def test_reasons_are_read_the_way_stage_leaves_them():
    """stage 의 실패한 회차(60문항 중 59문항)가 남긴 모양 그대로: 못 만든 수는 requested_types.missing 에, 이름과 까닭은 자리마다 남긴 기록에 있다."""
    result = {"requested_types": {"missing": {"oe_vocab_error": 2, "imitation:faf28f65": 1, "imitation:cb7dda3a": 1}, "unresolved": []},
              "generation_diagnostics": {"failures": [
                  {"type_id": "implication", "messages": ["not accepted by set runner"]},      # 나중에 채워진 자리의 기록이다. 못 만든 유형이 아니다
                  {"type_id": "oe_vocab_error", "display_name": "서술형 어법오류(어휘오류 교정) / constructed_response_conditions", "status": "source_bundle_planning_failed"},
                  {"type_id": "oe_vocab_error", "display_name": "서술형 어법오류(어휘오류 교정) / constructed_response_conditions", "status": "source_bundle_planning_failed"}]},
              "imitation_lane": {"failures": [{"type_id": "imitation:faf28f65", "display_name": "복수 정답 내용 추론형", "status": "새로 생긴 까닭"}]}}
    assert mockexam.reasons_of(result, {}) == ["못 만든 유형: 서술형 어법오류(어휘오류 교정) 2문항(이 범위의 지문으로는 낼 수 없었어요), 복수 정답 내용 추론형 1문항, 그 밖에 1문항"]
    assert mockexam.reasons_of(result, {}, 1)[0].startswith("주문보다 덜 나온 유형(일부는 다른 유형으로 채웠어요): 서술형 어법오류")      # 모자란 것은 1문항뿐이다. 나머지는 다른 유형으로 채웠다
    assert mockexam.reasons_of(result, {}, 4)[0].startswith("못 만든 유형: ")
    assert mockexam.reasons_of({"requested_types": {"missing": {"x": 2}}}, {}) == []      # 이름을 모르면 숫자만 말한다
    assert mockexam.reasons_of({"generation_diagnostics": {"failures": [{"type_id": "grammar", "messages": ["slot_deadline"]}]}}, {"grammar": "어법"}) == []      # 예전 모양: 유형별 수가 없다


# ---------------------------------------------------------------- 코드 리뷰에서 나온 것

def test_a_login_lost_right_after_the_charge_still_leaves_a_task_that_finishes(tk, monkeypatch):  # noqa: F811
    """차감한 뒤에 생성 서버로 보내다가 로그인이 풀려도, 지켜볼 작업은 남아서 다시 보내고 끝까지 간다(차감만 되고 아무도 모르는 일이 없다)."""
    from app import tukddak

    ready(tk)
    real, calls = tukddak.mock_dispatch, []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise tukddak.LoginExpired()
        return real(*a, **k)

    monkeypatch.setattr(tukddak, "mock_dispatch", flaky)
    monkeypatch.setattr(mockexam, "REDISPATCH_SEC", 0.3)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    task = made(tk)
    assert task["status"] == "done" and task["outcome"]["made"] == 3 and task["outcome"]["charged"] == 60 and len(calls) == 2
    assert len(posts(tk, "prepare_school_exam_mock_task")) == 1 and not events_of(tk, "approval_failed")


def test_a_login_that_expires_midway_does_not_abandon_the_round(tk, monkeypatch):  # noqa: F811
    """만드는 동안 로그인이 풀려도 포기하지 않는다. 다시 통하면 이어서 문제지로 묶고 닫는다."""
    from app import tukddak

    ready(tk)
    real, left = tukddak.mock_row, {"n": 0}

    def flaky(*a, **k):
        if left["n"] > 0:
            left["n"] -= 1
            raise tukddak.LoginExpired()
        return real(*a, **k)

    monkeypatch.setattr(tukddak, "mock_row", flaky)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    left["n"] = 3
    task = made(tk)
    assert task["status"] == "done" and task["outcome"]["made"] == 3 and mock_task(tk)["status"] == "done"
    assert [s["text"] for s in task["steps"]].count("뚝딱 로그인이 만료됐어요. 다시 로그인하시면 이어서 마무리해요") == 1 and not events_of(tk, "generation_lost")


def test_when_the_refund_cannot_be_seen_it_does_not_say_nothing_was_charged(tk, monkeypatch):  # noqa: F811
    from app import tukddak

    ready(tk)
    tk.world.mock_deliver = 0

    def down(_charge):
        raise tukddak.TukddakError("UNREACHABLE", "원장을 읽지 못했어요", 503)

    monkeypatch.setattr(tukddak, "mock_ledger", down)
    card = ask(tk, count=3)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    o = made(tk)["outcome"]
    assert "차감된 크레딧은 없어요" not in o["headline"] and "쓴 60크레딧의 환불은 아직 확인하지 못했어요. 뚝딱의 크레딧 내역을 확인해 주세요." in o["headline"]


def test_a_spoken_change_to_one_line_keeps_the_rest_of_the_card(tk, monkeypatch):  # noqa: F811
    """말로 한 줄만 고치면, 보고 있던 카드의 나머지 줄과 범위는 그대로다(30문항 기준으로 다시 나누지 않는다)."""
    ready(tk)
    picked, real = [], mockexam._pick_folder
    monkeypatch.setattr(mockexam, "_pick_folder", lambda wanted: (picked.append(wanted), real(wanted))[1])
    first = ask(tk, count=20)
    rows = first["form"]["types"]
    one = next(r for r in rows if r["count"] >= 2)
    second = ask(tk, "그 유형만 한 문항 줄여 줘", types=[{"type_id": one["type_id"], "count": one["count"] - 1}])
    after = {r["type_id"]: r["count"] for r in second["form"]["types"]}
    assert sum(after.values()) == 19 and second["title"] == "380크레딧으로 만들까요?" and after[one["type_id"]] == one["count"] - 1
    assert all(after[r["type_id"]] == r["count"] for r in rows if r["type_id"] != one["type_id"])
    third = ask(tk, "더 어렵게 해 줘", difficulty="더 어렵게")      # 난이도만 바꿔도 줄은 그대로다
    assert {r["type_id"]: r["count"] for r in third["form"]["types"]} == after and dict(third["rows"])["난이도"] == "더 어렵게"
    # 학교를 다시 말하지 않아도 보고 있던 카드의 학교다(stage 에서는 분석을 기억해 둔 다른 학교로 넘어갔다). 앞의 카드는 닫혀 한 장만 남는다
    assert picked == [None, FOLDER, FOLDER]
    assert [a["id"] for a in tk.c.get("/api/approvals").json() if a["status"] == "pending"] == [third["id"]]


def test_a_school_that_is_not_in_tukddak_is_not_swapped_for_the_only_one(tk):  # noqa: F811
    ready(tk)
    out = ask(tk, folder="새별고 1학년")
    ev = tool_event(out)      # 확인 카드가 떴다면 여기서 걸린다
    assert ev["status"] == "asked" and ev["summary"] == "그 학교는 아직 뚝딱에 없어요" and "다른 학교의 것으로 만들지 않는다" in told(tk)["message"]


def test_if_the_card_cannot_follow_the_analysis_the_next_steps_come_back(tk, monkeypatch):  # noqa: F811
    from app.gateway import Refused

    ask(tk)      # 기출이 없어 부탁을 미뤄 둔다

    def broken(*_a, **_k):
        raise Refused("그 범위의 지문을 찾지 못했다")

    monkeypatch.setattr(mockexam, "_card", broken)
    assert run_setup(tk, DDUK)["status"] == "done"
    [note] = wait_for(lambda: [e for e in events_of(tk, "mock_note") if "바로 잇지 못했어요" in e["meta"]["headline"]], timeout=10)
    assert [o["key"] for o in note["meta"]["card"]["options"]][:2] == ["variant", "mock"] and not events_of(tk, "approval_next")


def test_while_an_earlier_exam_waits_for_the_teachers_answer_it_says_so(tk):  # noqa: F811
    """앞의 기출이 일부만 읽혀 선생님의 답을 기다리는 중이면 '분석이 돌고 있다'고 하지 않는다(그러면 선생님도 비서도 기다리기만 한다)."""
    ready(tk)
    with db.acting_as(TEACHER):
        db.q("""insert into tasks (user_id, title, kind, input, status, progress, steps)
                values (:u, '기출 분석', 'exam_setup', cast(:i as jsonb), 'running', 40, cast('[]' as jsonb))""",
             u=db.uid(), i=db.jsonb({"phase": "consent", "folder_key": FOLDER, "folder": "뚝딱고등학교 2학년"}))
    ev = tool_event(ask(tk))
    assert ev["status"] == "asked" and ev["summary"] == "앞의 기출이 선생님의 답을 기다리고 있어요"
    assert "그것부터 정해야 한다" in told(tk)["message"] and "분석이 아직 돌고 있다" not in told(tk)["message"]
    assert not [a for a in tk.c.get("/api/approvals").json() if a["status"] == "pending"]
    with db.acting_as(TEACHER):      # 검사가 넣은 작업이라 스스로 끝나지 않는다. 닫아 둔다
        db.q("update tasks set status='cancelled' where user_id=:u and kind='exam_setup' and status='running'", u=db.uid())


# ---------------------------------------------------------------- 먼저 권하기

def test_a_near_exam_gets_one_suggestion_that_only_opens_the_card(tk):  # noqa: F811
    ready(tk)
    with db.acting_as(TEACHER):
        [card] = mockexam.suggestions()
        assert card["dedupe_key"] == f"mock:{FOLDER}:2026-s2final" and card["category"] == "material" and card["action"]["tool"] == "tukddak_mock_exam"
        assert card["body"] == "뚝딱고등학교 2학년 2학기 기말고사가 8일 남았어요. 분석해 둔 기출과 저장해 두신 범위로 동형모의고사 30문항을 만들어 둘까요?"
        assert workflows._store_cards([card]) == 1 and workflows._store_cards(mockexam.suggestions()) == 0      # 같은 시험에 다시 권하지 않는다
    shown = next(c for c in tk.c.get("/api/cards").json() if c["action"])
    assert shown["action"]["button"] == "확인 카드 보기" and dict(shown["action"]["rows"])["크레딧"] == "600 (확인 카드에서 한 번 더 보여 드려요)"
    r = tk.c.post(f"/api/cards/{shown['id']}/accept").json()
    assert r["generation"]["started"] is False and r["generation"]["approval_id"]
    # 눌러도 만들기는 시작되지 않는다. 대화에 확인 카드만 뜬다
    appr = next(a for a in tk.c.get("/api/approvals").json() if a["id"] == r["generation"]["approval_id"])
    assert appr["status"] == "pending" and appr["tool"] == "tukddak_mock_exam" and appr["title"] == "600크레딧으로 만들까요?"
    assert posts(tk, "prepare_school_exam_mock_task") == [] and tk.world.balance() == 1240
    # 이번 시험의 동형모의고사를 만들고 나면 더 권하지 않는다
    tk.thread = r["generation"]["thread_id"]
    tk.c.post(f"/api/approvals/{appr['id']}/approve")
    assert made(tk)["status"] == "done"
    with db.acting_as(TEACHER):
        assert mockexam.suggestions() == []


def test_without_a_saved_range_the_suggestion_asks_for_the_range_first(tk):  # noqa: F811
    """범위는 뚝딱 웹의 홈에서만 저장된다. 비서만 쓰는 선생님에게도 권하고, 누르면 대화에서 범위부터 여쭌다."""
    ready(tk)
    tk.world.user_preferences[:] = [p for p in tk.world.user_preferences if not p["key"].startswith("home_seasons:ranges:")]
    with db.acting_as(TEACHER):
        [card] = mockexam.suggestions()
        assert card["body"].endswith("분석해 둔 기출로 동형모의고사 30문항을 만들어 둘까요? 누르면 시험 범위부터 여쭤볼게요.")
        assert "refs" not in card["action"]["args"] and card["action"]["button"] == "범위 알려 주기" and dict(card["action"]["rows"])["범위"] == "누르면 여쭤볼게요"
        workflows._store_cards([card])
    shown = next(c for c in tk.c.get("/api/cards").json() if c["action"])
    r = tk.c.post(f"/api/cards/{shown['id']}/accept").json()
    assert r["generation"]["started"] is False and not r["generation"].get("approval_id")
    with db.acting_as(TEACHER):
        [m] = db.q("select content from messages where thread_id=:t", t=r["generation"]["thread_id"])
    assert m["content"].startswith("뚝딱고등학교 2학년 동형모의고사 30문항을 준비할게요. 기출은 준비돼 있으니 이번 시험 범위만 알려 주세요.")
    assert not [a for a in tk.c.get("/api/approvals").json() if a["tool"] == "tukddak_mock_exam"] and posts(tk, "prepare_school_exam_mock_task") == []


def test_exams_uploaded_on_the_web_are_enough_for_a_suggestion(tk):  # noqa: F811
    """비서로 기출을 등록한 적이 없어도, 뚝딱에 올려 둔 기출이 있는 학교의 시험이 가까우면 권한다."""
    with db.acting_as(TEACHER):
        assert mockexam.suggestions() == []      # 비서도 뚝딱도 기출을 모른다
    ready(tk)
    assert tk.c.delete(f"/api/exam-setups/{tk.c.get('/api/exam-setups').json()[0]['id']}").status_code == 200      # 비서의 기억에는 없고 뚝딱에만 기출이 있다
    with db.acting_as(TEACHER):
        [card] = mockexam.suggestions()
    assert "올려 두신 기출과 저장해 두신 범위로 동형모의고사 30문항을 만들어 둘까요?" in card["body"] and dict(card["action"]["rows"])["기출"].startswith("뚝딱에 올려 두신 ")


def test_a_suggestion_for_uploaded_exams_opens_the_pick_card_and_analyses_nothing(tk):  # noqa: F811
    """뚝딱에 올려 둔 기출로 권한 제안을 눌러도 바로 분석하지 않는다. 대화에 고르는 카드가 뜬다."""
    web_only(tk)
    before = len(analyses(tk))
    with db.acting_as(TEACHER):
        assert workflows._store_cards(mockexam.suggestions()) == 1
    shown = next(c for c in tk.c.get("/api/cards").json() if c["action"])
    r = tk.c.post(f"/api/cards/{shown['id']}/accept").json()
    assert r["generation"]["started"] is False and not r["generation"].get("approval_id")
    last = tk.c.get(f"/api/threads/{r['generation']['thread_id']}/messages").json()[-1]
    assert last["content"] == "뚝딱고등학교 2학년은 뚝딱에 올려 두신 기출이 1부 있어요. 이 기출로 분석할까요, 새 기출을 보내 주실래요?"
    [tool] = last["meta"]["tools"]
    assert tool["status"] == "asked" and tool["card"]["kind"] == "choices" and [o["key"] for o in tool["card"]["options"]] == ["use", "new"]
    assert len(analyses(tk)) == before and not [a for a in tk.c.get("/api/approvals").json() if a["tool"] == "tukddak_mock_exam"]


def test_no_suggestion_without_an_analysed_exam_or_when_the_exam_is_far(tk):  # noqa: F811
    with db.acting_as(TEACHER):
        assert mockexam.suggestions() == []      # 기출 분석이 없다
    ready(tk)
    for p in tk.world.user_preferences:
        if p["key"].startswith("home_seasons:seasons:"):
            p["value"]["examDate"] = "2099-01-01"
    with db.acting_as(TEACHER):
        assert mockexam.suggestions() == [] and examsetup.for_folder(FOLDER)


@needs_chromium
def test_the_paper_comes_out_as_pdf_and_hwpx_though_it_has_no_cover_setting(tk, monkeypatch):  # noqa: F811
    """동형모의고사 문제지에는 뚝딱 화면에 표지 칸이 없다. 그래도 PDF 와 한글 파일을 받는다(표지 스위치를 기다리다 그만두지 않는다)."""
    import dataclasses

    from app import auth, export

    ready(tk)
    tk.c.post(f"/api/approvals/{ask(tk, count=3)['id']}/approve")
    task = made(tk)
    monkeypatch.setattr(export, "settings", dataclasses.replace(export.settings, tukddak_web_url=auth.cfg.supabase_url))
    sheet = next(s for s in tk.world.worksheet_sheets if s["id"] == task["outcome"]["sheet_id"])
    # 물려받은 설정에 표지와 표지 사진이 켜져 있어도(문제지에는 표지 칸이 없다) 표지를 기다리다 실패하지 않는다
    sheet["material_settings"] = {"view": {"showAnswerSheet": True, "showExplanationSheet": True, "coverEnabled": True, "coverTemplate": "photo",
                                           "coverPhotoPath": "covers/12345678-1234-1234-abcd-000000000001.png"}}
    with db.acting_as(TEACHER):
        t = export.check(task["id"], "hwpx")      # 워크북과 달리 한글 파일도 된다
        token = export._token()
    assert t["kind"] == "mock"
    url = f"{auth.cfg.supabase_url}/worksheet?project={t['project_id']}&sheet={t['sheet_id']}"
    pdf = export._run_browser(url, t["sheet_id"], token, "pdf", lambda _: None, mock=True)
    assert pdf["data"].startswith(b"%PDF") and pdf["pages"] >= 1
    assert export.check_hwpx(export._run_browser(url, t["sheet_id"], token, "hwpx", lambda _: None, mock=True)["data"])["paragraphs"] > 0
