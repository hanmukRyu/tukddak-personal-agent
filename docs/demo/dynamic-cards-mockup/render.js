/* 목업의 화면. data.js 의 값을 읽어 그린다.
   - drawCard: 도구(show_card)가 받은 인자 하나를 카드 한 장으로 그린다. 카드는 모두 이 함수가 그린다.
   - check: 그 인자가 도구의 인자 규칙(MOCK.CARD_TOOL.parameters)에 맞는지 본다. 맞지 않는 카드는 빨간 글로 보인다.
   - 나머지는 대화 틀(말풍선, 다음 말 보내기)과 페이지를 채우는 코드다. */
(() => {
  const M = window.MOCK

  // ---------------------------------------------------------------- 작은 도구
  const el = (tag, cls, kids) => {
    const e = document.createElement(tag)
    if (cls) e.className = cls
    for (const k of [].concat(kids ?? [])) if (k != null && k !== false) e.append(k)
    return e
  }
  // 그림은 앱의 것(frontend/src/ui.tsx 의 ICONS)을 옮겼다.
  const S = 'fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"'
  const ICONS = {
    menu: `<path ${S} d="M6 9.5h12M6 14.5h12"/>`,
    close: `<path ${S} d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>`,
    send: `<path ${S} stroke-width="2.3" d="M12 18.5v-13M6.5 11 12 5.5 17.5 11"/>`,
    check: `<path ${S} stroke-width="2.3" d="M6.5 12.5l3.7 3.7 7.3-8"/>`,
    chevron: `<path ${S} d="M9.5 6l6 6-6 6"/>`,
    down: `<path ${S} d="M6.5 9.5l5.5 5.5 5.5-5.5"/>`,
    search: `<circle ${S} cx="11" cy="11" r="5.5"/><path ${S} d="M15.3 15.3 19 19"/>`,
    globe: `<circle ${S} cx="12" cy="12" r="8"/><path ${S} d="M4 12h16M12 4c2.5 2.3 3.5 5 3.5 8s-1 5.7-3.5 8c-2.5-2.3-3.5-5-3.5-8s1-5.7 3.5-8z"/>`,
    calendar: `<rect ${S} x="4.5" y="6" width="15" height="13.5" rx="3"/><path ${S} d="M4.5 10.5h15M8.5 4v3.5M15.5 4v3.5"/>`,
    note: `<rect ${S} x="5.5" y="4.5" width="13" height="15" rx="3"/><path ${S} d="M9 9.5h6M9 13h6M9 16.5h3"/>`,
    brain: `<path ${S} d="M12 5.5v13"/><path ${S} d="M12 7a3 3 0 0 0-5.6-1.2A3.2 3.2 0 0 0 4.5 11a3.3 3.3 0 0 0 1.3 5.2A3.2 3.2 0 0 0 12 17"/><path ${S} d="M12 7a3 3 0 0 1 5.6-1.2A3.2 3.2 0 0 1 19.5 11a3.3 3.3 0 0 1-1.3 5.2A3.2 3.2 0 0 1 12 17"/>`,
    bell: `<path ${S} d="M6.5 16.5V11a5.5 5.5 0 0 1 11 0v5.5l1.5 1.5h-14z"/><path ${S} d="M10 20a2.2 2.2 0 0 0 4 0"/>`,
    list: `<path ${S} d="M9 7h10M9 12h10M9 17h10M5 7h.01M5 12h.01M5 17h.01"/>`,
    sun: `<circle ${S} cx="12" cy="12" r="3.5"/><path ${S} d="M12 4v1.5M12 18.5V20M4 12h1.5M18.5 12H20M6.3 6.3l1.1 1.1M16.6 16.6l1.1 1.1M6.3 17.7l1.1-1.1M16.6 7.4l1.1-1.1"/>`,
    clip: `<path ${S} d="M18 11.5l-6.3 6.3a3.7 3.7 0 0 1-5.2-5.2l7-7a2.5 2.5 0 0 1 3.5 3.5l-6.8 6.8a1.2 1.2 0 0 1-1.7-1.7l6-6"/>`,
    pencil: `<path ${S} d="M5 19l1-4L15.5 5.5a2.1 2.1 0 0 1 3 3L9 18z"/><path ${S} d="M14 7l3 3"/>`,
    wrench: `<path ${S} d="M14.5 6.5a4 4 0 0 0-5.2 5.2L4.5 16.5l3 3 4.8-4.8a4 4 0 0 0 5.2-5.2l-2.6 2.6-2.4-.6-.6-2.4z"/>`,
  }
  const icon = (name, size = 22) => {
    const s = el('span', 'icon-wrap')
    s.innerHTML = `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] ?? ICONS.note}</svg>`
    return s.firstChild
  }
  // 캐릭터(말랑이)의 가만히 있는 모습. 앱의 그림(frontend/src/mascotRig.ts)에서 몸과 얼굴을 옮겼다.
  const BODY = 'M60 28C83 28 99 44 99 69 99 93 84 108 60 108S21 93 21 69C21 44 37 28 60 28z'
  const mascot = (size) => {
    const s = el('span', 'mascot')
    s.style.width = s.style.height = `${size}px`
    s.innerHTML = `<svg viewBox="0 0 120 120" aria-hidden="true">
      <path d="M60 31C60 22 61 15 63 9" fill="none" stroke="var(--c-deep)" stroke-width="4.2" stroke-linecap="round"/>
      <g transform="translate(63 9) rotate(12)"><rect x="-10" y="-11" width="20" height="12" rx="4.2" fill="var(--c-deep)"/><rect x="-10" y="-11" width="5.5" height="12" rx="2.6" fill="var(--c-bubble)"/><rect x="4.500" y="-11" width="5.5" height="12" rx="2.6" fill="var(--c-bubble)"/></g>
      <path d="${BODY}" fill="var(--c-main)"/>
      <ellipse cx="41" cy="45" rx="9" ry="4.6" fill="#fff" opacity=".78" transform="rotate(-36 41 45)"/>
      <g transform="translate(60 67)">
        <circle cx="-13" r="10.5" fill="#fff" fill-opacity=".3" stroke="#1d1d1f" stroke-width="2.3"/><circle cx="13" r="10.5" fill="#fff" fill-opacity=".3" stroke="#1d1d1f" stroke-width="2.3"/>
        <path d="M-2.6 -1.2q2.6-2.6 5.2 0" fill="none" stroke="#1d1d1f" stroke-width="2.3" stroke-linecap="round"/>
        <ellipse cx="-13" rx="3.5" ry="3.9" fill="#1d1d1f"/><ellipse cx="13" rx="3.5" ry="3.9" fill="#1d1d1f"/>
        <path d="M-5 13.5Q0 17 5 13.5" fill="none" stroke="#1d1d1f" stroke-width="2.2" stroke-linecap="round"/>
      </g></svg>`
    return s
  }

  // ---------------------------------------------------------------- 도구의 인자 규칙에 맞는지 보기
  // 인자 규칙에 쓰인 것만 본다: type, const, enum, required, properties, additionalProperties:false, items, minItems, maxItems, maxLength, minimum, anyOf.
  function check(schema, v, at = '카드') {
    if (schema.anyOf) {
      const tries = schema.anyOf.map((s) => check(s, v, at))
      if (tries.some((t) => !t.length)) return []
      // 종류(type 값)가 같은 갈래의 잘못만 알려 준다. 그래야 무엇이 틀렸는지 읽힌다.
      const same = schema.anyOf.findIndex((s) => s.properties?.type?.const === v?.type)
      return same >= 0 ? tries[same] : [`${at}: 알 수 없는 부품이다(${JSON.stringify(v?.type)})`]
    }
    const out = []
    if ('const' in schema) return v === schema.const ? [] : [`${at}: ${JSON.stringify(schema.const)} 이어야 한다`]
    const kind = Array.isArray(v) ? 'array' : Number.isInteger(v) ? 'integer' : typeof v
    if (schema.type && schema.type !== kind) return [`${at}: ${schema.type} 이어야 하는데 ${kind} 이다`]
    if (schema.enum && !schema.enum.includes(v)) out.push(`${at}: ${schema.enum.join(', ')} 가운데 하나여야 한다`)
    if (schema.maxLength != null && v.length > schema.maxLength) out.push(`${at}: ${schema.maxLength}자를 넘는다(${v.length}자)`)
    if (schema.minimum != null && v < schema.minimum) out.push(`${at}: ${schema.minimum} 이상이어야 한다`)
    if (kind === 'array') {
      if (schema.minItems != null && v.length < schema.minItems) out.push(`${at}: ${schema.minItems}개 이상이어야 한다`)
      if (schema.maxItems != null && v.length > schema.maxItems) out.push(`${at}: ${schema.maxItems}개를 넘는다(${v.length}개)`)
      if (schema.items) v.forEach((x, i) => out.push(...check(schema.items, x, `${at}[${i}]`)))
    }
    if (kind === 'object') {
      for (const k of schema.required ?? []) if (!(k in v)) out.push(`${at}: ${k} 가 없다`)
      for (const [k, x] of Object.entries(v)) {
        if (schema.properties?.[k]) out.push(...check(schema.properties[k], x, `${at}.${k}`))
        else if (schema.additionalProperties === false) out.push(`${at}: ${k} 는 받지 않는 값이다`)
      }
      // 규칙으로 적을 수 없어 서버가 따로 볼 것: 표의 줄마다 값의 수가 열의 수와 같다. columns 가 없으면 값은 줄마다 둘이다.
      if (v.type === 'table' && Array.isArray(v.rows)) {
        const n = Array.isArray(v.columns) ? v.columns.length : 2
        v.rows.forEach((r, i) => { if (Array.isArray(r) && r.length !== n) out.push(`${at}.rows[${i}]: 값이 ${r.length}개인데 열은 ${n}개다`) })
      }
    }
    return out
  }
  const checked = []      // 그린 카드마다 [제목, 잘못 목록]

  // ---------------------------------------------------------------- 카드 그리기
  let drill = 'inline'      // 눌러 보는 줄을 누르면: inline(그 자리에서 펼친다) | sheet(아래에서 창이 올라온다)
  const CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫'

  function drawBlock(b) {
    if (b.type === 'table') {
      const t = el('table', `dc-table cols-${b.rows[0].length}${b.columns ? '' : ' kv'}`)
      if (b.columns) t.append(el('thead', '', el('tr', '', b.columns.map((c) => el('th', '', c)))))
      t.append(el('tbody', '', b.rows.map((r) => el('tr', '', r.map((x, i) => el(i ? 'td' : 'th', x === '–' ? 'none' : '', x))))))
      return t
    }
    if (b.type === 'note') return el('p', 'dc-note', b.text)
    if (b.type === 'list') {
      const items = b.items.map((it, i) => el('li', '', [
        el('small', '', b.numbered ? `${i + 1}. ${it.title}` : it.title),
        it.text ? el('span', '', it.text) : null]))
      return more(el('ol', 'dc-list', items), items, b.show)
    }
    if (b.type === 'rows') {
      const items = b.items.map((it, i) => {
        const row = el('div', 'dc-row')
        const btn = el('button', 'dc-row-btn', [
          b.numbered ? el('i', 'dc-num', CIRCLED[i] ?? `${i + 1}`) : null,
          el('span', 'dc-row-text', [el('b', '', it.title), it.sub ? el('small', '', it.sub) : null]),
          it.value ? el('span', 'dc-value', it.value) : null,
          el('span', 'dc-chev', icon(drill === 'sheet' ? 'chevron' : 'down', 18)),
        ])
        btn.type = 'button'
        btn.setAttribute('aria-expanded', 'false')
        const detail = el('div', 'dc-detail', it.detail.map(drawBlock))
        detail.hidden = true
        btn.onclick = () => {
          if (drill === 'sheet') return openSheet(it)
          detail.hidden = !detail.hidden
          btn.setAttribute('aria-expanded', String(!detail.hidden))
          row.classList.toggle('open', !detail.hidden)
        }
        row.append(btn, detail)
        return row
      })
      return more(el('div', 'dc-rows', items), items, b.show)
    }
    return el('p', 'dc-bad', `알 수 없는 부품: ${b.type}`)
  }

  /** show 를 넘는 항목은 숨기고 "모두 보기" 버튼을 붙인다. 몇 개가 더 있는지는 화면이 센다(모델이 세지 않는다). */
  function more(box, items, show) {
    if (!show || items.length <= show) return box
    const rest = items.slice(show)
    rest.forEach((x) => { x.hidden = true })
    const btn = el('button', 'pill white block dc-more', `모두 보기 · ${rest.length}개 더`)
    btn.type = 'button'
    btn.onclick = () => {
      const open = rest[0].hidden
      rest.forEach((x) => { x.hidden = !open })
      btn.textContent = open ? '접기' : `모두 보기 · ${rest.length}개 더`
    }
    return el('div', 'dc-more-wrap', [box, btn])
  }

  /** 도구가 받은 인자 하나 → 카드 한 장. withJson 이면 카드 아래에 그 인자를 펼쳐 보는 버튼을 붙인다(목업에만 있는 것). */
  function drawCard(args, withJson = true) {
    const bad = check(M.CARD_TOOL.parameters, args)
    checked.push([args.title, bad])
    const card = el('div', 'card show-card', [
      el('div', 'card-title', [
        el('span', 'box', icon(args.icon ?? 'note', 20)),
        el('div', '', [el('b', '', args.title), args.summary ? el('small', 'muted', args.summary) : null]),
      ]),
      ...(args.blocks ?? []).map(drawBlock),
      bad.length ? el('p', 'dc-bad', `인자 규칙에 맞지 않는다: ${bad.join(' / ')}`) : null,
    ])
    if (!withJson) return card
    const pre = el('pre', 'json', JSON.stringify(args, null, 2))
    pre.hidden = true
    const btn = el('button', 'json-btn', '도구가 받은 값 보기')
    btn.type = 'button'
    btn.onclick = () => { pre.hidden = !pre.hidden; btn.textContent = pre.hidden ? '도구가 받은 값 보기' : '도구가 받은 값 접기' }
    return el('div', 'card-wrap', [card, btn, pre])
  }

  // ---------------------------------------------------------------- 아래에서 올라오는 창
  function openSheet(it) {
    closeSheet()
    const x = el('button', 'round-btn', icon('close'))
    x.type = 'button'
    x.setAttribute('aria-label', '닫기')
    x.onclick = closeSheet
    const sheet = el('div', 'sheet', [
      el('div', 'sheet-head', [el('div', '', [el('b', '', it.title), it.sub ? el('small', 'muted', it.sub) : null]), x]),
      el('div', 'sheet-body', it.detail.map(drawBlock)),
    ])
    sheet.setAttribute('role', 'dialog')
    sheet.setAttribute('aria-label', it.title)
    const back = el('div', 'sheet-back', sheet)
    back.onclick = (e) => { if (e.target === back) closeSheet() }
    document.body.append(back)
  }
  function closeSheet() { document.querySelector('.sheet-back')?.remove() }
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeSheet() })

  // ---------------------------------------------------------------- 대화 틀
  /** 지금도 있는 '한 일' 카드(일정 넣기, 메모 저장). 앱의 DoneCard 와 같은 모양이다. */
  function doneCard(d) {
    const detail = d.note ? el('div', 'card-detail md', d.note.split('\n').map((l) => el('div', '', l))) : null
    if (detail) detail.hidden = true
    const open = d.note ? el('button', 'pill black', '메모 보기') : null
    if (open) { open.type = 'button'; open.onclick = () => { detail.hidden = !detail.hidden; open.textContent = detail.hidden ? '메모 보기' : '접기' } }
    return el('div', 'card done-card', [
      el('div', 'card-title', [el('span', 'check', icon('check', 15)), el('b', '', d.title)]),
      d.name ? el('div', 'card-body', d.name) : null,
      d.rows ? el('dl', 'rows', d.rows.map(([k, v]) => el('div', '', [el('dt', '', k), el('dd', '', v)]))) : null,
      detail,
      el('div', 'card-actions', [el('button', 'pill white', '되돌리기'), open]),
    ])
  }
  const bubbles = (lines) => el('div', 'bubbles', lines.map((t) => el('div', 'bubble', t)))
  const userMsg = (t) => el('div', 'msg user', el('div', 'bubble', t.user))
  function assistantMsg(t) {
    return el('div', 'msg assistant', [
      t.tools ? el('div', 'tool-lines', t.tools.map((s) => el('div', '', [icon('check', 14), el('span', '', s)]))) : null,
      bubbles(t.say),
      t.cards || t.done ? el('div', 'cards', [...(t.cards ?? []).map((c) => drawCard(c)), t.done ? doneCard(t.done) : null]) : null,
      t.after ? bubbles(t.after) : null,
    ])
  }

  /** 휴대폰 화면 하나. play 이면 첫 말만 보이고, 보내기 버튼을 누를 때마다 다음 말이 나간다. */
  function phone(turns, { play = false, id } = {}) {
    const msgs = el('div', 'msgs')
    const draft = el('div', 'draft')
    const send = el('button', 'send', icon('send'))
    send.type = 'button'
    send.setAttribute('aria-label', '보내기')
    const box = el('div', 'phone', [
      el('div', 'top', [el('span', 'round-btn', icon('menu')), el('div', 'who', [el('span', 'face', mascot(44)), el('span', 'name-tag', '뚝딱')]), el('span', 'round-gap')]),
      msgs,
      el('div', 'composer', [draft, send]),
    ])
    if (id) box.id = id
    let shown = 0
    const put = (t) => { msgs.append(userMsg(t), assistantMsg(t)); shown += 1 }
    const sync = () => {
      const next = turns[shown]
      draft.textContent = play && next ? next.user : '메시지 보내기'
      draft.classList.toggle('empty', !(play && next))
      send.disabled = !(play && next)
      box.dataset.shown = String(shown)
      box.dispatchEvent(new CustomEvent('shown', { bubbles: true }))
    }
    const quick = matchMedia('(prefers-reduced-motion: reduce)').matches
    box.next = () => {
      const t = turns[shown]
      if (!t || box.dataset.busy) return
      if (quick) { put(t); sync(); return }
      box.dataset.busy = '1'
      const typing = el('div', 'msg assistant', el('div', 'bubble typing', [el('i'), el('i'), el('i')]))
      msgs.append(userMsg(t), typing)
      draft.textContent = '메시지 보내기'; draft.classList.add('empty'); send.disabled = true
      setTimeout(() => {
        const answer = assistantMsg(t)
        typing.replaceWith(answer)
        shown += 1
        delete box.dataset.busy
        sync()
        answer.previousSibling.scrollIntoView({ behavior: 'smooth', block: 'start' })      // 방금 보낸 말이 화면 위쪽에 오게
      }, 550)
    }
    box.all = () => { while (shown < turns.length) put(turns[shown]); sync() }
    box.reset = () => { msgs.replaceChildren(); shown = 0; put(turns[0]); sync() }
    send.onclick = box.next
    if (play) put(turns[0]); else turns.forEach(put)
    sync()
    return box
  }

  // ---------------------------------------------------------------- 페이지 채우기
  const $ = (id) => document.getElementById(id)

  function fill() {
    checked.length = 0
    closeSheet()

    // 장면 1: 카드를 붙인 뒤(보내기 버튼으로 진행)와 지금
    const after = phone(M.PICKLE_FLOW, { play: true, id: 'flow-after' })
    const step = el('span', 'step')
    const btn = (label, fn) => { const b = el('button', 'chip-btn', label); b.type = 'button'; b.onclick = fn; return b }
    const nextBtn = btn('다음 말 보내기', () => after.next())
    after.addEventListener('shown', () => {
      const n = Number(after.dataset.shown)
      step.textContent = `${n} / ${M.PICKLE_FLOW.length}번째 말까지`
      nextBtn.disabled = n >= M.PICKLE_FLOW.length
    })
    $('flow-after-slot').replaceChildren(after, el('div', 'controls', [nextBtn, btn('끝까지 보기', () => after.all()), btn('처음으로', () => after.reset()), step]))
    after.reset()
    $('flow-now-slot').replaceChildren(phone(M.PICKLE_FLOW_NOW, { id: 'flow-now' }))

    // 장면 2~5, 6~8
    const scene = (s, n) => el('article', 'scene', [
      el('header', '', [el('span', 'scene-num', `장면 ${n}`), s.side ? el('span', `side ${s.side === '수업' ? 'teach' : 'life'}`, s.side) : null, el('h3', '', s.title), el('p', '', s.why)]),
      phone(s.turns, { id: `scene-${s.id}` }),
    ])
    $('our-scenes').replaceChildren(...M.OUR_SCENES.map((s, i) => scene(s, i + 2)))
    $('text-scenes').replaceChildren(...M.TEXT_SCENES.map((s, i) => scene(s, i + 2 + M.OUR_SCENES.length)))

    // 부품 견본
    $('parts').replaceChildren(...M.PART_SAMPLES.map((p) => el('div', 'part', [
      el('div', 'part-text', [el('h3', '', p.part), el('code', '', p.field), el('p', '', p.use)]),
      el('div', 'part-sample', drawCard(p.card, false)),
    ])))

    // 인자 규칙
    $('tool-json').textContent = JSON.stringify(M.CARD_TOOL, null, 2)

    // 인자 규칙에 맞는지
    const bad = checked.filter(([, errs]) => errs.length)
    const v = $('verdict')
    v.className = bad.length ? 'verdict bad' : 'verdict ok'
    v.textContent = bad.length
      ? `카드 ${checked.length}장 가운데 ${bad.length}장이 인자 규칙에 맞지 않는다: ${bad.map(([t]) => t).join(', ')}`
      : `이 페이지의 카드 ${checked.length}장은 모두 아래 인자 규칙에 맞는 값 하나에서 그렸다.`
    v.dataset.cards = String(checked.length)
    v.dataset.bad = String(bad.length)
  }

  // 눌러 보는 줄을 누르면 무엇이 열리는지 고르는 버튼
  document.querySelectorAll('[data-drill]').forEach((b) => {
    b.onclick = () => {
      drill = b.dataset.drill
      document.querySelectorAll('[data-drill]').forEach((x) => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', String(x === b)) })
      fill()
    }
  })

  window.MOCK_UI = { check, drawCard }
  fill()
})()
