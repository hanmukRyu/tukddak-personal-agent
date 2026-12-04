// 이 화면을 연 뒤로 끝까지 써 보인 인사. 다른 탭에 갔다 오면 채팅 화면이 새로 그려지는데, 이미 다 읽은 인사를 처음부터 다시 쓰지 않는다.
// 선생님이 말을 보내 인사를 거뒀거나, 로그아웃했거나, 새로 로그인했으면 비운다. 그다음에 뜨는 인사는 새 인사다.
export const typedOnce = new Set<string>()

// 처음 온 선생님의 인사가 채팅의 어디에 섰는가: 인사를 띄울 때 이미 와 있던 마지막 메시지의 번호(하나도 없었으면 0).
// 그 뒤에 온 글(뚝딱 사용 기록을 정리한 글 등)은 인사 아래에 선다. 인사가 먼저 있었고 그 글이 나중에 왔으니 화면에서도 그 순서다.
// 다른 탭에 갔다 오거나 화면을 새로 고쳐도 같은 자리에 서도록 이 창의 저장소에 둔다. 창을 닫았다가 다시 들어오면 새 인사라서, 이미 와 있는 글 아래에 선다.
const AT = 'welcome.at'
const stored = (): number | null => {
  try {
    const v = sessionStorage.getItem(AT)
    return v !== null && Number.isFinite(Number(v)) ? Number(v) : null
  } catch { return null }      // 저장소를 못 쓰는 브라우저. 이 화면을 연 동안만 기억한다
}
let at = stored()
export const welcomeAt = {
  get: () => at,
  set: (id: number) => {
    at = id
    try { sessionStorage.setItem(AT, String(id)) } catch { /* 위와 같다 */ }
  },
}

export const forgetTypedGreetings = () => {
  typedOnce.clear()
  at = null
  try { sessionStorage.removeItem(AT) } catch { /* 위와 같다 */ }
}

// 이 창에 들어온 선생님이 지난번과 다르면 지난 선생님의 인사 자리를 잊는다. 다른 창에서 계정을 바꾼 뒤 이 창을 새로 고치면,
// 로그인과 로그아웃을 거치지 않고 다른 선생님으로 들어온다. 누구인지는 견줄 수 있는 짧은 값으로만 남긴다(메일 주소를 적지 않는다).
const WHO = 'welcome.who'
export const greetingsFor = (who: string) => {
  let h = 5381
  for (const ch of who) h = ((h * 33) ^ ch.codePointAt(0)!) >>> 0
  const mark = h.toString(36)
  try {
    if (sessionStorage.getItem(WHO) !== mark) forgetTypedGreetings()
    sessionStorage.setItem(WHO, mark)
  } catch { /* 위와 같다 */ }
}
