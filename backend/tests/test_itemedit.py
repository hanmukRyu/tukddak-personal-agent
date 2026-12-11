"""만든 문항 하나만 고치기(app/itemedit.py, 이슈 #66 의 6번): 그 문항만 다시 만들기, 정답만 바꾸기. 뚝딱은 흉내 서버가 맡는다.

확인 카드를 띄울 때까지는 뚝딱에 쓰는 것이 없고, 선생님이 '바꾸기'를 눌러야 그 문항 한 줄만 바뀐다. 크레딧은 들지 않는다.
"""

import pytest

from app import db, gateway, itemcheck, itemedit, tools
from app.llm import LLMResult
from tests.conftest import wait_for
from evals.tukddak_stub import TEACHER
from tests.test_generation import EXT, ask, call, finished, say, tk  # noqa: F401

FOUR = [{"type_id": 12, "count": 4}]      # 지문 4개에 한 문항씩


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(itemedit, "ENABLED", True)


def made(tk, **world) -> dict:  # noqa: F811
    """변형문제 4문항을 만들어 둔다. 맡긴 일을 돌려준다."""
    tk.world.item_sec = 0.03
    for k, v in world.items():
        setattr(tk.world, k, v)
    card = ask(tk, types=FOUR, count=4)
    tk.c.post(f"/api/approvals/{card['id']}/approve")
    return finished(tk)


def rows_of(tk, task: dict) -> list[dict]:  # noqa: F811
    return sorted((i for i in tk.world.worksheet_sheet_items if i["sheet_id"] == task["outcome"]["sheet_id"]), key=lambda i: i["display_order"])


def edit(tk, **args) -> dict:  # noqa: F811
    """"3번만 다시 만들어 줘": 비서가 도구를 부른다. 확인 카드가 떴으면 카드를, 아니면 그 답의 이벤트를 돌려준다."""
    tk.fake.script = [call("tukddak_edit_item", **args), LLMResult("카드에서 확인해 주세요.")]
    events = say(tk.c, "3번만 고쳐 줘", tk.thread)
    return next((e["approval"] for e in events if e["type"] == "approval"), None) or {"events": events}


def press(tk, card: dict) -> dict:  # noqa: F811
    """'바꾸기'를 누르고 그 일이 끝날 때까지 기다린다. 대화에 남은 결과 한 줄을 돌려준다."""
    assert tk.c.post(f"/api/approvals/{card['id']}/approve").json() == {"ok": True}
    return wait_for(lambda: next((m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json()
                                  if m["meta"].get("approval_id") == card["id"] and m["meta"].get("kind") in ("approval_done", "approval_failed")), None), timeout=20)


def patches(tk) -> list[dict]:  # noqa: F811
    return [b for m, path, b in tk.world.requests if m == "PATCH" and path.endswith("/worksheet_sheet_items")]


def regens(tk) -> list[dict]:  # noqa: F811
    return [b for m, path, b in tk.world.requests if m == "POST" and path.endswith("/material-item-regenerate")]


# ---------------------------------------------------------------- 켜 두지 않았을 때

def test_the_tool_is_not_offered_until_it_is_switched_on(tk):  # noqa: F811
    made(tk)
    spec = gateway.REGISTRY["tukddak_edit_item"]
    assert not spec.offered() and "tukddak_edit_item" not in {t["name"] for t in tools.tool_definitions()}
    out = edit(tk, number=3, request="다시 만들어 줘")
    assert "events" in out and regens(tk) == [] and patches(tk) == []


def test_switched_on_it_is_offered(tk, on):  # noqa: F811
    assert gateway.REGISTRY["tukddak_edit_item"].offered() and "tukddak_edit_item" in {t["name"] for t in tools.tool_definitions()}


# ---------------------------------------------------------------- 그 문항만 다시 만들기

def test_regenerating_one_item_shows_the_new_item_and_changes_nothing_until_pressed(tk, on):  # noqa: F811
    task = made(tk, wrong_key=(3,))
    before, balance = [dict(i) for i in rows_of(tk, task)], tk.world.balance()
    starts = len(tk.world.starts())
    card = edit(tk, number=3, request="정답이 하나가 되게 다시 만들어 줘")
    rows = dict(card["rows"])
    assert card["title"] == "3번을 이 문항으로 바꿀까요?" and card["labels"] == ["취소", "바꾸기"] and card["tier"] == "T2"
    assert rows["자료"].endswith("· 3번") and rows["요청"] == "정답이 하나가 되게 다시 만들어 줘" and rows["정답"] == "⑤ → ②"
    assert rows["달라진 점"] == "요청에 맞춰 정답과 해설을 다시 맞췄어요."
    assert card["note"] == "바꾸면 원래 문항은 뚝딱의 문제지에서 사라져요. 크레딧은 들지 않아요."
    # 카드에 새 문항이 통째로 실린다: 발문, 지문, 선지, 정답, 해설
    shown = card["detail"]["question"]
    assert card["detail"]["kind"] == "question" and shown["no"] == 3 and shown["answer"] == "2" and len(shown["choices"]) == 5
    assert shown["passage"] == before[2]["passage"] and shown["explanation"].startswith("(다시 만든 해설)")
    # 뚝딱 웹이 보내는 것과 같은 요청이 한 번 나갔다. 정답표와 해설을 포함한 지금의 문항, 유형의 주소, 한 문항
    [req] = regens(tk)
    assert set(req) == {"instructions", "spec", "item", "context"} and req["instructions"] == "정답이 하나가 되게 다시 만들어 줘"
    assert req["spec"] == {"l1": "blank", "l2": "word", "count": 1, "grade": "고2", "difficulty": "중"}
    assert set(req["item"]) == {"instruction", "passage", "passage_sub", "choices", "answer", "answer_text", "condition_text", "word_bank", "answer_space", "full_details"}
    assert req["item"]["answer"] == "5" and req["item"]["passage"] == before[2]["passage"]
    assert set(req["context"]) == {"source_year", "source_month", "source_grade", "source_organization", "source_question_number"}
    # 누르기 전: 뚝딱의 문항은 그대로이고 크레딧도 그대로다
    assert rows_of(tk, task) == before and patches(tk) == [] and tk.world.balance() == balance

    assert press(tk, card)["meta"]["done_text"] == "3번을 새 문항으로 바꿨어요"
    after = rows_of(tk, task)
    assert after[2]["answer"] == "2" and after[2]["full_details"].startswith("(다시 만든 해설)") and after[2]["modification_note"] == "정답이 하나가 되게 다시 만들어 줘"
    assert after[2]["edit_state"] is None and after[2]["difficulty"] == 3 and after[2]["content"] == after[2]["passage"]
    assert (after[2]["id"], after[2]["display_order"], after[2]["question_type_id"]) == (before[2]["id"], 2, before[2]["question_type_id"])
    assert [i for n, i in enumerate(after) if n != 2] == [b for n, b in enumerate(before) if n != 2]
    # 그 문항 한 줄만, 읽었을 때 그대로일 때만 바꿨다. 자료를 다시 만들지 않았고 크레딧도 들지 않았다
    [patch] = patches(tk)
    assert not {"id", "sheet_id", "display_order", "variation_id", "parent_id", "original_question_id", "question_type_id", "source_year"} & set(patch)
    assert len(tk.world.starts()) == starts and tk.world.balance() == balance
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert view[2]["answer"] == "2" and view[2]["explanation"].startswith("(다시 만든 해설)")


def test_the_first_items_preview_on_the_result_card_follows_the_change(tk, on):  # noqa: F811
    task = made(tk)
    card = edit(tk, number=1, request="해설을 더 자세히")
    press(tk, card)
    assert tk.c.get("/api/tasks").json()[0]["outcome"]["first"]["explanation"].startswith("(다시 만든 해설)")
    assert task["outcome"]["first"]["explanation"] != tk.c.get("/api/tasks").json()[0]["outcome"]["first"]["explanation"]


def test_nothing_is_applied_when_the_item_changed_after_the_card(tk, on):  # noqa: F811
    task = made(tk, wrong_key=(3,))
    card = edit(tk, number=3, request="다시 만들어 줘")
    row = rows_of(tk, task)[2]
    row.update(instruction="선생님이 뚝딱 웹에서 고친 발문", updated_at="2031-01-01T00:00:00Z")      # 카드를 띄운 뒤 선생님이 웹에서 고쳤다
    done = press(tk, card)
    now = rows_of(tk, task)[2]
    assert now["instruction"] == "선생님이 뚝딱 웹에서 고친 발문" and now["answer"] == "5" and "modification_note" not in now
    assert done["meta"]["kind"] == "approval_failed" and done["meta"]["reason"] == "카드를 띄운 뒤에 3번 문항이 뚝딱에서 바뀌어서 아무것도 바꾸지 않았어요. 지금의 문항으로 다시 말씀해 주세요."


def test_tukddaks_refusal_is_passed_on_and_the_original_stays(tk, on):  # noqa: F811
    task = made(tk)
    tk.world.regen_error = ("unsupported_instruction", "유형을 바꾸는 요청은 한 문항 재생성에서 지원하지 않아요.")
    out = edit(tk, number=2, request="이 문항을 어법 문제로 바꿔 줘")
    assert "events" in out and patches(tk) == []
    told = [e for e in out["events"] if e["type"] == "tool" and e.get("name") == "tukddak_edit_item"]
    assert told and told[-1].get("summary") == "다시 만들지 못했어요"
    refused = [a for a in tk.c.get("/api/audit").json() if a["tool"] == "tukddak_edit_item"][0]
    assert refused["outcome"] == "refused" and "유형을 바꾸는 요청은" in str(refused)
    assert rows_of(tk, task)[1]["answer"] == "2"


@pytest.mark.parametrize("args, summary", [
    ({"number": 9, "request": "다시"}, "그 번호의 문항이 없어요"),
    ({"number": 0, "request": "다시"}, "그 번호의 문항이 없어요"),
    ({"number": 2}, "어떻게 고칠지 여쭤볼게요"),
    ({"number": 2, "answer": 2}, "이미 그 정답이에요"),
    ({"number": 2, "answer": 7}, "몇 번으로 바꿀지 여쭤볼게요"),
    ({"number": 2, "answer": 4, "request": "정답을 4번으로"}, "어떻게 고칠지 다시 볼게요"),      # 정답만 바꿀지 다시 만들지 서버가 짐작하지 않는다
    ({"number": 2, "request": "다시", "task_id": 999999}, "고칠 자료를 찾지 못했어요"),
])
def test_it_refuses_without_asking_tukddak_when_the_request_cannot_be_done(tk, on, args, summary):  # noqa: F811
    made(tk)
    out = edit(tk, **args)
    told = [e for e in out["events"] if e["type"] == "tool" and e.get("name") == "tukddak_edit_item"]
    assert told[-1].get("summary") == summary and regens(tk) == [] and patches(tk) == []


def test_a_workbook_item_is_not_edited_here(tk, on):  # noqa: F811
    tk.world.item_sec = 0.03
    tk.fake.script = [call("tukddak_generate", kind="workbook", refs=EXT[:1], types=["vocab_test", "fill_blank"]), LLMResult("아래에서 확인해 주세요.")]
    events = say(tk.c, "3과 워크북 만들어 줘")
    tk.thread = next(e["thread_id"] for e in events if e["type"] == "thread")
    tk.c.post(f"/api/approvals/{next(e['approval'] for e in events if e['type'] == 'approval')['id']}/approve")
    assert finished(tk)["outcome"]["sheet_id"]
    out = edit(tk, number=1, request="다시")
    told = [e for e in out["events"] if e["type"] == "tool" and e.get("name") == "tukddak_edit_item"]
    assert told[-1].get("summary") == "워크북 문항은 아직 못 고쳐요" and regens(tk) == [] and patches(tk) == []


# ---------------------------------------------------------------- 정답만 바꾸기

def test_changing_only_the_answer_touches_only_the_answer(tk, on):  # noqa: F811
    task = made(tk)
    before = dict(rows_of(tk, task)[1])
    card = edit(tk, number=2, answer=4)
    rows = dict(card["rows"])
    assert card["title"] == "2번의 정답을 바꿀까요?" and rows["정답"] == "② → ④" and "그대로" in rows["해설"] and card["detail"] is None
    assert card["note"] == "뚝딱의 문제지에 바로 반영돼요. 크레딧은 들지 않아요."
    assert regens(tk) == [] and patches(tk) == [] and rows_of(tk, task)[1]["answer"] == "2"
    assert press(tk, card)["meta"]["done_text"] == "2번의 정답을 바꿨어요"
    [patch] = patches(tk)
    assert set(patch) == {"answer", "updated_at"} and patch["answer"] == "4"
    after = rows_of(tk, task)[1]
    assert after["answer"] == "4" and after["full_details"] == before["full_details"] and after["choices"] == before["choices"]


def test_a_mock_exams_item_is_edited_like_a_variant_item(tk, on):  # noqa: F811
    """동형모의고사의 문항은 변형문제와 같은 표에 같은 모양으로 담긴다. 여기서는 맡긴 일의 종류만 동형모의고사로 바꿔 본다."""
    task = made(tk)
    with db.acting_as(TEACHER):
        db.q("update tasks set input = jsonb_set(input, '{kind}', '\"mock\"') where id=:i", i=task["id"])
    card = edit(tk, number=2, answer=4)
    assert card["title"] == "2번의 정답을 바꿀까요?"
    press(tk, card)
    assert rows_of(tk, task)[1]["answer"] == "4"


def test_an_item_edited_in_the_web_editor_keeps_its_answer_here(tk, on):  # noqa: F811
    task = made(tk)
    tk.c.get(f"/api/generations/{task['id']}/items")      # 한 번 읽어 고친 때와 편집 상태가 붙게 한다
    rows_of(tk, task)[1]["edit_state"] = {"baseline": {}, "marks": []}
    out = edit(tk, number=2, answer=4)
    told = [e for e in out["events"] if e["type"] == "tool" and e.get("name") == "tukddak_edit_item"]
    assert told[-1].get("summary") == "뚝딱 웹에서 고친 문항이에요" and patches(tk) == []


# ---------------------------------------------------------------- 만든 문항 확인(#82)과 함께

def test_the_new_item_is_solved_once_and_the_held_list_follows(tk, on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk, wrong_key=(3,))
    assert task["outcome"]["headline"] == "변형문제 4문항 다 만들었어요. 1문항은 한 번 확인해 주세요(3번)."
    card = edit(tk, number=3, request="정답이 하나가 되게")
    assert "확인" not in dict(card["rows"])      # 새 문항은 풀어 보니 정답표와 같다
    press(tk, card)
    o = tk.c.get("/api/tasks").json()[0]["outcome"]
    assert o["review"]["held"] == [] and o["headline"] == "변형문제 4문항 다 만들었어요."
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert [v["check"]["state"] for v in view] == ["ok", "ok", "ok", "ok"]


def test_a_new_item_that_still_looks_wrong_says_so_on_the_card(tk, on, monkeypatch):  # noqa: F811
    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk)
    tk.world.regen_candidate = {"answer": "5"}      # 다시 만든 문항의 정답표가 또 틀렸다
    card = edit(tk, number=2, request="더 어렵게")
    assert dict(card["rows"])["확인"] == "풀어 보니 ②이 답으로 나왔어요(정답표는 ⑤)."
    press(tk, card)
    o = tk.c.get("/api/tasks").json()[0]["outcome"]
    assert [(h["no"], h["why"]) for h in o["review"]["held"]] == [(2, "풀어 보니 ②이 답으로 나왔어요(정답표는 ⑤).")]
    assert o["headline"] == "변형문제 4문항 다 만들었어요. 1문항은 한 번 확인해 주세요(2번)."
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert view[1]["check"]["state"] == "held"


# ---------------------------------------------------------------- 리뷰(#83)에서 나온 것

def done_card(tk, task: dict) -> dict:  # noqa: F811
    """대화에 남은 결과 카드가 그리는 값(메시지에 적힌 것)."""
    return [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["meta"].get("kind") == "generation_done" and m["meta"].get("task_id") == task["id"]][0]["meta"]


def test_the_result_card_in_the_chat_follows_the_change(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 첫 번째): 대화의 결과 카드는 메시지에 적힌 값으로 그린다. 문항을 바꾼 뒤에도 옛 첫 문항과 옛 보류가 남았다."""
    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk, wrong_key=(1,))
    was = done_card(tk, task)
    assert was["review"]["held"][0]["no"] == 1 and was["first"]["answer"] == "5" and "(1번)" in was["headline"]
    press(tk, edit(tk, number=1, request="정답이 하나가 되게"))
    now = done_card(tk, task)
    assert now["review"]["held"] == [] and now["first"]["answer"] == "2" and now["headline"] == "변형문제 4문항 다 만들었어요."
    assert now["first"]["explanation"].startswith("(다시 만든 해설)") and (now["made"], now["charged"]) == (was["made"], was["charged"])


def test_changing_an_answer_does_not_leave_the_item_counted_as_solved(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 첫 번째): 풀어 본 네 문항 가운데 하나의 정답을 바꾸면, 그 문항은 더는 풀어 본 문항이 아니다."""
    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk)
    r = task["outcome"]["review"]
    assert (r["solved"], r["skipped"], r["held"]) == (4, 0, [])
    press(tk, edit(tk, number=2, answer=4))
    r = tk.c.get("/api/tasks").json()[0]["outcome"]["review"]
    assert (r["solved"], r["skipped"]) == (3, 1) and len(r["ok"]) == 3 and r["held"] == []
    assert done_card(tk, task)["review"]["solved"] == 3
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert [v.get("check", {}).get("state") for v in view] == ["ok", None, "ok", "ok"]
    # 다시 만든 문항은 새로 풀어 본 결과로 센다
    press(tk, edit(tk, number=2, request="다시 만들어 줘"))
    r = tk.c.get("/api/tasks").json()[0]["outcome"]["review"]
    assert (r["solved"], r["skipped"]) == (4, 0) and len(r["ok"]) == 4


def test_the_school_format_pdf_is_not_offered_after_an_item_was_changed(tk, on):  # noqa: F811
    """리뷰(#83, 첫 번째): 학교 시험지 양식 PDF 는 고치기 전의 문항으로 만든 파일이다. 문항을 바꾼 뒤에도 그대로 내주면 옛 문항이 나간다."""
    task = made(tk)
    with db.acting_as(TEACHER):
        db.q("""update tasks set input = input || '{"kind": "mock", "mock_exam_id": "00000000-0000-4000-8000-00000000abcd"}'::jsonb where id=:i""", i=task["id"])
    tk.world.mock_paper = {"status": "succeeded", "page_count": 8, "pdf_url": "https://example.com/paper.pdf"}
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json()["status"] == "ready"
    card = edit(tk, number=2, answer=4)
    assert "학교 시험지 양식 PDF" in card["note"]      # 누르기 전에 알린다
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json()["status"] == "ready"      # 누르기 전에는 그대로다
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper/file", follow_redirects=False).headers["location"] == "https://example.com/paper.pdf"
    press(tk, card)
    assert tk.c.get(f"/api/mock-exams/{task['id']}/school-paper").json() == {"status": "none", "edited": True}
    # 리뷰(#83, 다섯 번째): 화면이 예전에 받아 둔 단추를 그대로 들고 있어도, 단추가 여는 주소는 누른 때에 다시 확인한다
    late = tk.c.get(f"/api/mock-exams/{task['id']}/school-paper/file", follow_redirects=False)
    assert late.status_code == 409 and "location" not in late.headers and "문항을 고친 뒤" in late.text


def test_an_item_that_still_duplicates_another_stays_marked(monkeypatch):
    """리뷰(#83, 두 번째): 다시 만든 문항이 해설만 달라졌으면 2번은 여전히 1번과 겹친다. 겹친다는 보류를 그냥 내리면 안 된다."""
    from tests.test_itemcheck import q, solved_as

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    items = [q(id="a", full_details="옛 해설"), q(id="b"), q(id="c", passage="Other passage.")]
    solved_as(monkeypatch, {})
    r = itemcheck.review(items, "variant")
    assert [(h["no"], h["kind"]) for h in r["held"]] == [(2, "duplicate")] and (r["solved"], r["skipped"]) == (2, 0)

    def after(number, row, **more):
        old = items[number - 1]
        now = [row if it["id"] == old["id"] else it for it in items]
        new = itemedit.review_after(r, {"item_id": old["id"], "number": number, "was_solvable": True, **more}, now)
        return new, [v.get("check", {}).get("state") for v in itemcheck.marks(new, [{} for _ in now], now)]

    # 1번을 다시 만들었는데 해설만 달라졌다: 2번은 여전히 1번과 겹친다
    new, shown = after(1, dict(items[0], full_details="새 해설"), check={"state": "ok"})
    assert [(h["no"], h["kind"]) for h in new["held"]] == [(2, "duplicate")] and shown == ["ok", "held", "ok"] and new["solved"] == 2
    # 2번(겹친다던 문항)을 다시 만들었는데 해설만 달라졌다: 여전히 겹친다
    new, shown = after(2, dict(items[1], full_details="새 해설"), check={"state": "ok"})
    assert [(h["no"], h["kind"]) for h in new["held"]] == [(2, "duplicate")] and shown == ["ok", "held", "ok"] and new["solved"] == 2
    # 1번의 지문이 달라졌다: 2번은 더는 겹치지 않는다. 2번은 풀어 본 적이 없는 문항이다
    new, shown = after(1, dict(items[0], passage="A new passage."), check={"state": "ok"})
    assert new["held"] == [] and shown == ["ok", None, "ok"] and (new["solved"], new["skipped"]) == (2, 1)
    # 2번의 지문이 달라졌다: 보류가 내려가고 새로 풀어 본 결과가 올라간다
    new, shown = after(2, dict(items[1], passage="A new passage."), check={"state": "ok"})
    assert new["held"] == [] and shown == ["ok", "ok", "ok"] and (new["solved"], new["skipped"]) == (3, 0)


def test_flaws_seen_without_solving_are_judged_again_on_the_sheet_as_it_is_now(monkeypatch):
    """리뷰(#83, 세 번째): 풀기 전에 보이는 흠은 바꾼 뒤의 문제지로 다시 가린다. 바꾼 문항의 보류를 그냥 내리면 고쳐지지 않은 흠이 사라진다."""
    from tests.test_itemcheck import q, solved_as

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    solved_as(monkeypatch, {})
    # 같은 선지가 둘인 문항의 정답만 바꿨다: 선지는 그대로다
    twins = [q(id="a", choices=("A", "B", "B", "D", "E")), q(id="b", passage="Other passage.")]
    r = itemcheck.review(twins, "variant")
    assert [(h["no"], h["kind"]) for h in r["held"]] == [(1, "same_choice")] and (r["solved"], r["skipped"]) == (1, 0)
    new = itemedit.review_after(r, {"item_id": "a", "number": 1, "mode": "answer", "was_solvable": False}, [dict(twins[0], answer="4"), twins[1]])
    assert [(h["no"], h["kind"]) for h in new["held"]] == [(1, "same_choice")] and (new["solved"], new["skipped"]) == (1, 0)
    # 같은 문항 셋 가운데 첫째를 다시 만들었다: 남은 둘은 여전히 서로 겹친다
    three = [q(id="a"), q(id="b"), q(id="c")]
    r = itemcheck.review(three, "variant")
    assert [(h["no"], h["kind"]) for h in r["held"]] == [(2, "duplicate"), (3, "duplicate")]
    now = [dict(three[0], passage="A new passage."), three[1], three[2]]
    new = itemedit.review_after(r, {"item_id": "a", "number": 1, "was_solvable": True, "check": {"state": "ok"}}, now)
    assert [(h["no"], h["kind"], h["why"]) for h in new["held"]] == [(3, "duplicate", "2번과 지문·발문·선지가 같아요.")]
    assert (new["solved"], new["skipped"], len(new["ok"])) == (1, 1, 1)      # 1번은 새로 풀어 봤고, 보류에서 풀린 2번은 풀어 본 적이 없다
    assert [v.get("check", {}).get("state") for v in itemcheck.marks(new, [{} for _ in now], now)] == ["ok", None, "held"]
    # 다시 만든 문항이 정답표가 선지와 맞지 않으면 풀어 본 결과가 아니라 그 흠으로 적는다
    bad = [dict(three[0], passage="A new passage.", answer="9"), three[1], three[2]]
    new = itemedit.review_after(r, {"item_id": "a", "number": 1, "was_solvable": True, "check": {"state": "held", "kind": "key", "why": "x"}}, bad)
    assert [(h["no"], h["kind"]) for h in new["held"]] == [(1, "key"), (3, "duplicate")] and new["solved"] == 0


def test_two_changes_to_one_material_at_once_both_stay_in_the_result(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 두 번째): 카드 두 장을 잇달아 누르면 두 일이 같은 결과를 읽고 서로를 덮어썼다(풀어 본 수가 3으로 남았다)."""
    import threading

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk)
    rows = rows_of(tk, task)
    both = threading.Barrier(2)
    real = itemedit.review_after

    def slow(r, a, items):      # 둘이 모두 결과를 읽은 뒤에 쓰게 한다. 줄을 서면 둘째는 여기에 오지 못하고 첫째가 기다리다 그냥 간다
        try:
            both.wait(timeout=1.5)
        except threading.BrokenBarrierError:
            pass
        return real(r, a, items)
    monkeypatch.setattr(itemedit, "review_after", slow)

    def change(number):
        with db.acting_as(TEACHER):
            itemedit._refresh_outcome({"task_id": task["id"], "sheet_id": task["outcome"]["sheet_id"], "item_id": rows[number - 1]["id"], "number": number,
                                       "mode": "answer", "was_solvable": True}, rows[number - 1])
    for n in (2, 3):      # 뚝딱의 두 문항은 이미 바뀌었다
        rows[n - 1]["answer"] = "4"
    threads = [threading.Thread(target=change, args=(n,)) for n in (2, 3)]
    [t.start() for t in threads]
    [t.join(timeout=20) for t in threads]
    r = tk.c.get("/api/tasks").json()[0]["outcome"]["review"]
    assert (r["solved"], r["skipped"]) == (2, 2) and len(r["ok"]) == 2
    assert done_card(tk, task)["review"]["solved"] == 2


def test_a_check_goes_only_onto_the_item_that_was_solved(monkeypatch):
    """리뷰(#83, 네 번째): 바꾼 직후에 뚝딱에서 그 문항이 또 바뀌었으면, 다시 읽은 문항은 우리가 풀어 본 문항이 아니다. 풀어 본 결과를 붙이지 않는다."""
    from tests.test_itemcheck import q, solved_as

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    solved_as(monkeypatch, {})
    items = [q(id="a"), q(id="b", passage="Other passage.")]
    r = itemcheck.review(items, "variant")
    applied = dict(items[0], passage="What we solved.")
    a = {"item_id": "a", "number": 1, "was_solvable": True, "check": {"state": "ok"}, "applied_fp": itemcheck.fingerprint(applied)}
    same = itemedit.review_after(r, a, [applied, items[1]])
    assert (same["solved"], same["skipped"], len(same["ok"])) == (2, 0, 2)
    later = [dict(applied, passage="Edited again on the web."), items[1]]
    other = itemedit.review_after(r, a, later)
    assert (other["solved"], other["skipped"], len(other["ok"])) == (1, 1, 1)
    assert [v.get("check", {}).get("state") for v in itemcheck.marks(other, [{} for _ in later], later)] == [None, "ok"]


def test_a_material_made_without_the_check_still_keeps_the_new_items_mark(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 네 번째): 문항 확인 없이 만든 자료(확인을 넣기 전의 자료)도, 다시 만든 문항이 정답표와 다르면 그 표시가 결과에 남아야 한다."""
    task = made(tk)
    assert task["outcome"].get("review") is None
    monkeypatch.setattr(itemcheck, "ENABLED", True)
    tk.world.regen_candidate = {"answer": "5"}
    card = edit(tk, number=2, request="더 어렵게")
    assert dict(card["rows"])["확인"] == "풀어 보니 ②이 답으로 나왔어요(정답표는 ⑤)."
    press(tk, card)
    o = tk.c.get("/api/tasks").json()[0]["outcome"]
    assert [(h["no"], h["kind"]) for h in o["review"]["held"]] == [(2, "answer")] and (o["review"]["solved"], o["review"]["skipped"]) == (1, 3)
    assert o["headline"] == "변형문제 4문항 다 만들었어요. 1문항은 한 번 확인해 주세요(2번)."
    card_now = done_card(tk, task)
    assert card_now["review"]["held"][0]["no"] == 2 and card_now["headline"] == o["headline"]
    said = [m for m in tk.c.get(f"/api/threads/{tk.thread}/messages").json() if m["meta"].get("kind") == "generation_done"][0]["content"]
    assert "문항 확인: 선생님이 한 번 봐야 할 문항 — 2번" in said      # 대화 모델이 읽는 글에도 남는다
    view = tk.c.get(f"/api/generations/{task['id']}/items").json()["items"]
    assert [v.get("check", {}).get("state") for v in view] == [None, "held", None, None]


def test_a_late_refresh_does_not_undo_a_newer_change(monkeypatch):
    """리뷰(#83, 다섯 번째): 같은 문항을 두 번 바꿨는데 앞의 일이 결과를 늦게 맞추면, 다시 읽은 문제지에는 뒤의 문항이 있다. 뒤의 결과를 지우지 않는다."""
    from tests.test_itemcheck import q, solved_as

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    solved_as(monkeypatch, {})
    items = [q(id="a"), q(id="b", passage="Other passage.")]
    r = itemcheck.review(items, "variant")
    first, second = dict(items[0], passage="First change."), dict(items[0], passage="Second change.")
    now = [second, items[1]]      # 뚝딱에는 뒤의 문항이 있다
    r = itemedit.review_after(r, {"item_id": "a", "number": 1, "was_solvable": True, "check": {"state": "ok"}, "applied_fp": itemcheck.fingerprint(second)}, now)
    assert (r["solved"], len(r["ok"])) == (2, 2)
    late = itemedit.review_after(r, {"item_id": "a", "number": 1, "was_solvable": True, "check": {"state": "ok"}, "applied_fp": itemcheck.fingerprint(first)}, now)
    assert (late["solved"], late["skipped"], len(late["ok"])) == (2, 0, 2)
    assert [v.get("check", {}).get("state") for v in itemcheck.marks(late, [{} for _ in now], now)] == ["ok", "ok"]


def test_changing_the_answer_also_clears_the_answer_text_the_files_print(tk, on):  # noqa: F811
    """리뷰(#83, 여섯 번째): 뚝딱의 한글 파일과 정답지는 answer_text 가 있으면 그것을 정답으로 찍는다. 번호만 바꾸면 파일에는 옛 정답이 나간다."""
    task = made(tk)
    rows = rows_of(tk, task)
    rows[1]["answer_text"] = "②"      # 2번의 정답 번호가 answer_text 에도 적혀 있다
    press(tk, edit(tk, number=2, answer=4))
    assert (rows_of(tk, task)[1]["answer"], rows_of(tk, task)[1]["answer_text"]) == ("4", None)
    assert patches(tk)[-1].keys() == {"answer", "answer_text", "updated_at"}
    # 번호가 아닌 글이 적혀 있으면 어떻게 고쳐 쓸지 알 수 없다. 여기서 바꾸지 않고 뚝딱 웹을 안내한다
    rows[2]["answer_text"] = "the third choice, written out"
    before = len(patches(tk))
    out = edit(tk, number=3, answer=1)
    assert "events" in out and len(patches(tk)) == before
    assert any("이 문항의 정답은 여기서 못 바꿔요" in str(e) for e in out["events"])


def as_mock_with_a_paper(tk, task):  # noqa: F811
    with db.acting_as(TEACHER):
        db.q("""update tasks set input = input || '{"kind": "mock", "mock_exam_id": "00000000-0000-4000-8000-00000000abcd"}'::jsonb where id=:i""", i=task["id"])
    tk.world.mock_paper = {"status": "succeeded", "page_count": 8, "pdf_url": "https://example.com/paper.pdf"}


def paper_file(tk, task) -> int:  # noqa: F811
    return tk.c.get(f"/api/mock-exams/{task['id']}/school-paper/file", follow_redirects=False).status_code


def lose_the_reply(monkeypatch, written: bool):
    """고치라는 요청의 답이 끊긴다. written 이면 요청은 들어갔고, 아니면 들어가지도 않았다."""
    from app import tukddak

    real = tukddak.update_if

    def lost(*args, **kw):
        if written:
            real(*args, **kw)
        raise tukddak.TukddakError("NO_REPLY", "뚝딱의 답을 받지 못했어요")
    monkeypatch.setattr(tukddak, "update_if", lost)


def test_a_lost_reply_is_settled_by_reading_the_item_again(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 일곱 번째): 고치라는 요청은 들어갔는데 답만 끊기면, 실패했다고 하고 옛 PDF 를 계속 내줬다. 그 문항을 다시 읽어 가린다."""
    task = made(tk)
    as_mock_with_a_paper(tk, task)
    lose_the_reply(monkeypatch, written=True)
    done = press(tk, edit(tk, number=2, answer=4))
    assert done["meta"]["kind"] == "approval_done" and done["meta"]["done_text"] == "2번의 정답을 바꿨어요"      # 다시 읽어 보니 들어가 있다
    assert rows_of(tk, task)[1]["answer"] == "4" and paper_file(tk, task) == 409


def test_a_request_that_never_arrived_is_a_plain_failure(tk, on, monkeypatch):  # noqa: F811
    """요청이 들어가지 않았다: 다시 읽어 보니 그대로다. 실패라고 말하고, 바뀐 것이 없으니 PDF 도 그대로 내준다."""
    task = made(tk)
    as_mock_with_a_paper(tk, task)
    lose_the_reply(monkeypatch, written=False)
    done = press(tk, edit(tk, number=2, answer=4))
    assert done["meta"]["kind"] == "approval_failed" and rows_of(tk, task)[1]["answer"] != "4" and paper_file(tk, task) == 302


def test_when_it_cannot_tell_it_says_so_and_holds_the_old_pdf_back(tk, on, monkeypatch):  # noqa: F811
    """답도 못 받고 다시 읽지도 못했다: 바뀌었는지 모른다고 말하고, 가려질 때까지 고치기 전의 PDF 는 내주지 않는다."""
    from app import tukddak

    task = made(tk)
    as_mock_with_a_paper(tk, task)
    card = edit(tk, number=2, answer=4)
    lose_the_reply(monkeypatch, written=True)
    rows = tukddak.rows
    monkeypatch.setattr(tukddak, "rows", lambda table, **kw: (_ for _ in ()).throw(tukddak.TukddakError("NO_REPLY", "x")) if "id" in kw else rows(table, **kw))
    done = press(tk, card)
    assert done["meta"]["kind"] == "approval_failed" and "바뀌었는지" in done["meta"]["reason"] and "문항 넘겨 보기" in done["meta"]["reason"]
    assert paper_file(tk, task) == 409


def test_the_result_still_drops_the_old_check_when_the_sheet_cannot_be_read_again(tk, on, monkeypatch):  # noqa: F811
    """리뷰(#83, 일곱 번째): 문항은 바뀌었는데 문제지를 다시 읽지 못하면 결과 카드가 '네 문항을 풀어 봤다'고 그대로 말했다."""
    from app import tukddak

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    task = made(tk)
    card = edit(tk, number=2, answer=4)
    rows, down = tukddak.rows, [True]
    monkeypatch.setattr(tukddak, "rows", lambda table, **kw: (_ for _ in ()).throw(tukddak.TukddakError("NO_REPLY", "x")) if down[0] and "sheet_id" in kw else rows(table, **kw))
    done = press(tk, card)
    down[0] = False
    assert done["meta"]["kind"] == "approval_done" and rows_of(tk, task)[1]["answer"] == "4"
    r = tk.c.get("/api/tasks").json()[0]["outcome"]["review"]
    assert (r["solved"], r["skipped"]) == (3, 1) and len(r["ok"]) == 3


def test_a_flaw_in_the_changed_item_itself_stays_even_when_the_sheet_cannot_be_read(monkeypatch):
    """리뷰(#83, 여덟 번째): 문제지를 다시 읽지 못해도, 바꾼 문항 하나에서 보이는 흠(같은 선지, 정답표)은 넣은 문항으로 다시 가릴 수 있다."""
    from tests.test_itemcheck import q, solved_as

    monkeypatch.setattr(itemcheck, "ENABLED", True)
    solved_as(monkeypatch, {})
    items = [q(id="a", choices=("A", "B", "B", "D", "E")), q(id="b", passage="Other passage.")]
    r = itemcheck.review(items, "variant")
    assert [(h["no"], h["kind"]) for h in r["held"]] == [(1, "same_choice")]
    row = dict(items[0], answer="4")
    new = itemedit.review_without_sheet(r, {"item_id": "a", "number": 1, "mode": "answer", "was_solvable": False, "applied_fp": itemcheck.fingerprint(row)}, row)
    assert [(h["no"], h["kind"]) for h in new["held"]] == [(1, "same_choice")] and (new["solved"], new["skipped"]) == (1, 0)
    now = [row, items[1]]
    assert [v.get("check", {}).get("state") for v in itemcheck.marks(new, [{} for _ in now], now)] == ["held", "ok"]
