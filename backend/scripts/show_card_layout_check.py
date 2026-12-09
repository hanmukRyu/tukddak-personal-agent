"""390px 화면에서 긴 카드의 줄바꿈과 펼침 버튼을 확인한다. 서버·DB·모델은 쓰지 않는다.

    .venv/bin/python scripts/show_card_layout_check.py
    .venv/bin/python scripts/show_card_layout_check.py --screenshots /tmp/card-layout

frontend의 설치된 패키지와 로컬 Playwright Chromium이 필요하다.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend"
sys.path.insert(0, str(BACKEND))

from app.showcard import show  # noqa: E402

URL = "https://example.com/" + "w" * 155
CASES = [
    ("table", {"title": "긴 항목 이름", "blocks": [
        {"type": "table", "rows": [["자" * 40, "값"]]},
    ]}, [".dc-table tbody th"]),
    ("row", {"title": "눌러 보는 줄", "blocks": [
        {"type": "rows", "numbered": True, "items": [
            {"title": "Candidate", "value": "W" * 24, "detail": [{"type": "note", "text": URL}]},
        ]},
    ]}, [".dc-value"]),
    ("list", {"title": "긴 주소 목록", "blocks": [
        {"type": "list", "items": [{"title": "항목", "text": URL}]},
    ]}, [".dc-list span"]),
    ("note", {"title": "긴 주소 메모", "blocks": [
        {"type": "note", "text": URL},
    ]}, [".dc-note"]),
    ("heading", {"title": URL[:60], "summary": URL[:160], "blocks": [
        {"type": "note", "text": "본문"},
    ]}, [".card-title b", ".card-title small"]),
    ("short", {"title": "교재별 기출유형", "summary": "블루와 레드의 유형별 문제 수", "blocks": [
        {"type": "table", "rows": [["빈칸 추론", "2문제"]]},
        {"type": "rows", "numbered": True, "items": [
            {"title": "블루", "value": "8문제", "detail": [{"type": "note", "text": "유형별 상세 내용"}]},
        ]},
    ]}, []),
]

# 앱에서 쓰는 대화 틀에 실제 카드 컴포넌트를 넣는다. 백엔드나 웹 서버는 띄우지 않는다.
ENTRY = """
import { createRoot } from 'react-dom/client';
import { ShowCard } from './src/ShowCard';
const root = createRoot(document.getElementById('root'));
window.renderCard = card => root.render(
  <div className="stage"><div className="app"><main className="view">
    <div className="chat"><div className="msgs"><div className="msg-wrap">
      <div className="msg assistant"><div className="cards"><ShowCard c={card} /></div></div>
    </div></div></div>
  </main></div></div>
);
"""

BUNDLE = """
require('esbuild').build({
  stdin: { contents: require('fs').readFileSync(0, 'utf8'), resolveDir: process.cwd(), loader: 'tsx' },
  bundle: true, write: false, jsx: 'automatic',
  define: { 'process.env.NODE_ENV': '"production"' },
}).then(result => process.stdout.write(result.outputFiles[0].text));
"""

MEASURE = """selectors => {
  const msgs = document.querySelector('.msgs');
  const card = document.querySelector('.show-card');
  const bounds = card.getBoundingClientRect();
  const range = document.createRange();
  const textRects = el => {
    range.selectNodeContents(el);
    return [...range.getClientRects()];
  };
  const wide = [...card.querySelectorAll('*')].filter(el => {
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && (rect.left < bounds.left - 0.5 || rect.right > bounds.right + 0.5);
  }).map(el => el.className?.baseVal ?? (el.className || el.tagName));
  const badText = selectors.filter(sel => {
    const el = card.querySelector(sel);
    const rect = el.getBoundingClientRect();
    const lines = textRects(el);
    return lines.length < 2 ||
      lines.some(line => line.left < rect.left - 0.5 || line.right > rect.right + 0.5);
  });
  return { scroll: msgs.scrollWidth, viewport: msgs.clientWidth, wide, badText };
}"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    shots = parser.parse_args().screenshots
    if shots is not None:
        shots.mkdir(parents=True, exist_ok=True)

    js = subprocess.check_output(["node", "-e", BUNDLE], cwd=FRONTEND, input=ENTRY, text=True)
    css = (FRONTEND / "src/App.css").read_text(encoding="utf-8")
    failed = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, args, wrap in CASES:
            card = show(args)
            assert card["status"] == "ok", card
            page = browser.new_page(viewport={"width": 390, "height": 844}, locale="ko-KR", reduced_motion="reduce")
            page.set_content('<!doctype html><html lang="ko"><div id="root"></div></html>')
            page.add_style_tag(content=css)
            page.add_script_tag(content=js)
            page.evaluate("card => window.renderCard(card)", card["ui_card"])
            page.locator(".show-card").wait_for()
            states = {"closed": page.evaluate(MEASURE, wrap)}
            if name == "row":
                row = page.locator(".dc-row-btn")
                expect(row).to_have_attribute("aria-expanded", "false")
                expect(row.locator(".dc-chev svg")).to_be_visible()
                row.click()
                expect(row).to_have_attribute("aria-expanded", "true")
                expect(page.locator(".dc-detail .dc-note")).to_have_text(URL)
                states["open"] = page.evaluate(MEASURE, [*wrap, ".dc-detail .dc-note"])
            for state, got in states.items():
                ok = got["scroll"] == got["viewport"] and not got["wide"] and not got["badText"]
                print(f"{name}/{state}: {'PASS' if ok else 'FAIL'} {got}")
                if not ok:
                    failed.append(f"{name}/{state}")
            if shots is not None:
                page.screenshot(path=str(shots / f"{name}.png"))
            page.close()
        browser.close()
    if failed:
        sys.exit("카드 너비 또는 줄바꿈 실패: " + ", ".join(failed))


if __name__ == "__main__":
    main()
