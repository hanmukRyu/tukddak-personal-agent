import { useState, type ReactNode } from 'react'
import { type Json } from './api'
import { Icon } from './ui'

/** 답의 내용을 담아 보여 주는 카드(도구 show_card, backend/app/showcard.py). 머리(그림, 제목, 한 줄)와 부품 한 개에서 네 개로 이루어진다.
 *  부품: 표(table), 목록(list), 눌러 보는 줄(rows), 덧붙이는 말(note). 서버가 인자 규칙에 맞는 값만 보낸다. 모양의 근거는 docs/demo/dynamic-cards-mockup/ 에 있다. */

const ICONS = ['note', 'list', 'calendar', 'search', 'globe', 'pencil', 'bell', 'sun', 'clip', 'brain']
const CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫'

/** show 를 넘는 항목은 접어 두고 "모두 보기"를 붙인다. 몇 개가 더 있는지는 화면이 센다(모델이 세지 않는다). */
function More({ items, show, wrap }: { items: ReactNode[]; show?: number; wrap: (shown: ReactNode[]) => ReactNode }) {
  const [all, setAll] = useState(false)
  if (!show || items.length <= show) return wrap(items)
  return (
    <div className="dc-more-wrap">
      {wrap(all ? items : items.slice(0, show))}
      <button type="button" className="pill white block dc-more" aria-expanded={all} onClick={() => setAll(!all)}>
        {all ? '접기' : `모두 보기 · ${items.length - show}개 더`}
      </button>
    </div>
  )
}

/** 눌러 보는 줄 하나. 누르면 그 자리에서 펼친다. */
function Row({ it, mark }: { it: Json; mark?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className={`dc-row ${open ? 'open' : ''}`}>
      <button type="button" className="dc-row-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
        {mark && <i className="dc-num">{mark}</i>}
        <span className="dc-row-text"><b>{it.title}</b>{it.sub && <small>{it.sub}</small>}</span>
        {it.value && <span className="dc-value">{it.value}</span>}
        <span className="dc-chev"><Icon name="down" size={18} /></span>
      </button>
      {open && <div className="dc-detail">{(it.detail as Json[]).map((b, i) => <Block key={i} b={b} />)}</div>}
    </div>
  )
}

function Block({ b }: { b: Json }) {
  if (b.type === 'table') {
    const rows = b.rows as string[][]
    return (
      <table className={`dc-table cols-${rows[0].length} ${b.columns ? '' : 'kv'}`}>
        {b.columns && <thead><tr>{(b.columns as string[]).map((c, i) => <th key={i} scope="col">{c}</th>)}</tr></thead>}
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((x, j) => (j ? <td key={j} className={x === '–' || x === '-' ? 'none' : ''}>{x}</td> : <th key={j} scope="row">{x}</th>))}</tr>
          ))}
        </tbody>
      </table>
    )
  }
  if (b.type === 'note') return <p className="dc-note">{b.text}</p>
  if (b.type === 'list') {
    // 이름 아래에 글이 있으면 이름은 작은 회색 머리로 놓고, 이름뿐이면 이름이 곧 본문이다(작은 회색으로 두면 목록 전체가 흐리게 보인다)
    const items = (b.items as Json[]).map((it, i) => {
      const title = b.numbered ? `${i + 1}. ${it.title}` : it.title
      return <li key={i}>{it.text ? <><small>{title}</small><span>{it.text}</span></> : <span>{title}</span>}</li>
    })
    return <More items={items} show={b.show} wrap={(shown) => <ol className="dc-list">{shown}</ol>} />
  }
  if (b.type === 'rows') {
    const items = (b.items as Json[]).map((it, i) => <Row key={i} it={it} mark={b.numbered ? CIRCLED[i] ?? `${i + 1}` : undefined} />)
    return <More items={items} show={b.show} wrap={(shown) => <div className="dc-rows">{shown}</div>} />
  }
  return null      // 이 화면이 모르는 부품(서버가 먼저 새 부품을 내보낸 경우)은 그리지 않는다
}

export function ShowCard({ c }: { c: Json }) {
  return (
    <div className="card show-card">
      <div className="card-title">
        <span className="box"><Icon name={ICONS.includes(c.icon) ? c.icon : 'note'} size={20} /></span>
        <div><b>{c.title}</b>{c.summary && <small className="muted">{c.summary}</small>}</div>
      </div>
      {((c.blocks as Json[]) ?? []).map((b, i) => <Block key={i} b={b} />)}
    </div>
  )
}
