/** 둘러보기: 비서가 먼저 건네는 제안, 이 선생님이 지금 해 볼 만한 일, 그리고 맡겨 볼 만한 일의 예시. */
import { useEffect, useRef, useState } from 'react'
import { send, type Json } from './api'
import { usePoll } from './hooks'
import { Empty, Icon, Markdown, Rows } from './ui'

const CATEGORY_EMOJI: Record<string, string> = { follow_up: '💬', preparation: '🎒', schedule_conflict: '⏰', deadline: '📌', goal: '🎯', idea: '💡', material: '📝' }

/** 지금 해 볼 만한 일: 첫 화면의 버튼과 같은 줄을 서버가 같은 조건으로 골라 준다(/api/explore/offers. 선생님의 뚝딱 상태, 확인해 둔 범위와 크레딧, 일정).
 *  text 는 누르면 선생님의 말로 그대로 보내지는 부탁이고, body 는 뚝딱의 한마디나 누르면 일어나는 일이다. */
type Offer = { type: string; text: string; body: string; hint: string }
const OFFER_EMOJI: Record<string, string> = { variant: '📝', workbook: '📒', setup: '🏫', receive: '📥', schedule: '📅', routine: '☀️', lookup: '🔎' }

/** 누구에게나 같은 예시. 선생님이 어디까지 도움을 필요로 할지 미리 알 수 없어 그대로 둔다. 다만 이 선생님의 상태에서 나온 것들 뒤에 놓는다. */
const IDEAS: { emoji: string; title: string; body: string; prompt: string }[] = [
  { emoji: '📅', title: '일정을 대신 잡아 드릴 수 있어요.', body: '말씀만 하시면 캘린더에 넣고, 겹치는 일정이 있으면 먼저 알려 드려요. 치과부터 잡아 볼까요?', prompt: '내일 오후 3시에 치과 잡아줘' },
  { emoji: '🔎', title: '숙소나 물건을 찾아서 견줘 드릴 수 있어요.', body: '조건을 주시면 여러 곳을 읽고 후보를 추려 드려요. 제주 숙소로 한번 해 볼까요?', prompt: '다음 달 제주 2박 3일 숙소 후보 조사해 줘. 조용한 곳, 1박 20만 원 이하' },
  { emoji: '☀️', title: '매일 아침 그날 일정을 정리해 드릴 수 있어요.', body: '정한 시각에 오늘 일정과 챙길 점을 보내 드려요. 아침 8시로 켜 둘까요?', prompt: '매일 아침 8시에 그날 일정 브리핑 해 줘' },
  { emoji: '🛒', title: '레시피로 장보기 목록을 만들어 드릴 수 있어요.', body: '레시피 주소를 주시면 재료를 뽑아 메모에 정리해 둬요. 순두부찌개로 해 볼까요?', prompt: `이 레시피로 장보기 목록 만들어 줘: ${location.origin}/demo/pages/recipe` },
  { emoji: '🏃', title: '세워 둔 목표를 같이 챙겨 드릴 수 있어요.', body: '목표를 말씀해 주시면 기억해 뒀다가 중간중간 어떻게 되어 가는지 여쭤볼게요.', prompt: '올해 안에 10km 마라톤 완주가 목표야' },
]

export function Explore({ cards, reload, onAsk, onOpenThread }: { cards: Json[]; reload: () => void; onAsk: (prompt: string) => void; onOpenThread: (id: number) => void }) {
  const [openId, setOpenId] = useState<number | null>(null)
  const [looking, setLooking] = useState(false)
  const [showOld, setShowOld] = useState(false)
  const fresh = cards.filter((c) => c.status === 'new')
  const old = cards.filter((c) => c.status !== 'new')
  const [starting, setStarting] = useState<number | null>(null)
  // 화면을 열 때, 제안이 달라질 때(맡겼다, 넘겼다, 새 제안이 왔다), 그리고 30초마다 다시 읽는다. 권유는 일정과 뚝딱의 상태에서 나오고,
  // 뒤에서 확인이 끝나면 달라지기 때문이다(열어 둔 화면에 낡은 권유가 남지 않게). cards 는 3초마다 새 배열로 오므로 배열이 아니라 내용으로 가른다.
  // 읽기만 하고 '보였다'로 세지 않는다.
  const [offered, reloadOffers] = usePoll<{ items: Offer[] }>('/api/explore/offers', 30000, { items: [] })
  const offers = offered.items ?? []
  const cardsKey = cards.map((c) => `${c.id}:${c.status}`).join(',')
  const cardsSeen = useRef(cardsKey)
  useEffect(() => {
    if (cardsSeen.current === cardsKey) return
    cardsSeen.current = cardsKey
    reloadOffers()
  }, [cardsKey, reloadOffers])
  const act = (id: number, a: string) => send(`/api/cards/${id}/${a}`).then(reload)
  /** 자료 만들기 제안의 '만들기'. 이 버튼이 곧 승인이고, 진행과 결과는 새로 열린 대화에 남는다.
   *  동형모의고사 제안은 권하기만 한다: 누르면 대화가 열리고 확인 카드가 뜬다(크레딧은 그 카드의 '만들기'로만 나간다). */
  const make = async (id: number) => {
    setStarting(id)
    try {
      const r = await send(`/api/cards/${id}/accept`)
      reload()
      if (r.generation?.thread_id) onOpenThread(r.generation.thread_id)
    } finally { setStarting(null) }
  }
  const look = async () => {
    setLooking(true)
    await send('/api/cards/generate').catch(() => {})
    for (const ms of [4000, 9000, 15000, 25000]) setTimeout(reload, ms)
    setTimeout(() => setLooking(false), 25000)
  }
  return (
    <div className="page explore">
      <div className="page-head">
        <h1>둘러보기</h1>
        <button type="button" className="chip-btn" disabled={looking} onClick={look}><Icon name="refresh" size={15} />{looking ? '살펴보는 중…' : '지금 살펴보기'}</button>
      </div>
      {fresh.length === 0 && (looking || offers.length === 0) && (
        <Empty>{looking ? '일정과 기억을 살펴보고 있어요. 조금만 기다려 주세요.' : '지금은 먼저 건넬 일이 없어요. 대화를 나누다 보면 챙길 일이 여기 모여요.'}</Empty>
      )}
      <ul className="suggest">
        {fresh.map((c) => {
          const open = openId === c.id
          return (
            <li key={c.id} className={open ? 'open' : ''}>
              <button type="button" className="suggest-main" onClick={() => setOpenId(open ? null : c.id)}>
                <span className="emoji">{c.emoji || CATEGORY_EMOJI[c.category] || '✨'}</span>
                <span className="text"><b>{c.title}</b><span>{c.body}</span></span>
              </button>
              {open && (
                <div className="suggest-more">
                  {c.detail && <div className="card"><div className="card-title"><span className="box"><Icon name="globe" size={18} /></span><b>미리 찾아봤어요</b></div><div className="card-detail"><Markdown>{c.detail}</Markdown></div></div>}
                  {c.action ? (
                    // 자료 만들기 제안: 제안 카드가 곧 확인 카드다. 크레딧과 남는 크레딧은 서버가 계산한 값이다.
                    <div className="card approval pending">
                      <div className="card-title"><span className="q">?</span><b>{c.action.ask}</b></div>
                      <Rows rows={c.action.rows} />
                      {c.action.note && <small className="muted">{c.action.note}</small>}
                      <div className="card-actions">
                        <button type="button" className="pill white" disabled={starting !== null} onClick={() => act(c.id, 'dismiss')}>괜찮아요</button>
                        <button type="button" className="pill black" disabled={starting !== null} onClick={() => make(c.id)}>{starting === c.id ? (c.action.button ? '여는 중…' : '시작하는 중…') : c.action.button ?? '만들기'}</button>
                      </div>
                    </div>
                  ) : (
                    <div className="card-actions">
                      <button type="button" className="pill white" onClick={() => act(c.id, 'dismiss')}>괜찮아요</button>
                      <button type="button" className="pill black" onClick={() => { act(c.id, 'accept'); if (c.suggested_prompt) onAsk(c.suggested_prompt) }}>좋아요, 해 주세요</button>
                    </div>
                  )}
                  <button type="button" className="text-btn" onClick={() => act(c.id, 'stop')}>이런 제안은 그만 받을게요</button>
                </div>
              )}
            </li>
          )
        })}
      </ul>

      {offers.length > 0 && (
        <>
          <h3 className="section">지금 해 볼 만한 일</h3>
          <ul className="suggest offers">
            {offers.map((o) => (
              <li key={o.text}>
                <button type="button" className="suggest-main" onClick={() => onAsk(o.text)}>
                  <span className="emoji">{OFFER_EMOJI[o.type] ?? '✨'}</span>
                  <span className="text"><b>{o.text}</b><span>{o.hint ? `${o.hint} · ${o.body}` : o.body}</span></span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <h3 className="section">이런 일도 맡겨 보세요</h3>
      <ul className="suggest">
        {IDEAS.filter((i) => !offers.some((o) => o.text === i.prompt)).map((i) => (      // 위에서 같은 부탁을 이미 권했으면(아침 브리핑) 되풀이하지 않는다
          <li key={i.title}>
            <button type="button" className="suggest-main" onClick={() => onAsk(i.prompt)}>
              <span className="emoji">{i.emoji}</span>
              <span className="text"><b>{i.title}</b><span>{i.body}</span></span>
            </button>
          </li>
        ))}
      </ul>

      {old.length > 0 && (
        <>
          <button type="button" className="text-btn section" onClick={() => setShowOld(!showOld)}>지난 제안 {old.length}개 {showOld ? '접기' : '보기'}</button>
          {showOld && (
            <ul className="suggest old">
              {old.map((c) => (
                <li key={c.id}>
                  <div className="suggest-main">
                    <span className="emoji">{c.emoji || CATEGORY_EMOJI[c.category] || '✨'}</span>
                    <span className="text"><b>{c.title}</b><span>{{ accepted: '맡기셨어요', dismissed: '넘기셨어요', stopped: '이런 제안은 그만 받기로 하셨어요' }[c.status as string] ?? ''}</span></span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}
