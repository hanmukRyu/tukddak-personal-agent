"""비서가 대화에서 쓴 글(기사를 바탕으로 만든 지문, 번역한 지문)도 자료가 된다: 자료로 만들기 → 확인 카드 → 자료함.

2026-12-05 stage 에서 있었던 일을 그대로 옮긴 것이다. 비서가 기사로 영어 지문을 만들어 보여 주고는 "제가 쓴 지문은 자료함에 넣을 수 없어요.
복사해 보내 주세요"라고 했고, 선생님이 그대로 붙여 보내자 이번에는 "영어 지문을 찾지 못했어요"라며 거절했다.
- 자료 도구는 '보낸 자료'(attachments)만 받았다. 비서가 답에 쓴 글을 자료로 넘길 길이 없었다.
- 붙여 넣은 글은 400자가 넘어야 자료로 잡혔다. 뚝딱이 받는 가장 짧은 지문은 200자라, 그 사이의 지문은 붙여도 자료가 되지 않고
  그 대화의 앞선 자료(한국어 기사)가 대신 집혔다.
"""

from app import db, gateway, materials
from evals.tukddak_stub import TEACHER
from tests.conftest import wait_for
from tests.test_generation import tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)
from tests.test_materials import call, say, thread_of

# 그날 비서가 만든 지문 그대로(294자). 뚝딱이 받는 길이(200~6,000자) 안이다.
WRITTEN = ("On December 5, the leader of South Korea’s People Power Party was scheduled to attend a rally in Yeongju, visit Punggi Ginseng Market, "
           "and tour a development project site in Bonghwa. Other political parties also planned events on issues including democratic merit "
           "and wartime operational control.")
KOREAN_ARTICLE = {"kind": "other", "title": "[오늘의 주요일정]정치(12월5일 토요일)", "summary": "영어 지문이나 문제는 없어요", "items": [],
                  "other_text": "국민의힘 대표는 영주에서 열리는 집회에 참석한다."}


def article_thread(tk) -> int:  # noqa: F811
    """선생님이 한국어 기사의 주소를 주고 영어 지문을 부탁한 대화: 그 기사가 이 대화의 '가장 최근 자료'다."""
    tid = thread_of(say(tk.c, "이 기사로 짧은 영어 지문 하나 써 줘"))
    with db.acting_as(TEACHER):
        att = db.one("""insert into attachments (user_id, thread_id, kind, name, status, reading)
                        values (:u,:t,'url',:n,'ready',cast(:r as jsonb)) returning id""", u=TEACHER, t=tid, n=KOREAN_ARTICLE["title"], r=materials._tidy(KOREAN_ARTICLE))["id"]
        db.q("""update messages set meta = jsonb_set(meta, '{attachments}', cast(:a as jsonb))
                where id = (select max(id) from messages where thread_id=:t and role='user')""", t=tid, a=db.jsonb([{"id": att, "name": KOREAN_ARTICLE["title"], "kind": "url"}]))
    return tid


def test_a_passage_the_assistant_wrote_is_registered_without_the_teacher_copying_it(tk):  # noqa: F811
    tid = article_thread(tk)
    out, ui = call("material_from_text", {"text": WRITTEN, "title": "12월 5일 정치 일정"}, tid)
    assert out["status"] == "ok" and out["registerable"] is True and out["chars"] == len(WRITTEN), out
    with db.acting_as(TEACHER):
        att = materials.get(out["attachment_id"])
    assert (att["kind"], att["status"], att["thread_id"], att["name"]) == ("draft", "ready", tid, "12월 5일 정치 일정")
    assert materials.chip(att)["kind_label"] == "비서가 쓴 글" and ui["status"] == "ok"
    # 번호를 주지 않아도 방금 만든 자료가 '이 자료'다(앞서 받은 한국어 기사가 아니다)
    _, card = call("tukddak_register_passage", {}, tid)
    rows = dict(card["approval"]["rows"])
    assert card["approval"]["title"] == "뚝딱 자료함에 넣을까요?" and rows["묶음 이름"] == "12월 5일 정치 일정"
    assert rows["지문"].startswith("1개\n· On December 5, the leader of South Korea")
    before = len(tk.world.user_passage_sources)      # 카드를 누르기 전에는 들어가지 않는다
    assert tk.c.post(f"/api/approvals/{card['approval']['id']}/approve").status_code == 200
    wait_for(lambda: db.one("select 1 as x from messages where thread_id=:t and meta->>'kind'='registered'", t=tid), timeout=20)
    assert len(tk.world.user_passage_sources) == before + 1
    src = tk.world.user_passage_sources[-1]
    assert [p["passage_text"] for p in tk.world.user_passages if p["source_id"] == src["id"]] == [WRITTEN]      # 쓴 글 그대로


def test_a_written_text_too_short_for_tukddak_says_so_before_the_card(tk):  # noqa: F811
    tid = article_thread(tk)
    short = WRITTEN[:150]
    out, _ = call("material_from_text", {"text": short}, tid)
    assert out["status"] == "ok" and out["registerable"] is False and "200" in out["message"]      # 자료는 되지만(해석 등) 자료함에는 못 넣는다고 미리 안다
    refused, _ = call("tukddak_register_passage", {}, tid)
    assert refused["status"] == "error" and "지문이 너무 짧아요" in refused["message"]
    nothing, _ = call("material_from_text", {"text": "오늘 일정 정리해 줘"}, tid)
    assert nothing["status"] == "error" and "영어" in nothing["message"]


def test_the_shortest_passage_tukddak_accepts_is_a_material_when_pasted(tk):  # noqa: F811
    assert materials.REG_MIN <= len(WRITTEN) < 400 and materials.pasted_passage(WRITTEN) == WRITTEN
    assert materials.pasted_passage(WRITTEN[:materials.REG_MIN - 20]) is None      # 뚝딱이 받지 않는 길이는 보통의 말로 둔다
    assert materials.pasted_passage("내일 3시에 치과 잡아줘") is None and materials.pasted_passage("이 사이트 좀 봐 줘 https://example.com/" + "a" * 500) is None
    assert materials.pasted_passage("Can you find a good article about volcanoes for my class tomorrow? " * 2) is None      # 영어로 한 부탁
    tid = article_thread(tk)
    say(tk.c, WRITTEN, thread_id=tid)
    att = db.one("select id, kind, status from attachments where thread_id=:t order by id desc limit 1", t=tid)
    assert (att["kind"], att["status"]) == ("text", "ready")
    _, card = call("tukddak_register_passage", {}, tid)      # 붙여 넣은 글이 '이 자료'다
    assert dict(card["approval"]["rows"])["지문"].startswith("1개\n· On December 5")


def test_register_names_the_material_it_looked_at_when_there_is_no_passage(tk):  # noqa: F811
    tid = article_thread(tk)
    out, _ = call("tukddak_register_passage", {}, tid)
    assert out["status"] == "error" and KOREAN_ARTICLE["title"] in out["message"] and "영어 지문이 없다" in out["message"]


def test_the_assistant_is_told_how_to_hand_over_what_it_wrote():
    from app import agent

    spec = gateway.REGISTRY["material_from_text"]
    assert spec.tier == "T0" and not spec.side_effect and "material_from_text" in agent.SYSTEM
    assert "material_from_text" in gateway.REGISTRY["tukddak_register_passage"].description
    assert f"{materials.REG_MIN}~{materials.REG_MAX}자" in spec.description      # 뚝딱이 받는 길이를 쓰기 전에 안다
