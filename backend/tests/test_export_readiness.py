"""The browser must export the resolved design, not the earlier item-ready render."""

import pytest

from app import auth, db, export
from evals.tukddak_stub import TEACHER
from tests.test_export import needs_chromium, real, tk  # noqa: F401


def _render(world, fmt="pdf", options=None):
    task = world.task
    sheet = task["outcome"]["sheet_id"]
    project = task["input"]["project_id"]
    with db.acting_as(TEACHER):
        token = export._token()
    return export._run_browser(f"{auth.cfg.supabase_url}/worksheet?project={project}&sheet={sheet}", sheet, token, fmt, lambda _: None, options)


def _sheet(real):
    return next(row for row in real.world.worksheet_sheets if row["id"] == real.task["outcome"]["sheet_id"])


@needs_chromium
@pytest.mark.parametrize("fmt", ["pdf", "hwpx"])
def test_waits_for_saved_settings_after_items_are_ready(real, fmt):
    real.world.web_ready_ms = 0
    real.world.web_settings_ms = 1300
    _sheet(real)["material_settings"] = {"view": {"showAnswerSheet": False, "showExplanationSheet": False}}
    got = _render(real, fmt)
    if fmt == "pdf":
        assert got["pages"] == 6  # 1 cover, 5 content, no default answer sheet
    else:
        assert export.check_hwpx(got["data"])["paragraphs"] == 31


@needs_chromium
def test_waits_for_saved_typography_even_when_critical_controls_already_match(real):
    real.world.web_ready_ms = 0
    real.world.web_commit_ms = 2500  # successful read, then delayed design commit
    saved = {"view": {"fontSize": 14}}  # cover and answer toggles already match in both renders
    _sheet(real)["material_settings"] = saved
    assert _render(real)["pages"] == 11  # 1 cover, 8 larger-font content, answer + explanations
    assert _sheet(real)["material_settings"] == saved
    assert ("PATCH", "/rest/v1/worksheet_sheets") not in real.world.web_requests


@needs_chromium
@pytest.mark.parametrize("source", ["project", "account"])
def test_waits_until_inherited_design_is_applied(real, source):
    real.world.web_ready_ms = 0
    real.world.web_settings_ms = 700
    current = _sheet(real)
    current["material_settings"] = None
    inherited = {"view": {"coverEnabled": False, "showAnswerSheet": False, "showExplanationSheet": False}}
    if source == "project":
        real.world.worksheet_sheets.append({**current, "id": "older-sheet", "material_settings": inherited})
    else:
        real.world.user_preferences.append({"user_id": TEACHER, "key": "material_memory:recent", "value": inherited})
    assert _render(real)["pages"] == 5
    assert current["material_settings"] is None  # the editor tried its first save; no write reached the upstream
    assert ("PATCH", "/rest/v1/worksheet_sheets") not in real.world.web_requests


@needs_chromium
@pytest.mark.parametrize("inherited", [False, True])
def test_no_file_if_design_reads_fail(real, inherited):
    if inherited:
        _sheet(real)["material_settings"] = None
        real.world.web_inheritance_error = True
    else:
        real.world.web_settings_error = True
    with pytest.raises(export.ExportError, match="설정을 확인하지 못해"):
        _render(real)


@needs_chromium
def test_requires_decoded_portrait_when_cover_uses_uploaded_photo(real, monkeypatch):
    photo = "covers/12345678-1234-1234-abcd-000000000001.png"
    _sheet(real)["material_settings"] = {"view": {"coverEnabled": True, "coverTemplate": "photo", "coverPhotoPath": photo}}
    assert _render(real)["pages"] == 8
    assert ("POST", export.COVER_SIGN_ROOT + photo) in real.world.web_requests
    assert ("GET", export.COVER_SIGN_ROOT + photo) in real.world.web_requests
    assert ("PATCH", "/rest/v1/worksheet_sheets") not in real.world.web_requests
    real.world.web_cover_error = True
    monkeypatch.setattr(export, "TOTAL_SEC", 5)
    with pytest.raises(export.ExportError, match="표지 사진을 불러오지 못해"):
        _render(real)
    assert _render(real, options={"cover": False})["pages"] == 7


def test_only_the_single_read_signing_path_is_allowed_for_post():
    api = "https://abc.supabase.co"
    guard = export._Guard("https://web.tukddak.example", api)
    photo = "covers/12345678-1234-1234-abcd-000000000001.png"
    assert guard.allows("POST", api + export.COVER_SIGN_ROOT + photo)
    assert not guard.allows("POST", api + export.COVER_SIGN_ROOT.rstrip("/"))
    assert not guard.allows("POST", api + "/storage/v1/object/uploads/" + photo)
    assert not guard.allows("POST", api + export.COVER_SIGN_ROOT + "passages/private.png")
    assert not guard.allows("DELETE", api + export.COVER_SIGN_ROOT + photo)
