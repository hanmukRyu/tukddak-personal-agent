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
  같은 패널에 글자 칸(표지 제목, 선생님 이름, 머리말, 바닥글 문구), 숫자 단추('글자 크기 줄이기/키우기'), 고르는 칸(단, 테마 색, 표지 디자인은 radiogroup, 용지는 combobox)이 있다.
  표지 칸들은 표지를 넣어야 나타나고, '제본용 여백'은 접혀 있는 '고급' 안에 있다. 워크북에는 단을 고르는 칸이 없다.
  동형모의고사 문제지(sheet.type 이 mock)에는 표지·목차·간지 칸이 없고 표지도 찍히지 않는다(뚝딱 웹 FirstMaterialDesignPanel 의 isSchoolMock).
  스위치를 바꾸면 쪽을 다시 나누고(그동안 내보내기를 누르면 "페이지를 나누는 중이에요" 안내 뒤 끝나는 대로 인쇄를 연다) 설정을 저장하려 한다.
  문항을 불러오는 동안에는 자리 표시([data-slot="skeleton"])가 보인다. 디자인 조회는 별개라 문항 뒤에 끝날 수도 있다.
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
<div id="root"><header><b id="title">불러오는 중</b><span id="actions"></span></header><section id="preview" aria-label="자료 미리보기"><div data-slot="skeleton">불러오는 중</div></section></div>
<ol id="toasts"></ol>
<script>
const sheet = new URLSearchParams(location.search).get('sheet')
const project = new URLSearchParams(location.search).get('project')
const key = 'sb-' + location.hostname.split('.')[0] + '-auth-token'
let session = null
try { session = JSON.parse(localStorage.getItem(key)) } catch (e) {}
const api = (path, init = {}) => fetch(path, { ...init, headers: { authorization: 'Bearer ' + session.access_token, apikey: 'stub-key', 'x-from-web': '1' } })
const el = (tag, text, attrs = {}) => { const e = document.createElement(tag); if (text != null) e.textContent = text; for (const k in attrs) e.setAttribute(k, attrs[k]); return e }
const toast = text => { const li = el('li', text, { 'data-sonner-toast': '' }); document.getElementById('toasts').append(li); setTimeout(() => li.remove(), 4000) }
const state = { ready: false, flowing: false, printWhenDone: false, sheet: null, items: [], printing: false, exporting: false,
  settings: { '표지': true, '목차': false, '간지': false, '머리말': true, '정답지': true, '해설지': true, '한글 파일에서 정답을 미주로': false, '난이도': true, '유형': true,
    '제본용 여백': false },
  values: { '표지 제목': '', '표지 부제': '', '선생님 이름': '', '표지 학교명': '', '머리말 왼쪽': '', '머리말 오른쪽': '', '바닥글 문구': '' },
  numbers: { '글자 크기': 10, '줄 간격': 1.25 }, choices: { '단': '2단', '용지': 'A4', '테마 색': '블루', '표지 디자인': '기본형' }, advanced: false }
const STORED = { coverEnabled: '표지', tocEnabled: '목차', dividerEnabled: '간지', headerEnabled: '머리말', showAnswerSheet: '정답지', showExplanationSheet: '해설지',
  hwpxAnswerEndnotes: '한글 파일에서 정답을 미주로' }
const COVER_NAMES = { photo: '인물형', graphic: '그래픽형', basic: '기본형' }
const photo = () => el('img', null, { src: state.photo, alt: '', style: 'position:absolute; top:100px' })

function saveDesign() {
  const view = { ...state.savedView, fontSize: state.numbers['글자 크기'] }
  for (const key in STORED) view[key] = state.settings[STORED[key]]
  api('/rest/v1/worksheet_sheets?id=eq.' + sheet, { method: 'PATCH', body: JSON.stringify({ material_settings: { view } }) }).catch(() => {})
}

let autosave
function changed() {      // 설정이 바뀌면 저장하려 하고(서버의 브라우저에서는 막힌다) 쪽을 다시 나눈다
  if (state.designReady) {
    clearTimeout(autosave)
    autosave = setTimeout(saveDesign, 150)
  }
  state.flowing = true
  setTimeout(() => { state.flowing = false; if (state.printWhenDone) { state.printWhenDone = false; startPrint() } }, 400)
}

function panel() {
  const old = document.querySelector('aside')
  if (old) return old.remove()
  const aside = el('aside', null, { 'aria-label': '디자인 설정' })
  document.body.append(aside)
  render(aside)
}

function render(aside) {
  aside.replaceChildren()
  const workbook = state.sheet && state.sheet.type === 'workbook'
  const toggle = (name, disabled = false) => {
    const line = el('label', name), sw = el('button', '', { role: 'switch', 'aria-label': name, 'aria-checked': String(state.settings[name]) })
    sw.disabled = disabled
    sw.onclick = () => { state.settings[name] = !state.settings[name]; changed(); render(aside) }      // 표지를 넣으면 표지 칸들이 나타난다
    line.append(sw)
    aside.append(line)
  }
  const field = (name, tag) => {
    const input = el(tag, null, { 'aria-label': name, placeholder: name })
    input.value = state.values[name]
    input.oninput = () => { state.values[name] = input.value; changed() }
    aside.append(input)
  }
  const stepper = (name, step, digits) => {
    const line = el('div'), box = el('span'), down = el('button', '−', { 'aria-label': name + ' 줄이기' }), up = el('button', '+', { 'aria-label': name + ' 키우기' })
    const move = d => { state.numbers[name] = Math.round((state.numbers[name] + step * d) * 100) / 100; changed(); render(aside) }
    down.onclick = () => move(-1)
    up.onclick = () => move(1)
    box.append(down, el('span', state.numbers[name].toFixed(digits)), up)
    line.append(el('span', name), box)
    aside.append(line)
  }
  const radios = (name, options, named) => {
    const group = el('div', null, { role: 'radiogroup', 'aria-label': name })
    for (const option of options) {
      const r = el('button', named ? '' : option, { role: 'radio', 'aria-checked': String(state.choices[name] === option), ...(named ? { 'aria-label': option } : {}) })
      r.onclick = () => { state.choices[name] = option; changed(); render(aside) }
      group.append(r)
    }
    aside.append(group)
  }
  for (const name of ['난이도', '유형']) if (!workbook) toggle(name)      // 워크북에는 없는 설정
  stepper('글자 크기', 0.5, 1)
  stepper('줄 간격', 0.05, 2)
  if (!workbook) radios('단', ['1단', '2단', '모의고사형', '교재형'])       // 워크북은 판형을 고르지 않는다
  const paper = el('button', state.choices['용지'], { role: 'combobox', 'aria-label': '용지' })
  paper.onclick = () => {
    const list = el('div', null, { role: 'listbox' })
    for (const size of ['A4', 'B4']) {
      const option = el('div', size, { role: 'option' })
      option.onclick = () => { state.choices['용지'] = size; list.remove(); changed(); render(aside) }
      list.append(option)
    }
    document.body.append(list)
  }
  aside.append(paper)
  const mock = state.sheet && state.sheet.type === 'mock'
  if (!mock) for (const name of ['표지', '목차', '간지']) toggle(name)
  radios('테마 색', ['블루', '흑백', '오렌지', '그린'], true)
  if (!mock && state.settings['표지']) {
    radios('표지 디자인', ['인물형', '그래픽형', '기본형'])
    field('표지 제목', 'textarea'); field('표지 부제', 'textarea'); field('선생님 이름', 'input'); field('표지 학교명', 'input')
  }
  toggle('머리말')
  if (state.settings['머리말']) { field('머리말 왼쪽', 'input'); field('머리말 오른쪽', 'input') }
  field('바닥글 문구', 'input')
  for (const name of ['정답지', '해설지']) toggle(name)
  toggle('한글 파일에서 정답을 미주로', !state.settings['정답지'] && !state.settings['해설지'])
  const more = el('button', '고급')
  more.onclick = () => { state.advanced = !state.advanced; render(aside) }
  aside.append(more)
  if (state.advanced) toggle('제본용 여백')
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
  const on = state.settings, v = state.values
  if (on['표지']) {
    const p = page()
    p.append(el('h1', v['표지 제목'] || state.sheet.title), el('p', '표지 ' + state.choices['표지 디자인'] + ' ' + v['선생님 이름']))
    if (state.choices['표지 디자인'] === '인물형' && state.photo) p.append(photo())
  }
  // 한 쪽에 들어가는 문항 수: 2단이면 6, 1단이면 3. 글자가 12pt 이상이면 둘씩 덜 들어간다
  const per = Math.max(1, (state.choices['단'] === '1단' ? 3 : 6) - (state.numbers['글자 크기'] >= 12 ? 2 : 0))
  for (let i = 0; i < state.items.length; i += per) {
    const p = page()
    if (on['머리말']) p.append(el('p', (v['머리말 왼쪽'] || state.sheet.title) + ' · 머리말 · ' + v['머리말 오른쪽']))
    for (const item of state.items.slice(i, i + per)) p.append(el('p', text(item)))
    if (v['바닥글 문구']) p.append(el('p', v['바닥글 문구']))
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
  const [w, h] = state.choices['용지'] === 'B4' ? [257, 364] : [210, 297]
  layer.append(el('style', '@media print { @page { size: ' + w + 'mm ' + h + 'mm; margin: 0; } html, body { margin: 0 !important; padding: 0 !important; } ' +
    'body > *:not(.material-print-layer) { display: none !important; } .material-print-layer { display: block; } ' +
    '.material-print-layer [data-print-page] { width: ' + w + 'mm; height: ' + h + 'mm; overflow: hidden; break-after: page; box-sizing: border-box; padding: 20mm; white-space: pre-wrap; } }'))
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
    const answers = state.settings['정답지']
    // The actual writer drops the trailing section without answers;
    // inline endnotes retain the selected explanation instead.
    const explanations = state.settings['해설지'] && (answers || state.settings['한글 파일에서 정답을 미주로'])
    const r = await api('/fake-web/hwpx?sheet=' + sheet + '&answers=' + (answers ? 1 : 0) + '&explanations=' + (explanations ? 1 : 0))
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

async function loadDesign() {
  const rows = async (path) => {
    const r = await api(path)
    if (!r.ok) throw new Error('settings')
    return await r.json()
  }
  try {
    const prefs = await rows('/rest/v1/user_preferences?select=key,value&user_id=eq.' + session.user.id)
    await rows('/rest/v1/projects?select=id,title,school,school_id,grade&id=eq.' + project + '&deleted_at=is.null')
    let saved = (await rows('/rest/v1/worksheet_sheets?select=material_settings&id=eq.' + sheet))[0].material_settings
    const inherit = saved == null
    if (inherit) {
      saved = prefs.find(row => row.key === 'material_memory:recent')?.value ??
        (await rows('/rest/v1/worksheet_sheets?select=material_settings&project_id=eq.' + project +
          '&id=neq.' + sheet + '&deleted_at=is.null&material_settings=not.is.null&order=created_at.desc&limit=1'))[0]?.material_settings
    }
    await new Promise(done => setTimeout(done, __COMMIT_MS__))
    const view = saved?.view || {}
    for (const key in STORED) if (typeof view[key] === 'boolean') state.settings[STORED[key]] = view[key]
    if (state.sheet.type === 'mock') state.settings['표지'] = false
    if (typeof view.headerEnabled !== 'boolean') state.settings['머리말'] = true
    if (typeof view.fontSize === 'number') state.numbers['글자 크기'] = view.fontSize
    if (view.coverTemplate) state.choices['표지 디자인'] = COVER_NAMES[view.coverTemplate]
    state.savedView = view
    state.designReady = true
    const open = document.querySelector('aside')
    if (open) { open.remove(); panel() }
    if (inherit) setTimeout(saveDesign, 150)
    if (view.coverPhotoPath) {
      const r = await api('/storage/v1/object/sign/uploads/' + view.coverPhotoPath, { method: 'POST', body: '{"expiresIn":3600}' })
      if (r.ok) {
        state.photo = '/storage/v1' + (await r.json()).signedURL
        document.getElementById('preview').append(photo())
      }
    }
  } catch (e) {
    document.getElementById('preview').append(el('p', '설정을 확인하지 못해 변경 내용을 저장하지 않고 있어요.', { role: 'alert' }))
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
  if (state.sheet && state.sheet.type === 'mock') state.settings['표지'] = false
  if (!state.sheet) { document.getElementById('preview').textContent = '삭제됐거나 주소가 잘못됐어요. 대시보드에서 자료를 다시 열어주세요.'; return }
  const table = state.sheet.type === 'workbook' ? 'workbook_items' : 'worksheet_sheet_items'
  const items = await (await api('/rest/v1/' + table + '?sheet_id=eq.' + sheet)).json()
  state.items = items.sort((a, b) => a.display_order - b.display_order)
  await new Promise(done => setTimeout(done, __READY_MS__))      // 문항을 불러와 쪽을 나누는 동안에는 내보내기가 안 된다
  document.getElementById('title').textContent = state.sheet.title
  document.getElementById('preview').textContent = state.items.length + '문제'
  state.ready = true
  await loadDesign()
}
boot()
</script></body></html>"""


def page(ready_ms: int, commit_ms: int = 0) -> str:
    return PAGE.replace("__READY_MS__", str(int(ready_ms))).replace("__COMMIT_MS__", str(int(commit_ms)))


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
