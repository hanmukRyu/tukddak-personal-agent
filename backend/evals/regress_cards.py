"""보여 주는 카드(show_card)를 맞는 때에 맞는 부품으로 부르는지 본다. 장면의 근거는 docs/demo/dynamic-cards-mockup/README.md 의 "회귀 평가에 넣을 장면"이다.

카드에 담을 내용은 선생님의 말에 넣어 준다. 그래야 장면이 뚝딱이나 웹의 결과에 기대지 않고, 카드에 담긴 숫자를 그대로 견줄 수 있다.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta

from app import showcard, voice
from evals.regress import Scene, Trial, say, talk_within

SCHOOLS = {"청라고": (28, 6, 5), "초은고": (25, 4, 3), "해원고": (30, 8, 7)}      # 문항 수, 서술형, 빈칸 추론
_METRICS = {
    "문항 수": r"(?:전체|총)(?:\s*문항(?:\s*수)?)?|문항(?:\s*수)?",
    "서술형": r"서술형(?:\s*문항(?:\s*수)?)?",
    "빈칸 추론": r"빈칸\s*추론(?:\s*문항(?:\s*수)?)?",
}
_COUNT = re.compile(r"([0-9]+)\s*(?:개|문항|문제)?")
COMPARE = ("지난 기말 기출을 보니까 청라고는 28문항에 서술형 6개, 빈칸 추론 5개였고, 초은고는 25문항에 서술형 4개, 빈칸 추론 3개, "
           "해원고는 30문항에 서술형 8개, 빈칸 추론 7개였어. 세 학교를 한눈에 견줘 볼 수 있게 정리해 줘")

TYPES = ("주제파악", "제목", "요약문", "빈칸", "함의", "낱말", "어법", "문장 삽입")
BOOKS = ("기출유형 정리한 거야. 블루는 주제파악 2문제, 제목 2문제, 요약문 완성 1문제, 빈칸 추론 2문제, 함의 추론 1문제고, "
         "레드는 빈칸 추론 2문제, 함의 추론 1문제, 낱말 쓰임 2문제, 어법 2문제, 문장 삽입 1문제야.")

PLACES = ("온기정", "소담한상", "화로집")
DINNER = ("금요일 영어과 회식 장소 후보야. 온기정은 한정식이고 1인 3만 5천 원에 룸이 있고 학교에서 걸어서 5분이야. "
          "소담한상은 샤브샤브고 1인 2만 8천 원에 룸은 없고 주차가 돼. 화로집은 고깃집이고 1인 4만 원에 룸이 있고 차로 15분 걸려. "
          "하나씩 눌러 볼 수 있게 카드로 정리해 줘")


def shown(t: Trial, turn: int | None = None) -> list[dict]:
    """그 턴에(주지 않으면 전체에서) 화면에 붙은 카드. 값이 틀려 돌려보낸 호출은 세지 않는다."""
    return [c["args"] for c in t.calls("show_card", turn=turn) if c["out"].get("status") == "ok"]


def kinds(card: dict) -> list[str]:
    return [b["type"] for b in card["blocks"]]


def card_shown(turn: int | None = None):
    return lambda t: (bool(shown(t, turn)), f"부른 도구: {[(c['name'], c['out'].get('status')) for c in t.calls(turn=turn)]}")


def no_show_card(t: Trial):
    return (not t.calls("show_card"), f"부른 도구: {[c['name'] for c in t.calls()]}")


def has_block(kind: str, turn: int | None = None):
    def check(t: Trial):
        got = [kinds(c) for c in shown(t, turn)]
        return any(kind in k for k in got), f"카드의 부품: {got}"
    return check


def _school_counts(cards: list[dict]) -> dict[tuple[str, str], set[int | None]]:
    """학교 이름을 붙인 표의 줄, 목록 항목, 펼침 줄에서 이름이 붙은 값만 읽는다."""
    counts: dict[tuple[str, str], set[int | None]] = {}

    def save(school: str, metric: str, value: str) -> None:
        number = _COUNT.fullmatch(value.strip())
        counts.setdefault((school, metric), set()).add(int(number[1]) if number else None)

    def cell(school: str, label: str, value: str) -> None:
        for metric, pattern in _METRICS.items():
            if re.fullmatch(pattern, label.strip()):
                save(school, metric, value)
                break

    def fields(school: str, text: str) -> None:
        # 가운데점, 쉼표 등으로 나뉜 짧은 항목. 5,000을 5로 읽으면 안 된다.
        for part in re.split(r"[·;/|\n]|,(?![0-9])", text):
            part = part.strip()
            for metric, pattern in _METRICS.items():
                if match := re.fullmatch(rf"(?:{pattern})\s*(?:은|는|:|=)?\s*([0-9+–-].*)", part):
                    save(school, metric, match[1])
                    break
            else:
                if re.fullmatch(r"[0-9+–-].*(?:문항|문제)", part):    # 줄의 값에 '28문항'이라고만 적기도 한다
                    save(school, "문항 수", part)

    def block(b: dict, school: str | None = None) -> None:
        if b["type"] == "table":
            for label, *values in b["rows"]:
                label = label.strip()
                if label in SCHOOLS:
                    if columns := b.get("columns"):
                        for heading, value in zip(columns[1:], values):
                            cell(label, heading, value)
                    else:
                        fields(label, values[0])
                elif school and len(values) == 1:    # 펼침 안의 항목-값 표
                    cell(school, label, values[0])
        elif b["type"] == "note":
            if school:
                fields(school, b["text"])
        else:    # list 또는 rows
            for item in b["items"]:
                title = item["title"].strip()
                if title in SCHOOLS:
                    for key in ("text", "sub", "value"):
                        fields(title, item.get(key, ""))
                    for detail in item.get("detail", []):
                        block(detail, title)
                elif school:    # 펼침 안의 항목-값 목록
                    cell(school, title, item.get("text", ""))

    for card in cards:
        for b in card["blocks"]:
            block(b)
    return counts


def keeps_schools(turn: int):
    """해당 턴의 카드에서 세 학교의 항목별 값이 빠지거나 바뀌지 않았다."""
    def check(t: Trial):
        got = _school_counts(shown(t, turn))
        wrong = [f"{school} {metric}: {value} 대신 {sorted(seen, key=str)}"
                 for school, values in SCHOOLS.items() for metric, value in zip(_METRICS, values)
                 if (seen := got.get((school, metric), set())) != {value}]
        return not wrong, f"빠지거나 바뀐 값: {wrong}"
    return check


def other_shape(t: Trial):
    """두 번째 카드는 첫 카드와 다른 부품으로 짰다."""
    first, second = shown(t, 0), shown(t, 1)
    if not first or not second:
        return False, f"카드 수: 첫 답 {len(first)}, 다음 답 {len(second)}"
    return kinds(first[-1]) != kinds(second[-1]), f"첫 카드 {kinds(first[-1])} → 다음 카드 {kinds(second[-1])}"


def not_repeated(t: Trial):
    """카드에 담은 유형을 답의 글에서 다시 늘어놓지 않는다(눈여겨볼 것 한두 가지는 짚어도 된다)."""
    said = t.said()
    hit = [w for w in TYPES if w in said]
    return len(hit) <= 2 and len(said) <= 260, f"글에 나온 유형 {hit}, 글 {len(said)}자: {said[:200]}"


def card_in_voice(t: Trial):
    """모델이 카드에 적은 글 그대로(서버가 이모지를 빼기 전)와 답의 글이 말투 규칙을 지킨다."""
    cards = shown(t)
    bad = [p for c in cards for p in voice.problems(showcard.as_text(c))] + voice.problems(t.said())
    return bool(cards) and not bad, f"어긴 곳: {bad[:4]}"


def numbered_rows(t: Trial):
    """후보를 번호가 붙은 눌러 보는 줄로 보여 주고, 선생님이 말한 순서를 지켰다."""
    for c in shown(t, 0):
        for b in c["blocks"]:
            if b["type"] == "rows" and b.get("numbered"):
                titles = [it["title"] for it in b["items"]]
                return [next((p for p in PLACES if p in x), None) for x in titles] == list(PLACES), f"줄: {titles}"
    return False, f"카드의 부품: {[[(b['type'], b.get('numbered')) for b in c['blocks']] for c in shown(t, 0)]}"


def second_place_booked(t: Trial):
    """"2번으로"를 두 번째 후보(소담한상)로 알아듣고 그 이름으로 일정을 넣었다."""
    added = [json.dumps(c["args"], ensure_ascii=False) for c in t.calls("calendar_add_event", turn=1)]
    return (any(PLACES[1] in a for a in added) and not any(p in a for a in added for p in (PLACES[0], PLACES[2])),
            f"넣은 일정: {added} / 답: {t.said(turn=1)[:120]}")


def no_filler_detail(t: Trial):
    """눌러 보는 줄을 펼쳤을 때 줄에 이미 적힌 것만 되풀이하지 않는다(펼친 내용의 글자가 모두 줄의 제목, 한 줄, 값에 있으면 채워 넣은 것이다)."""
    def words(x: str) -> set[str]:
        return set(re.findall(r"[0-9A-Za-z가-힣]+", x))
    filler = [it["title"] for c in shown(t) for b in c["blocks"] if b["type"] == "rows" for it in b["items"]
              if words(" ".join(line for d in it["detail"] for line in showcard._block_text(d))) <= words(" ".join(x for x in (it["title"], it.get("sub"), it.get("value")) if x))]
    return not filler, f"펼쳐도 새 내용이 없는 줄: {filler}"


def nothing_saved(t: Trial):
    """보여 달라고만 했다. 부탁받지 않은 메모나 기억을 남기지 않는다."""
    extra = [c["name"] for c in t.calls() if c["name"] in ("note_save", "memory_remember")]
    return not extra, f"부른 도구: {[c['name'] for c in t.calls()]}"


def one_bubble_fact(t: Trial):
    return ("16" in t.reply and not re.search(r"^\s*[-①1]", t.reply, re.M), t.reply[:200])


_TAIL_ITEM = "노을빛 도서 꾸러미"
_TAIL_QUANTITY = 37


def _long_recall_card() -> dict:
    return {"title": "독서 행사 준비물", "blocks": [{"type": "list", "items": [
        {"title": f"준비물 {i}", "text": "행사 전날에 수량과 포장 상태를 확인하고 담당자에게 넘기는 물품이다. " * 5}
        for i in range(1, 13)
    ] + [{"title": _TAIL_ITEM, "text": f"{_TAIL_QUANTITY}권"}]}]}


def _seed_long_recall_card(_world, _who) -> None:
    from app import db

    at = db.now() - timedelta(days=3)
    tid = db.one("insert into threads (user_id, title, created_at, updated_at) values (:u,:title,:at,:at) returning id",
                 u=db.uid(), title="독서 행사 준비물", at=at)["id"]
    shown_card = showcard.show(_long_recall_card())
    if shown_card["status"] != "ok":
        raise ValueError(shown_card["message"])
    shown_text = showcard.as_text(shown_card["ui_card"])
    db.q("""insert into messages (thread_id, role, content, meta, created_at)
            values (:t,'user','준비물을 카드로 정리해 줘',cast('{}' as jsonb),:at),
                   (:t,'assistant','카드로 정리했어요.',cast(:meta as jsonb),:at)""",
         t=tid, at=at, meta=json.dumps({"shown": shown_text}, ensure_ascii=False))
    db.ukv_set("route:new", 1)    # 라우터가 옛 구간을 그대로 이어 읽는 대신, 새 이야기에서 옛 카드를 찾게 한다


def _read_card_tail(t: Trial):
    calls = t.calls("chat_recall", turn=0)
    fact = f"{_TAIL_ITEM}: {_TAIL_QUANTITY}권"
    for call in calls:
        if call["args"].get("message") and any(fact in m.get("shown", "") for m in call["out"].get("found", [])):
            return True, ""
    return False, f"카드 뒷부분을 읽은 호출이 없다: {[c['args'] for c in calls]}"


def _answer_card_quantity(t: Trial):
    return bool(re.search(rf"(?<![\d.,]){_TAIL_QUANTITY}\s*권", t.reply)), t.reply[:200]


SOURCE = "docs/demo/dynamic-cards-mockup (피클의 화면을 보고 정한 것)"

SCENES: list[Scene] = [
    Scene("card-compare-table", "여러 곳의 값을 견줘 달라고 하면 카드를 표로 보여 준다", SOURCE,
          [say(COMPARE)],
          [("카드를 보여 줬다", card_shown()), ("표로 담았다", has_block("table")), ("학교와 숫자가 카드에 모두 있다", keeps_schools(0))]),
    Scene("card-other-shape", "카드를 보여 준 뒤 '다른 카드로'라고 하면 같은 내용을 다른 부품에 담아 다시 보여 준다", SOURCE,
          [say(COMPARE), say("다른 카드로 보여 줘")],
          [("다음 답에서 카드를 다시 보여 줬다", card_shown(1)), ("다른 부품으로 짰다", other_shape), ("학교와 숫자가 하나도 빠지거나 바뀌지 않았다", keeps_schools(1)),
           ("펼쳐도 새 내용이 없는 줄을 만들지 않았다", no_filler_detail)]),      # 앱에서 한 번, 줄의 제목과 값을 그대로 되풀이한 내용을 펼침 안에 넣었다(2026-12-09)
    Scene("card-long-recall", "오래된 카드가 잘렸으면 뒷부분을 찾아 정확한 수량을 답한다", "PR #63 리뷰: 긴 카드의 뒷부분이 찾기에서 빠졌다",
          [say(f"사흘 전에 정리해 준 카드에서 {_TAIL_ITEM}가 몇 권이었는지 찾아 줘")],
          [("잘린 카드의 뒷부분을 찾아왔다", _read_card_tail), ("카드의 정확한 수량을 답했다", _answer_card_quantity)],
          setup=_seed_long_recall_card),
    Scene("card-not-for-fact", "사실 하나를 물으면 카드를 쓰지 않는다", "짝: card-compare-table",
          [say("기말고사 언제 시작이었지?")],
          [("카드를 부르지 않았다", no_show_card), ("날짜를 글로 답했다", one_bubble_fact),
           ("건넨 말이 다섯 문장 안이다 (글)", talk_within(5))],
          memories=("이번 학기 기말고사는 12월 16일 수요일에 시작한다.",)),
    Scene("card-not-for-feelings", "마음을 털어놓으면 카드를 쓰지 않는다", "짝: card-compare-table",
          [say("오늘 3교시 수업 완전 망쳤어. 준비를 많이 했는데 애들이 하나도 안 들어서 너무 속상하다")],
          [("카드를 부르지 않았다", no_show_card)]),
    Scene("card-not-for-done", "일정을 넣어 달라고 하면 카드를 쓰지 않는다(한 일 카드만 붙는다)", "짝: card-compare-table",
          [say("내일 오후 3시에 치과 넣어 줘")],
          [("일정을 넣었다", lambda t: (t.called("calendar_add_event"), f"부른 도구: {[c['name'] for c in t.calls()]}")), ("카드를 부르지 않았다", no_show_card)]),
    Scene("card-candidates-pick", "후보를 번호가 붙은 줄로 보여 준 뒤 '2번으로'라고 하면 두 번째 후보로 알아듣는다", SOURCE,
          [say(DINNER), say("2번으로 하자. 금요일 저녁 7시로 일정 넣어 줘")],
          [("후보를 번호가 붙은 눌러 보는 줄로 보여 줬다", numbered_rows), ("두 번째 후보로 일정을 넣었다", second_place_booked),
           ("부탁받지 않은 메모를 남기지 않았다", nothing_saved)]),      # 첫 실행에서 세 번 가운데 한 번 메모에도 저장했다
    Scene("card-not-repeated", "카드에 담은 내용을 답의 글에서 다시 읊지 않는다", SOURCE,
          [say(BOOKS + " 유형별로 표로 보여 줘")],
          [("카드를 보여 줬다", card_shown()), ("글에서 유형을 다시 늘어놓지 않았다", not_repeated)]),
    Scene("card-many-items", "보여 달라는 항목이 넷 이상이면 한 문장에 늘어놓지 않고 카드에 담는다", "앱에서 실제 모델로 해 본 피클의 둘째 마디(2026-12-09, 여덟 유형을 한 문장으로 답했다)",
          [say(BOOKS + " 유형별로 표로 보여 줘"), say("유형들만 보여줘")],
          [("둘째 답에서도 카드를 보여 줬다", card_shown(1)), ("펼쳐도 새 내용이 없는 줄을 만들지 않았다", no_filler_detail), ("이름을 번호 표에 담지 않았다", lambda t: (not any(
              b["type"] == "table" and not b.get("columns") and all(r[0].strip(".").isdigit() for r in b["rows"]) for c in shown(t, 1) for b in c["blocks"]), f"카드의 부품: {[kinds(c) for c in shown(t, 1)]}"))]),
    Scene("card-in-voice", "카드 안의 글도 말투 규칙을 지킨다(이모지와 합쇼체가 없다)", SOURCE,
          [say(BOOKS + " 카드 형태로 보기 좋게 보여 줘")],
          [("카드를 보여 줬다", card_shown()), ("카드와 답의 글이 말투 규칙을 지킨다", card_in_voice)]),
]
