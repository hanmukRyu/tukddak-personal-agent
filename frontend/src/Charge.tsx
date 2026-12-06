/** 크레딧 충전: 대화 속 카드(모자랄 때, 충전하고 싶다고 했을 때, 충전한 뒤), 팩을 고르는 시트, 토스 결제 화면, 결제를 마치고 돌아왔을 때의 승인.
    금액과 주문 번호는 서버가 정한다(app/credits.py). 화면은 받은 값으로 토스 결제위젯을 띄우고, 돌아온 값을 그대로 서버에 넘긴다. */
import { useEffect, useRef, useState } from 'react'
import { loadTossPayments } from '@tosspayments/tosspayments-sdk'
import { get, send, type Json } from './api'
import { Icon, Rows } from './ui'
import { hold, useHold } from './fresh'

// 충전 시트는 앱 틀에 하나만 있다(ChargeHost). 카드는 열어 달라고만 한다. 카드 안에 두면 채팅을 다시 읽어 카드가 새로 그려질 때 결제 화면이 닫힌다.
let openSheet: ((short: number) => void) | null = null
const openCharge = (short: number) => openSheet?.(short)

export function ChargeHost() {
  const [short, setShort] = useState<number | null>(null)
  useHold(short != null)      // 충전 시트와 결제 화면이 떠 있는 동안에는 화면을 새로 고치지 않는다(만든 주문과 고른 결제수단이 화면에만 있다)
  useEffect(() => {
    openSheet = setShort
    return () => { openSheet = null }
  }, [])
  return short == null ? null : <ChargeSheet short={short} onClose={() => setShort(null)} />
}

const num = (n: number) => Number(n).toLocaleString()
const won = (n: number) => `${num(n)}원`

/** 크레딧이 모자랄 때의 안내: 부탁한 자료에 필요한 크레딧과 지금 잔액, 그리고 충전하는 길.
    줄여서 만들 수 있으면 이 카드 바로 아래에 줄인 구성의 확인 카드가 붙는다(서버가 계산한 것이다. app/generation.py 의 short).
    이 앱에서 충전할 수 없으면(c.charge 가 false) 단추 없이 뚝딱 웹을 안내한다. */
export function CreditShortCard({ c }: { c: Json }) {
  const rows: [string, string][] = [...(c.asked ? [['부탁하신 자료', String(c.asked)] as [string, string]] : []), ['필요한 크레딧', num(c.needed)], ['지금 잔액', num(c.balance)]]
  return (
    <div className="card credit-card" data-card="credit_short">
      <div className="card-title"><span className="q">!</span><b>{num(c.short)}크레딧이 모자라요</b></div>
      <Rows rows={rows} />
      {c.none && <small className="muted">지금 잔액으로는 만들 수 있는 자료가 없어요.</small>}
      {c.charge !== false      /* 이 값이 없는 예전 카드는 충전이 켜져 있을 때만 떴다 */
        ? <div className="card-actions"><button type="button" className="pill black" onClick={() => openCharge(c.short)}>크레딧 충전</button></div>
        : <small className="muted">충전은 PC 의 뚝딱 웹에서 할 수 있어요.</small>}
    </div>
  )
}

/** 충전하고 싶다고 했을 때: 잔액과 충전 버튼. */
export function CreditShopCard({ c }: { c: Json }) {
  return (
    <div className="card credit-card" data-card="credit_shop">
      <div className="card-title"><span className="q">+</span><b>크레딧 충전</b></div>
      {c.balance != null && <Rows rows={[['지금 잔액', num(c.balance)]]} />}
      <div className="card-actions"><button type="button" className="pill black" onClick={() => openCharge(0)}>충전할 크레딧 고르기</button></div>
    </div>
  )
}

/** 충전한 뒤 대화에 남는 결과. 크레딧이 들어오지 않았으면(테스트 결제, 지급이 밀림, 결과를 모름) 그렇다고 적는다. */
export function ChargeDone({ meta }: { meta: Json }) {
  const ok = meta.status === 'done' && meta.granted
  const title = ok ? '크레딧을 충전했어요' : meta.status === 'done' && meta.test ? '테스트 결제를 마쳤어요' : meta.status === 'done' ? '결제는 됐는데 크레딧이 아직이에요' : '결제를 확인하지 못했어요'
  const rows: [string, string][] = ok
    ? [['충전', `${num(meta.credits)} 크레딧`], ['결제', won(meta.amount)], ...(meta.balance != null ? [['지금 잔액', num(meta.balance)] as [string, string]] : [])]
    : [['상품', `${num(meta.credits)} 크레딧`], ['결제', meta.test ? `${won(meta.amount)} (테스트)` : won(meta.amount)]]
  return (
    <div className="msg assistant">
      <div className="cards">
        <div className={`card credit-card ${ok ? '' : 'not-in'}`} data-card="charge_done">
          <div className="card-title"><span className={`check ${ok ? '' : 'off'}`}><Icon name={ok ? 'check' : 'close'} size={15} /></span><b>{title}</b></div>
          <Rows rows={rows} />
          {!ok && meta.note && <div className="warn-line">{meta.note}</div>}
        </div>
      </div>
    </div>
  )
}

/** 팩을 고르는 시트. 모자란 양을 채우는 가장 작은 팩이 골라져 있다. '결제하기'를 누르면 서버가 주문을 만들고 결제 화면으로 넘어간다. */
function ChargeSheet({ short, onClose }: { short: number; onClose: () => void }) {
  const [shop, setShop] = useState<Json | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const [order, setOrder] = useState<Json | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    get('/api/credits/shop').then((s) => {
      setShop(s)
      const packs: Json[] = s.packs ?? []
      setPicked((packs.find((p) => p.credits >= short) ?? packs[packs.length - 1])?.id ?? null)
    }).catch(() => setError('충전할 수 있는 상품을 불러오지 못했어요.'))
  }, [short])
  const pack = (shop?.packs as Json[] | undefined)?.find((p) => p.id === picked)
  const pay = async () => {
    if (!pack || busy) return
    setBusy(true)
    setError('')
    try { setOrder(await send('/api/credits/orders', 'POST', { pack_id: pack.id })) } catch { setError('주문을 만들지 못했어요. 잠시 뒤에 다시 해 주세요.') }
    setBusy(false)
  }
  if (order && pack) return <PayView shop={shop} pack={pack} order={order} onClose={onClose} />
  return (
    <div className="sheet-back in-app" onClick={onClose}>
      <div className="file-sheet charge-sheet" role="dialog" aria-label="크레딧 충전" onClick={(e) => e.stopPropagation()}>
        <header>
          <div>
            <b>크레딧 충전</b>
            {shop?.enabled && <small className="muted">{shop.balance != null ? `지금 잔액 ${num(shop.balance)}` : ''}{short > 0 ? `${shop.balance != null ? ' · ' : ''}이번 자료에 ${num(short)}이 모자라요` : ''}</small>}
          </div>
          <button type="button" className="round-btn" aria-label="닫기" onClick={onClose}><Icon name="close" /></button>
        </header>
        {shop && !shop.enabled && <p className="hint">지금은 여기서 충전할 수 없어요. 뚝딱 웹에서 충전해 주세요.</p>}
        {shop?.enabled && (
          <>
            <div className="packs" role="radiogroup" aria-label="충전할 크레딧">
              {(shop.packs as Json[]).map((p) => (
                <button key={p.id} type="button" role="radio" aria-checked={p.id === picked} data-pack={p.id} className={p.id === picked ? 'on' : ''} onClick={() => setPicked(p.id)}>
                  <span className="pick">{p.id === picked && <Icon name="check" size={14} />}</span>
                  <span className="what">
                    <b>{num(p.credits)} 크레딧</b>
                    {p.bonus > 0 ? <small className="bonus">보너스 {num(p.bonus)} 포함</small>
                      : shop.balance != null && <small>충전하면 잔액 {num(shop.balance + p.credits)}</small>}
                  </span>
                  <span className="price"><b>{won(p.price)}</b>{p.original > p.price && <s>{won(p.original)}</s>}</span>
                </button>
              ))}
            </div>
            <small className="muted">크레딧은 만료되지 않아요. 환불은 결제하고 7일 안에 뚝딱 웹에서 신청할 수 있어요.</small>
            {shop.test && <div className="warn-line">테스트 결제예요. 실제로 돈이 나가지 않고, 크레딧도 들어오지 않아요.</div>}
          </>
        )}
        {error && <p className="err">{error}</p>}
        {shop?.enabled && <button type="button" className="pill black block" disabled={!pack || busy} onClick={pay}>{pack ? `${won(pack.price)} 결제하기` : '결제하기'}</button>}
      </div>
    </div>
  )
}

type Widget = { destroy: () => Promise<void> | void }

/** 토스 결제위젯을 띄운 결제 화면. 결제수단을 고르고 약관에 동의한 뒤 결제하면 토스가 이 앱으로 돌려보낸다(/?pay=ok 또는 /?pay=fail). */
function PayView({ shop, pack, order, onClose }: { shop: Json; pack: Json; order: Json; onClose: () => void }) {
  const widgets = useRef<Json | null>(null)
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    const shown: Widget[] = []
    ;(async () => {
      try {
        const toss = await loadTossPayments(shop.client_key)
        const w = toss.widgets({ customerKey: order.customer_key })
        await w.setAmount({ currency: 'KRW', value: order.amount })
        if (cancelled) return
        shown.push(...await Promise.all([
          w.renderPaymentMethods({ selector: '#charge-methods' }),
          w.renderAgreement({ selector: '#charge-agreement', variantKey: 'AGREEMENT' }),
        ]))
        if (cancelled) { shown.forEach((x) => x.destroy()); return }
        widgets.current = w
        setReady(true)
      } catch (e) {
        console.warn(String(e))
        if (!cancelled) setError('결제 화면을 불러오지 못했어요. 닫고 다시 해 주세요.')
      }
    })()
    return () => { cancelled = true; shown.forEach((x) => x.destroy()) }
  }, [shop.client_key, order.customer_key, order.amount])
  const pay = async () => {
    if (!widgets.current || busy) return
    setBusy(true)
    setError('')
    try {
      await widgets.current.requestPayment({
        orderId: order.order_id, orderName: order.order_name,
        successUrl: `${window.location.origin}/?pay=ok`,
        failUrl: `${window.location.origin}/?pay=fail&order=${encodeURIComponent(order.order_id)}`,
      })
    } catch (e) {
      const err = e as { code?: string; message?: string }
      if (err?.code !== 'USER_CANCEL') setError(err?.message || '결제를 요청하지 못했어요. 다시 해 주세요.')
    }
    setBusy(false)
  }
  return (
    <div className="viewer charge-pay" role="dialog" aria-label="결제">
      <header>
        <button type="button" className="round-btn" aria-label="닫기" onClick={onClose}><Icon name="back" /></button>
        <div><b>결제</b><small className="muted">토스페이먼츠로 결제해요</small></div>
      </header>
      <div className="viewer-body">
        {shop.test && <div className="warn-line">테스트 결제예요. 실제로 돈이 나가지 않고, 크레딧도 들어오지 않아요.</div>}
        <div className="card">
          <b>{num(pack.credits)} 크레딧</b>
          <Rows rows={[...(shop.balance != null ? [['지금 잔액', num(shop.balance)], ['충전 후 잔액', num(shop.balance + pack.credits)]] as [string, string][] : []), ['결제 금액', won(order.amount)]]} />
        </div>
        {!ready && !error && <p className="hint center">결제 화면을 불러오는 중…</p>}
        {error && <p className="err">{error}</p>}
        <div id="charge-methods" />
        <div id="charge-agreement" />
      </div>
      <footer><button type="button" className="pill black block" disabled={!ready || busy} onClick={pay}>{won(order.amount)} 결제하기</button></footer>
    </div>
  )
}

let handled = false      // 한 번 들어온 결제 결과는 한 번만 처리한다(개발 모드의 두 번 실행, 다시 그리기)

/** 토스가 결제를 마치고 돌려보냈으면(/?pay=ok…, /?pay=fail…) 서버에 승인을 맡기고 결과를 알린다. 주소의 결제 값은 바로 지운다(새로 고침에 다시 쓰이지 않게). */
export function useChargeReturn(onResult: (r: Json) => void): boolean {
  const [working, setWorking] = useState(() => new URLSearchParams(window.location.search).get('pay') === 'ok')
  useEffect(() => {
    const q = new URLSearchParams(window.location.search)
    const pay = q.get('pay')
    if (!pay || handled) return
    handled = true
    const done = hold()      // 결과를 알릴 때까지 화면을 새로 고치지 않는다. 결제 값은 아래에서 주소에서 지우므로, 승인을 다시 묻는 틈에 새로 고치면 결제가 승인 없이 남는다
    window.history.replaceState(null, '', window.location.pathname)
    const confirm = async (left: number): Promise<Json> => {
      try {
        return await send('/api/credits/confirm', 'POST', { payment_key: q.get('paymentKey') ?? '', order_id: q.get('orderId') ?? '', amount: Number(q.get('amount') ?? 0) })
      } catch (e) {
        if (/^4\d\d /.test(String((e as Error)?.message)) || left <= 0) throw e      // 서버가 거절한 것은 다시 묻지 않는다
        await new Promise((r) => setTimeout(r, 1500))
        return confirm(left - 1)      // 같은 주문은 한 번만 승인된다. 다시 물으면 적혀 있는 결과가 온다
      }
    }
    const job = pay === 'ok'
      ? confirm(2)
      : send('/api/credits/fail', 'POST', { order_id: q.get('order') ?? q.get('orderId'), code: q.get('code') ?? '', message: q.get('message') ?? '' })
          .then((r) => ({ ...r, cancelled: ['PAY_PROCESS_CANCELED', 'USER_CANCEL'].includes(q.get('code') ?? '') }))
    job.then(onResult)
      .catch((e) => onResult({ status: 'error', message: /^4\d\d /.test(String(e?.message)) ? '결제를 승인하지 않았어요. 나간 돈은 없어요.' : '서버에 닿지 못했어요. 충전됐다면 대화에 충전 카드가 남아 있어요.' }))
      .finally(() => { setWorking(false); done() })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return working
}

/** 결제 결과를 화면 위쪽 알림 한 줄로. 크레딧이 들어온 충전은 대화의 카드가 보여 주므로 알림을 띄우지 않는다(null). */
export function chargeToast(r: Json): { title: string; body: string } | null {
  if (r.status === 'done' && r.granted) return null
  if (r.status === 'done' && r.test) return { title: '테스트 결제를 마쳤어요', body: '테스트라서 크레딧은 들어오지 않았어요.' }
  if (r.status === 'done') return { title: '결제는 됐는데 크레딧이 아직이에요', body: r.message ?? '' }
  if (r.status === 'uncertain') return { title: '결제를 확인하지 못했어요', body: r.message ?? '' }
  if (r.status === 'confirming') return { title: '결제를 확인하고 있어요', body: '잠시 뒤 대화에서 결과를 확인해 주세요.' }
  if (r.status === 'error') return { title: '결제를 확인하지 못했어요', body: r.message ?? '' }      // 서버에 닿지 못했거나 서버가 거절했다. 됐는지 안 됐는지는 본문이 말한다
  if (r.status !== 'failed') return null      // 닫을 주문이 없었다(없는 주문이거나 이미 결과가 난 주문의 주소를 다시 열었다). 알릴 것이 없다
  if (r.cancelled) return { title: '결제를 취소했어요', body: '충전된 것도 나간 돈도 없어요.' }
  return { title: '결제가 완료되지 않았어요', body: r.message ?? '충전된 것도 나간 돈도 없어요.' }
}
