"""Honor the file format's actual capabilities before an export is queued."""

import pytest

from app import db, export


@pytest.mark.parametrize("options", [
    {"cover": True}, {"cover_title": "제목"}, {"toc": False}, {"dividers": True},
    {"header": True}, {"footer": False}, {"header_right": "시험명"}, {"footer_text": "학원 이름"},
    {"paper": "B4"}, {"page_numbers": True}, {"theme": "그린"}, {"binding_margin": True},
    {"binding": "양면"}, {"font_size": 18}, {"font_size": "14.01"}, {"layout": "모의고사형"},
])
def test_pdf_settings_cannot_make_unsupported_hwpx_promises(options):
    assert export.validate_options("pdf", options)
    with pytest.raises(export.ExportError) as error:
        export.validate_options("hwpx", options)
    assert error.value.code == "UNSUPPORTED"


def test_hwpx_supports_columns_answer_endnotes_and_its_actual_type_sizes():
    options = {"layout": "1단", "hwpx_endnotes": True, "answer_sheet": True,
               "explanation_sheet": False, "font_size": 14, "line_height": 1.4}
    assert export.validate_options("hwpx", options) == options
    with pytest.raises(export.ExportError, match="미주"):
        export.validate_options("pdf", {"hwpx_endnotes": False})
    with pytest.raises(export.ExportError, match="해설"):
        export.validate_options("hwpx", {"answer_sheet": False, "explanation_sheet": True, "hwpx_endnotes": False})


def test_hwpx_wont_guess_unobservable_switches_for_an_override(monkeypatch):
    page = object()
    monkeypatch.setattr(export, "_open_design", lambda _: None)
    monkeypatch.setattr(export, "_states", lambda *_: {
        "answer_sheet": True, "explanation_sheet": None, "hwpx_endnotes": False,
    })
    with pytest.raises(export.ExportError, match="설정을 확인하지 못해") as error:
        export._expected_hwpx_content(page, {"answer_sheet": False})
    assert error.value.code == "WEB"


def test_latest_task_prefers_current_thread_even_with_many_newer_materials():
    here = db.one("insert into threads (user_id,title) values ('demo','old thread') returning id")["id"]
    elsewhere = db.one("insert into threads (user_id,title) values ('demo','new threads') returning id")["id"]
    current = db.one("""
        insert into tasks (user_id, thread_id, kind, title, input, status, outcome)
        values ('demo', :thread, 'generation', 'old material', '{}', 'done', '{"sheet_id":"old"}')
        returning id
    """, thread=here)["id"]
    newest = db.q("""
        insert into tasks (user_id, thread_id, kind, title, input, status, outcome)
        select 'demo', :thread, 'generation', 'new material', '{}', 'done', '{"sheet_id":"new"}'
        from generate_series(1, 25) returning id
    """, thread=elsewhere)[-1]["id"]
    assert export.latest_task(here) == current
    assert export.latest_task(elsewhere) == newest
    assert export.latest_task(999_999) == newest
    assert export.latest_task() == newest
