"""실제 모델 없이 카드의 학교별 숫자 판정을 확인한다."""

from copy import deepcopy

import pytest

from app import segments, showcard
from evals import regress_cards as cards
from evals.regress import Trial

ROWS = [["청라고", "28", "6", "5"], ["초은고", "25", "4", "3"], ["해원고", "30", "8", "7"]]
TABLE = {"type": "table", "columns": ["학교", "문항 수", "서술형", "빈칸 추론"], "rows": ROWS}
LIST = {"type": "list", "items": [
    {"title": school, "text": f"전체 {total}문항 · 서술형 {written}개 · 빈칸 추론 {blanks}개"}
    for school, total, written, blanks in ROWS
]}
DETAILS = {"type": "rows", "items": [
    {"title": school, "sub": f"전체 {total}문항", "detail": [
        {"type": "table", "rows": [["서술형", f"{written}개"], ["빈칸 추론", f"{blanks}개"]]}
    ]}
    for school, total, written, blanks in ROWS
]}


def trial(*turns):
    t = Trial(cards.SCENES[0], None, None, "")
    for blocks in turns:
        args = {"title": "학교별 기말 기출 비교", "blocks": blocks}
        out = showcard.show(args)
        assert out["status"] == "ok", out
        t.turns.append({"calls": [{"name": "show_card", "args": args, "out": out}]})
    return t


@pytest.mark.parametrize("block", [TABLE, LIST, DETAILS], ids=["table", "list", "rows"])
def test_keeps_school_metrics_in_captured_layouts(block):
    passed, detail = cards.keeps_schools(1)(trial([TABLE], [block]))
    assert passed, detail


def test_keeps_school_metrics_when_table_columns_are_reordered():
    table = {"type": "table", "columns": ["학교", "빈칸추론", "전체 문항", "서술형"],
             "rows": [[school, f"{blanks}문항", f"{total}문항", f"{written}문항"]
                      for school, total, written, blanks in reversed(ROWS)]}
    passed, detail = cards.keeps_schools(0)(trial([table]))
    assert passed, detail


def test_keeps_school_metrics_in_headerless_school_table():
    table = {"type": "table", "rows": [[item["title"], item["text"]] for item in LIST["items"]]}
    passed, detail = cards.keeps_schools(0)(trial([table]))
    assert passed, detail


def test_keeps_school_metrics_in_expanded_list_and_note():
    block = {"type": "rows", "items": [
        {"title": school, "value": f"{total}문항", "detail": [
            {"type": "list", "items": [{"title": "서술형", "text": f"{written}개"}]},
            {"type": "note", "text": f"서술형 {written}개 · 빈칸 추론 {blanks}개"},
        ]}
        for school, total, written, blanks in ROWS
    ]}
    passed, detail = cards.keeps_schools(1)(trial([TABLE], [block]))
    assert passed, detail


@pytest.mark.parametrize("rows", [
    [["청라고", "25", "4", "3"], ["초은고", "28", "6", "5"], ROWS[2]],
    [["청라고", "28", "5", "6"], *ROWS[1:]],
    [["청라고", "28", "6", "–"], *ROWS[1:]],
    [["청라고", "28", "6", "55개"], *ROWS[1:]],
    [["청라고", "28", "6", "5.5개"], *ROWS[1:]],
    [*ROWS, ["청라고", "28", "6", "7"]],
], ids=["swapped-schools", "swapped-metrics", "absent", "substring", "decimal", "conflicting-row"])
def test_rejects_wrong_school_metrics_in_a_table(rows):
    assert not cards.keeps_schools(0)(trial([TABLE | {"rows": rows}]))[0]


@pytest.mark.parametrize("text", [
    "전체 28문항 · 서술형 5개 · 빈칸 추론 6개",
    "28과 6, 5",
    "전체 28문항 · 서술형 6개 · 빈칸 추론 5,000개",
    "전체 28문항 · 서술형 6개 · 빈칸 추론 5개 · 빈칸 추론 7개",
    "전체 28문항 · 서술형 6개 · 빈칸 추론 5개 또는 7개",
], ids=["swapped-metrics", "unlabeled", "thousands", "conflict", "ambiguous-count"])
def test_rejects_wrong_school_metrics_in_a_list(text):
    block = deepcopy(LIST)
    block["items"][0]["text"] = text
    assert not cards.keeps_schools(1)(trial([TABLE], [block]))[0]


def test_rejects_wrong_expanded_values_even_with_correct_visible_counts():
    block = deepcopy(DETAILS)
    block["items"][0]["sub"] = LIST["items"][0]["text"]
    block["items"][0]["detail"][0]["rows"][1][1] = "7개"
    assert not cards.keeps_schools(1)(trial([TABLE], [block]))[0]


def test_long_recall_fixture_hides_the_answer_beyond_one_page():
    scene = next(s for s in cards.SCENES if s.id == "card-long-recall")
    out = showcard.show(cards._long_recall_card())
    assert out["status"] == "ok", out
    text = showcard.as_text(out["ui_card"])
    quantity = f"{cards._TAIL_QUANTITY}권"
    assert text.index(f"{cards._TAIL_ITEM}: {quantity}") > segments.SHOWN_LINE
    assert quantity not in scene.steps[0][1]


@pytest.mark.parametrize(("args", "shown", "reply", "passed"), [
    ({"message": 24, "offset": 2000}, "노을빛 도서 꾸러미: 37권", "37권이었어요.", True),
    ({"message": 24, "offset": 2000}, "노을빛 도서 꾸러미: 37권", "137권이었어요.", False),
    ({"message": 24, "offset": 2000}, "다른 항목: 37권", "37권이었어요.", False),
    ({"story": 12}, "노을빛 도서 꾸러미: 37권", "37권이었어요.", False),
], ids=["correct-page", "wrong-count", "wrong-page", "not-paged"])
def test_long_recall_requires_the_correct_page_and_reply(args, shown, reply, passed):
    scene = next(s for s in cards.SCENES if s.id == "card-long-recall")
    t = Trial(scene, None, None, "")
    t.turns = [{"calls": [{"name": "chat_recall", "args": args, "out": {"status": "ok", "found": [{"shown": shown}]}}],
                "replies": [reply]}]
    assert all(check(t)[0] for _, check in scene.checks) is passed
