// 이 화면을 연 뒤로 끝까지 써 보인 인사. 다른 탭에 갔다 오면 채팅 화면이 새로 그려지는데, 이미 다 읽은 인사를 처음부터 다시 쓰지 않는다.
// 선생님이 말을 보내 인사를 거뒀거나 로그아웃했으면 비운다. 그다음에 뜨는 인사는 새 인사다.
export const typedOnce = new Set<string>()
export const forgetTypedGreetings = () => typedOnce.clear()
