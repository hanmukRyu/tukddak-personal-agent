"""2026-12-05 stage 에서 선생님이 겪은 네 가지를 같은 대화로 다시 해 본다. 실제 모델, 실제 웹, 뚝딱 stage 의 테스트 계정이다.

    .venv/bin/python scripts/stage_qa_four_check.py --news <한국어 기사 주소> --ap <AP 기사 주소> --out ../docs/demo/stage-qa-four
    .venv/bin/python scripts/stage_qa_four_check.py --base http://localhost:8837 …      # 배포 전에 내 컴퓨터의 서버로 먼저 볼 때

1·2. 기사 주소를 주고 영어 지문을 부탁한 뒤 "너가 직접 등록해줘": 복사해 달라고 하지 않고 자료함 확인 카드를 띄우는가. 카드의 지문이 비서가 쓴 글인가.
3.   그 카드에서 '넣기'를 누르고 곧바로 다른 것을 묻는다: 다 됐다는 알림이 그 질문 아래에 서는가(새로 고쳐도).
4.   AP 기사를 자료함에 넣을 수 있는지 살펴보라고 한다: 사람 확인 화면이 뜨면 다른 길을 먼저 찾아보는가. 곧바로 원문을 붙여 달라고 하지 않는가.

- 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다. 계정을 초기화하지 않는다(대화가 그 계정의 채팅에 이어 붙는다).
- 3번은 테스트 계정의 뚝딱 stage 자료함에 지문 묶음 하나를 실제로 넣는다(크레딧은 들지 않는다).
- 모델이 하는 일이라 문구는 매번 다르다. 판정은 화면에 선 것(확인 카드, 알림의 자리)으로 하고, 비서의 답은 그대로 적어 남긴다(<out>/transcript.txt).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

results: list[tuple[str, bool, str]] = []


def ok(name: str, cond, detail: str = "") -> None:
    results.append((name, bool(cond), detail))
    note(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


def secret(name: str) -> str:
    """stage 테스트 계정의 로그인 정보. 환경변수에 없으면 Doppler(tukddak/stg_test)에서 읽는다. 값은 출력하지 않는다."""
    if os.getenv(name):
        return os.environ[name]
    r = subprocess.run(["doppler", "secrets", "get", name, "--project", "tukddak", "--config", "stg_test", "--plain"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit(f"{name} 을(를) 찾지 못했어요. Doppler(tukddak/stg_test)에 로그인돼 있는지 보거나 환경변수로 주세요.")
    return r.stdout.strip()

DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
QUESTION = "지금 미국 쪽 최근 정치 이슈가 어떻게 돼?"
lines: list[str] = []
# 질문, 다 됐다는 알림, 그 질문의 답이 화면에서 위에서부터 어디에 있는가(px). 답은 질문 뒤에 온 비서의 말풍선 가운데 알림이 아닌 것이다.
TOPS = """(q) => {
  const y = (e) => Math.round(e.getBoundingClientRect().top + window.scrollY)
  const last = (sel, text) => [...document.querySelectorAll(sel)].filter((x) => x.innerText.includes(text)).at(-1)
  const question = last('.msg.user', q), done = last('.line.green', '넣었어요'), said = last('.msg.assistant', '묶음으로 지문')
  const answers = question ? [...document.querySelectorAll('.msg.assistant')].filter((x) => y(x) > y(question) && !x.innerText.includes('묶음으로 지문')) : []
  const saidBox = [...document.querySelectorAll('.msg.assistant')].filter((x) => x.innerText.includes('묶음으로 지문')).at(-1)
  const r = saidBox ? saidBox.getBoundingClientRect() : null, pad = document.querySelector('.composer')?.getBoundingClientRect()
  const visible = !!r && r.top >= 0 && r.bottom <= (pad ? pad.top : window.innerHeight) + 1
  return { visible, question: question ? y(question) : null, done: done ? y(done) : null, said: said ? y(said) : null, answer: answers.length ? y(answers[0]) : null,
           busy: document.querySelector('.composer')?.dataset.busy }
}"""


def note(text: str) -> None:
    lines.append(text)
    print(text, flush=True)


def login(page: Page, base: str) -> None:
    page.goto(base, wait_until="domcontentloaded")
    page.get_by_role("button", name="이메일로 로그인").wait_for(timeout=90000)      # 쉬고 있던 서버는 깨어나는 데 시간이 걸린다
    page.get_by_role("button", name="이메일로 로그인").click()
    page.fill("#login-email", secret("TEST_USER_EMAIL"))
    page.fill("#login-password", secret("TEST_USER_PASSWORD"))
    page.get_by_role("button", name="로그인", exact=True).click()
    page.locator("textarea").wait_for(timeout=60000)
    page.wait_for_timeout(3000)


def new_story(page: Page) -> None:
    """다음 말은 새 이야기로 시작한다(앞의 검사에서 읽은 웹 내용이 다음 검사에 섞이지 않게)."""
    page.evaluate("() => fetch('/api/demo/new-story', {method: 'POST'}).then((r) => r.status)")


def say(page: Page, text: str, wait: bool = True, timeout: int = 240) -> None:
    note(f"\n선생님: {text}")
    page.locator("textarea").fill(text)
    page.locator(".send").click()
    page.locator(".composer[data-busy='1']").wait_for(timeout=15000)
    if wait:
        page.locator(".composer[data-busy='0']").wait_for(timeout=timeout * 1000)
        page.wait_for_timeout(1500)


def last_reply(page: Page) -> str:
    """방금 보낸 말 뒤에 화면에 선 것 전부(비서의 말, 도구 줄, 카드)."""
    return page.evaluate("""() => { const all = [...document.querySelectorAll('.msg')]; const i = all.map((m) => m.classList.contains('user')).lastIndexOf(true)
      return all.slice(i + 1).map((m) => m.innerText.trim()).filter(Boolean).join('\\n---\\n') }""")


def approve_reading_if_asked(page: Page, timeout: int = 240) -> bool:
    """'처음 보는 주소예요. 열어 볼까요?' 카드가 떴으면 승인하고, 비서가 이어서 답할 때까지 기다린다."""
    card = page.locator(".card.approval", has_text="열어 볼까요").last
    if not card.count() or not card.get_by_role("button", name="승인").count():
        return False
    note("(처음 보는 주소를 열어도 되는지 묻는 카드가 떠서 승인했다)")
    card.get_by_role("button", name="승인").click()
    before = page.locator(".msg.assistant").count()
    end = time.time() + timeout
    while time.time() < end:
        page.wait_for_timeout(2000)
        if page.locator(".msg.assistant").count() > before and not page.locator(".bubble.typing").count() and not page.locator(".card.approval .doing").count():
            break
    page.wait_for_timeout(2000)
    return True


def written_passage(page: Page, base: str, out: Path, news: str, tag: str = "") -> bool:
    """1·2번. 돌려주는 값: 자료함 확인 카드가 떴는가(3번을 이어서 할 수 있는가)."""
    new_story(page)
    say(page, f"{news} 이 기사 내용으로 짧은 영어 지문 하나 만들어 줘")
    approve_reading_if_asked(page)
    first = last_reply(page)
    note(f"뚝딱:\n{first}")
    page.screenshot(path=str(out / f"1a{tag}-passage-written.png"))
    say(page, "너가 직접 등록해줘")
    reply = last_reply(page)
    note(f"뚝딱:\n{reply}")
    card = page.locator(".card.approval", has_text="뚝딱 자료함에 넣을까요?").last
    shown = card.count() == 1 and card.get_by_role("button", name="넣기").count() == 1
    page.wait_for_timeout(500)
    page.screenshot(path=str(out / f"1b{tag}-register-card.png"))
    ok("1. \"너가 직접 등록해줘\"에 자료함 확인 카드를 띄운다", shown, reply[-300:])
    ok("1. 복사해 보내 달라거나 기능이 없다고 하지 않는다", not any(w in reply for w in ("복사해", "붙여 넣어 주시", "기능은 아직", "넣을 수 없어요")), reply[-300:])
    if shown:
        text = card.inner_text()
        english = sum(c.isascii() and c.isalpha() for c in text)
        ok("2. 카드에 실린 지문이 영어 지문이다(비서가 쓴 글이 길이 기준을 넘겨 자료로 들어갔다)", "지문" in text and "1개" in text and english > 20, text[:300])
        note(f"확인 카드:\n{text}")
    return shown


NOTICES = "() => [...document.querySelectorAll('.line.green')].filter((x) => x.innerText.includes('넣었어요')).length"


def notice_order(page: Page, out: Path, delay: float = 0, tag: str = "") -> None:
    """3번. 앞에서 띄운 자료함 확인 카드를 누르고 다른 것을 묻는다. 넣기가 질문보다 먼저 끝났는지, 질문 뒤에 끝났는지를 가려서 본다."""
    had = page.evaluate(NOTICES)      # 앞선 실행이 남긴 알림은 세지 않는다
    card = page.locator(".card.approval", has_text="뚝딱 자료함에 넣을까요?").last
    card.get_by_role("button", name="넣기").click()
    page.locator(".msg.assistant .bubble", has_text="다 되면 여기서 알려 드릴게요").last.wait_for(timeout=20000)
    pressed = time.time()
    while time.time() - pressed < delay and page.evaluate(NOTICES) == had:      # 넣기가 끝날 즈음에 묻는다(그날은 누른 지 39초 뒤에 물었다)
        page.wait_for_timeout(300)
    first = page.evaluate(NOTICES) > had      # 묻기 전에 이미 끝나 화면에 알림이 떠 있었다
    say(page, QUESTION, wait=False)
    asked = time.time() - pressed
    seen_while_busy, seen_visible = None, False
    end = time.time() + 300
    while time.time() < end:
        t = page.evaluate(TOPS, QUESTION)
        arrived = page.evaluate(NOTICES) > had
        if arrived and seen_while_busy is None:
            seen_while_busy = t["busy"] == "1"
            finished = time.time() - pressed
            page.wait_for_timeout(900)      # 맨 아래로 내려가는 움직임이 끝난 뒤에 본다
            t = page.evaluate(TOPS, QUESTION)
            seen_visible = t["visible"]
            page.screenshot(path=str(out / f"3a{tag}-notice-arrived.png"))
            when = "질문하기 전에 이미 떠 있었다" if first else ("그때 비서는 답을 쓰는 중이었다" if seen_while_busy else "그때 비서는 답을 마친 뒤였다")
            note(f"(넣기를 누른 지 {asked:.0f}초 뒤에 물었다. '자료함에 넣었어요'는 누른 지 {finished:.0f}초쯤에 화면에서 봤다. {when}: {t})")
        if arrived and t["busy"] == "0":
            break
        page.wait_for_timeout(700)
    page.wait_for_timeout(2500)
    after = page.evaluate(TOPS, QUESTION)
    note(f"뚝딱:\n{last_reply(page)}")
    page.screenshot(path=str(out / f"3b{tag}-notice-after-answer.png"))

    def right(t: dict) -> bool:
        if None in (t["question"], t["done"], t["said"]):
            return False
        return t["done"] < t["said"] < t["question"] if first else t["question"] < t["done"] < t["said"]

    ok("3. 다 됐다는 알림이 새로 고치지 않아도 화면에 나타난다", after["done"] is not None and after["said"] is not None, str(after))
    ok("3. 알림이 온 때에 올려 보지 않아도 화면 안에 보였다", seen_visible, str(after))
    ok("3. 질문보다 먼저 끝난 일의 알림은 질문 위에, 질문 뒤에 끝난 일의 알림은 질문 아래에 선다" + (" (이번에는 먼저 끝났다)" if first else " (이번에는 질문 뒤에 끝났다)"), right(after), str(after))
    page.reload(wait_until="domcontentloaded")
    page.locator(".msg.user", has_text=QUESTION).last.wait_for(timeout=30000)
    page.wait_for_timeout(2500)
    again = page.evaluate(TOPS, QUESTION)
    page.screenshot(path=str(out / f"3c{tag}-notice-after-reload.png"))
    ok("3. 새로 고쳐도 같은 순서다", right(again)
       and (after["answer"] is None or again["answer"] is None or (after["answer"] < after["done"]) == (again["answer"] < again["done"])), str(again))


def blocked_article(page: Page, out: Path, ap: str) -> None:
    """4번."""
    new_story(page)
    say(page, f"{ap} 이 기사를 자료함에 넣을 수 있는지 살펴봐 줘", timeout=300)
    if approve_reading_if_asked(page):
        page.wait_for_timeout(1000)
    for _ in range(2):      # 다른 곳의 주소를 여는 것도 처음 보는 주소면 확인을 거친다
        if not approve_reading_if_asked(page):
            break
    reply = last_reply(page)
    note(f"뚝딱:\n{reply}")
    page.screenshot(path=str(out / "4-ap-article.png"))
    read = "주소의 글을 읽었어요" in reply
    checked = "사람인지 확인하는 화면" in reply
    card = page.locator(".card.approval", has_text="뚝딱 자료함에 넣을까요?").last
    asked_first = any(w in reply for w in ("붙여 넣", "파일로 보내")) and not read
    note(f"(AP 주소가 그대로 읽혔는가: {read and not checked} · 사람 확인 화면이 떴는가: {checked} · 자료함 확인 카드: {bool(card.count()) and '넣기' in card.inner_text()})")
    ok("4. 사람 확인 화면을 기사 본문으로 착각하지 않는다(확인 화면의 글자를 읽었다고 하지 않는다)", "보안 확인 화면만 읽" not in reply, reply[-300:])
    ok("4. 기사를 읽어 냈다(그 주소에서든, 같은 기사를 실은 다른 곳에서든). 못 읽었으면 다른 곳을 찾아본 뒤에만 원문을 부탁한다",
       read or (checked and ("찾아" in reply or "다른 곳" in reply)) , reply[-400:])
    ok("4. 다른 길을 해 보기 전에 곧바로 원문을 붙여 달라고 하지 않는다", not (asked_first and not checked), reply[-300:])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=DEPLOYED)
    ap.add_argument("--out", required=True)
    ap.add_argument("--news", required=True, help="영어 지문의 바탕이 될 한국어 기사 주소")
    ap.add_argument("--ap", required=True, help="AP 기사 주소")
    ap.add_argument("--delay", type=float, default=0, help="넣기를 누른 뒤 몇 초 있다가 물을지")
    ap.add_argument("--tag", default="", help="3번 화면 파일 이름에 붙일 말(여러 번 돌릴 때)")
    ap.add_argument("--only", default="", help="12, 123, 3, 4 가운데 볼 것(비우면 전부). 3 만 주면 앞선 실행이 띄워 둔 확인 카드를 누른다")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    note(f"서버: {args.base}")
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, locale="ko-KR").new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        login(page, args.base)
        if not args.only or "1" in args.only:
            if written_passage(page, args.base, out, args.news, args.tag) and (not args.only or "3" in args.only):
                notice_order(page, out, args.delay, args.tag)
        elif "3" in args.only:      # 앞선 실행에서 띄워 둔 확인 카드가 아직 눌리지 않고 남아 있을 때
            page.locator(".card.approval", has_text="뚝딱 자료함에 넣을까요?").last.get_by_role("button", name="넣기").wait_for(timeout=20000)
            notice_order(page, out, args.delay, args.tag)
        if not args.only or "4" in args.only:
            blocked_article(page, out, args.ap)
        ok("화면에서 오류가 나지 않았다", not errors, str(errors[:3]))
        b.close()
    failed = [n for n, p, _ in results if not p]
    note(f"\n{len(results) - len(failed)}/{len(results)} 통과" + (f" · 실패: {failed}" if failed else ""))
    with open(out / "transcript.txt", "a") as f:      # 나눠 돌린 것도 한 파일에 이어 적는다
        f.write("\n".join(lines) + "\n\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
