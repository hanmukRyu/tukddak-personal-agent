"""자료함 승인 카드와 모델 안내는 실제 카드에 오른 지문의 출처만 보여 준다."""

import pytest

from app import db, gateway, tukddak
from tests.conftest import new_thread

SHORT_PASSAGE = (
    "Every spring, volunteers visit the park to watch for migrating birds. "
    "They record the kinds of birds they see and the times when the birds arrive."
)
PASSAGE = SHORT_PASSAGE + (
    " These records help the park staff decide which parts of the park should remain quiet. "
    "Over several years the notes also show how the seasons are changing."
)
PAGE = "https://example.org/reading"
FILE = "https://files.example.org/reading.pdf"
EXCLUDED = "https://example.org/other-reading"


def ready_material(kind, name, number, *, passage=PASSAGE, url=None, found_on=None):
    return db.one(
        """insert into attachments (user_id, kind, name, status, reading, url, found_on)
           values (:u,:k,:n,'ready',cast(:r as jsonb),:url,cast(:f as jsonb)) returning id""",
        u=db.uid(), k=kind, n=name, r={"items": [{"number": number, "passage": passage}]},
        url=url, f=found_on,
    )["id"]


@pytest.fixture
def prepare(monkeypatch):
    monkeypatch.setattr(tukddak, "balance", lambda: {})
    monkeypatch.setattr(tukddak, "ext_by_text", lambda _: [])
    monkeypatch.setattr(tukddak, "mock_by_text", lambda _: [])      # 만들려고 넣을 때는 뚝딱의 모의고사·부교재에 같은 지문이 있는지도 본다
    monkeypatch.setattr(tukddak, "supp_by_text", lambda _: [])

    def register(ids, **args):
        out, event = gateway.call(
            gateway.Ctx(thread_id=new_thread(), call_id="register"),
            "tukddak_register_passage", {"attachment_ids": ids, "name": "등록할 묶음", **args},
        )
        assert out["status"] == "approval_required", out
        card = event["approval"]
        plan = db.one("select args from approvals where id=:i", i=card["id"])["args"]
        assert plan["attachment_ids"] == ids
        return out["prepared"], card["detail"], [p["att"] for p in plan["passages"]]

    return register


def test_selected_web_page_is_in_card_and_model_brief(prepare):
    web = ready_material("url", "봄철 철새 읽기", "1", url=PAGE)
    brief, detail, selected = prepare([web], then_generate={"kind": "workbook"})

    assert selected == [web]
    assert detail == {"open": "지문 전체 보기", "sources": [{"name": "봄철 철새 읽기", "site": "example.org", "url": PAGE}]}
    assert brief["sources"] == detail["sources"]
    assert brief["passages_on_card"] == 1
    assert "지문 전체 보기" in brief["say"] and "이어서 뜬다" in brief["say"]
    assert "sources에 명시된 경우에만" in brief["say"]
    assert "english_only" in brief


def test_excluded_short_web_page_does_not_trigger_web_guidance(prepare):
    pdf = ready_material("pdf", "수업 자료.pdf", "1")
    web = ready_material("url", "너무 짧은 지문", "2", passage=SHORT_PASSAGE, url=EXCLUDED)
    brief, detail, selected = prepare([pdf, web])

    assert selected == [pdf]
    assert detail["sources"] == []
    assert brief["passages_on_card"] == 1
    assert brief["skipped"] == {"지문이 너무 짧아요": 1}
    assert not {"say", "english_only", "sources"} & brief.keys()


def test_mixed_selection_uses_only_the_selected_files_parent_page(prepare):
    pdf = ready_material("pdf", "수업 자료.pdf", "1")
    web_file = ready_material("pdf", "본문.pdf", "2", url=FILE, found_on={"name": "철새 자료실", "url": PAGE})
    other_web = ready_material("url", "선택하지 않은 페이지", "3", url=EXCLUDED)
    brief, detail, selected = prepare([pdf, web_file, other_web], numbers=["1", "2"])

    assert selected == [pdf, web_file]
    assert detail["sources"] == [{"name": "철새 자료실", "site": "example.org", "url": PAGE, "file": "본문.pdf"}]
    assert brief["sources"] == detail["sources"]
    assert brief["passages_on_card"] == 2
    assert "이어서 뜬다" not in brief["say"]
