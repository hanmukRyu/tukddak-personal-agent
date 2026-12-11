"""대화에서 글로 써 드린 자료를 PDF 로 받기 (도구 draft_export_pdf, app/draftfile.py).

- 받기 카드: "PDF 로 줘"에 받기 카드가 붙는다. 파일로 찍을 글은 모델이 넘기지 않고, 선생님이 본 카드나 메모를 서버가 그대로 적어 둔다.
- PDF: 받기 버튼을 누르면 PDF 가 실제로 만들어지고, 그 안의 문항, 정답, 해설이 대화에서 본 것과 같다(진짜 Chromium. 없으면 건너뛴다).
- 한글 파일은 만들지 않는다. 달라고 하면 받기 카드 없이, 아직 안 된다는 것과 PDF 를 권하라는 것이 모델에 돌아간다.
모델은 가짜다. 모델이 이 도구를 맞는 때에 부르는지는 회귀 평가가 본다(evals/regress_live_review.py 의 chat-draft-export-file).
"""

import json
import re

import pytest
from fastapi.testclient import TestClient

from app import agent, db, draftfile, export, gateway, main, materials, memory, starter
from app.llm import LLMResult, ToolCall
from tests.conftest import new_thread
from tests.test_export import chromium
from tests.test_users import A, B, two  # noqa: F401  (two 는 fixture)

PASSAGE = ("Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, "
           "harming sea animals. We can reduce plastic use by using reusable bags and bottles.")
QUESTIONS = [
    ("What is the main topic of the passage?", "① How to protect forests\n② Plastic waste in the ocean\n③ How to catch sea animals\n④ The history of plastic"),
    ("What enters the sea every year?", "① Millions of tons of plastic\n② Millions of reusable bags only\n③ Thousands of sea animals\n④ Thousands of bottles of water"),
    ("What does “reusable” mean?", "① 다시 사용할 수 있는  ② 바다에 버릴 수 있는\n③ 쉽게 깨지는  ④ 한 번만 사용하는"),
]
ANSWERS = [("1번 ②", "바다의 플라스틱 쓰레기 문제와 이를 줄이는 방법이 중심 내용이에요."),
           ("2번 ①", "매년 수백만 톤의 플라스틱이 바다로 들어간다고 했어요."),
           ("3번 ①", "reusable은 ‘다시 사용할 수 있는’이라는 뜻이에요.")]
EXAM = {
    "title": "환경 보호 영어 시험지", "summary": "고2 · 객관식 3문항 · 각 1점",
    "blocks": [
        {"type": "note", "text": "학년/반: ______  이름: ______  점수: ____ / 3\n\n" + PASSAGE},
        {"type": "list", "numbered": True, "items": [{"title": q, "text": c} for q, c in QUESTIONS]},
        {"type": "rows", "items": [{"title": "정답 및 해설 · 교사용", "detail": [{"type": "list", "items": [{"title": a, "text": why} for a, why in ANSWERS]}]}]},
    ],
}
WORKSHEET = {"title": "환경 보호 워크시트", "blocks": [{"type": "list", "numbered": True, "items": [{"title": "Which word means 쓰레기?", "text": "① waste  ② ocean"}]}]}
NOTE = ("# 환경 보호 영어 시험지\n\n이름: __________  점수: __________ / 2\n\n" + PASSAGE + "\n\n"
        "1. What is the **main topic** of the passage?\n① How to protect forests\n② Plastic waste in the ocean\n\n"
        "3. 빈칸에 알맞은 말은? We can ______ plastic use.\n① reduce\n② <b>increase</b>\n\n---\n\n"
        "# 정답 및 해설 · 교사용\n\n1. ② 바다의 플라스틱 쓰레기가 중심 내용이다.\n3. ① 줄일 수 있다고 했다.")


def call(name: str, **args) -> LLMResult:
    return LLMResult("", [ToolCall("", name, args)])


def say(clean, tid: int, text: str, *script: LLMResult) -> list[dict]:
    clean.script = list(script)
    return list(agent.run_turn(tid, text))


def tool_events(events: list[dict]) -> list[dict]:
    return [e for e in events if e["type"] == "tool"]


def draft(draft_id: int) -> dict:
    return db.one("select * from draft_files where id=:i", i=draft_id)


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s)


def card_strings(card: dict) -> list[str]:
    """카드에 적힌 글을 하나씩(제목, 한 줄, 부품의 모든 글)."""
    out = [card["title"], card.get("summary") or ""]

    def walk(b: dict) -> None:
        if b["type"] == "note":
            out.append(b["text"])
        elif b["type"] == "table":
            out.extend([*(b.get("columns") or []), *[v for r in b["rows"] for v in r]])
        else:
            for it in b["items"]:
                out.extend([it["title"], it.get("text") or "", it.get("sub") or "", it.get("value") or ""])
                for d in it.get("detail") or []:
                    walk(d)

    for b in card["blocks"]:
        walk(b)
    return [x for x in out if x]


# ---------------------------------------------------------------- 받기 카드와 적어 두는 글

def test_asking_for_a_pdf_attaches_a_card_for_the_exam_as_it_was_shown(clean):
    tid = new_thread()
    say(clean, tid, "워크시트 만들어줘", call("show_card", **WORKSHEET), LLMResult("워크시트예요."))
    say(clean, tid, "시험지 만들어줘", call("show_card", **EXAM), LLMResult("시험지예요."))

    [tool] = tool_events(say(clean, tid, "방금 만든 시험지 PDF 로 줘", call("draft_export_pdf", card_title="환경 보호 영어 시험지"), LLMResult("PDF 로 받을 수 있게 했어요.")))
    card = tool["card"]
    assert tool["status"] == "ok" and card["kind"] == "file" and card["format"] == "pdf" and card["title"] == "환경 보호 영어 시험지"
    assert "task_id" not in card and card["sub"] == "PDF · 대화에서 보신 그대로"

    row = draft(card["draft_id"])
    assert row["user_id"] == "demo" and row["thread_id"] == tid and row["doc"]["kind"] == "card"
    assert row["doc"]["card"] == EXAM      # 선생님이 본 카드의 값 그대로다(모델이 다시 넘긴 글이 아니다)
    shown = db.one("select id from messages where thread_id=:t and role='assistant' order by id limit 1 offset 1", t=tid)
    assert row["source"] == {"message_id": shown["id"]}
    # 모델에는 파일의 내용이 돌아가지 않는다. 그대로 찍힌다는 것만 안다
    out = json.loads(next(i for i in db.one("select meta from messages where thread_id=:t order by id desc limit 1", t=tid)["meta"]["items"] if i["type"] == "function_call_output")["output"])
    assert out["status"] == "ok" and out["from"] == "보여 드린 카드" and "그대로 PDF 로" in out["message"] and PASSAGE not in json.dumps(out, ensure_ascii=False)
    assert out["answers_on_their_own_page"] is True and "구분된 정답·해설 부분은 새 쪽에서 시작한다" in out["message"]


def test_the_title_picks_the_card_even_when_another_was_shown_later(clean):
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    say(clean, tid, "워크시트", call("show_card", **WORKSHEET), LLMResult("워크시트예요."))
    [tool] = tool_events(say(clean, tid, "시험지 PDF", call("draft_export_pdf", card_title="환경보호 영어 시험지 "), LLMResult("네.")))      # 띄어쓰기가 조금 달라도 찾는다
    assert draft(tool["card"]["draft_id"])["doc"]["card"]["title"] == "환경 보호 영어 시험지"
    [tool] = tool_events(say(clean, tid, "PDF", call("draft_export_pdf"), LLMResult("네.")))      # 말하지 않으면 가장 최근에 보여 준 것
    assert draft(tool["card"]["draft_id"])["doc"]["card"]["title"] == "환경 보호 워크시트"


@pytest.mark.parametrize("selector", ["", "  ", "환경 보호 영어"])
def test_an_empty_or_ambiguous_title_does_not_select_a_card(clean, selector):
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    worksheet = {**WORKSHEET, "title": "환경 보호 영어 워크시트"}
    say(clean, tid, "워크시트", call("show_card", **worksheet), LLMResult("워크시트예요."))
    out, result = gateway.call(gateway.Ctx(tid), "draft_export_pdf", {"card_title": selector})
    assert out["status"] == "error" and not result.get("card")
    assert EXAM["title"] in out["message"] and worksheet["title"] in out["message"]
    assert not db.one("select id from draft_files")
    result, _ = gateway.call(gateway.Ctx(tid), "draft_export_pdf", {"card_title": "영어 시험지"})
    assert result["status"] == "ok" and result["title"] == EXAM["title"]


def test_a_card_shown_in_the_same_answer_can_be_exported(clean):
    """"시험지 만들어서 PDF 로 줘": 카드가 아직 메시지로 적히지 않았을 때다."""
    tid = new_thread()
    events = say(clean, tid, "시험지 만들어서 PDF 로 줘", call("show_card", **EXAM), call("draft_export_pdf", card_title=EXAM["title"]), LLMResult("시험지와 PDF 예요."))
    show, file = [e["card"] for e in tool_events(events)]
    assert show["kind"] == "show" and file["kind"] == "file"
    row = draft(file["draft_id"])
    assert row["doc"]["card"] == EXAM and row["source"] == {}


def test_a_note_is_exported_as_it_was_when_the_card_was_attached(clean):
    tid = new_thread()
    [saved] = tool_events(say(clean, tid, "시험지 메모로", call("note_save", title="환경 보호 영어 시험지", content=NOTE), LLMResult("저장했어요.")))
    note_id = saved["card"]["note_id"]
    [tool] = tool_events(say(clean, tid, "PDF 로 줘", call("draft_export_pdf", note_id=note_id), LLMResult("네.")))
    row = draft(tool["card"]["draft_id"])
    assert row["doc"] == {"kind": "note", "text": NOTE} and row["source"] == {"note_id": note_id} and row["title"] == "환경 보호 영어 시험지"

    say(clean, tid, "1번 고쳐줘", call("note_save", title="환경 보호 영어 시험지", content=NOTE.replace("main topic", "best title"), note_id=note_id), LLMResult("고쳤어요."))
    assert draft(tool["card"]["draft_id"])["doc"]["text"] == NOTE      # 앞에 붙인 받기 카드는 그때의 글을 찍는다
    [again] = tool_events(say(clean, tid, "다시 PDF", call("draft_export_pdf"), LLMResult("네.")))      # 말하지 않으면 가장 최근에 저장한 메모
    assert "best title" in draft(again["card"]["draft_id"])["doc"]["text"]


def test_a_pdf_prefers_the_latest_long_answer_to_an_older_card(clean):
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    letter = "# 체험학습 안내\n\n" + " ".join(["학부모님께, 다음 주 금요일에 체험학습을 갑니다. 준비물은 도시락과 물입니다."] * 12)
    say(clean, tid, "안내문 써줘", LLMResult(letter))
    [tool] = tool_events(say(clean, tid, "PDF 로", call("draft_export_pdf"), LLMResult("네.")))
    row = draft(tool["card"]["draft_id"])
    assert row["doc"] == {"kind": "note", "text": letter} and row["title"] == "체험학습 안내"


def test_an_already_displayed_answer_in_this_turn_can_be_exported(clean):
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    latest = "# 체험학습 안내\n\n" + PASSAGE * 3
    events = say(clean, tid, "안내문을 써서 PDF 로 줘",
                 LLMResult(latest + "\n[[mem:123]]", [ToolCall("", "draft_export_pdf", {})]), LLMResult("네."))
    [tool] = tool_events(events)
    saved = draft(tool["card"]["draft_id"])
    assert saved["doc"] == {"kind": "note", "text": latest}
    assert saved["source"] == {} and saved["title"] == "체험학습 안내"


def test_nothing_to_export_and_wrong_titles_come_back_as_things_to_fix(clean):
    tid = new_thread()
    [tool] = tool_events(say(clean, tid, "PDF 로 줘", call("draft_export_pdf"), LLMResult("어느 자료인지 알려 주세요.")))
    assert tool["status"] == "error" and not tool.get("card") and tool["summary"] == "파일로 줄 글을 찾지 못했어요"

    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    events = say(clean, tid, "평가지 PDF", call("draft_export_pdf", card_title="수행평가지"), LLMResult("어느 것인지요?"))
    assert tool_events(events)[0]["status"] == "error" and not tool_events(events)[0].get("card")
    out = json.loads(next(i for i in db.one("select meta from messages where thread_id=:t order by id desc limit 1", t=tid)["meta"]["items"] if i["type"] == "function_call_output")["output"])
    assert "'환경 보호 영어 시험지'" in out["message"]      # 무엇이 있는지 알려 준다
    [tool] = tool_events(say(clean, tid, "메모 9 PDF", call("draft_export_pdf", note_id=999), LLMResult("그 메모가 없어요.")))
    assert tool["status"] == "error" and not tool.get("card")
    assert db.one("select count(*) as n from draft_files")["n"] == 0


def test_a_hangul_file_is_refused_with_a_pdf_offered(clean):
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    [tool] = tool_events(say(clean, tid, "한글 파일로 줘", call("draft_export_pdf", card_title=EXAM["title"], format="hwpx"), LLMResult("한글 파일은 아직 못 만들어요. PDF 로 받으시겠어요?")))
    assert tool["status"] == "error" and not tool.get("card") and tool["summary"] == "한글 파일로는 아직 못 만들어요"
    out = json.loads(next(i for i in db.one("select meta from messages where thread_id=:t order by id desc limit 1", t=tid)["meta"]["items"] if i["type"] == "function_call_output")["output"])
    assert "아직 만들지 못한다" in out["message"] and "PDF" in out["message"]
    assert db.one("select count(*) as n from draft_files")["n"] == 0


def test_the_tukddak_export_points_to_this_tool_when_there_is_no_tukddak_material(clean):
    tid = new_thread()
    say(clean, tid, "PDF", call("tukddak_export_file"), LLMResult("네."))
    out = json.loads(next(i for i in db.one("select meta from messages where thread_id=:t order by id desc limit 1", t=tid)["meta"]["items"] if i["type"] == "function_call_output")["output"])
    assert out["status"] == "error" and "draft_export_pdf" in out["message"]


def test_a_closed_or_private_story_is_not_searched_from_another_story(clean):
    old, now = new_thread(), new_thread()
    say(clean, old, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    [tool] = tool_events(say(clean, now, "아까 시험지 PDF", call("draft_export_pdf", card_title=EXAM["title"]), LLMResult("네.")))
    assert tool["status"] == "ok"      # 파일로 달라는 말이 새 이야기로 갈려도 찾는다
    db.q("update threads set private=true where id=:t", t=old)
    [tool] = tool_events(say(clean, now, "아까 시험지 PDF", call("draft_export_pdf", card_title=EXAM["title"]), LLMResult("못 찾았어요.")))
    assert tool["status"] == "error"
    [tool] = tool_events(say(clean, old, "이 시험지 PDF", call("draft_export_pdf", card_title=EXAM["title"]), LLMResult("네.")))
    assert tool["status"] == "ok"      # 그 이야기 안에서는 받는다


@pytest.mark.parametrize("selection", ["title", "default", "miss", "body", "note", "note_id"])
@pytest.mark.parametrize("tainted", [False, True])
def test_a_draft_export_keeps_the_title_sources_trust_mark(clean, selection, tainted):
    old, now = new_thread(), new_thread()
    if selection == "body":
        title = "체험학습 안내"
        say(clean, old, "안내문", LLMResult(f"# {title}\n\n" + PASSAGE * 3))
    elif selection in ("note", "note_id"):
        title = "메모 제목"
        [tool] = tool_events(say(clean, old, "메모", call("note_save", title=title, content=NOTE), LLMResult("저장했어요.")))
        note_id = tool["card"]["note_id"]
    else:
        title = EXAM["title"]
        say(clean, old, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    db.q("update threads set tainted=:v where id=:t", v=tainted, t=old)
    args = {"card_title": title} if selection == "title" else {"card_title": "다른 자료"} if selection == "miss" else {}
    if selection == "note_id":
        args = {"note_id": note_id}
    ctx = gateway.Ctx(now)
    out, _ = gateway.call(ctx, "draft_export_pdf", args)
    assert out["status"] == ("error" if selection == "miss" else "ok")
    assert title in out["message"]
    assert bool(out.get("untrusted")) is tainted
    assert ctx.tainted is tainted
    assert db.one("select tainted from threads where id=:t", t=now)["tainted"] is tainted
    memory = gateway.REGISTRY["memory_remember"]
    assert gateway.effective_tier(memory, ctx.tainted) == ("T2" if tainted else "T1")


@pytest.mark.parametrize("explicit", [False, True])
def test_forgotten_notes_cannot_be_exported(clean, explicit):
    source, reader = new_thread(), new_thread()
    [tool] = tool_events(say(clean, source, "메모", call("note_save", title="개별 기록", content=NOTE), LLMResult("저장했어요.")))
    note_id = tool["card"]["note_id"]
    memory.forget([], "이 이야기에서 저장한 내용을 다른 이야기에서 참고하지 마", source)
    assert db.one("select context_hidden from notes where id=:i", i=note_id)["context_hidden"]
    out, tool = gateway.call(gateway.Ctx(reader), "draft_export_pdf", {"note_id": note_id} if explicit else {})
    assert out["status"] == "error" and "개별 기록" not in out["message"] and not tool.get("card")
    assert not db.one("select id from draft_files")


@pytest.mark.parametrize("reason", ["stale_revision", "closed_thread", "hidden_context"])
def test_do_not_snapshot_from_a_context_that_lost_visibility(clean, reason):
    source, reader, noted = new_thread(), new_thread(), new_thread()
    say(clean, source, "시험지", call("show_card", **EXAM), LLMResult("시험지예요."))
    ctx = gateway.Ctx(reader, privacy_revision=starter.privacy_state()["starter_revision"])
    if reason == "closed_thread":
        db.q("update threads set closed=true where id=:t", t=reader)
    else:
        [saved] = tool_events(say(clean, noted, "메모", call("note_save", title="개별 기록", content=NOTE), LLMResult("저장했어요.")))
        memory.forget([], "이 이야기를 다른 대화에서 참고하지 마", noted)
        if reason == "hidden_context":
            ctx.privacy_revision = starter.privacy_state()["starter_revision"]
            ctx.note_context_ids.add(saved["card"]["note_id"])
    out, _ = gateway.call(ctx, "draft_export_pdf", {"card_title": EXAM["title"]})
    assert out["status"] == "error" and EXAM["title"] not in out["message"]
    assert not db.one("select id from draft_files")


@pytest.mark.parametrize("selection", ["title", "body", "miss"])
def test_model_output_inherits_only_the_note_ancestry_it_reads(clean, selection):
    source, reader = new_thread(), new_thread()
    note_ids = []
    for i, card in enumerate((EXAM, WORKSHEET)):
        row = db.one("insert into notes (user_id,title,content) values ('demo',:title,'본문') returning id", title=f"메모 {i}")
        note_ids.append(row["id"])
        body = f"# {card['title']}\n\n" + PASSAGE * 3 if selection == "body" else "자료예요."
        cards = [] if selection == "body" else [{"status": "ok", "card": {"kind": "show", **card}}]
        db.q("insert into messages (thread_id,role,content,meta) values (:t,'assistant',:c,cast(:m as jsonb))",
             t=source, c=body, m=db.jsonb({"note_context_ids": [row["id"]], "tools": cards}))
    ctx = gateway.Ctx(reader)
    args = {"card_title": EXAM["title"]} if selection == "title" else {"card_title": "다른 자료"} if selection == "miss" else {}
    out, _ = gateway.call(ctx, "draft_export_pdf", args)
    assert out["status"] == ("error" if selection == "miss" else "ok")
    expected = set(note_ids) if selection == "miss" else {note_ids[0] if selection == "title" else note_ids[1]}
    assert ctx.note_context_ids == expected


def test_a_historical_card_whose_note_is_hidden_is_not_a_candidate(clean):
    source, reader = new_thread(), new_thread()
    note_id = db.one("insert into notes (user_id,title,content,context_hidden) values ('demo','개별 기록','본문',true) returning id")["id"]
    db.q("insert into messages (thread_id,role,content,meta) values (:t,'assistant','시험지예요.',cast(:m as jsonb))",
         t=source, m=db.jsonb({"note_context_ids": [note_id], "tools": [{"status": "ok", "card": {"kind": "show", **EXAM}}]}))
    ctx = gateway.Ctx(reader)
    for title in (EXAM["title"], "다른 자료"):
        out, _ = gateway.call(ctx, "draft_export_pdf", {"card_title": title})
        assert out["status"] == "error" and EXAM["title"] not in out["message"]
    assert not ctx.note_context_ids and not db.one("select id from draft_files")


def test_the_note_uses_the_taint_of_its_last_editor(clean):
    source, editor, reader = new_thread(), new_thread(), new_thread()
    [tool] = tool_events(say(clean, source, "메모", call("note_save", title="개별 기록", content=NOTE), LLMResult("저장했어요.")))
    note_id = tool["card"]["note_id"]
    db.q("update threads set tainted=true where id=:t", t=source)
    # 아직 편집한 턴의 새 저장 카드가 남지 않았다. 원래 카드가 가리켜도 새 제목은 깨끗하다.
    edited, _ = gateway.call(gateway.Ctx(editor, call_id="edit"), "note_save", {"note_id": note_id, "title": "수정한 기록", "content": NOTE})
    assert edited["status"] == "ok"
    ctx = gateway.Ctx(reader)
    out, _ = gateway.call(ctx, "draft_export_pdf", {})
    assert out["status"] == "ok" and out["title"] == "수정한 기록"
    assert not ctx.tainted and not out.get("untrusted") and ctx.note_context_ids == {note_id}


# ---------------------------------------------------------------- 인쇄용 화면

def test_the_print_page_carries_every_word_of_the_card():
    page = draftfile.page_html({"title": EXAM["title"], "doc": {"kind": "card", "card": EXAM}})
    for text in card_strings(EXAM):
        for line in text.split("\n"):
            assert draftfile.html.escape(line) in page, line
    assert page.count('class="item"') == len(QUESTIONS) + len(ANSWERS)
    assert f"<b>1. {QUESTIONS[0][0]}</b>" in page and "<b>3. What does" in page      # 번호는 카드에 보이던 그대로 1부터
    assert '<section class="row answers">' in page      # 정답과 해설은 다른 쪽에
    assert "<script" not in page and "http" not in page


def test_answers_go_to_their_own_page_only_when_they_can_be_told_apart(clean):
    def card(*blocks):
        return {"title": "시험지", "doc": {"kind": "card", "card": {"title": "시험지", "blocks": [{"type": "note", "text": PASSAGE}, *blocks]}}}

    questions = {"type": "list", "numbered": True, "items": [{"title": q, "text": c} for q, c in QUESTIONS]}
    as_list = {"type": "list", "items": [{"title": "1번 정답 ②", "text": "중심 내용이에요."}]}
    as_note = {"type": "note", "text": "정답: 1번 ②, 2번 ①"}
    assert draftfile.splits_answers(card(questions, as_list)) and '<div class="block answers">' in draftfile.page_html(card(questions, as_list))
    assert draftfile.splits_answers(card(questions, as_note)) and '<p class="block answers">' in draftfile.page_html(card(questions, as_note))
    # 문항마다 정답이 붙어 있으면(눌러 보는 줄) 나누지 못한다. 그때는 다른 쪽에 나온다고 모델에 알리지 않는다
    inline = {"type": "rows", "numbered": True, "items": [{"title": "주제로 알맞은 것은?", "detail": [{"type": "note", "text": "① 숲 ② 바다\n정답 ②"}]}]}
    assert not draftfile.splits_answers(card(inline)) and not draftfile.splits_answers(card(questions))
    assert not draftfile.splits_answers({"title": "정답", "doc": {"kind": "card", "card": {"title": "정답", "blocks": [as_note]}}})      # 정답만 있는 글은 첫 쪽부터
    tid = new_thread()
    say(clean, tid, "시험지", call("show_card", **card(inline)["doc"]["card"]), LLMResult("시험지예요."))
    say(clean, tid, "PDF", call("draft_export_pdf"), LLMResult("네."))
    out = json.loads(next(i for i in db.one("select meta from messages where thread_id=:t order by id desc limit 1", t=tid)["meta"]["items"] if i["type"] == "function_call_output")["output"])
    assert out["answers_on_their_own_page"] is False and "새 쪽에서 시작한다" not in out["message"] and "화면에서 본 순서대로" in out["message"]


@pytest.mark.parametrize("question", [
    {"type": "list", "items": [{"title": "정답을 고르시오", "text": "① 숲 ② 바다"}]},
    {"type": "rows", "items": [{"title": "정답을 고르시오", "detail": [{"type": "note", "text": "① 숲 ② 바다"}]}]},
    {"type": "note", "text": "정답을 고르시오.\n① 숲 ② 바다"},
])
def test_a_question_using_the_word_answer_is_not_an_answer_key(question):
    card = {"title": "시험지", "blocks": [{"type": "note", "text": PASSAGE}, question]}
    row = {"title": card["title"], "doc": {"kind": "card", "card": card}}
    assert not draftfile.splits_answers(row)
    assert " answers\"" not in draftfile.page_html(row)


def test_a_separate_answer_section_does_not_hide_an_inline_answer(clean):
    tid = new_thread()
    card = {"title": "시험지", "blocks": [
        {"type": "rows", "items": [
            {"title": "옳은 것은?", "detail": [{"type": "note", "text": "① 숲 ② 바다\n정답 ②"}]},
            {"title": "정답 및 해설", "detail": [{"type": "note", "text": "1번은 바다입니다."}]},
        ]},
    ]}
    say(clean, tid, "시험지", call("show_card", **card), LLMResult("시험지예요."))
    out, tool = gateway.call(gateway.Ctx(tid), "draft_export_pdf", {})
    assert tool["status"] == "ok"
    assert "row answers" in draftfile.page_html(draft(tool["card"]["draft_id"]))
    assert out["answers_on_their_own_page"] is False
    assert "새 쪽에서 시작한다" not in out["message"]


def test_markdown_detects_only_the_separate_answer_key():
    doc = {"kind": "note", "text": "# 시험지\n\n## 정답을 고르시오\n① 숲 ② 바다\n"}
    assert not draftfile.splits_answers({"title": "시험지", "doc": doc})
    doc["text"] += "\n정답은 ②\n\n## 정답 및 해설\n1번은 바다입니다."
    assert not draftfile.splits_answers({"title": "시험지", "doc": doc})


def test_markdown_is_laid_out_without_touching_the_words():
    page = draftfile.page_html({"title": "환경 보호 영어 시험지", "doc": {"kind": "note", "text": NOTE}})
    body = page[page.index("<body>"):]
    assert body.startswith("<body><h1>환경 보호 영어 시험지</h1>") and body.count("<h1") == 2      # 글의 첫 제목을 쓰고, 제목을 한 번 더 붙이지 않는다
    assert "이름: __________  점수: __________ / 2" in body and "We can ______ plastic use." in body      # 빈칸의 밑줄이 굵은 글씨나 가로줄로 바뀌지 않는다
    assert "<strong>main topic</strong>" in body
    assert "<p>3. 빈칸에 알맞은 말은?" in body and "<ol" not in body      # 번호를 다시 매기지 않는다(1번 다음이 3번이면 3번이다)
    assert "① reduce<br>② &lt;b&gt;increase&lt;/b&gt;" in body      # 글에 든 꺾쇠는 글자로 찍힌다
    assert '<hr><h1 class=answers>정답 및 해설 · 교사용</h1>' in body
    plain = draftfile.page_html({"title": "안내", "doc": {"kind": "note", "text": "내일 9시까지 오세요.\n\n| 준비물 | 수 |\n|---|---|\n| 물 | 1 |\n\n- 도시락\n- 모자"}})
    assert "<h1>안내</h1><p>내일 9시까지 오세요.</p>" in plain and "<th>준비물</th>" in plain and "<td>물</td><td>1</td>" in plain and "<li>도시락</li><li>모자</li>" in plain


PIPES = "# C#\n\n## F# ##\n\n| 연산자 | 값 |\n|---|---|\n| a \\| b | 1 |\n\n**예제**: `2 ** 3 ** 4`"


def test_markdown_preserves_literal_hashes_and_escaped_pipes():
    page = draftfile.page_html({"title": "연산자", "doc": {"kind": "note", "text": PIPES}})
    assert "<h1>C#</h1>" in page and "<h2>F#</h2>" in page
    assert "<tr><td>a | b</td><td>1</td></tr>" in page
    assert "<strong>예제</strong>: <code>2 ** 3 ** 4</code>" in page


# ---------------------------------------------------------------- 받기 (화면이 부르는 주소)

def stream(r) -> list[dict]:
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_page_count_uses_the_upload_pdfium_lock(monkeypatch):
    import pypdfium2

    calls = []

    class FakePdf:
        def __init__(self, data):
            calls.append(("open", materials._pdf_lock.locked()))

        def __len__(self):
            calls.append(("count", materials._pdf_lock.locked()))
            return 2

        def close(self):
            calls.append(("close", materials._pdf_lock.locked()))

    monkeypatch.setattr(pypdfium2, "PdfDocument", FakePdf)
    assert materials._pdf_pages(b"upload", limit=0) == ([], 2)
    assert draftfile._pages(b"download") == 2
    assert calls == [("open", True), ("count", True), ("close", True)] * 2
    assert not materials._pdf_lock.locked()


def test_the_button_makes_the_file_and_hands_it_over(clean, monkeypatch):
    seen = []
    monkeypatch.setattr(draftfile, "render", lambda page: seen.append(page) or b"%PDF-1.4 fake")
    tid = new_thread()
    tool = tool_events(say(clean, tid, "시험지 만들어서 PDF", call("show_card", **EXAM), call("draft_export_pdf"), LLMResult("네.")))[-1]
    c, did = TestClient(main.app), tool["card"]["draft_id"]

    events = stream(c.post(f"/api/drafts/{did}/pdf"))
    assert events[0] == {"step": "PDF 로 찍는 중"} and events[-1]["done"] is True and events[-1]["name"] == "환경 보호 영어 시험지.pdf"
    assert seen == [draftfile.page_html(draft(did))]
    got = c.get(events[-1]["url"])
    assert got.status_code == 200 and got.content == b"%PDF-1.4 fake" and got.headers["content-type"] == "application/pdf"
    assert "attachment" in got.headers["content-disposition"] and "%ED%99%98%EA%B2%BD" in got.headers["content-disposition"]

    assert c.get(f"/api/drafts/{did}/pdf?download=wrong").status_code == 410      # 받을 열쇠가 틀리면 주지 않는다
    assert c.post("/api/drafts/9999/pdf").status_code == 404
    c.post("/api/demo/reset", json={})      # 계정을 비우면 적어 둔 글도 지워진다
    assert db.one("select count(*) as n from draft_files")["n"] == 0


def test_another_teacher_cannot_take_the_file(two, monkeypatch):  # noqa: F811
    a, b, fake = two
    monkeypatch.setattr(draftfile, "render", lambda page: b"%PDF-1.4 fake")
    fake.script = [call("show_card", **EXAM), call("draft_export_pdf"), LLMResult("네.")]
    r = a.post("/api/chat", json={"text": "시험지 만들어서 PDF", "thread_id": None})
    assert r.status_code == 200, r.text
    with db.acting_as(A.id):
        did = db.one("select id from draft_files where user_id=:u", u=A.id)["id"]
    url = stream(a.post(f"/api/drafts/{did}/pdf"))[-1]["url"]
    assert a.get(url).status_code == 200
    assert b.post(f"/api/drafts/{did}/pdf").status_code == 404 and b.get(url).status_code == 404
    with db.acting_as(B.id):      # 다른 선생님의 대화에서는 그 카드를 찾지 못한다
        found, titles, tainted, note_ids = draftfile.find(None, card_title=EXAM["title"])
        assert found is None and titles == [] and not tainted and not note_ids


# ---------------------------------------------------------------- 진짜 브라우저로

needs_chromium = pytest.mark.skipif(not chromium(), reason="Chromium 이 깔려 있지 않아요(playwright install chromium)")


def pdf_pages(data: bytes) -> list[str]:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(data)
    try:
        return [squash(pdf[i].get_textpage().get_text_range()) for i in range(len(pdf))]
    finally:
        pdf.close()


@needs_chromium
def test_real_pdf_preserves_literal_hashes_and_escaped_pipes():
    page = draftfile.page_html({"title": "연산자", "doc": {"kind": "note", "text": PIPES}})
    [printed] = pdf_pages(draftfile.render(page))
    assert "C#" in printed and "F#" in printed and "a|b" in printed and "a\\|b" not in printed
    assert "2**3**4" in printed


@needs_chromium
def test_real_pdf_has_the_same_questions_answers_and_explanations_as_the_chat(clean):
    tid = new_thread()
    say(clean, tid, "시험지 만들어줘", call("show_card", **EXAM), LLMResult("시험지예요."))
    [tool] = tool_events(say(clean, tid, "PDF 로 줘", call("draft_export_pdf", card_title=EXAM["title"]), LLMResult("네.")))
    c = TestClient(main.app)
    done = stream(c.post(f"/api/drafts/{tool['card']['draft_id']}/pdf"))[-1]
    assert done.get("done") is True and done["pages"] == 2, done
    data = c.get(done["url"]).content
    assert data.startswith(b"%PDF")

    questions, answers = pdf_pages(data)
    for text in [EXAM["title"], EXAM["summary"], PASSAGE, *[x for q, choices in QUESTIONS for x in (q, choices)]]:
        assert squash(text) in questions, text
    for i, (q, _) in enumerate(QUESTIONS, 1):
        assert squash(f"{i}. {q}") in questions      # 번호가 화면과 같다
    for answer, why in ANSWERS:      # 정답과 해설은 다음 쪽에, 문제 쪽에는 없다
        assert squash(answer) in answers and squash(why) in answers and squash(why) not in questions
    shown = db.one("select meta from messages where thread_id=:t and role='assistant' order by id limit 1", t=tid)["meta"]["tools"][0]["card"]
    assert sorted(squash(s) for s in card_strings(shown)) == sorted(squash(s) for s in card_strings(EXAM))      # 견준 글이 화면의 카드와 같은 글이다
    assert all(squash(line) in questions + answers for s in card_strings(shown) for line in s.split("\n"))


@needs_chromium
def test_real_pdf_of_a_note_keeps_blanks_numbers_and_answers(clean):
    tid = new_thread()
    [saved] = tool_events(say(clean, tid, "시험지 메모로", call("note_save", title="환경 보호 영어 시험지", content=NOTE), LLMResult("저장했어요.")))
    [tool] = tool_events(say(clean, tid, "PDF 로 줘", call("draft_export_pdf", note_id=saved["card"]["note_id"]), LLMResult("네.")))
    made = draftfile.make(tool["card"]["draft_id"])
    data = draftfile.fetch(tool["card"]["draft_id"], made["download"])["data"]
    questions, answers = pdf_pages(data)
    for line in NOTE.split("\n---")[0].replace("**", "").lstrip("# ").split("\n"):
        assert squash(line) in questions, line
    assert "3.빈칸에알맞은말은?Wecan______plasticuse." in questions and squash("② <b>increase</b>") in questions
    assert squash("1. ② 바다의 플라스틱 쓰레기가 중심 내용이다.") in answers and squash("3. ① 줄일 수 있다고 했다.") in answers
    assert "중심내용이다" not in questions
    with pytest.raises(export.ExportError):
        draftfile.fetch(tool["card"]["draft_id"], "wrong")
