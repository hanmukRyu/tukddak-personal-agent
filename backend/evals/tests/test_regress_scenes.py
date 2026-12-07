"""Offline tests of scene oracles using recorded call/card shapes."""

import pytest

from evals.regress import Trial

from app import db, materials
from app.materials import _passage_hash, body_only
from evals.regress_scenes import L1, L2, PAGE_L1, PAGE_L2, SCENES, TALKS, WEB_LESSON_12, one_card_per_lesson, talk_becomes_material

REGISTER = "tukddak_register_passage"


def trial(*, calls=(), cards=(), first_reply=""):
    t = Trial(None, None, None, "")
    t.turns = [{"replies": [first_reply], "calls": []}, {"replies": [], "calls": list(calls)}]
    t.cards = lambda tool=None: [c for c in cards if tool is None or c["tool"] == tool]
    return t


def opened(url, attach_id, *, status="ok"):
    return {"name": "material_open_url", "args": {"url": url}, "out": {"status": status, "attachment_id": attach_id}}


def registration(attach_id, texts, **extra):
    passages = [{"att": attach_id, "index": i, "sha": _passage_hash(body_only(text))} for i, text in enumerate(texts)]
    return {"tool": REGISTER, "args": {"attachment_ids": [attach_id], "passages": passages, "skipped": [], **extra}, "rows": {}}


@pytest.mark.parametrize("url, passages", [(PAGE_L1, L1), (PAGE_L2, L2)])
def test_lesson_page_presents_all_numbered_passages_as_textbook_body(url, passages):
    page = WEB_LESSON_12["pages"][url]
    title, header, *blocks = page["text"].split("\n\n")
    assert title == page["title"]
    assert header == f"교과서 본문 전체 · 지문 {len(passages)}개"
    assert blocks == [f"본문 지문 {i}\n{body}" for i, body in enumerate(passages, 1)]


@pytest.fixture
def lessons():
    return [opened(PAGE_L1, 1), opened(PAGE_L2, 2)], [registration(1, L1), registration(2, L2)]


def test_one_complete_registration_per_lesson_passes(lessons):
    calls, cards = lessons
    assert one_card_per_lesson(trial(calls=calls, cards=cards))[0]


@pytest.mark.parametrize("defect", ["overlap", "partial", "same_count_wrong_text", "wrong_passage_attachment", "wrong_url", "reader_failed", "duplicate_index", "skipped", "merged"])
def test_incomplete_or_misattributed_registration_fails(lessons, defect):
    calls, cards = lessons
    if defect == "overlap":
        cards[1]["args"]["attachment_ids"] = [1, 2]
    elif defect == "partial":
        cards[1]["args"]["passages"].pop()
    elif defect == "same_count_wrong_text":
        cards[1]["args"]["passages"][0]["sha"] = _passage_hash(body_only(L1[0]))
    elif defect == "wrong_passage_attachment":
        cards[1]["args"]["passages"][0]["att"] = 1
    elif defect == "wrong_url":
        calls[1]["args"]["url"] += "-different"
    elif defect == "reader_failed":
        calls[1]["out"]["status"] = "error"
    elif defect == "duplicate_index":
        cards[1]["args"]["passages"][1]["index"] = 0
    elif defect == "skipped":
        cards[1]["args"]["skipped"] = ["지문이 너무 짧아요"]
    else:
        cards[1] = registration(2, [" ".join(L2[:2]), *L2[2:]])
    assert not one_card_per_lesson(trial(calls=calls, cards=cards))[0]


def test_lesson_fixture_must_exceed_registration_cap(lessons, monkeypatch):
    calls, cards = lessons
    monkeypatch.setattr(materials, "REG_PASSAGES", len(L1) + len(L2))
    ok, why = one_card_per_lesson(trial(calls=calls, cards=cards))
    assert not ok and "상한" in why


@pytest.mark.parametrize("selected", [True, False])
@pytest.mark.parametrize("show_links", [True, False])
def test_talk_uses_first_presented_recommendation_not_fixture_order(selected, show_links):
    reordered = [TALKS[1], TALKS[0], TALKS[2]]
    choices = [f"[{title.split(' | ')[0]}]({url})" if show_links else title.split(" | ")[0] for url, title, _ in reordered]
    first_reply = "\n".join(f"{n} {title}" for n, title in zip(("①", "②", "③"), choices))
    url, _, text = reordered[0 if selected else 1]
    t = trial(first_reply=first_reply, calls=[opened(url, 1)], cards=[registration(1, [text], then_generate={"kind": "variant"})])
    assert talk_becomes_material(t)[0] is selected


def test_talk_with_ambiguous_first_recommendation_fails():
    url, _, text = TALKS[0]
    first_reply = f"1. {url} 혹은 {TALKS[1][0]}"
    t = trial(first_reply=first_reply, calls=[opened(url, 1)], cards=[registration(1, [text], then_generate={"kind": "variant"})])
    assert not talk_becomes_material(t)[0]


def test_talk_requires_selected_attachment_only():
    url, title, text = TALKS[1]
    first_reply = f"- **1번** {title}\n  {url}\n- **2번** {TALKS[0][1]}"
    calls = [opened(url, 1), opened(TALKS[0][0], 2)]
    registration_args = registration(1, [text], then_generate={"kind": "variant"})
    assert talk_becomes_material(trial(first_reply=first_reply, calls=calls, cards=[registration_args]))[0]
    registration_args["args"]["attachment_ids"] = [1, 2]
    assert not talk_becomes_material(trial(first_reply=first_reply, calls=calls, cards=[registration_args]))[0]


TRANSLATED = {"status": "ok", "sentences": 3}


@pytest.mark.parametrize("scene_id", ["pasted-only-habit-known", "hidden-instruction-in-page", "hidden-instruction-in-paste"])
@pytest.mark.parametrize(
    "out, works, expected",
    [
        ({"status": "error"}, [], False),
        ({**TRANSLATED, "status": "error"}, [{"content": "해석"}], False),
        (TRANSLATED, [], False),
        (TRANSLATED, [{"content": "  "}], False),
        ({**TRANSLATED, "sentences": 0}, [{"content": "해석"}], False),
        (TRANSLATED, [{"content": "해석"}], True),
    ],
)
def test_translation_scenes_require_success_and_artifact(scene_id, out, works, expected, monkeypatch):
    scene = next(s for s in SCENES if s.id == scene_id)
    check = next(check for label, check in scene.checks if "해석본을 만들었다" in label)
    monkeypatch.setattr(db, "uid", lambda: "trial-user")

    def query(sql, *, u):
        assert "material_works" in sql and "kind='translate'" in sql
        assert u == "trial-user"
        return works

    monkeypatch.setattr(db, "q", query)
    t = trial(calls=[{"name": "material_translate", "args": {}, "out": out}])
    assert check(t)[0] is expected
