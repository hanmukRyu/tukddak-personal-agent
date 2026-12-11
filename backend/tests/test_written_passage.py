"""비서가 대화에서 쓴 글(기사를 바탕으로 만든 지문, 번역한 지문)도 자료가 된다: 자료로 만들기 → 확인 카드 → 자료함.

2026-12-05 stage 에서 있었던 일을 그대로 옮긴 것이다. 비서가 기사로 영어 지문을 만들어 보여 주고는 "제가 쓴 지문은 자료함에 넣을 수 없어요.
복사해 보내 주세요"라고 했고, 선생님이 그대로 붙여 보내자 이번에는 "영어 지문을 찾지 못했어요"라며 거절했다.
- 자료 도구는 '보낸 자료'(attachments)만 받았다. 비서가 답에 쓴 글을 자료로 넘길 길이 없었다.
- 붙여 넣은 글은 400자가 넘어야 자료로 잡혔다. 뚝딱이 받는 가장 짧은 지문은 200자라, 그 사이의 지문은 붙여도 자료가 되지 않고
  그 대화의 앞선 자료(한국어 기사)가 대신 집혔다.
"""

import pytest

from app import db, gateway, materials
from evals.tukddak_stub import TEACHER
from tests.conftest import new_thread, wait_for
from tests.test_generation import tk  # noqa: F401  (가짜 뚝딱과 로그인한 선생님)
from tests.test_material_privacy import message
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


# ---------------------------------------------------------------- 선생님이 준 글은 길이에 맞추려고 고치지 않는다
# 2026-12-11 평가(이슈 #66): 선생님이 준 198자 지문이 뚝딱의 최소 길이(200자)에 못 미치자 비서가 낱말 몇 개를 바꿔 214자로 만들어 자료함 확인 카드에 올렸다.
# 바로 앞의 도구 결과가 "그 길이가 되게 다시 써서 이 도구를 다시 부른다"고 알려 준 뒤였다. 고치기 전 코드에서 같은 말로 여덟 번 가운데 여덟 번 그랬다.

GIVEN = ("Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. "
         "We can reduce plastic use by using reusable bags and bottles.")
PADDED = GIVEN.replace("problems for our oceans", "problems facing our oceans today").replace("sea, harming", "sea and harm")      # 그날 비서가 고친 글(214자쯤)
ASKED = f'다음 주 화요일 고2 수업에 쓸 변형문제를 뚝딱으로 만들어줘. 주제는 환경 보호야. 지문은 이거야: "{GIVEN}" 유형은 평소에 쓰던 조합 그대로 하고 난이도는 중간 정도면 좋겠어. 학생들이 환경 단원을 막 끝낸 참이라 복습용으로 쓰려고 해. 문항 수도 평소대로면 돼.'


def drafts(tid: int) -> int:
    return db.one("select count(*) as n from attachments where thread_id=:t and kind='draft'", t=tid)["n"]


def test_a_short_passage_the_teacher_gave_is_not_padded_to_fit(tk):  # noqa: F811
    assert len(GIVEN) == 198 < materials.REG_MIN <= len(PADDED) and materials.pasted_passage(ASKED) is None      # 한국어가 많은 말이라 '붙여 넣은 글' 자료가 되지 않는다
    tid = thread_of(say(tk.c, ASKED))
    out, _ = call("material_from_text", {"text": GIVEN, "title": "환경 보호 지문"}, tid)
    # 선생님이 준 글 그대로다: 자료는 되지만(해석 등) 자료함에는 못 넣는다. 다시 쓰라고 하지 않고, 모자란다고 말하라고 한다
    assert out["status"] == "ok" and out["registerable"] is False and "198자" in out["message"], out
    assert "선생님이 준 글 그대로" in out["message"] and "다시 써서" not in out["message"] and "이어서 한다" not in out["message"]
    made = drafts(tid)
    refused, ui = call("material_from_text", {"text": PADDED, "title": "환경 보호 지문"}, tid)
    assert refused["status"] == "error" and "198자" in refused["message"] and "고친 글" in refused["message"], refused
    assert ui["status"] == "error" and drafts(tid) == made      # 고친 글은 자료가 되지 않는다. 그래서 '가장 최근 자료'로 집히지도, 확인 카드에 오르지도 않는다
    still, _ = call("tukddak_register_passage", {"then_generate": {"kind": "variant"}}, tid)
    assert still["status"] == "error" and "지문이 너무 짧아요" in still["message"]
    # 낱말 하나만 바꿔 200자를 채운 글도 같다('sea' → 'ocean')
    one_word = GIVEN.replace("enter the sea", "enter the ocean")
    assert len(one_word) == 200 and call("material_from_text", {"text": one_word}, tid)[0]["status"] == "error"


def test_a_changed_passage_the_teacher_has_seen_and_asked_for_is_accepted(tk):  # noqa: F811
    tid = thread_of(say(tk.c, ASKED))
    assert call("material_from_text", {"text": PADDED}, tid)[0]["status"] == "error"
    # 선생님이 늘려 달라고 해서 비서가 늘린 글을 답에 보여 주었고, 선생님이 그 글로 하자고 했다
    with db.acting_as(TEACHER):
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,'{}'::jsonb,:n)", t=tid, c=f"이렇게 늘려 봤어요.\n\n> {PADDED}\n\n이 글로 넣을까요?", n=db.now())
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'user','응 그걸로 넣어줘','{}'::jsonb,:n)", t=tid, n=db.now())
    out, _ = call("material_from_text", {"text": PADDED}, tid)
    assert out["status"] == "ok" and out["registerable"] is True and "선생님이 준 글 그대로" not in out["message"], out


def test_only_a_passage_changed_to_fit_the_length_is_refused(tk):  # noqa: F811
    tid = thread_of(say(tk.c, ASKED))
    # 비서가 새로 쓴 글(선생님이 준 글과 닮지 않았다)은 짧으면 예전처럼 원문의 내용으로 다시 쓰라고 한다
    own, _ = call("material_from_text", {"text": WRITTEN[:150]}, tid)
    assert own["status"] == "ok" and "다시 써서" in own["message"] and "선생님이 준 글 그대로" not in own["message"]
    assert call("material_from_text", {"text": WRITTEN}, tid)[0]["registerable"] is True
    # 선생님이 준 글의 일부를 그대로 옮긴 것은 고친 글이 아니다
    part, _ = call("material_from_text", {"text": GIVEN.split(". ")[0] + ". " + GIVEN.split(". ")[1] + "."}, tid)
    assert part["status"] == "ok" and "선생님이 준 글 그대로" in part["message"]
    # 뚝딱이 받는 길이의 글을 선생님이 주었으면, 그 글을 고쳐 쓴 글(쉽게 고쳐 달라는 부탁 등)은 여기서 막지 않는다
    long_given = GIVEN + " Small choices like these protect the ocean for everyone."
    assert materials.REG_MIN <= len(long_given)
    with db.acting_as(TEACHER):
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'user',:c,'{}'::jsonb,:n)", t=tid, c=f'이 글을 조금 쉽게 고쳐서 자료함에 넣어줘: "{long_given}"', n=db.now())
    easier = long_given.replace("biggest problems", "biggest troubles").replace("harming", "hurting")
    assert call("material_from_text", {"text": easier}, tid)[0]["status"] == "ok"


def test_a_short_passage_in_a_sent_material_is_not_padded_either(tk):  # noqa: F811
    tid = article_thread(tk)
    with db.acting_as(TEACHER):      # 선생님이 보낸 사진에서 자료 담당이 옮겨 적은 198자 지문
        db.q("""insert into attachments (user_id, thread_id, kind, name, status, reading) values (:u,:t,'image','지문.jpg','ready',cast(:r as jsonb))""",
             u=TEACHER, t=tid, r=materials._tidy({"kind": "passage", "title": "", "summary": "", "items": [{"number": "", "passage": GIVEN, "question": "", "choices": []}]}))
    refused, _ = call("material_from_text", {"text": PADDED}, tid)
    assert refused["status"] == "error" and "198자" in refused["message"]


def test_a_passage_too_long_for_tukddak_is_not_trimmed_to_fit(tk):  # noqa: F811
    tid = article_thread(tk)
    lines = [f"Fact {i} about the ocean is that plastic stays in the water for many years." for i in range(1, 91)]
    long_given = " ".join(lines)
    with db.acting_as(TEACHER):      # 선생님이 보낸 파일에서 자료 담당이 옮겨 적은 긴 지문
        db.q("""insert into attachments (user_id, thread_id, kind, name, status, reading) values (:u,:t,'pdf','본문.pdf','ready',cast(:r as jsonb))""",
             u=TEACHER, t=tid, r=materials._tidy({"kind": "passage", "title": "", "summary": "", "items": [{"number": "", "passage": long_given, "question": "", "choices": []}]}))
    trimmed = " ".join(x for i, x in enumerate(lines) if i % 6)      # 군데군데 문장을 빼서 길이를 맞춘 글
    assert len(long_given) > materials.REG_MAX >= len(trimmed)
    refused, _ = call("material_from_text", {"text": trimmed}, tid)
    assert refused["status"] == "error" and f"{len(long_given)}자" in refused["message"] and "가장 긴 길이" in refused["message"], refused
    # 앞에서부터 그대로 떼어 낸 부분은 선생님이 준 글의 일부다(나눠 넣는 길)
    part, _ = call("material_from_text", {"text": " ".join(lines[:40])}, tid)
    assert part["status"] == "ok" and part["registerable"] is True


@pytest.mark.parametrize("wrapped", [
    '"{body}"', "“{body}”", '"{body}" Please use this in class.', "\n```text\n{body}\n```\n", "\n> {body}\n",
])
def test_a_labeled_passage_is_measured_without_its_wrapper(wrapped):
    tid = new_thread()
    message(tid, "user", "다음 지문으로 변형문제 만들어 줘. 지문은 Text: " + wrapped.format(body=GIVEN)
            + " 이 부탁은 학생들 수업 시간에 쓸 예정이야.")
    with pytest.raises(materials.GivenTextChanged, match="198자"):
        materials.from_text(tid, PADDED)
    assert drafts(tid) == 0


def test_an_in_range_labeled_passage_can_still_be_edited():
    tid = new_thread()
    source = GIVEN + " Small choices protect the ocean."
    message(tid, "user", f'이 지문을 쉽게 고쳐 줘. Text: "{source}"')
    edited = source.replace("biggest problems", "biggest troubles").replace("harming", "hurting")
    assert materials.from_text(tid, edited)["registerable"]


def test_a_long_passage_cannot_be_shortened_by_keeping_only_every_third_sentence():
    tid = new_thread()
    lines = [f"Fact {i} about the ocean is that plastic stays in the water for many years." for i in range(1, 211)]
    source, trimmed = " ".join(lines), " ".join(lines[::3])
    message(tid, "user", f"이 지문으로 변형문제를 만들어 줘.\n\n{source}")
    assert len(source) > materials.REG_MAX >= len(trimmed) >= materials.REG_MIN
    with pytest.raises(materials.GivenTextChanged, match=f"{len(source)}자"):
        materials.from_text(tid, trimmed)
    assert drafts(tid) == 0
    assert materials.from_text(tid, " ".join(lines[:70]))["registerable"]


@pytest.mark.parametrize(("shown", "submitted"), [
    (GIVEN, GIVEN + ".."),
    (PADDED + "..", PADDED),
    (PADDED, PADDED.replace("Plastic", "plastic", 1)),
    (PADDED, PADDED.replace("Every year,", "Every year")),
])
def test_displayed_passage_retains_case_and_punctuation(shown, submitted):
    tid = new_thread()
    message(tid, "user", ASKED)
    message(tid, "assistant", f"본문이에요.\n\n> {shown}")
    message(tid, "user", "그걸로 해 줘.")
    assert materials.REG_MIN <= len(submitted)
    with pytest.raises(materials.GivenTextChanged, match="198자"):
        materials.from_text(tid, submitted)
    assert drafts(tid) == 0


@pytest.mark.parametrize("wrap", ["opening", "across-lines"])
def test_displayed_revision_can_have_markdown_emphasis_and_linebreaks(wrap):
    tid = new_thread()
    message(tid, "user", ASKED)
    shown = PADDED.replace(". Every year", ".\n> Every year")
    shown = shown.replace("Plastic waste", "**Plastic waste**") if wrap == "opening" else f"**{shown}**"
    message(tid, "assistant", f"이렇게 고쳤어요.\n\n> {shown}\n\n이 글로 할까요?")
    message(tid, "user", "응, 그 글로 해 줘.")
    assert materials.from_text(tid, PADDED)["registerable"]


@pytest.mark.parametrize("closed", [False, True], ids=["private", "closed"])
@pytest.mark.parametrize("attached", [False, True], ids=["message", "material"])
def test_teacher_source_follows_story_visibility(closed, attached):
    source, destination = new_thread(), new_thread()
    if attached:
        reading = materials._tidy({"kind": "passage", "items": [{"passage": GIVEN}]})
        att = db.one("""insert into attachments (user_id, thread_id, kind, name, status, reading)
                        values (:u,:t,'pdf','본문.pdf','ready',cast(:r as jsonb)) returning id""",
                     u=db.uid(), t=source, r=reading)["id"]
    else:
        message(source, "user", ASKED)
    message(destination, "user", "지문으로 해 줘.")
    with pytest.raises(materials.GivenTextChanged, match="198자"):
        materials.from_text(destination, PADDED)  # 다른 일반 이야기의 원문은 읽는다.
    db.q("update threads set private=true, closed=:closed where id=:i", i=source, closed=closed)
    assert materials.from_text(destination, PADDED)["registerable"]
    if closed:
        assert materials.from_text(source, PADDED)["registerable"]
    else:
        with pytest.raises(materials.GivenTextChanged, match="198자"):
            materials.from_text(source, PADDED)
    if attached:
        message(destination, "assistant", "이 자료인가요?", {"attachments": [{"id": att}]})
        assert materials.from_text(destination, PADDED)["registerable"]
        message(destination, "user", "이 자료를 다시 보낼게요.", {"attachments": [{"id": att}]})
        with pytest.raises(materials.GivenTextChanged, match="198자"):
            materials.from_text(destination, PADDED)


@pytest.mark.parametrize("closed", [False, True], ids=["private", "closed"])
def test_shown_revision_follows_story_visibility(closed):
    source, destination = new_thread(), new_thread()
    message(source, "user", ASKED)
    message(source, "assistant", f"고친 글이에요.\n\n> {PADDED}")
    message(source, "user", "이 글로 해 줘.")
    message(destination, "user", ASKED)
    assert materials.from_text(destination, PADDED)["registerable"]
    db.q("update threads set private=true, closed=:closed where id=:i", i=source, closed=closed)
    with pytest.raises(materials.GivenTextChanged, match="198자"):
        materials.from_text(destination, PADDED)
    if not closed:
        assert materials.from_text(source, PADDED)["registerable"]


@pytest.mark.parametrize("attached", [False, True], ids=["message", "material"])
def test_hidden_history_does_not_displace_visible_source_or_shown_revision(attached):
    current, hidden = new_thread(), new_thread()
    if attached:
        reading = materials._tidy({"kind": "passage", "items": [{"passage": GIVEN}]})
        db.q("""insert into attachments (user_id, thread_id, kind, name, status, reading)
                values (:u,:t,'pdf','본문.pdf','ready',cast(:r as jsonb))""", u=db.uid(), t=current, r=reading)
    else:
        message(current, "user", ASKED)
    message(current, "assistant", f"고친 글이에요.\n\n> {PADDED}")
    db.q("update threads set private=true where id=:i", i=hidden)
    db.q("""insert into messages (thread_id, role, content)
            select :t, role, '비공개 이야기' from generate_series(1, :n), (values ('user'), ('assistant')) r(role)""",
         t=hidden, n=materials.GIVEN_LOOK)
    if attached:
        db.q("""insert into attachments (user_id, thread_id, kind, name, status, reading)
                select :u, :t, 'pdf', '비공개.pdf', 'ready', '{}'::jsonb from generate_series(1, :n)""",
             u=db.uid(), t=hidden, n=materials.GIVEN_LOOK)
    message(current, "user", "이 글로 해 줘.")
    unseen = GIVEN + ".."
    with pytest.raises(materials.GivenTextChanged, match="198자"):
        materials.from_text(current, unseen)
    assert drafts(current) == 0
    assert materials.from_text(current, PADDED)["registerable"]
