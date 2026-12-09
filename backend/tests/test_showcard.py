"""보여 주는 카드(도구 show_card, app/showcard.py): 답의 내용을 표, 목록, 눌러 보는 줄에 담아 보여 준다.

- 도구: 인자 규칙에 맞지 않는 값은 화면으로 가지 않고, 무엇이 틀렸는지가 모델에 돌아간다. 맞는 값은 카드가 되어 답에 붙는다.
- 지난 카드: 카드의 내용은 답의 글이 아니라 도구를 부른 기록에 있다. 그래도 다음 답에서 보이고("다른 카드로"),
  도구 기록을 다시 싣지 않는 오래된 답에서도 보이고, 지난 이야기 찾기가 카드에 담긴 낱말로 찾는다.
모델은 가짜다. 모델이 이 도구를 맞는 때에 부르는지는 회귀 평가가 본다(evals/regress_cards.py).
"""

import json

from app import agent, db, gateway, memory, segments, showcard, tools
from app.llm import LLMResult, ToolCall
from tests.conftest import new_thread

BLUE = [["주제파악", "2"], ["제목", "2"], ["요약문 완성", "1"], ["빈칸 추론", "2"], ["함의 추론", "1"]]
CARD = {
    "title": "교재별 기출유형", "icon": "brain", "summary": "블루와 레드의 유형별 문제 수",
    "blocks": [
        {"type": "table", "columns": ["유형", "블루", "레드"], "rows": [["빈칸 추론", "2", "2"], ["낱말 쓰임", "–", "2"]]},
        {"type": "rows", "numbered": True, "show": 1, "items": [
            {"title": "블루", "sub": "다섯 유형", "value": "8문제", "detail": [{"type": "table", "rows": BLUE}, {"type": "note", "text": "주제파악과 제목이 가장 많아요."}]},
            {"title": "레드", "value": "8문제", "detail": [{"type": "list", "numbered": True, "items": [{"title": "어법", "text": "2문제"}]}]}]},
    ],
}


def call(args: dict, thread_id: int | None = None) -> tuple[dict, dict]:
    return gateway.call(gateway.Ctx(thread_id=thread_id or new_thread(), call_id="c1"), "show_card", args)


def say(clean, tid: int, text: str, *script: LLMResult) -> list[dict]:
    clean.script = list(script)
    return list(agent.run_turn(tid, text))


def test_a_valid_card_goes_to_the_screen_and_not_back_to_the_model():
    out, ui = call(CARD)
    assert out["status"] == "ok" and "ui_card" not in out
    assert ui["card"]["kind"] == "show" and ui["card"]["title"] == "교재별 기출유형" and ui["card"]["blocks"] == CARD["blocks"]
    assert ui["tier"] == "T0" and "approval" not in ui      # 확인 없이 바로 붙는다
    assert ui["summary"] == "카드로 정리했어요 · 교재별 기출유형"


def test_wrong_values_come_back_as_things_to_fix():
    def errors(**changes) -> str:
        out, ui = call({**CARD, **changes})
        assert out["status"] == "error" and not ui.get("card") and not ui["summary"]      # 틀린 값은 화면에 가지 않는다
        return out["message"]

    # 표의 줄마다 값의 수가 열의 수와 같아야 한다. columns 가 없으면 둘이다
    assert "blocks[0].rows[1]: 값이 2개인데 열은 3개다" in errors(blocks=[{"type": "table", "columns": ["유형", "블루", "레드"], "rows": [["빈칸", "2", "2"], ["어법", "2"]]}])
    assert "값이 3개인데 열은 2개다" in errors(blocks=[{"type": "table", "rows": [["빈칸", "2", "2"]]}])
    assert "type 은 table, list, note, rows 가운데 하나여야 한다" in errors(blocks=[{"type": "chart", "data": []}])
    assert "icon" in errors(icon="🎯")
    assert "1개 이상이어야 한다" in errors(blocks=[])
    assert "4개를 넘는다" in errors(blocks=[{"type": "note", "text": "가"}] * 5)
    # 눌러서 펼친 곳에 다시 눌러 보는 줄을 넣을 수 없다(한 겹까지)
    nested = {"type": "rows", "items": [{"title": "블루", "detail": [{"type": "rows", "items": [{"title": "가", "detail": [{"type": "note", "text": "나"}]}]}]}]}
    assert "detail[0]: type 은 table, list, note 가운데 하나여야 한다" in errors(blocks=[nested])
    assert "detail 가 없다" in errors(blocks=[{"type": "rows", "items": [{"title": "블루"}]}])
    assert "color 는 받지 않는 값이다" in errors(color="blue")
    # 모델이 고쳐 부를 수 있게 다시 부르라는 말이 함께 간다
    assert "show_card 를 다시 부른다" in errors(blocks="표")
    # 여러 가지가 틀려도 결과가 끝없이 길어지지 않는다
    assert errors(blocks=[{"type": "table", "rows": [["가"] * 5] * 12}]).count("\n- ") <= 8


def test_length_limits_guide_the_model_but_a_little_over_is_drawn():
    assert showcard.problems({**CARD, "title": "가" * 40}) == []      # 30자가 길잡이다. 조금 넘겼다고 다시 부르게 하지 않는다
    assert "30자를 넘는다(61자)" in showcard.problems({**CARD, "title": "가" * 61})[0]


def test_emoji_is_taken_out_of_the_card():
    _, ui = call({**CARD, "title": "🎯 교재별 기출유형", "blocks": [{"type": "note", "text": "빈칸 추론이 많아요 ✨"}, {"type": "list", "items": [{"title": "📘 블루", "text": "8문제"}]}]})
    c = ui["card"]
    assert c["title"] == "교재별 기출유형" and c["blocks"][0]["text"] == "빈칸 추론이 많아요" and c["blocks"][1]["items"][0]["title"] == "블루"
    assert ui["summary"] == "카드로 정리했어요 · 교재별 기출유형"
    # 표의 빈칸 표시(–)와 번호는 그대로다
    assert showcard.clean("– ① 12/4(금) 19:00") == "– ① 12/4(금) 19:00"


def test_the_model_gets_rules_every_provider_accepts():
    spec = next(t for t in tools.tool_definitions() if t["name"] == "show_card")
    raw = json.dumps(spec["parameters"], ensure_ascii=False)
    assert '"const"' not in raw and "additionalProperties" not in raw      # 제공자마다 받는 것이 다른 둘은 서버가 본다
    kinds = [b["properties"]["type"]["enum"] for b in spec["parameters"]["properties"]["blocks"]["items"]["anyOf"]]
    assert kinds == [["table"], ["list"], ["note"], ["rows"]]
    assert set(spec["parameters"]["properties"]["icon"]["enum"]) == set(showcard.ICONS)


def test_card_text_keeps_what_is_behind_a_tap():
    text = showcard.as_text(CARD)
    assert text.startswith("[보여 준 카드: 교재별 기출유형 (블루와 레드의 유형별 문제 수)]")
    for word in ("유형 | 블루 | 레드", "낱말 쓰임 | – | 2", "1. 블루 · 다섯 유형 · 8문제", "요약문 완성 | 1", "주제파악과 제목이 가장 많아요.", "2. 레드 · 8문제", "1. 어법: 2문제"):
        assert word in text


def test_the_next_answer_sees_the_card_it_just_showed(clean):
    tid = new_thread()
    events = say(clean, tid, "기출유형 표로 보여 줘", LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("표로 정리했어요."))
    shown = next(e for e in events if e["type"] == "tool")
    assert shown["card"]["kind"] == "show"
    msg = db.one("select content, meta from messages where thread_id=:t and role='assistant'", t=tid)
    assert msg["content"] == "표로 정리했어요." and msg["meta"]["shown"] == showcard.as_text(CARD)
    assert msg["meta"]["tools"][0]["card"]["blocks"] == CARD["blocks"]      # 화면은 다시 들어와도 이 값으로 그린다
    # "다른 카드로": 모델 입력에 방금 부른 도구의 인자가 그대로 있다
    say(clean, tid, "다른 카드로", LLMResult("네."))
    seen = clean.seen_inputs[-1]
    again = next(i for i in seen if i.get("type") == "function_call" and i["name"] == "show_card")
    assert json.loads(again["arguments"]) == CARD
    assert not any("[보여 준 카드" in str(i.get("content")) for i in seen)      # 도구 기록이 실린 답에는 글로 한 번 더 붙이지 않는다


def test_an_old_answer_still_carries_its_card_as_text(clean, monkeypatch):
    tid = new_thread()
    say(clean, tid, "기출유형 표로 보여 줘", LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("표로 정리했어요."))
    monkeypatch.setattr(agent, "REPLAY_TOOL_TURNS", 1)      # 도구 기록은 최근 답 몇 개에만 다시 싣는다
    say(clean, tid, "고마워", LLMResult("넵."))
    say(clean, tid, "아까 그 카드에서 레드만 다시", LLMResult("네."))
    seen = clean.seen_inputs[-1]
    assert not any(i.get("type") == "function_call" for i in seen)
    old = next(i for i in seen if i.get("role") == "assistant" and "표로 정리했어요." in i["content"])
    assert "[보여 준 카드: 교재별 기출유형" in old["content"] and "낱말 쓰임 | – | 2" in old["content"]


def test_a_rejected_card_leaves_nothing_behind(clean):
    tid = new_thread()
    bad = {**CARD, "blocks": [{"type": "table", "columns": ["유형", "블루"], "rows": [["빈칸", "2", "2"]]}]}
    say(clean, tid, "표로", LLMResult("", [ToolCall("", "show_card", bad)]), LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("표로 정리했어요."))
    msg = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)
    assert [bool(t.get("card")) for t in msg["meta"]["tools"]] == [False, True]
    assert msg["meta"]["shown"] == showcard.as_text(CARD)
    # 모델은 두 번째 호출에 앞서 무엇이 틀렸는지 받았다
    fix = next(i for i in clean.seen_inputs[1] if i.get("type") == "function_call_output")
    assert "값이 3개인데 열은 2개다" in fix["output"]


def test_recall_finds_words_that_are_only_in_a_card(clean):
    old = new_thread()
    say(clean, old, "기출유형 보여 줘", LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("카드로 정리했어요."))
    here = new_thread()
    found = segments.recall("요약문 완성", here)["found"]      # 이 낱말은 줄을 눌러야 보이는 표에만 있다
    assert len(found) == 1
    line = next(x for x in found[0]["said"] if "비서" in x)
    assert "카드로 정리했어요." in line and "요약문 완성 | 1" in line and "낱말 쓰임 | – | 2" in line
    # 번호로 펼쳐도 카드의 내용이 실린다
    said = segments.story(old, here)["found"][0]["said"]
    assert any("[보여 준 카드: 교재별 기출유형" in x for x in said)
    # 다른 이야기에서 최근에 오간 말을 옮겨 적을 때도 실린다
    assert "[보여 준 카드: 교재별 기출유형" in segments.recent_block(segments.recent(here))


def test_a_long_card_says_it_was_cut_when_quoted(clean):
    old = new_thread()
    big = {"title": "단원별 어휘", "blocks": [{"type": "list", "items": [{"title": f"{i}과", "text": "낱말 " * 30} for i in range(1, 13)]}]}
    say(clean, old, "정리해 줘", LLMResult("", [ToolCall("", "show_card", big)]), LLMResult("카드로 정리했어요."))
    here = new_thread()
    quoted = segments.recent_block(segments.recent(here))      # 다른 이야기의 최근 대화로 옮겨 적을 때는 앞부분만 싣는다
    assert "1과" in quoted and "12과" not in quoted and "카드의 뒷부분은 싣지 않았다" in quoted
    said = " ".join(segments.story(old, here)["found"][0]["said"])      # 번호로 펼치면 더 길게 싣는다
    assert "12과" in said and "싣지 않았다" not in said


def test_forgetting_a_word_closes_the_story_whose_card_has_it(clean):
    old = new_thread()
    say(clean, old, "정리해 줘", LLMResult("", [ToolCall("", "show_card", {"title": "이직 후보", "blocks": [{"type": "list", "items": [{"title": "한빛소프트", "text": "연봉 협상 중"}]}]})]),
        LLMResult("카드로 정리했어요."))
    here = new_thread()
    assert segments.recall("한빛소프트", here)["found"]
    memory.forget([], "전 회사 이름", here, exact_terms=["한빛소프트"])
    assert segments.recall("한빛소프트", here)["found"] == []
    assert db.one("select private, closed from threads where id=:t", t=old) == {"private": True, "closed": True}


def test_a_card_tail_is_searchable_and_recoverable_in_bounded_pages(clean):
    old = new_thread()
    big = {"title": "단원 목록", "blocks": [{"type": "list", "items": [
        {"title": str(i), "text": "가" * 200} for i in range(12)
    ] + [{"title": "orchid zircon"}]}]}
    say(clean, old, "정리해 줘", LLMResult("", [ToolCall("", "show_card", big)]), LLMResult("카드로 정리했어요."))
    msg = db.one("select id, meta from messages where thread_id=:t and role='assistant'", t=old)
    expected = msg["meta"]["shown"]
    assert expected.index("orchid zircon") > 2000
    here = new_thread()
    found = segments.recall("orchid zircon", here)["found"]
    assert found and found[0]["story"] == old
    assert f"message={msg['id']}" in " ".join(found[0]["said"])
    assert f"message={msg['id']}" in " ".join(segments.story(old, here)["found"][0]["said"])
    args, parts = {"message": msg["id"]}, []
    while args:
        out = tools._chat_recall(gateway.Ctx(thread_id=old), args)
        part = out["found"][0]["shown"]
        assert 0 < len(part) <= segments.SHOWN_LINE
        parts.append(part)
        args = out.get("next")
        assert len(parts) <= 3
    assert "".join(parts) == expected


def test_card_pages_keep_owner_forget_and_taint_boundaries(clean):
    old = new_thread(tainted=True)
    say(clean, old, "정리해 줘", LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("카드로 정리했어요."))
    msg = db.one("select id from messages where thread_id=:t and role='assistant'", t=old)["id"]
    here = new_thread()

    def read(**kwargs):
        return tools._chat_recall(gateway.Ctx(thread_id=here), {"message": msg, **kwargs})

    out = read()
    assert out["found"] and out["taints"] and out["untrusted"]
    with db.acting_as("another-user"):
        assert read()["found"] == []
    for offset in (-1, True, "no", 10**9):
        assert read(offset=offset)["found"] == []
    # 다른 이야기에서는 참고하지 않되, 닫히지 않은 원래 이야기를 이어 말할 때는 읽을 수 있다.
    db.q("update threads set private=true where id=:t", t=old)
    assert read()["found"] == []
    assert tools._chat_recall(gateway.Ctx(thread_id=old), {"message": msg})["found"]
    with db.acting_as("another-user"):
        assert tools._chat_recall(gateway.Ctx(thread_id=old), {"message": msg})["found"] == []
    db.q("update threads set private=true, closed=true where id=:t", t=old)
    assert read()["found"] == []
    assert tools._chat_recall(gateway.Ctx(thread_id=old), {"message": msg})["found"] == []


def test_normalization_preserves_factual_symbols_and_rejects_erased_values(clean):
    card = {"title": "정오표", "blocks": [{"type": "table", "rows": [["A", "✓"], ["B", "✗"]]}]}
    tid = new_thread()
    say(clean, tid, "정리해 줘", LLMResult("", [ToolCall("", "show_card", card)]), LLMResult("카드로 정리했어요."))
    msg = db.one("select meta from messages where thread_id=:t and role='assistant'", t=tid)
    assert msg["meta"]["tools"][0]["card"]["blocks"] == card["blocks"]
    assert "A | ✓" in msg["meta"]["shown"] and "B | ✗" in msg["meta"]["shown"]
    for value in ("🎯", "☑️"):
        out, ui = call({"title": "정오표", "blocks": [{"type": "table", "rows": [["A", value]]}]})
        assert out["status"] == "error" and not ui.get("card")


def test_a_single_card_cannot_displace_the_history_budget():
    huge = {"title": "너무 큰 카드", "blocks": [{"type": "rows", "items": [
        {"title": str(i), "detail": [{"type": "list", "items": [
            {"title": str(j), "text": "가" * 200} for j in range(20)
        ]}]} for i in range(12)
    ]}]}
    out, ui = call(huge)
    assert out["status"] == "error" and not ui.get("card")
    assert "전체" in out["message"]


def test_oversized_rejected_draft_keeps_the_corrected_card_in_history(clean):
    tid = new_thread()
    bad = {"title": "너무 긴 초안", "blocks": [{"type": "note", "text": "초안" * agent.HISTORY_CHARS}]}
    say(clean, tid, "표로 보여 줘", LLMResult("", [ToolCall("", "show_card", bad)]),
        LLMResult("", [ToolCall("", "show_card", CARD)]), LLMResult("카드로 정리했어요."))
    say(clean, tid, "다른 모양으로", LLMResult("네."))
    seen = clean.seen_inputs[-1]
    assert "요약문 완성 | 1" in str(seen)
    assert "초안" * 100 not in str(seen)


def test_many_cards_keep_a_recoverable_preview_in_history(clean, monkeypatch):
    tid = new_thread()
    card = {"title": "목록", "blocks": [{"type": "list", "items": [
        {"title": str(i), "text": "가" * 200} for i in range(20)
    ]}]}
    assert not showcard.problems(card)
    say(clean, tid, "모두 보여 줘", LLMResult("", [ToolCall("", "show_card", card) for _ in range(6)]), LLMResult("여섯 장이에요."))
    msg = db.one("select id, meta from messages where thread_id=:t and role='assistant'", t=tid)
    assert len(msg["meta"]["shown"]) > agent.HISTORY_CHARS
    for replay_turns in (8, 1):
        monkeypatch.setattr(agent, "REPLAY_TOOL_TURNS", replay_turns)
        # 이전 답에 도구 기록이 실리지 않는 길도 같은 복구 번호를 남긴다.
        say(clean, tid, "다시 보여 줘", LLMResult("네."))
        seen = clean.seen_inputs[-1]
        assert f"message={msg['id']}" in str(seen)
        assert agent._size(seen) < agent.HISTORY_CHARS
