"""자료 검토에서 확인한 회귀: 실제 DB, 모델 및 뚝딱은 로컬 스텁."""
import io
import json
import zipfile

import pytest

from app import auth, db, gateway, materials, tukddak
from app.materials_fake import OWN_PASSAGE, SAMPLE_CHOICES, SAMPLE_INSTRUCTION, SAMPLE_PASSAGE

MARKED = SAMPLE_PASSAGE.replace("an evergreen tree", "<u>an evergreen tree</u>", 1)


def ready(name, *items):
    return db.one(
        """insert into attachments (user_id, kind, name, status, reading)
           values (:u,'text',:n,'ready',cast(:r as jsonb)) returning id""",
        u=db.uid(), n=name, r=materials._tidy({"kind": "exam", "items": items}),
    )["id"]


def question(**changes):
    return {"number": "30", "instruction": SAMPLE_INSTRUCTION, "passage": MARKED,
            "choices": SAMPLE_CHOICES, **changes}


@pytest.mark.parametrize("changes", [
    {"instruction": "밑줄 친 부분이 글에서 의미하지 않는 것은?"},
    {"choices": [SAMPLE_CHOICES[0], "② another answer", *SAMPLE_CHOICES[2:]]},
    {"choices": ["①" + SAMPLE_CHOICES[1][1:], "②" + SAMPLE_CHOICES[0][1:], *SAMPLE_CHOICES[2:]]},
    {"passage": SAMPLE_PASSAGE.replace("small failures", "<u>small failures</u>")},
    {"passage": SAMPLE_PASSAGE.replace("branches keep growing", "branches stop growing")},
    {"passage": SAMPLE_PASSAGE},
    {"cut": "end"},
])
def test_official_answer_requires_same_complete_question(changes):
    found = {"where": "mock", "same": True, "question": {
        "instruction": SAMPLE_INSTRUCTION, "passage_raw": MARKED, "passage_refined": SAMPLE_PASSAGE,
        "choices": [{"label": c[0], "text": c[2:]} for c in SAMPLE_CHOICES], "correct_answer": "2",
    }}
    assert materials.official_answer(question(), found) == "②"
    assert materials.official_answer(question(**changes), found) is None


@pytest.mark.parametrize("answer", ["0", "-1", "6", None])
def test_official_answer_refuses_out_of_range_choice(answer):
    q = question(correct_answer=answer, passage_raw=MARKED)
    assert materials.official_answer(question(), {"where": "mock", "same": True, "question": q}) is None


def test_official_answer_does_not_assume_unmarked_underlines_are_identical():
    q = question(instruction="밑줄 친 부분의 의미는?", passage=SAMPLE_PASSAGE)
    found = {"where": "mock", "same": True, "question": {**q, "passage_raw": SAMPLE_PASSAGE, "correct_answer": "2"}}
    assert materials.official_answer(q, found) is None


def test_official_answer_requires_missing_insertion_markers_to_be_present():
    q = question(instruction="주어진 문장이 들어가기에 가장 적절한 곳은?", passage=SAMPLE_PASSAGE)
    found = {"where": "mock", "same": True, "question": {**q, "passage_raw": SAMPLE_PASSAGE, "correct_answer": "2"}}
    assert materials.official_answer(q, found) is None


@pytest.mark.parametrize("structure", [
    {"passage_raw_1": MARKED, "passage_raw_2": "A separate sentence that changes the answer."},
    {"underlines": [{"text": "small failures", "label": "a"}]},
])
def test_official_answer_refuses_unverified_canonical_structure(structure):
    q = question(passage_raw=MARKED, correct_answer="2", **structure)
    assert materials.official_answer(question(), {"where": "mock", "same": True, "question": q}) is None


@pytest.mark.parametrize("instruction", [
    "글의 흐름으로 보아, 주어진 문장이 들어가기에 가장 적절한 곳을 고르시오.",
    "주어진 글 다음에 이어질 글의 순서로 가장 적절한 것은?",
])
def test_official_answer_refuses_composite_questions_without_complete_structure(instruction):
    passage = MARKED + " (A) first (B) second (C) third ① ② ③ ④ ⑤"
    item = question(instruction=instruction, passage=passage)
    q = {**item, "passage_raw": passage, "correct_answer": "3"}
    assert materials.official_answer(item, {"where": "mock", "same": True, "question": q}) is None


def test_mock_candidate_query_requests_canonical_structure(monkeypatch):
    calls = []
    monkeypatch.setattr(tukddak, "data_query", lambda table, cols, *_a, **_kw: calls.append(cols) or [])
    tukddak.mock_by_text("%text%")
    assert {"passage_raw_1", "passage_raw_2", "underlines"} <= set(calls[0].split(","))


def test_solve_associates_duplicate_printed_numbers_to_their_own_attachments(monkeypatch):
    first = ready("첫 시험지", question())
    second = ready("두 번째 시험지", question(passage=OWN_PASSAGE))

    class Solver:
        def complete_json(self, *, input, **_):
            questions = json.loads(input)["questions"]
            return {"answers": [{("id" if "id" in q else "number"): q.get("id", q["number"]),
                                 "answer": "⑤" if q["passage"] == OWN_PASSAGE else "②",
                                 "reason": q["passage"].split()[0], "confidence": "high"} for q in reversed(questions)]}

    monkeypatch.setattr(materials, "get_llm", Solver)
    monkeypatch.setattr(materials, "match_tukddak", lambda _: None)
    result = materials.solve(None, [first, second])
    assert [(a["number"], a["answer"]) for a in result["answers"]] == [("30", "②"), ("30", "⑤")]
    assert [a["attachment_name"] for a in result["answers"]] == ["첫 시험지", "두 번째 시험지"]
    assert "첫 시험지" in result["ui_card"]["sub"] and "두 번째 시험지" in result["ui_card"]["sub"]


@pytest.mark.parametrize("numbers", [["23"], ["21", "23"]])
def test_pick_does_not_silently_ignore_explicit_missing_numbers(numbers):
    aid = ready("시험지", question(number="21"), question(number="22"))
    with pytest.raises(materials.NothingToDo, match="23"):
        materials.pick(None, [aid], numbers)


def zipped(members, compression=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as z:
        for name, data in members:
            z.writestr(name, data)
    return buf.getvalue()


def section(body=""):
    return f'<hp:sec xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">{body}</hp:sec>'


@pytest.mark.parametrize("limit,value,members", [
    ("MAX_BYTES", 75, [("Contents/section0.xml", section())]),
    ("MAX_HWPX_MEMBER_BYTES", 128, [("Contents/section0.xml", section("x" * 256))]),
    ("MAX_HWPX_EXPANDED_BYTES", 150, [(f"Contents/section{i}.xml", section()) for i in range(3)]),
    ("MAX_HWPX_MEMBERS", 2, [("Contents/section0.xml", section()), ("one", ""), ("two", "")]),
])
def test_hwpx_checks_limits_before_opening_any_members(monkeypatch, limit, value, members):
    data = zipped(members)
    monkeypatch.setattr(materials, limit, value, raising=False)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *_a, **_kw: pytest.fail("제한에 걸린 문서의 항목을 읽음"))
    with pytest.raises(materials.Rejected):
        materials._hwpx(data)


def test_hwpx_rejects_unsupported_compression_before_open(monkeypatch):
    data = zipped([("Contents/section0.xml", section())], compression=zipfile.ZIP_BZIP2)
    monkeypatch.setattr(zipfile.ZipFile, "open", lambda *_a, **_kw: pytest.fail("지원하지 않는 압축 방식으로 읽음"))
    with pytest.raises(materials.Rejected):
        materials._hwpx(data)


def test_hwpx_rejects_entity_expansion():
    data = zipped([("Contents/section0.xml", '<!DOCTYPE x [<!ENTITY a "expanded">]>' + section("&a;"))])
    with pytest.raises(materials.Rejected):
        materials._hwpx(data)


def test_hwpx_stops_collecting_text_at_reader_limit():
    paragraph = "<hp:p><hp:run><hp:t>" + ("a" * (materials.MAX_TEXT + 50)) + "</hp:t></hp:run></hp:p>"
    data = zipped([("Contents/section0.xml", section(paragraph)),
                   ("Contents/section1.xml", section(paragraph))])
    text, images = materials._hwpx(data)
    assert len(text) == materials.MAX_TEXT + 1 and not images


def test_hwpx_caps_image_conversion_work(monkeypatch):
    data = zipped([("Contents/section0.xml", section())] +
                  [(f"BinData/{i:02}.png", b"image") for i in range(materials.MAX_FILES + 2)])
    converted = []
    monkeypatch.setattr(materials, "_jpeg", lambda b, **_: converted.append(b) or b)
    assert len(materials._hwpx(data)[1]) == materials.MAX_FILES
    assert len(converted) == materials.MAX_FILES


def plan_for(*attachments):
    return materials.register_plan(None, {"attachment_ids": list(attachments), "name": "확인 시험"})


@pytest.fixture
def register_stub(monkeypatch):
    class Stub:
        analysis = []
        writes = []

        def analyze(self, text):
            self.analysis.append((db.uid(), text))
            return {"passage_text": text}

        def write(self, source_id, name, raw, detection, rows):
            self.writes.append((source_id, rows))
            return {"created": True, "source_name": name}

    stub = Stub()
    monkeypatch.setattr(tukddak, "balance", lambda: 1)
    monkeypatch.setattr(tukddak, "ext_by_text", lambda _: [])
    monkeypatch.setattr(tukddak, "ext_sources", lambda **_: [])
    monkeypatch.setattr(tukddak, "analyze_passage", stub.analyze)
    monkeypatch.setattr(tukddak, "create_passage_extraction", stub.write)
    monkeypatch.setattr(tukddak, "select_types", lambda *_: [])
    return stub


def test_parallel_approved_registration_keeps_the_logged_in_user(monkeypatch, register_stub):
    monkeypatch.setattr(auth.cfg, "required", True)
    with db.acting_as("review-teacher"):
        aid = ready("두 지문", question(), question(number="31", passage=OWN_PASSAGE))
        plan = plan_for(aid)
        approved = gateway.create_approval(gateway.Ctx(thread_id=None), gateway.REGISTRY["tukddak_register_passage"], plan, "T2")
        result = gateway.execute_approved(gateway.claim_approval(approved["id"]))
    assert result["status"] == "ok"
    assert sorted(user for user, _ in register_stub.analysis) == ["review-teacher"] * 2


def test_register_plan_keeps_stable_approved_ids_without_copying_full_text(register_stub):
    aid = ready("두 지문", question(), question(number="31", passage=OWN_PASSAGE))
    plan = plan_for(aid)
    assert OWN_PASSAGE[:40] not in json.dumps(plan)
    assert OWN_PASSAGE[:40] in dict(materials.register_rows(plan))["지문"]
    assert materials.register(plan)["status"] == "ok"
    assert materials.register(plan)["status"] == "ok"
    first, second = register_stub.writes
    assert first[0] == second[0] == plan["source_id"]
    assert [r["id"] for r in first[1]] == [r["id"] for r in second[1]]


@pytest.mark.parametrize("code", ["NO_REPLY", "NO_RESULT"])
def test_unknown_registration_outcome_is_not_retried_or_called_unsaved(monkeypatch, register_stub, code):
    aid = ready("지문", question())
    plan = plan_for(aid)
    writes, reads = [], []

    def ambiguous(source_id, *_):
        writes.append(source_id)
        raise tukddak.TukddakError(code, "응답 없음")

    monkeypatch.setattr(tukddak, "create_passage_extraction", ambiguous)
    monkeypatch.setattr(tukddak, "ext_sources", lambda *, ids: reads.extend(ids) or [])
    approved = gateway.create_approval(gateway.Ctx(thread_id=None), gateway.REGISTRY["tukddak_register_passage"], plan, "T2")
    row = gateway.claim_approval(approved["id"])
    result = gateway.execute_approved(row)
    again = gateway.execute_approved(row)
    assert result["status"] == again["status"] == "uncertain"
    assert "확인하지 못" in result["user_message"] and "저장된 것은 없" not in result["user_message"]
    assert writes == reads == [plan["source_id"]]


def test_lost_reply_can_be_confirmed_by_exact_source_and_passage_ids(monkeypatch, register_stub):
    aid = ready("지문", question())
    plan = plan_for(aid)

    def committed_before_reply(source_id, name, raw, detection, rows):
        register_stub.write(source_id, name, raw, detection, rows)
        raise tukddak.TukddakError("NO_REPLY", "응답 없음")

    monkeypatch.setattr(tukddak, "create_passage_extraction", committed_before_reply)
    monkeypatch.setattr(tukddak, "ext_sources", lambda *, ids: [{"id": ids[0], "source_name": "확인 시험"}])
    monkeypatch.setattr(tukddak, "ext_passages", lambda _: [
        {"id": row["id"], "passage_index": i} for i, row in enumerate(register_stub.writes[0][1])
    ])
    result = materials.register(plan)
    assert result["status"] == "ok"
    assert result["refs"] == [f"ext:{plan['source_id']}:0"]
    assert len(register_stub.writes) == 1


@pytest.mark.parametrize("claimed", [False, True])
def test_delete_clears_pending_registration_even_if_already_claimed(register_stub, claimed):
    aid = ready("지문", question(passage=OWN_PASSAGE))
    plan = plan_for(aid)
    approved = gateway.create_approval(gateway.Ctx(thread_id=None), gateway.REGISTRY["tukddak_register_passage"],
                                       {**plan, "passages": [{"text": OWN_PASSAGE, "first": OWN_PASSAGE[:44]}]}, "T2")
    stale = gateway.claim_approval(approved["id"]) if claimed else None
    assert materials.delete(aid)
    row = db.one("select status, args from approvals where id=:i", i=approved["id"])
    assert row["status"] == "rejected" and row["args"] == {}
    assert gateway.claim_approval(approved["id"]) is None
    if stale:
        result = gateway.execute_approved(stale)
        assert result["status"] == "error"
    assert not register_stub.analysis and not register_stub.writes


def test_registration_rechecks_deleted_attachment_after_analysis(monkeypatch, register_stub):
    aid = ready("지문", question())
    plan = plan_for(aid)

    def delete_during_analysis(text):
        assert materials.delete(aid)
        return register_stub.analyze(text)

    monkeypatch.setattr(tukddak, "analyze_passage", delete_during_analysis)
    result = materials.register(plan)
    assert result["status"] == "error" and "지워" in result["user_message"]
    assert not register_stub.writes


def test_registration_refuses_an_edited_passage_without_reapproval(register_stub):
    aid = ready("지문", question())
    plan = plan_for(aid)
    db.q("update attachments set reading=cast(:r as jsonb) where id=:i", i=aid,
         r=materials._tidy({"kind": "exam", "items": [question(passage=OWN_PASSAGE)]}))
    assert materials.register(plan)["status"] == "error"
    assert not register_stub.analysis and not register_stub.writes


def test_registration_does_not_use_another_users_approval_args(register_stub):
    aid = ready("지문", question())
    plan = plan_for(aid)
    with db.acting_as("other-teacher"):
        assert materials.register(plan)["status"] == "error"
    assert not register_stub.analysis and not register_stub.writes
