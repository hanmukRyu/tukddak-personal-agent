"""가짜 뚝딱 웹의 자료 화면. 가짜 뚝딱 서버(tukddak_stub.py)가 /worksheet 에서 내준다.

파일 받기(app/export.py)는 서버의 브라우저로 뚝딱 웹을 열어 내보내기 메뉴를 누른다. 그 브라우저 쪽을 테스트와 흐름 확인에서
진짜로 돌려 보려고, 뚝딱 웹이 그 일에 쓰는 겉모양만 흉내 낸다. 선생님에게 나가는 파일을 대신 만드는 것이 아니다(시험에서만 쓴다).
흉내 내는 것(근거는 뚝딱 저장소. app/export.py 의 '뚝딱 웹의 모양' 절과 같다):
- 로그인 상태는 localStorage 의 sb-<호스트 첫마디>-auth-token 에서 읽는다. 없거나 통하지 않으면 /login 으로 보낸다.
- 폭 768px 아래에서는 자료 화면을 열지 않는다.
- 내보내기 버튼(data-coachmark="export-button")을 누르면 메뉴(role=menuitem 둘)가 뜬다. 닫힐 때 잠깐 남아 있다.
- PDF: 인쇄 화면(.material-print-layer 안의 [data-print-page])을 붙이고 두 프레임 뒤 window.print() 를 부른다.
  'afterprint' 나 인쇄 미디어 해제 신호가 오면 인쇄 화면을 걷는다. 준비가 안 됐으면 안내(data-sonner-toast)만 띄운다.
- 한글: 파일을 받아 <a download> 로 내려 준다. 워크북이면 지원하지 않는다는 안내만 띄운다.
- '디자인 설정' 단추를 누르면 패널(aside[aria-label="디자인 설정"])이 열리고, 그 안의 스위치(role=switch, aria-label 이 이름)로 표지·정답지·해설지 등을 넣고 뺀다.
  스위치를 바꾸면 쪽을 다시 나누고(그동안 내보내기를 누르면 "페이지를 나누는 중이에요" 안내 뒤 끝나는 대로 인쇄를 연다) 설정을 저장하려 한다.
  문항을 불러오는 동안에는 자리 표시([data-slot="skeleton"])가 보이고, 다 불러오면 저장된 설정이 화면의 설정을 덮는다.
- 열기만 해도 선생님 계정에 쓰는 요청을 보낸다(최근 자료 표시, 설정 저장, 환영 크레딧, 사용 기록, 썸네일, 로그인 갱신).
  서버의 브라우저는 이것들을 막아야 한다. 가짜 서버는 이 화면이 보낸 요청을 world.web_requests 에 적어 둔다.
"""

from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

LOGIN_PAGE = '<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>로그인</title></head><body><h1>로그인</h1></body></html>'

PAGE = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>가짜 뚝딱 | 자료</title>
<style>
  body { font: 14px/1.5 sans-serif; margin: 0; }
  header { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; border-bottom: 1px solid #ddd; }
  [role=menu] { position: absolute; right: 16px; top: 52px; border: 1px solid #ccc; background: #fff; }
  [role=menuitem] { padding: 8px 14px; cursor: pointer; }
  aside { position: absolute; right: 0; top: 60px; width: 320px; border: 1px solid #ccc; background: #fff; padding: 8px; }
  aside label { display: flex; justify-content: space-between; padding: 4px 0; }
  [role=switch][aria-checked=true] { background: #1559ff; color: #fff; }
  #toasts { position: fixed; right: 12px; bottom: 12px; list-style: none; margin: 0; padding: 0; }
  @media screen { .material-print-layer { display: none; } }
</style></head><body>
<div id="root"><header><b id="title">불러오는 중</b><span id="actions"></span></header><main id="preview"><div data-slot="skeleton">불러오는 중</div></main></div>
<ol id="toasts"></ol>
<script>
const sheet = new URLSearchParams(location.search).get('sheet')
const key = 'sb-' + location.hostname.split('.')[0] + '-auth-token'
let session = null
try { session = JSON.parse(localStorage.getItem(key)) } catch (e) {}
const api = (path, init = {}) => fetch(path, { ...init, headers: { authorization: 'Bearer ' + session.access_token, apikey: 'stub-key', 'x-from-web': '1' } })
const el = (tag, text, attrs = {}) => { const e = document.createElement(tag); if (text != null) e.textContent = text; for (const k in attrs) e.setAttribute(k, attrs[k]); return e }
const toast = text => { const li = el('li', text, { 'data-sonner-toast': '' }); document.getElementById('toasts').append(li); setTimeout(() => li.remove(), 4000) }
const state = { ready: false, flowing: false, printWhenDone: false, sheet: null, items: [], printing: false, exporting: false,
  settings: { '표지': true, '목차': false, '간지': false, '머리말': true, '정답지': true, '해설지': false, '한글 파일에서 정답을 미주로': false, '난이도': true, '유형': true } }
const STORED = { coverEnabled: '표지', tocEnabled: '목차', dividerEnabled: '간지', headerEnabled: '머리말', showAnswerSheet: '정답지', showExplanationSheet: '해설지' }

function panel() {
  const old = document.querySelector('aside')
  if (old) return old.remove()
  const aside = el('aside', null, { 'aria-label': '디자인 설정' })
  for (const name of Object.keys(state.settings)) {
    if (state.sheet && state.sheet.type === 'workbook' && (name === '난이도' || name === '유형')) continue      // 워크북에는 없는 설정
    const line = el('label', name), sw = el('button', '', { role: 'switch', 'aria-label': name, 'aria-checked': String(state.settings[name]) })
    sw.onclick = () => {
      state.settings[name] = !state.settings[name]
      sw.setAttribute('aria-checked', String(state.settings[name]))
      api('/rest/v1/worksheet_sheets?id=eq.' + sheet, { method: 'PATCH', body: '{}' }).catch(() => {})      // 설정 자동 저장(서버의 브라우저에서는 막힌다)
      state.flowing = true                                                                                  // 쪽을 다시 나눈다
      setTimeout(() => { state.flowing = false; if (state.printWhenDone) { state.printWhenDone = false; startPrint() } }, 400)
    }
    line.append(sw)
    aside.append(line)
  }
  document.body.append(aside)
}
const WRITES = [['POST', '/rest/v1/user_preferences'], ['PATCH', '/rest/v1/worksheet_sheets?id=eq.' + sheet], ['POST', '/rest/v1/rpc/grant_welcome_credits'],
  ['POST', '/functions/v1/track-event'], ['POST', '/storage/v1/object/sheet-thumbnails/x.webp'], ['POST', '/auth/v1/token?grant_type=refresh_token']]

function menu() {
  const old = document.querySelector('[role=menu]')
  if (old) return
  const m = el('div', null, { role: 'menu' })
  const close = () => { m.style.pointerEvents = 'none'; setTimeout(() => m.remove(), 150) }      // 닫히는 동안 잠깐 남아 있다
  const pdf = el('div', 'PDF로 저장 · 인쇄', { role: 'menuitem' }), hwpx = el('div', '한글 파일로 저장 .hwpx', { role: 'menuitem' })
  pdf.onclick = () => { close(); exportPdf() }
  hwpx.onclick = () => { close(); exportHwpx() }
  m.append(pdf, hwpx)
  document.body.append(m)
  addEventListener('keydown', function esc(e) { if (e.key === 'Escape') { close(); removeEventListener('keydown', esc) } })
}

function text(item) {
  if (state.sheet.type === 'workbook') return (item.section_type || '') + ' ' + JSON.stringify(item.content || {}).slice(0, 200)
  return (item.display_order + 1) + '. ' + (item.instruction || '') + '\n' + (item.passage || '') + '\n' + (item.choices || []).map((c, i) => (i + 1) + ') ' + c).join('  ')
}

function printPages() {
  const pages = [], page = () => { const p = el('div', null, { 'data-print-page': '' }); pages.push(p); return p }
  const on = state.settings
  if (on['표지']) page().append(el('h1', state.sheet.title), el('p', '표지'))
  for (let i = 0; i < state.items.length; i += 6) {
    const p = page()
    if (on['머리말']) p.append(el('p', state.sheet.title + ' · 머리말'))
    for (const item of state.items.slice(i, i + 6)) p.append(el('p', text(item)))
  }
  if (state.sheet.type !== 'workbook' && on['정답지']) {
    const p = page()
    p.append(el('h2', '정답'))
    for (const item of state.items) p.append(el('span', (item.display_order + 1) + ': ' + (item.answer || '') + '  '))
  }
  if (state.sheet.type !== 'workbook' && on['해설지']) {
    const p = page()
    p.append(el('h2', '해설'))
    for (const item of state.items) p.append(el('p', (item.display_order + 1) + '. 해설'))
  }
  return pages
}

function exportPdf() {
  api('/functions/v1/track-event', { method: 'POST', body: '{"event":"material_export_click","format":"pdf"}' }).catch(() => {})
  if (!state.ready) return toast('미리보기를 준비하고 있어요. 잠시 후 다시 시도해주세요')
  if (!state.items.length) return toast('내보낼 문제가 없어요')
  if (state.flowing) { toast('페이지를 나누는 중이에요. 끝나면 바로 인쇄 창을 열게요'); state.printWhenDone = true; return }
  startPrint()
}

function startPrint() {
  if (state.printing) return
  state.printing = true
  const layer = el('div', null, { class: 'material-print-layer' })
  layer.append(el('style', '@media print { @page { size: 210mm 297mm; margin: 0; } html, body { margin: 0 !important; padding: 0 !important; } ' +
    'body > *:not(.material-print-layer) { display: none !important; } .material-print-layer { display: block; } ' +
    '.material-print-layer [data-print-page] { width: 210mm; height: 297mm; overflow: hidden; break-after: page; box-sizing: border-box; padding: 20mm; white-space: pre-wrap; } }'))
  layer.append(...printPages())
  document.body.append(layer)
  const media = matchMedia('print')
  const finish = () => { if (!state.printing) return; state.printing = false; layer.remove(); removeEventListener('afterprint', finish); media.removeEventListener('change', onMedia) }
  const onMedia = e => { if (!e.matches) finish() }
  addEventListener('afterprint', finish)
  media.addEventListener('change', onMedia)
  requestAnimationFrame(() => requestAnimationFrame(() => { window.print(); if (state.printing) setTimeout(finish, 60000) }))
}

async function exportHwpx() {
  api('/functions/v1/track-event', { method: 'POST', body: '{"event":"material_export_click","format":"hwpx"}' }).catch(() => {})
  if (state.sheet && state.sheet.type === 'workbook') return toast('워크북은 아직 한글(.hwpx) 내보내기를 지원하지 않아요')
  if (!state.ready) return toast('아직 문제를 불러오는 중이에요. 잠시 후 다시 시도해주세요')
  if (!state.items.length) return toast('내보낼 문제가 없어요')
  if (state.exporting) return
  state.exporting = true
  try {
    const r = await api('/fake-web/hwpx?sheet=' + sheet + '&answers=' + (state.settings['정답지'] ? 1 : 0) + '&explanations=' + (state.settings['해설지'] ? 1 : 0))
    if (!r.ok) throw new Error('fetch')
    const a = el('a', null, { href: URL.createObjectURL(await r.blob()), download: decodeURIComponent(r.headers.get('x-filename')), style: 'display:none' })
    document.body.append(a)
    a.click()
    a.remove()
    toast('한글 파일로 내보냈어요')
  } catch (e) {
    toast('한글 파일로 내보내지 못했어요. 다시 시도해주세요.')
  } finally {
    state.exporting = false
  }
}

async function boot() {
  if (!session || !session.access_token) return location.replace('/login')
  if (matchMedia('(max-width: 767px)').matches) { document.getElementById('title').textContent = 'PC 에서 열어 주세요'; return }
  for (const [method, path] of WRITES) api(path, { method, body: '{}' }).catch(() => {})
  const r = await api('/rest/v1/worksheet_sheets?id=eq.' + sheet)
  if (r.status === 401) return location.replace('/login')
  const button = el('button', '내보내기', { 'data-coachmark': 'export-button' }), design = el('button', '디자인 설정')
  button.onclick = menu
  design.onclick = panel
  document.getElementById('actions').append(design, button)
  state.sheet = (await r.json())[0]
  if (!state.sheet) { document.getElementById('preview').textContent = '삭제됐거나 주소가 잘못됐어요. 대시보드에서 자료를 다시 열어주세요.'; return }
  const table = state.sheet.type === 'workbook' ? 'workbook_items' : 'worksheet_sheet_items'
  const items = await (await api('/rest/v1/' + table + '?sheet_id=eq.' + sheet)).json()
  state.items = items.sort((a, b) => a.display_order - b.display_order)
  await new Promise(done => setTimeout(done, __READY_MS__))      // 문항을 불러와 쪽을 나누는 동안에는 내보내기가 안 된다
  const saved = (state.sheet.material_settings || {}).view || {}      // 저장된 설정이 이제 도착해 화면의 설정을 덮는다
  for (const key in STORED) if (typeof saved[key] === 'boolean') state.settings[STORED[key]] = saved[key]
  const open = document.querySelector('aside')
  if (open) { open.remove(); panel() }
  document.getElementById('title').textContent = state.sheet.title
  document.getElementById('preview').textContent = state.items.length + '문제'
  state.ready = true
}
boot()
</script></body></html>"""


def page(ready_ms: int) -> str:
    return PAGE.replace("__READY_MS__", str(int(ready_ms)))


def hwpx(title: str, lines: list[str], answers: bool = False, explanations: bool = False) -> bytes:
    """한글 파일의 뼈대(압축 구조와 본문 XML)만 갖춘 파일. 진짜 뚝딱은 틀 파일에 문항을 채워 만든다. 정답지와 해설지를 켜면 한 문단씩 더 붙는다."""
    lines = [title, *lines, *(["정답"] if answers else []), *(["해설"] if explanations else [])]
    paragraphs = "".join(f"<hp:p><hp:run><hp:t>{escape(line)}</hp:t></hp:run></hp:p>" for line in lines)
    files = {
        "version.xml": '<?xml version="1.0" encoding="UTF-8"?><hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" major="5" minor="1"/>',
        "META-INF/container.xml": '<?xml version="1.0" encoding="UTF-8"?><ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container">'
                                  '<ocf:rootfiles><ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/></ocf:rootfiles></ocf:container>',
        "Contents/content.hpf": '<?xml version="1.0" encoding="UTF-8"?><opf:package xmlns:opf="http://www.idpf.org/2007/opf/"><opf:metadata>'
                                f"<opf:title>{escape(title)}</opf:title></opf:metadata></opf:package>",
        "Contents/header.xml": '<?xml version="1.0" encoding="UTF-8"?><hh:head xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" version="1.4"/>',
        "Contents/section0.xml": '<?xml version="1.0" encoding="UTF-8"?><hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
                                 f'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">{paragraphs}</hs:sec>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip", compress_type=zipfile.ZIP_STORED)      # 맨 앞에, 압축하지 않고
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()
