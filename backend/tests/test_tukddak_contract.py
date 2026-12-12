"""뚝딱에 보내는 요청 모양이 뚝딱 저장소(whip-up)의 지금 코드와 맞는지 확인한다.

뚝딱의 접수 기능은 공개된 약속이 아니라 뚝딱 웹 내부의 요청 모양이다. 뚝딱이 바꾸면 여기가 조용히 깨지므로,
우리가 보내는 필드 이름·허용값·단가·유형 목록을 뚝딱의 코드(Edge Function, 마이그레이션, 유형 카탈로그)와 글자 단위로 견준다.
뚝딱 저장소는 이 컴퓨터에서만 볼 수 있다. WHIPUP_REPO 로 위치를 주거나, 옆 폴더(tukttak_figma, whip-up-main)에 있으면 그것을 쓴다.
없으면 건너뛴다(그때는 가짜 서버 검사까지만 믿을 수 있다).

    WHIPUP_REPO=/path/to/whip-up .venv/bin/python -m pytest tests/test_tukddak_contract.py -q
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import generation, tukddak
from evals import tukddak_stub

HERE = Path(__file__).resolve()
CANDIDATES = [os.getenv("WHIPUP_REPO"), *(str(p / name) for p in HERE.parents[2:5] for name in ("tukttak_figma", "whip-up-main", "whip-up"))]
REPO = next((Path(c) for c in CANDIDATES if c and (Path(c) / "supabase/functions/variant-generate-starter/index.ts").exists()), None)
pytestmark = pytest.mark.skipif(REPO is None, reason="뚝딱 저장소(whip-up)가 이 컴퓨터에 없어요. WHIPUP_REPO 로 위치를 알려 주세요.")


def src(path: str) -> str:
    return (REPO / path).read_text()


def tree(path: str, folder: str) -> str:
    """파일 하나와, 그 파일에서 떼어 낸 조각들이 든 폴더를 이어 붙인 글. 뚝딱 웹이 큰 파일을 여러 개로 나눠도(2026-12-06) 같은 코드를 찾을 수 있다.
    테스트 파일은 뺀다(가짜 함수 이름이 걸린다)."""
    parts = [(REPO / path).read_text()] if (REPO / path).is_file() else []
    parts += [f.read_text() for f in sorted((REPO / folder).rglob("*.ts*")) if ".test." not in f.name]
    assert parts, f"{path} 도 {folder} 도 없다"
    return "\n".join(parts)


def fields(source: str, interface: str) -> set[str]:
    """TypeScript interface 의 필드 이름들."""
    body = re.search(rf"interface {interface}\s*\{{(.*?)\n\}}", source, re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return set(re.findall(r"^\s{2}([A-Za-z_0-9]+)\??:", body, re.M))


def str_set(source: str, name: str) -> set[str]:
    return set(re.findall(r'"([^"]+)"', re.search(rf"{name} = new Set\(\[(.*?)\]\)", source, re.S).group(1)))


def test_variant_request_matches_the_starter():
    index, build = src("supabase/functions/variant-generate-starter/index.ts"), src("supabase/functions/variant-generate-starter/build.ts")
    assert {"projectId", "taskName", "items"} <= fields(index, "StarterPayload")
    assert set(tukddak.VARIANT_ITEM_KEYS) <= fields(build, "VariantItem"), set(tukddak.VARIANT_ITEM_KEYS) - fields(build, "VariantItem")
    assert set(tukddak.VARIANT_SOURCE_KEYS) == fields(build, "VariantSourceSnapshot")
    assert int(re.search(r"MAX_GENERATION_ITEMS = (\d+)", index).group(1)) == generation.MAX_ITEMS
    assert (int(re.search(r"MIN_PASSAGE_LENGTH = (\d+)", build).group(1)), int(re.search(r"MAX_PASSAGE_LENGTH = (\d+)", build).group(1))) == (
        generation.MIN_PASSAGE, generation.MAX_PASSAGE)
    assert str_set(build, "VALID_GRADES") == tukddak_stub.GRADES and str_set(build, "VALID_DIFFICULTIES") == tukddak_stub.DIFFS
    assert str_set(build, "VALID_STEPS") == tukddak_stub.STEPS and {"V1", "V2", "V3", "V4", "V5", "V6"} <= tukddak_stub.STEPS
    # 단가를 가르는 규칙: passage_id 가 있으면 external, original_question_id 가 있으면 mock, 둘 다 없으면 supplementary
    rule = re.search(r"function resolveVariantBillingKind.*?\n\}", build, re.S).group(0)
    assert re.findall(r'return "(\w+)"', rule) == ["external", "mock", "supplementary"] and "item.passage_id" in rule and "item.original_question_id" in rule
    # 응답과 오류 코드
    assert "job_id: jobId" in index and "total_count: items.length" in index and '"INSUFFICIENT_CREDITS"' in index
    assert f'"{tukddak.VARIANT_STARTER}"' in src("src/utils/backgroundGeneration.ts").replace("'", '"')


def test_our_variant_items_pass_the_starters_own_checks():
    """우리가 만드는 문항이 뚝딱 접수 기능의 사전 검사(validateVariantItem 과 같은 규칙)를 통과하고, 뚝딱 웹이 보내는 것과 같은 열쇠만 쓴다."""
    passages = [{"ref": f"x{i}", "kind": k, "label": "t", "text": tukddak_stub.passage(f"p{i}"), "original_question_id": "q", "supplementary_passage_id": "s",
                 "source": dict.fromkeys(tukddak.VARIANT_SOURCE_KEYS)} for i, k in enumerate(("mock", "supplementary", "external"))]
    plan = {"_seed": 7, "level": "V1", "difficulty": "상", "grade": "고2", "slots": [[i % 3, t["type_id"]] for i, t in enumerate(generation.CATALOG["types"])]}
    items = generation._variant_items(plan, passages)
    web = re.search(r"items\.push\(\{(.*?)\n      \}\);", tree("src/utils/backgroundGeneration.ts", "src/utils/backgroundGeneration").split("export function buildVariantItems")[1], re.S).group(1)
    web_keys = (set(re.findall(r"(?:^|[\s{(])([a-z_0-9]+):", web)) | set(re.findall(r"^\s+([a-z_]+),$", web, re.M))      # 'l1: …' 와 'grade,' 꼴
                | {"variation_step"})                                                                                           # paraphraseRequestFields(level) 이 싣는다
    for it in items:
        assert tukddak_stub.invalid_variant_item(it) is None, it
        assert set(it) <= set(tukddak.VARIANT_ITEM_KEYS) and set(it) - {"passage_index"} <= web_keys, set(it) - web_keys
    by_id = {it["question_type_id"]: it for it in items}
    assert by_id[9]["axes"] == {"polarity": "mismatch"} and "axes" not in by_id[8]             # 내용 일치(불일치형)만 축을 싣는다
    assert by_id[10]["difficulty"] == "중" and by_id[12]["difficulty"] == "상"                    # 선지를 새로 쓰지 않는 유형 × 원지문 유지는 '중'으로 고정
    assert all(it["transform_type"] == "original" for it in items)


def test_workbook_request_matches_the_starter():
    index, build = src("supabase/functions/generate-starter/index.ts"), src("supabase/functions/generate-starter/build.ts")
    assert {"projectId", "taskType", "taskName", "workbookSource", "sectionTypes", "items"} <= fields(index, "StarterPayload")
    assert set(tukddak.WORKBOOK_ITEM_KEYS) <= fields(build, "WorkbookItem")
    assert 'TASK_TYPE = "WORKBOOK"' in index and '"INSUFFICIENT_CREDITS"' in index and "job_id: jobId" in index
    source = re.search(r"export interface WorkbookSource \{(.*?)\n\}", src("src/utils/workbookSource.ts"), re.S).group(1)
    for key in ("exam_scopes", "grade", "year", "month", "organization", "question_numbers", "supplementary", "material_id", "lesson_ids", "passage_ids",
                "external_sources", "source_id", "source_name", "passage_indices"):
        assert re.search(rf"\b{key}\??:", source), key
    mapping = dict(re.findall(r"^\s{2}(\w+): '(\w+)',", re.search(r"WORKBOOK_SECTION_TO_AGENT_VARIANT.*?= \{(.*?)\n\};", src("src/types/workbook.ts"), re.S).group(1), re.M))
    labels = dict(re.findall(r"^\s{2}(\w+): '([^']+)',", re.search(r"WORKBOOK_SECTION_LABELS.*?= \{(.*?)\n\};", src("src/types/workbook.ts"), re.S).group(1), re.M))
    ours = {s: v for s, (v, _) in generation.WORKBOOK.items()}
    assert ours == {s: v for s, v in mapping.items() if not s.startswith("webtoon")}            # 웹툰만 빼고 같은 목록
    assert {s: label for s, (_, label) in generation.WORKBOOK.items()} == {s: labels[s] for s in ours}
    assert "`${examGroup.year}년 ${examGroup.month}월 고${examGroup.grade} 모의고사 ${formatQuestionNumbers(numbers)} 문제`" in src("src/utils/workbookSource.ts")
    assert generation._fmt_numbers([18, 19, 20, 31]) == "18-20번, 31번"


def test_prices_match_tukddaks_rate_function():
    newest = sorted(p for p in (REPO / "supabase/migrations").glob("*.sql") if "FUNCTION public.generation_credit_rate" in p.read_text()
                    or "function public.generation_credit_rate" in p.read_text())[-1]
    rates = {k: int(v) for k, v in re.findall(r"WHEN '(\w+)' THEN (\d+)", newest.read_text())}
    assert {k: rates[k] for k in generation.RATE} == generation.RATE, newest.name
    assert {k: tukddak_stub.RATE[k] for k in tukddak_stub.RATE} == {k: rates[k] for k in tukddak_stub.RATE}


def test_other_calls_match_their_functions():
    cancel = src("supabase/functions/cancel-task/index.ts")
    assert "const { task_id } = await req.json();" in cancel
    bal = src("supabase/functions/credit-balance/index.ts")
    assert re.search(r"^\s+balance,$", bal, re.M) and "exempt_until:" in bal
    dq = src("supabase/functions/data-query/index.ts")
    for table in ("original_exams", "original_questions", "supplementary_materials", "supplementary_lessons", "supplementary_passages"):
        assert f'"{table}"' in dq.split("USER_OWNED_TABLES")[0], table
    assert {"eq", "in", "ilike"} <= str_set(dq, "ALLOWED_OPS")
    # 서버끼리의 요청(Origin 없음)은 막지 않는다
    assert "if (origin && !corsHeaders[\"Access-Control-Allow-Origin\"])" in src("supabase/functions/_shared/cors.ts")
    # 진행을 읽는 표의 상태 값
    statuses = "\n".join(p.read_text() for p in (REPO / "supabase/migrations").glob("*background_task*.sql")) + "\n".join(
        p.read_text() for p in (REPO / "supabase/migrations").glob("*finalizing*.sql"))
    for s in ("loading", "finalizing", "done", "error", "pending", "success"):
        assert f"'{s}'" in statuses, s
    # 문제지를 여는 주소
    preview = tree("src/components/BackgroundTaskPreview.tsx", "src/components/background-task-preview")
    assert "navigate(`/worksheet?${params.toString()}`)" in preview and re.search(r"project: getTaskProjectId\(task\).*?\n\s+sheet: task\.target_id", preview)
    assert 'path="/worksheet"' in src("src/App.tsx")


def test_file_export_presses_the_web_as_it_is_now():
    """파일 받기(app/export.py)는 뚝딱 웹의 내보내기 메뉴를 서버의 브라우저로 누른다. 그때 찾는 버튼, 읽는 안내 문구, 인쇄 화면의 모양을 뚝딱 웹의 코드와 견준다."""
    from app import export

    menu, labels = src("src/pages/material/MaterialExportMenu.tsx"), src("src/pages/material/materialHandsOn.ts")
    page, hook = tree("src/pages/material/MaterialPage.tsx", "src/pages/material/material-page"), src("src/hooks/useHwpxExport.ts")
    assert 'data-coachmark="export-button"' in menu and export.EXPORT_BUTTON == '[data-coachmark="export-button"]'
    assert "<DropdownMenuItem" in menu      # 항목은 role=menuitem 으로 뜬다(Radix)
    assert re.search(r"exportPdf: '([^']+)'", labels).group(1).startswith(export.MENU_ITEM["pdf"])
    assert re.search(r"exportHwpx: '([^']+)'", labels).group(1) == export.MENU_ITEM["hwpx"]
    assert "pdfLabel={MATERIAL_UI_LABELS.exportPdf}" in page      # 자료 화면은 이 문구로 메뉴를 띄운다
    # 자료 화면의 주소와, 그 화면이 열리지 않는 폭
    app = src("src/App.tsx")
    assert f'path="{export.SHEET_PATH}"' in app and f'<Navigate to="{export.LOGIN_PATH}" replace />' in src("src/components/auth/ProtectedRoute.tsx")
    assert "searchParams.get('project')" in page and "searchParams.get('sheet')" in page
    assert int(re.search(r"MOBILE_BREAKPOINT = (\d+)", src("src/components/ui/use-mobile.ts")).group(1)) <= export.VIEWPORT["width"]
    # 로그인 상태를 읽는 자리(supabase-js 의 기본 저장 이름)와, 처음 여는 자료의 제목 편집을 끄는 자리
    assert "storageKey" not in src("src/utils/supabase/client.ts") and "/^sb-.+-auth-token$/" in src("src/utils/supabase/persistedSession.ts")
    assert f"const KEY = '{export.TITLE_SEEN_KEY}'" in src("src/utils/sheetTitleEditSeen.ts")
    # 인쇄: 인쇄 화면을 붙이고 window.print() 를 부르며, 끝 신호(afterprint, 인쇄 미디어 해제)에 걷는다. 용지와 여백은 @page 가 정한다
    session, style = src("src/pages/material/usePrintSession.ts"), src("src/pages/material/materialPrintStyle.ts")
    assert "window.print()" in session and "'afterprint'" in session and "matchMedia('print')" in session and "if (!event.matches) finish()" in session
    assert f"PRINT_LAYER_CLASS = '{export.PRINT_LAYER[1:]}'" in style and "@page { size: ${width}mm ${height}mm; margin: 0; }" in style
    assert "print-color-adjust: exact" in style and "[data-print-page]" in style and export.PRINT_PAGE == "[data-print-page]"
    assert "data-print-page=" in src("src/pages/material/MaterialPrintLayer.tsx")
    # 버튼을 눌렀을 때의 안내 문구: 다시 누를 것, 기다릴 것, 안 되는 것
    for text in (*export.RETRY_TOASTS, *export.WAIT_TOASTS, "내보낼 문제가 없어요", export.GONE_TEXT):
        assert text in page, text
    unsupported = re.findall(r"return '([^']*지원하지 않아요)'", labels)
    assert len(unsupported) == 2 and all("내보내기를 지원하지 않아요" in t for t in unsupported)
    assert export.HWPX_WORKBOOK.startswith(re.search(r"kind === 'workbook'\) return '([^']+)'", labels).group(1))
    assert "if (!isVariationOnly)" in page      # 한글 파일은 변형문제만
    for needle in ("한글 파일로 내보내지 못했어요", "한글 템플릿을 불러오지 못했어요", "파일을 만들지 못했어요", "파일을 다운로드하지 못했어요", "네트워크 오류로 내보내지 못했어요"):
        assert needle in hook and any(n in needle for n, _, _ in export.FAIL_TOASTS), needle
    assert "downloadBlob(" in hook and "anchor.download = filename" in src("src/utils/hwpx/downloadBlob.ts")
    # 지나가게 두는 읽기 호출이 뚝딱에 있고, 막아야 하는 쓰기 호출이 그 화면에서 실제로 나간다(막는 까닭이 지금도 유효하다)
    for fn in export.READ_FN:
        assert (REPO / "supabase/functions" / fn / "index.ts").exists(), fn
    api = tree("src/utils/api.ts", "src/utils/api")
    for rpc in export.READ_RPC:
        assert f"'{rpc}'" in api, rpc
    auth_ctx, analytics = src("src/context/AuthContext.tsx"), src("src/utils/analytics.ts")
    assert "rpc('grant_welcome_credits')" in auth_ctx and "rpc('claim_comeback_credits')" in auth_ctx
    assert "trackBackend('material_export_click'" in analytics and "functions.invoke('track-event'" in analytics
    assert "analytics.material.exportClick({ format: 'pdf'" in page and "analytics.material.exportClick({ format: 'hwpx'" in page
    assert "markSheetOpened(" in page and "sheet-thumbnails" in src("src/utils/sheetThumbnailStorage.ts")
    # 이번 파일만 다르게: '디자인 설정' 패널의 스위치를 이름(aria-label)으로 찾아 누른다. 문항을 불러오는 동안의 자리 표시가 걷힌 뒤에 한다
    panel, view = src("src/pages/material/FirstMaterialDesignPanel.tsx"), src("src/pages/material/materialViewSettings.ts")
    assert f"designSettings: '{export.DESIGN_BUTTON}'" in labels and f'<aside aria-label="{export.DESIGN_BUTTON}"' in page
    assert "<Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={label} />" in panel
    # 표시 항목(난이도, 유형, 출처, 어휘 풀이)의 이름은 2026-12-08 부터 표(MATERIAL_DISPLAY_ROW_LABELS)에서 온다. 그 양식에서 안 되는 항목은 잠그지 않고 아예 그리지 않는다
    rows = re.search(r"MATERIAL_DISPLAY_ROW_LABELS[^=]*= \{(.*?)\n\};", labels, re.S)
    row_names = set(re.findall(r": '([^']+)'", rows.group(1))) if rows else set()
    assert not rows or "label={MATERIAL_DISPLAY_ROW_LABELS[key]}" in panel
    for name in export.SWITCHES.values():
        assert f'label="{name}"' in panel or name in row_names, name
    assert 'data-slot="skeleton"' in src("src/components/ui/skeleton.tsx") and export.LOADING == '[data-slot="skeleton"]' and "<PaperLoadingSkeleton />" in page
    for key, field in (("cover", "coverEnabled"), ("toc", "tocEnabled")):      # 표지와 목차는 한글 파일에 들어가지 않는다
        assert key in export.PDF_ONLY and re.search(rf"hwpx 내보내기에는 미적용\) \*/\n\s+{field}: boolean", view), field
    assert "showAnswerSheet: boolean" in view and "showExplanationSheet: boolean" in view
    # 스위치가 아닌 칸: 글자 칸(이름은 aria-label), 숫자 단추('이름 줄이기/키우기'), 하나를 고르는 칸(radiogroup, 용지는 combobox)
    for name in export.TEXTS.values():
        assert f'aria-label="{name}"' in panel or f'ariaLabel="{name}"' in panel, name
    assert "aria-label={`${label} 줄이기`}" in panel and "aria-label={`${label} 키우기`}" in panel
    # 글자 크기와 줄 간격의 범위는 2026-12-08 부터 상수(FONT_SIZE_RANGE, LINE_HEIGHT_RANGE)에 있다. 그 전에는 칸에 숫자로 적혀 있었다
    def stepper(name: str, const: str) -> tuple[str, float, float, float]:
        at = panel.index(f'label="{name}"')
        props = panel[at:panel.index("onChange", at)]
        inline = re.search(r"min=\{([\d.]+)\}\s+max=\{([\d.]+)\}\s+step=\{([\d.]+)\}", props)
        if not inline:
            assert f"min={{{const}.min}}" in props and f"max={{{const}.max}}" in props and f"step={{{const}.step}}" in props, props
            inline = re.search(rf"{const} = \{{ min: ([\d.]+), max: ([\d.]+), step: ([\d.]+) \}}", view)
        return (name, *(float(x) for x in inline.groups()))

    assert stepper("글자 크기", "FONT_SIZE_RANGE") == export.NUMBERS["font_size"] == ("글자 크기", 8.0, 24.0, 0.5)
    assert stepper("줄 간격", "LINE_HEIGHT_RANGE") == export.NUMBERS["line_height"] == ("줄 간격", 1.0, 2.5, 0.05)
    assert "display={lineValue.toFixed(2)}" in panel
    layouts = re.findall(r"label: '([^']+)' \}", labels[labels.index("export function materialLayoutChoices"):labels.index("export function materialLayoutChoices") + 1200])
    assert set(layouts) == set(export.CHOICES["layout"][1]) and "label: '단' | '양식'" in labels and export.CHOICES["layout"][0] == ("단", "양식")
    assert "if (kind === 'workbook') return null;" in labels      # 워크북은 판형을 고르지 않는다
    for key, const, name in (("paper", "PAGE_SIZE_OPTIONS", "용지"), ("theme", "ACCENT_COLOR_OPTIONS", "테마 색"), ("cover_design", "COVER_TEMPLATE_OPTIONS", "표지 디자인"),
                             ("binding", "BINDING_SIDES_OPTIONS", "제본 방식")):
        body = re.search(rf"export const {const}[^=]*= \[(.*?)\n\];", view, re.S).group(1)
        assert tuple(re.findall(r"label: '([^']+)'", body)) == export.CHOICES[key][1], key
        assert f'aria-label="{name}"' in panel or f'label="{name}"' in panel, name
    assert "{settings.coverEnabled && (" in panel and '<MoreToggle label="고급"' in panel and export.ADVANCED_BUTTON == "고급"      # 표지 칸은 표지를 넣어야, 제본은 '고급' 안에
    # 새 자료의 설정은 뚝딱이 기억한 것에서 출발한다: 이 학교 폴더의 직전 설정 → 계정의 최근 설정 → 화면 기본값
    memory = src("src/utils/materialSettingsMemory.ts")
    assert "export function recallMaterialSettings(" in memory and "recallMaterialSettings(memoryFolderKey)" in page


def test_hwpx_options_follow_the_upstream_serializer():
    from app import export

    material = src("src/pages/material/materialHwpxExport.ts")
    print_settings = src("src/types/print.ts")
    page_properties = src("src/utils/hwpx/hwpxXmlPrimitives.ts")
    maximum = re.search(r"fontSize: clamp\(raw.fontSize \?\? \d+, 8, (\d+)\)", print_settings)
    assert maximum and export.HWPX_FONT_MAX == float(maximum.group(1))
    assert "width=\"${A4_WIDTH_HWP}\" height=\"${A4_HEIGHT_HWP}\"" in page_properties
    assert "view.layoutType === 'one_column' ? '1col' : '2col'" in material
    assert "includeAnswers: viewSettings.showAnswerSheet" in tree("src/pages/material/MaterialPage.tsx", "src/pages/material/material-page")
    assert "if (!includeAnswers || answerPages.length === 0)" in src("src/utils/hwpx/buildDocumentXml.ts")


def test_export_waits_for_the_upstream_editor_design_contract():
    from app import export

    page = tree("src/pages/material/MaterialPage.tsx", "src/pages/material/material-page")
    api = tree("src/utils/api.ts", "src/utils/api")
    prefs = src("src/utils/userPrefs.ts")
    assert export.SETTINGS_FAILED in page
    saved = api.split("fetchSheetMaterialSettings: async", 1)[1].split("\n  },", 1)[0]
    inherited = api.split("fetchLatestProjectMaterialSettings: async", 1)[1].split("\n  },", 1)[0]
    assert all(".from('worksheet_sheets')" in body and ".select('material_settings')" in body for body in (saved, inherited))
    assert ".eq('id', sheetId)" in saved
    assert ".eq('project_id', projectId)" in inherited and ".neq('id', excludeSheetId)" in inherited
    project = api.split("getProjectMeta: async", 1)[1].split("\n  },", 1)[0]
    assert ".from('projects')" in project and "school_id" in project and ".eq('id', projectId)" in project
    assert "const TABLE = 'user_preferences'" in prefs and ".select('key, value')" in prefs and "const pageSize = 500" in prefs
    # A new sheet's autosave carries the committed inherited design; its inhibited
    # seed write is a different operation and cannot serve as that signal.
    assert "settingsLoadFailed || (sheetSettingsMissing && !inheritedDesignLoaded)" in page
    assert "if (skipNextSettingsSaveRef.current)" in page and "if (!sheetSettingsMissing) return;" in page
    assert "headerEnabled: true" in src("src/pages/material/materialViewSettings.ts")
    assert "headerEnabled: z.boolean().catch(DEFAULT_VIEW.headerEnabled)" in src("src/pages/material/materialSheetSettings.ts")
    assert 'label="머리말" checked={settings.headerEnabled} onChange={(v) => set(\'headerEnabled\', v)}' in src("src/pages/material/FirstMaterialDesignPanel.tsx")
    save = api.split("updateSheetMaterialSettings: async", 1)[1].split("\n  },", 1)[0]
    assert ".update({ material_settings: settings })" in save and ".eq('id', sheetId)" in save
    assert ("<" + export.PREVIEW.replace("[", " ").removesuffix("]")) in page
    cover = src("src/pages/material/covers/coverPhotoStorage.ts")
    assert "const BUCKET = 'uploads'" in cover and "covers/${crypto.randomUUID()}" in cover
    assert ".createSignedUrl(path, SIGNED_URL_EXPIRY)" in cover


def test_type_catalog_is_the_same_as_the_webs():
    """유형 목록(type_id, 주소, 이름, 난이도 고정 여부)을 뚝딱 웹의 카탈로그에서 다시 뽑아 견준다. node 와 뚝딱 저장소의 esbuild 가 있어야 한다."""
    esbuild = REPO / "node_modules/.bin/esbuild"
    if not esbuild.exists() or not shutil.which("node"):
        version = re.search(r"VARIANT_TAXONOMY_VERSION = '([^']+)'", src("src/utils/variantCatalog.ts")).group(1)
        assert version == generation.CATALOG["taxonomy"]
        pytest.skip("node 나 esbuild 가 없어 버전만 견줬어요")
    entry = (HERE.parents[1] / "scripts/tukddak/export_catalog.ts").read_text().replace("__WHIPUP_REPO__", str(REPO))
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:        # 뚝딱 저장소에는 아무것도 쓰지 않는다
        (Path(tmp) / "entry.ts").write_text(entry)
        subprocess.run([str(esbuild), f"{tmp}/entry.ts", "--bundle", "--format=esm", "--platform=node", f"--outfile={tmp}/entry.mjs", "--log-level=error"],
                       check=True, cwd=REPO)
        fresh = json.loads(subprocess.run(["node", f"{tmp}/entry.mjs"], check=True, capture_output=True, text=True).stdout)
    assert fresh == generation.CATALOG, "뚝딱의 유형 카탈로그가 바뀌었어요. scripts/tukddak/export_catalog.ts 로 app/tukddak_catalog.json 을 다시 만드세요."


def test_registering_a_passage_goes_the_way_the_web_does():
    """보낸 지문을 자료함에 넣는 길: 뚝딱 웹이 글로 지문을 등록할 때와 같은 서비스, 같은 RPC, 같은 칸 이름이어야 한다."""
    from app import config

    agent, save, wizard = src("src/utils/passageAgent.ts"), tree("src/utils/userPassages.ts", "src/utils/userPassages"), src("src/hooks/useExternalPassageWizard.ts")
    types, targets = src("src/types/passageAgent.ts"), src("src/config/passageAgentTargets.ts")
    sql = src("supabase/migrations/20261127120000_create_passage_extraction.sql")
    # 지문 분석 서비스: 주소, 경로, 글 입력의 요청 모양
    assert f"'{tukddak.AGENT_EXTRACT}'" in agent and f"'{tukddak.AGENT_SELECT_TYPES}'" in agent and "'Authorization': `Bearer ${token}`" in agent
    assert re.search(r"STAGING_PASSAGE_AGENT_URL = '([^']+)'", targets).group(1) == config.tukddak_agent("https://stqhhbefqkxconbabpmv.supabase.co")
    assert re.search(r"PROD_PASSAGE_AGENT_URL = '([^']+)'", targets).group(1) == config.tukddak_agent("https://wrkrikojpklgpqeytkou.supabase.co")
    assert re.search(r"STAGING_SUPABASE_HOST = '([^']+)'", targets).group(1) == "stqhhbefqkxconbabpmv.supabase.co"
    request = re.search(r"export interface ExtractRequest \{(.*?)\n\}", types, re.S).group(1)
    assert "input_type: 'text'" in request and "content: string" in request and "split?: boolean" in request
    assert {"passage_text", "passage_index", "style_category"} <= set(re.findall(r"(\w+)\??:", re.search(r"interface SelectTypesPassageInput \{(.*?)\n\}", types, re.S).group(1)))
    assert "include_open_ended: true" in wizard
    # 저장: 추출 → 유형 추천 → 묶음과 지문을 한 번에 넣는 RPC → 유형 추천 붙이기
    assert f"client.rpc('{tukddak.PASSAGE_RPC}', {{ p_source: sourceRow, p_passages: passageRows }})" in save
    source_row = re.search(r"const sourceRow = \{(.*?)\n  \};", save, re.S).group(1)
    assert set(re.findall(r"^\s{4}(\w+):", source_row, re.M)) == set(tukddak.SOURCE_ROW_KEYS)
    passage_row = re.search(r"const passageRows = .*?\(\{(.*?)\n  \}\)\);", save, re.S).group(1)
    assert set(re.findall(r"^\s{4}(\w+):", passage_row, re.M)) == set(tukddak.PASSAGE_ROW_KEYS)
    for col in tukddak.PASSAGE_ROW_KEYS:
        assert re.search(rf"\b{col}\b", sql), col
    assert "RETURN '{\"created\":true}'::jsonb" in sql and "(p_source->>'user_id')::uuid IS DISTINCT FROM owner_id" in sql
    assert "patchPassageMetadata(passageId, 'type_recommendations'" in save
    # 넣는 것 자체에는 크레딧이 들지 않는다: 지문 선차감 함수는 '변형 문제 선차감'이고, 등록 흐름은 그것을 부르지 않는다
    assert "외부지문 변형 문제 선차감" in src("src/utils/billing.ts") and "chargePassageCredits" not in wizard and "credit-charge-passage" not in save
    # 지운 묶음: deleted_at 을 찍는다
    assert ".update({ deleted_at: new Date().toISOString() })" in save


def test_finding_a_source_reads_what_the_query_function_allows():
    """출처 찾기: 뚝딱의 조회 함수가 그 표와 글 찾기(ilike)를 허용하고, 우리가 읽는 칸이 그 표에 있어야 한다."""
    index = src("supabase/functions/data-query/index.ts")
    assert {"original_questions", "original_exams", "supplementary_passages"} <= str_set(index, "ALLOWED_TABLES") and "ilike" in str_set(index, "ALLOWED_OPS")
    db_types = src("src/types/database-exams.ts")
    row = re.search(r"original_questions: \{\s*Row: \{(.*?)\}", db_types, re.S).group(1)
    assert {"passage_raw", "passage_refined", "choices", "correct_answer", "instruction", "number", "exam_id"} <= set(re.findall(r"(\w+)\??:", row))
    row = re.search(r"user_passages: \{\s*Row: \{(.*?)\}", db_types, re.S).group(1)
    assert {"passage_text", "source_id", "passage_index", "source_metadata"} <= set(re.findall(r"(\w+)\??:", row))


def test_school_exam_calls_go_the_way_the_web_does():
    """기출 올리기, 문항 추출, 일부만 읽힌 것의 동의, 출제 분석: 뚝딱 웹(학교 설정의 기출)이 보내는 모양 그대로 보낸다."""
    from app import examsetup

    agent, stage, consent = src("src/utils/schoolExamAgent.ts"), src("src/utils/schoolExamStage.ts"), src("src/utils/schoolExamPartialConsents.ts")
    # 추출 접수: 본문의 칸, 사진 한 장이면 주소 하나·여러 장이면 배열, 그리고 주인 기록
    body = tukddak.exam_extract_request("e1", 970, 2, ["school-exams/970/2/a.jpg"], "image", ["https://x/a"])
    item = re.search(r"const items = units\.map\(\(unit\) => \(\{(.*?)\n  \}\)\);", agent, re.S).group(1)
    assert set(body) == set(re.findall(r"^    ([a-z_]+):", item, re.M)) == {"extraction_id", "school_id", "grade", "storage_path", "request"}
    assert set(body["request"]) == {"input_type", "content"} and "input_type: unit.inputType" in item
    assert "unit.signedUrls.length === 1 ? unit.signedUrls[0] : unit.signedUrls" in item and isinstance(body["request"]["content"], str)
    assert isinstance(tukddak.exam_extract_request("e1", 970, 2, ["a", "b"], "image", ["u1", "u2"])["request"]["content"], list)
    assert "unit.storagePaths.join(',')" in item and tukddak.exam_extract_request("e1", 970, 2, ["a", "b"], "image", ["u1", "u2"])["storage_path"] == "a,b"
    assert "/school-exam/extract/background" in agent and "extract/background" in src_of(tukddak.exam_extract_start)
    owner = re.search(r"from\('school_exam_extraction_owners' as never\)\s*\.insert\(ids\.map\(\(id\) => \(\{(.*?)\}\)\)", agent, re.S).group(1)
    assert set(re.findall(r"^\s+(?:\.\.\.\(folder \? \{ )?([a-z_]+):", owner, re.M)) == {"extraction_id", "user_id", "scope_key"}
    assert all(k in src_of(tukddak.exam_extract_start) for k in ('"extraction_id"', '"user_id"', '"scope_key"'))
    # 뚝딱이 받는 파일 형식
    kinds = dict(re.findall(r"(\w+): '(pdf|image|hwpx)'", re.search(r"EXTENSION_INPUT_TYPE[^=]*= \{(.*?)\};", agent, re.S).group(1)))
    assert {v[0] for v in examsetup.KINDS.values()} == set(kinds.values()) and all(kinds.get(ext) == kind for kind, _, ext in examsetup.KINDS.values())
    # 출제 분석 접수
    start = re.search(r"school-exam/profile/start.*?body: JSON\.stringify\(\{(.*?)\n        \}\),", stage, re.S).group(1)
    assert set(re.findall(r"([a-z_]+):", start)) - {"school_track"} == {"extraction_ids", "accepted_partial_extraction_ids", "exam_kind", "grade"}
    code = src_of(tukddak.exam_profile_start)
    assert all(f'"{k}"' in code for k in ("extraction_ids", "accepted_partial_extraction_ids", "exam_kind", "grade")) and 'f"고{int(grade)}"' in code
    assert "`고${digit}`" in re.search(r"function toAgentGrade.*?\n\}", stage, re.S).group(0)
    # 일부만 읽힌 것을 받아들인다는 기록
    row = re.search(r"\.upsert\(\s*\{(.*?)\}(?: as never)?,\s*\{ onConflict: 'extraction_id' \}", consent, re.S).group(1)
    sent = set(re.findall(r"^\s+([a-z_]+)[,:]", row, re.M))
    assert sent == {"extraction_id", "user_id", "missing_question_count", "expected_question_count", "missing_page_count", "accepted_at", "updated_at"}
    assert all(f'"{k}"' in src_of(tukddak.exam_partial_consent) for k in sent) and "on_conflict=extraction_id" in src_of(tukddak.exam_partial_consent).replace('": "', "=").replace("'", "")


def src_of(fn) -> str:
    import inspect

    return inspect.getsource(fn)


def test_mock_exam_calls_go_the_way_the_web_does():
    """동형모의고사: 접수(차감과 작업 기록 → 생성 서버 → 접수 확정), 문제지 묶기, 환불, 닫기, 그만하기. 뚝딱 웹이 부르는 이름과 칸 그대로 부른다."""
    from app import mockexam

    stage, task, cancel = src("src/utils/schoolExamStage.ts"), src("src/utils/schoolExamMockTask.ts"), src("src/utils/schoolExamMockCancel.ts")
    types, plan = src("src/types/schoolExam.ts"), src("src/components/screens/dashboard/schoolProfile/mockFlow/buildMockPlan.ts")
    assemble, exams = src("supabase/functions/school-mock-assemble/index.ts"), src("src/utils/schoolExamExtractions.ts")
    wish = src("src/pages/dev/mock-live/mockRoundConstraints.ts")
    # 이름: 서버 함수, 묶는 함수, 생성 서버의 길, 작업 종류, 단가의 이름
    for name, where in ((tukddak.MOCK_PREPARE_RPC, task), (tukddak.MOCK_DISPATCHED_RPC, task), (tukddak.MOCK_REJECT_RPC, task), (tukddak.MOCK_CANCEL_RPC, cancel),
                        (tukddak.MOCK_REFUND_RPC, stage), (tukddak.MOCK_ASSEMBLE_FN, stage), (tukddak.MOCK_GENERATE_PATH, stage), (tukddak.MOCK_TASK_TYPE, types),
                        (f"'{tukddak.MOCK_KIND}'", stage), ("read_folder_exam_extractions", exams)):
        assert name in where, name
    # 서버 함수에 넘기는 칸
    assert all(k in task for k in ("p_mock_exam_id:", "p_target_count:", "p_task_name:", "p_metadata:", "p_task_id:")) and "p_task_id:" in cancel
    assert all(k in src_of(tukddak.mock_prepare) for k in ("p_mock_exam_id", "p_target_count", "p_task_name", "p_metadata"))
    assert all(k in stage for k in ("p_charge_id:", "p_kind: 'school_mock'", "p_actual_units:")) and all(
        k in src_of(tukddak.mock_refund) for k in ("p_charge_id", "p_kind", "p_actual_units"))
    assert "p_scope_key: folder, p_grade: grade" in exams and all(k in src_of(tukddak.exam_extractions) for k in ("p_scope_key", "p_grade", 'f"folder:{school}"'))
    # 단가와 문항 수의 범위
    assert int(re.search(r"SCHOOL_MOCK_CREDIT_PER_ITEM = (\d+)", stage).group(1)) == mockexam.RATE == tukddak_stub.MOCK_RATE
    assert int(re.search(r"DEFAULT_MOCK_TARGET_COUNT = (\d+)", types).group(1)) == mockexam.DEFAULT_COUNT
    assert int(re.search(r"MAX_MOCK_TARGET_COUNT = (\d+)", types).group(1)) == mockexam.MAX_COUNT
    # 생성 서버로 가는 본문과 작업 기록의 칸: 우리가 쓰는 이름이 뚝딱 웹의 코드에 그대로 있다
    a = {"folder": {"key": "한빛고등학교_2", "label": "한빛고등학교 2학년", "project_id": "p", "school": "한빛고등학교", "grade": "2"}, "school_id": 970,
         "extraction_ids": ["e1"], "accepted_partial": ["e1"], "exam_kind": "기말", "types": [{"type_id": "blank", "label": "빈칸", "count": 3}, {"type_id": "x", "label": "x", "count": 0}],
         "total": 3, "difficulty": "더 어렵게", "request": "어법은 관계사 위주로"}
    passages = [{"kind": "mock", "ref": "q:2-2026-9-20", "label": "2026년 9월 고2 모의고사 20번", "text": "A b c.", "original_question_id": "q1",
                 "source": {"source_year": 2026, "source_month": 9, "source_grade": 2, "source_organization": "", "source_question_number": 20}},
                {"kind": "external", "ref": "ext:s:0", "label": "3과 1번", "text": "D e f.", "passage_id": "u1", "source": {}},
                {"kind": "supplementary", "ref": "sup:1", "label": "수특 3강 1번", "text": "G h i.", "supplementary_passage_id": "s1", "source": {}}]
    body, meta = mockexam.build_request(a, "m1", passages, {"type_entries": []})
    assert set(body) <= set(tukddak.MOCK_REQUEST_KEYS) and set(meta) <= set(tukddak.MOCK_METADATA_KEYS) and meta["dispatch_request"] == body
    assert all(re.search(rf"\b{k}\b", stage) for k in body), [k for k in body if not re.search(rf"\b{k}\b", stage)]
    assert all(re.search(rf"\b{k}\b", task) for k in meta), [k for k in meta if not re.search(rf"\b{k}\b", task)]
    assert body["grade"] == "고2" and body["school_grade"] == "2" and body["teacher_constraints"]["requested_types"] == [{"type_id": "blank", "count": 3}]      # 0문항인 줄은 싣지 않는다
    assert [p["passage_id"] for p in body["passages"]] == ["q1", "u1", "s1"]
    assert [p["cost_source_type"] for p in body["passages"]] == ["mock_exam", "external_passage", "supplementary_material"]
    scope = src("src/utils/mockExamScope.ts")
    assert all(f"'{k}'" in scope for k in ("mock_exam", "external_passage", "supplementary_material"))
    assert body["passages"][0]["source"] == {"source_year": 2026, "source_month": 9, "source_grade": 2, "source_question_number": 20, "original_question_id": "q1"}      # 빈 칸은 뺀다
    assert meta["schoolId"] == 970 and "examFolder" not in meta and [p["title"] for p in meta["input_passages"]] == [p["label"] for p in passages]
    folder_meta = mockexam.build_request({**a, "school_id": None}, "m1", passages, None)[1]
    assert folder_meta["examFolder"] == "folder:한빛고등학교" and "schoolId" not in folder_meta and "profile_document" not in folder_meta["dispatch_request"]
    # 난이도 세 가지와 그때 보내는 값, 유형별 문항 수를 나누는 법
    weights = re.search(r"export function difficultyWeights.*?\n\}", wish, re.S).group(0)
    assert "{ 중: 1, 상: 2 }" in weights and "{ 하: 2, 중: 1 }" in weights and mockexam.LEVELS == {"기출 수준": None, "더 어렵게": {"중": 1, "상": 2}, "조금 쉽게": {"하": 2, "중": 1}}
    assert f"'{mockexam.SCHOOL_ONLY}'" in plan and "b.share - a.share || b.observed_count - a.observed_count" in plan and "e.observed_count > 0 && e.share > 0" in plan
    # 작업 이름
    assert "동형모의고사" in src("src/utils/schoolExamMockTaskLabel.ts") and mockexam.task_name("한빛고등학교", "2") == "한빛고등학교 2학년 · 동형모의고사"
    # 묶기의 본문과 오류 코드, 닫을 때의 조건
    assert all(k in assemble for k in ("mock_exam_id", "school_name", "task_id", "already_assembled", "item_count", "NO_RENDERABLE_QUESTIONS", "ASSEMBLE_IN_PROGRESS", "MOCK_NOT_READY"))
    assert all(k in src_of(tukddak.mock_assemble) for k in ('"mock_exam_id"', '"task_id"', '"school_name"', "item_count", "project_id"))
    assert all(k in src_of(mockexam.settle) + src_of(mockexam._assemble) for k in ("NO_RENDERABLE_QUESTIONS", "ASSEMBLE_IN_PROGRESS", "MOCK_NOT_READY", "TASK_NOT_ACTIVE"))
    settle = src("src/utils/schoolExamMockSettle.ts")
    assert settle.index("assembleMockExam") < settle.index("refundSchoolMockCredit")      # 묶은 뒤에 환불한다. 우리도 같은 순서다
    ours = src_of(mockexam.settle)
    assert ours.index("_assemble(inp") < ours.index("_close(job, charge, min(made, total), made)")
    assert "cancelled_at" in task and "cancelled_at" in src_of(mockexam._set_cancelled) and "metadata->>cancelled_at" in src_of(tukddak.mock_task_patch)
    assert all(k in src_of(tukddak.mock_task_patch) for k in ("in.(loading,finalizing)", "task_type"))


def test_editing_one_item_goes_the_way_the_web_editor_does():
    """만든 문항 하나만 고치기(app/itemedit.py)가 뚝딱 웹의 편집기와 같은 요청을 보내고 같은 칸을 바꾸는지."""
    from app import itemedit

    web = src("src/pages/material/editor/singleItemRegeneration.ts")
    build = re.search(r"export function buildSingleItemRegenerationRequest.*?\n\}\n", web, re.S).group(0)
    item = {"id": "i", "question_type_id": 9, "difficulty": 4, "source_grade": 1, "instruction": "발문", "passage": "P", "choices": ["a"], "answer": "1", "full_details": "해설"}
    body = itemedit.regeneration_body(item, "더 쉽게")
    assert set(body) == set(re.findall(r"^    (\w+)[:,]", build, re.M))                                # instructions, spec, item, context
    assert set(body["item"]) == set(re.findall(r"^      (\w+):", re.search(r"item: \{(.*?)\n    \},", build, re.S).group(1), re.M))
    assert set(body["context"]) == set(re.findall(r"(source_\w+):", re.search(r"context: \{(.*?)\n    \},", build, re.S).group(1)))
    assert body["spec"] == {"l1": "content_match", "l2": "standard", "axes": {"polarity": "mismatch"}, "count": 1, "grade": "고1", "difficulty": "상"}
    assert "...address, count: 1," in build and "{ high: '상', medium: '중', low: '하' }" in build and "item.sourceGrade : 2}" in build
    assert itemedit.regeneration_body({**item, "source_grade": None, "difficulty": None}, "x")["spec"]["grade"] == "고2"
    assert "client.functions.invoke('material-item-regenerate'" in web and "8_000" in build
    assert "({ high: 4, medium: 3, low: 2 } as const)[difficulty]" in web and "modificationNote: input.instructions" in web
    # 후보를 받아 주는 조건: 웹의 candidateSchema 가 꼭 있어야 한다고 보는 칸
    schema = re.search(r"const candidateSchema = z\.object\(\{(.*?)\n\}\)", web, re.S)
    if schema:
        required = {k for k, rule in re.findall(r"^  (\w+): (.+?),?$", schema.group(1), re.M) if "nullable" not in rule and "optional" not in rule and "nullish" not in rule}
        assert required <= {"instruction", "passage", "answer", "full_details", "difficulty"}, required
    # 함수는 후보만 만든다: 크레딧을 건드리지 않고 DB 에 쓰지 않는다. 실패도 200 에 {success:false} 로 준다
    fn = src("supabase/functions/material-item-regenerate/index.ts") + src("supabase/functions/material-item-regenerate/regenerate.ts")
    assert not re.search(r"credit|charge|\.from\(|\.rpc\(", fn, re.I) and "return { success: false, error: { code, message } };" in fn
    assert "value.instructions.length > 8_000" in fn and "spec.count !== 1" in fn
    # 적용: 읽었을 때의 updated_at 이 그대로일 때만 그 행을 바꾼다. 우리가 바꾸는 칸은 웹이 후보에서 가져오는 칸이고, 웹이 지금 행에서 그대로 두는 칸은 건드리지 않는다
    api = src("src/utils/api/sheetItems.ts").split("replaceWorksheetSheetItemGenerated: async (")[1]
    patch = re.search(r"const patch: Database\['public'\]\['Tables'\]\['worksheet_sheet_items'\]\['Update'\] = \{(.*?)\n    \};", api, re.S).group(1)
    kept = set(re.findall(r"^      (\w+): currentRow\.", patch, re.M))
    changed = set(re.findall(r"^      (\w+): (?:snapshotRow\.|null|new Date)", patch, re.M))
    ours = set(itemedit.replacement({"candidate": {**body["item"], "difficulty": "상"}, "request": "더 쉽게"}))
    assert kept == {"variation_id", "original_question_id", "parent_id", "source_year", "source_month", "source_grade", "source_organization", "source_question_number"}
    assert ours == changed - {"question_type_id", "type", "transform_type"}, (ours ^ changed)      # 유형은 다시 만들어도 그대로다(웹도 원래 값을 다시 적는다)
    assert not ours & kept and ".eq('updated_at', expectedUpdatedAt)" in api
    assert "question_type_id: input.item.question_type_id," in web and "type: input.item.type," in web
    # 정답만 바꿀 때: 뚝딱의 한글 파일과 정답지는 answer_text 가 있으면 그것을 찍는다. 그래서 번호가 거기에도 적혀 있으면 함께 비운다(app/itemedit.py 의 _answer_plan)
    assert "item.answerText || item.answer" in src("src/utils/hwpx/answerEndnote.ts") and "item.answerText || item.answer" in src("src/pages/material/answerSheet/entries.tsx")


def test_credit_packs_and_payment_confirm_match_tukddak():
    """이 앱이 파는 크레딧 팩(app/credits.py)과 뚝딱의 승인 기능에 보내는 요청이 뚝딱 저장소의 지금 코드와 같다."""
    from app import credits

    plans, web, index = src("supabase/functions/_shared/plans.ts"), src("src/utils/payment.ts"), src("supabase/functions/payment-confirm/index.ts")

    def table(name: str) -> dict[str, int]:
        body = re.search(rf"export const {name}: Record<string, number> = \{{(.*?)\}};", plans, re.S).group(1)
        return {k: int(v) for k, v in re.findall(r"^\s*(\w+): (\d+),", body, re.M)}

    prices, grants, bonus, original = table("PLAN_PRICES"), table("PLAN_CREDITS"), table("PLAN_BONUS_CREDITS"), table("PLAN_ORIGINAL_PRICES")
    on_sale = set(re.findall(r"^  (pack\d+): \{", web, re.M)) - {"pack500first"}      # 첫 충전 전용 팩은 이 앱에서 팔지 않는다
    assert {p["id"] for p in credits.PACKS} == on_sale
    for p in credits.PACKS:
        assert (p["price"], p["credits"], p["bonus"], p["original"]) == (prices[p["id"]], grants[p["id"]], bonus.get(p["id"], 0), original[p["id"]]), p["id"]
        assert f"orderName: '{p['order_name']}'" in web
    # 주문 번호의 모양과 승인 요청의 이름
    assert "return `${planId}-q${quantity}_${timestamp}_${random}`;" in web
    assert "const { paymentKey, orderId, amount } = await req.json();" in index
    assert r"orderId.match(/^([a-z0-9]+)-q(\d+)_/)" in index
    # 답에서 읽는 것과, 결과를 모를 때 결제 기록에서 찾아 보는 칸
    assert "creditBalance," in index and "sync_status: syncStatus," in index
    assert all(col in index for col in ("order_id: orderId,", "credits_to_grant: creditsToGrant,", "credits_granted: false,"))
