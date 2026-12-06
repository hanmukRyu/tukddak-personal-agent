"""선생님이 말한 범위가 뚝딱에 없을 때의 화면을 실제 브라우저(휴대폰 크기)로 확인한다. 2026-12-05 밤 배포 서버에서 선생님이 한 말 그대로다:
"워크북 필요햐" → "비상 교과서 3,4과". 그날 비서는 "뚝딱에서 찾지 못했어요. 지문을 보내 주세요"로 끝냈고 선생님은 32분 동안 말이 없었다.

    .venv/bin/python scripts/web_passage_check.py                  # 가짜 뚝딱, 가짜 모델, 가짜 웹: 찾은 경우와 못 찾은 경우의 화면
    .venv/bin/python scripts/web_passage_check.py --real-model     # 가짜 뚝딱, 실제 모델, 실제 웹(.env 의 모델 키를 쓴다)
    .venv/bin/python scripts/web_passage_check.py --stage          # 배포된 서버: 뚝딱 stage 의 테스트 계정, 실제 모델, 실제 웹
    PA_CHECK_PORT=8851 PA_CHECK_STUB_PORT=8852 .venv/bin/python scripts/web_passage_check.py      # 다른 세션과 부딪치지 않게 포트를 따로 준다
화면은 frontend/dist 를 쓴다(먼저 npm run build). 찍은 화면과 대화 기록은 docs/demo/web-passage/ 에 남는다(--out 으로 바꿀 수 있다).

보는 것:
- 비서가 웹을 찾아본다(도구 줄에 '찾아봤어요').
- 찾은 경우: 자료함 확인 카드에 읽어 온 곳과 지문이 보이고('지문 전체 보기'), '넣기'를 눌러야 들어가며, 넣은 뒤 처음 부탁(워크북)의 확인 카드가 이어서 뜬다.
- 못 찾은 경우: 무엇을 찾아봤는지 말한 뒤에 사진·파일·붙여 넣기를 부탁한다. 확인 카드는 뜨지 않는다.
실제 모델과 실제 웹에서는 어느 쪽이 될지 미리 알 수 없다. 화면에 선 것으로 가리고, 비서의 답은 그대로 적어 남긴다. 사람이 읽고 가린다.

- '넣기'는 누른다(크레딧이 들지 않는다. 배포 서버에서는 테스트 계정의 뚝딱 stage 자료함에 지문 묶음이 실제로 하나 들어간다). --no-register 를 주면 누르지 않는다.
- 크레딧이 드는 '만들기'는 누르지 않는다. 이 검사가 띄운 확인 카드는 끝날 때 모두 닫는다(남겨 두면 다음 검사가 멈춘다).
- 배포 서버의 로그인 정보는 Doppler(tukddak/stg_test)에서 읽고 출력하지 않는다. 계정을 초기화하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import generation_flow_check as g  # noqa: E402

DEPLOYED = os.getenv("PA_STAGE_URL", "https://tukddak-personal-agent-1090962180708.asia-northeast3.run.app")
PHONE = {"width": 390, "height": 844}
FIRST, SECOND = "워크북 필요햐", "비상 교과서 3,4과"
CARDS = 1      # 이번에 뜬 자료함 확인 카드 수(여러 과면 과마다 하나)
OLD_ANSWER = "뚝딱에서 찾지 못했어요"      # 그날의 답. 찾아보지 않고 이 말로 끝내면 안 된다
# 모델에게 주는 안내에만 나오는 말. 화면 어디에도 보이면 안 된다
MODEL_WORDS = ("web_lookup", "material_open_url", "tukddak_", "in_tukddak", "attachment_ids", "지시문의", "보내 달라고 한다")
ok, results = g.ok, g.results
lines: list[str] = []

# 가짜 웹: 교과서 본문을 올려 둔 블로그 하나(화면 검사용으로 지어 쓴 글이다. 실제 교과서의 글이 아니다)
BLOG = "https://example.com/blog/visang-english1-lesson3-4"
BLOG_TITLE = "비상 고2 영어Ⅰ 3과·4과 본문 (Lesson 3. The Power of Small Habits / Lesson 4. Voices of the City)"
PASSAGES = [
    "Most people believe that big results require big actions, so they wait for a perfect moment to change everything at once. "
    "However, researchers who study behavior have found that tiny routines, repeated every day, shape our lives far more than rare bursts of effort. "
    "A student who reads ten pages each night finishes more than a dozen books in a year without ever feeling overwhelmed.",
    "Small habits also change how we see ourselves. Each time you keep a simple promise, such as making your bed or reviewing one page of notes, "
    "you collect a piece of evidence that you are a reliable person. Over time these small pieces of evidence build a new identity, "
    "and the identity makes the next good choice easier. That is why experts advise starting with a habit so small that it is impossible to fail.",
    "Every city has a sound of its own, and people who have lived there for years can often recognize it with their eyes closed. "
    "The bells of an old market, the announcements at a subway station, and the songs of street musicians all become part of a shared memory. "
    "When a city grows quickly, however, many of these sounds disappear before anyone thinks of recording them.",
]
FOUND_WEB = {"search": [{"when": "비상", "results": [{"title": BLOG_TITLE, "url": BLOG}]}],
             "pages": {BLOG: {"title": BLOG_TITLE, "text": "Lesson 3\n\n" + PASSAGES[0] + "\n\n" + PASSAGES[1] + "\n\nLesson 4\n\n" + PASSAGES[2]}}}
EMPTY_WEB: dict = {"search": [], "pages": {}}


def note(text: str) -> None:
    lines.append(text)
    print(text, flush=True)


def say(page: Page, text: str, timeout: int = 420) -> str:
    """말하고 답이 끝날 때까지 기다린다. 그 말 뒤에 화면에 선 것 전부(비서의 말, 도구 줄, 카드)를 돌려준다."""
    note(f"\n선생님: {text}")
    page.locator("textarea").fill(text)
    page.locator("textarea").press("Enter")
    page.locator(".composer[data-busy='1']").wait_for(timeout=20000)
    t0 = time.time()
    page.locator(".composer[data-busy='0']").wait_for(timeout=timeout * 1000)
    page.wait_for_timeout(1500)
    approve_reading_if_asked(page, timeout)
    got = shown_after_last_words(page)
    note(f"뚝딱({round(time.time() - t0)}초):\n{got}")
    return got


def shown_after_last_words(page: Page) -> str:
    return page.evaluate("""() => { const all = [...document.querySelectorAll('.msg')]; const i = all.map((m) => m.classList.contains('user')).lastIndexOf(true)
      return all.slice(i + 1).map((m) => m.innerText.trim()).filter(Boolean).join('\\n---\\n') }""")


def approve_reading_if_asked(page: Page, timeout: int) -> None:
    """'처음 보는 주소예요. 열어 볼까요?' 카드가 떴으면 승인하고, 비서가 이어서 답할 때까지 기다린다(읽기만 하는 일이다)."""
    for _ in range(3):
        card = page.locator(".card.approval.pending", has_text="열어 볼까요").last
        if not card.count():
            return
        note("(처음 보는 주소를 열어도 되는지 묻는 카드가 떠서 승인했다)")
        before = page.locator(".msg.assistant").count()
        card.get_by_role("button", name="승인").click()
        end = time.time() + timeout
        while time.time() < end:
            page.wait_for_timeout(2000)
            if page.locator(".msg.assistant").count() > before and not page.locator(".bubble.typing").count() and not page.locator(".card.approval .doing").count():
                break
        page.wait_for_timeout(2500)


def close_cards(page: Page, keep: int) -> None:
    """이 검사가 띄운 확인 카드를 닫는다(왼쪽 버튼: 취소, 바꾸기, 거절). 시작할 때 있던 카드(keep 장)는 건드리지 않는다."""
    pending = page.locator(".card.approval.pending")
    for _ in range(8):
        if pending.count() <= keep:
            return
        pending.last.locator(".card-actions button").first.click()
        page.wait_for_timeout(1500)
        page.locator(".composer[data-busy='0']").wait_for(timeout=120000)
        page.wait_for_timeout(1500)


def shot(page: Page, out: Path, name: str) -> None:
    page.wait_for_timeout(700)
    page.screenshot(path=str(out / name))


def incident(page: Page, out: Path, tag: str, *, expect: str | None, register: bool, reply: str, real: bool) -> str:
    """그날의 말 그대로 해 본다. expect: 'found' | 'none' | None(실제 웹이라 어느 쪽일지 모른다). 돌려주는 값: 'found' | 'none' | 'asked'."""
    pending = page.locator(".card.approval.pending")
    had = pending.count()      # 앞선 사람이 남긴 카드가 있을 수 있다
    page.evaluate("() => fetch('/api/demo/new-story', {method: 'POST'}).then((r) => r.status)")      # 앞선 대화가 섞이지 않게 새 이야기로 시작한다
    first = say(page, FIRST)
    if not real:      # 실제 모델은 저장해 둔 범위가 있는 선생님께는 그 범위로 확인 카드를 먼저 띄우기도 한다(그날의 선생님께는 범위를 물었다). 답은 위에 적힌 대로다
        ok(f"[{tag}] \"{FIRST}\"만으로는 아무것도 만들지 않는다", pending.count() == had, first[-200:])
    got = say(page, SECOND)
    card = page.locator(".card.approval.pending", has_text="뚝딱 자료함에 넣을까요?")
    if real and card.count() == 0 and ("?" in got.splitlines()[-1] or "까요" in got[-80:]) and "사진" not in got:      # 어느 교재인지 되물었다. 한 번 답한다
        note("(비서가 어느 교재인지 되물어서 한 번 답했다)")
        shot(page, out, f"{tag}-0-asked-which-book.png")
        got = got + "\n" + say(page, reply)
    searched = "찾아봤어요 ·" in got
    ok(f"[{tag}] 비서가 웹을 찾아본다(도구 줄에 '찾아봤어요')", searched, got[-400:])
    leaked = [w for w in MODEL_WORDS if w in got]
    ok(f"[{tag}] 화면에 모델에게 주는 안내가 보이지 않는다", leaked == [], str(leaked))
    outcome = "found" if card.count() else "none"
    if expect:
        ok(f"[{tag}] 이 웹에서는 {'찾는다' if expect == 'found' else '찾지 못한다'}", outcome == expect, got[-300:])
    if outcome == "found":
        n = card.count()      # 여러 과면 과마다 카드가 하나씩 뜬다(한 묶음에 10개까지만 들어가서 한데 넣으면 뒤의 지문이 빠진다)
        note(f"자료함 확인 카드 {n}장")
        globals()["CARDS"] = n
        ok(f"[{tag}] 10개 제한으로 빠진 지문이 없다(여러 과면 과마다 묶음을 따로)", all("10개까지만" not in t for t in card.all_inner_texts()))
        for i in range(n):      # '넣기'를 누른 카드는 대기 목록에서 빠지므로, 누를 때는 늘 맨 앞 카드를 본다
            found(page, out, tag if n == 1 else f"{tag}-{i + 1}of{n}", card.nth(0 if register else i), got, register, had)
    else:
        said = got
        asks = next((i for i in (said.find(w) for w in ("사진", "파일", "붙여")) if i >= 0), -1)
        tried = next((i for i in (said.find(w) for w in ("찾아봤", "찾아보았", "찾아 봤", "열어 봤", "열어봤", "검색해")) if i >= 0), -1)
        ok(f"[{tag}] 못 찾았으면 무엇을 찾아봤는지 말한 뒤에 보내 달라고 한다", 0 <= tried < asks, said[-500:])
        ok(f"[{tag}] 찾아보지 않고 \"{OLD_ANSWER}\"로 끝내지 않는다", searched, said[-300:])
        ok(f"[{tag}] 지어낸 지문으로 자료함 확인 카드를 띄우지 않는다", card.count() == 0)
        shot(page, out, f"{tag}-1-not-found.png")
    close_cards(page, had)
    ok(f"[{tag}] 이 검사가 띄운 확인 카드를 남기지 않았다", pending.count() <= had, str(pending.count()))
    return outcome


def found(page: Page, out: Path, tag: str, card, got: str, register: bool, had: int) -> None:
    text = card.inner_text()
    note(f"확인 카드:\n{text}")
    ok(f"[{tag}] 자료함 확인 카드에 읽어 온 곳이 적혀 있다", "읽어 온 곳" in text and card.locator("a.source-link").count() >= 1, text)
    ok(f"[{tag}] 카드가 선생님 교재와 같은지 확인해 달라고 한다", "선생님 교재의 본문과 같은지" in text, text)
    ok(f"[{tag}] 넣은 뒤 워크북으로 이어진다고 적혀 있다(처음 부탁)", "워크북 만들기 확인 카드를 띄워요" in text, text)
    href = card.locator("a.source-link").first.get_attribute("href") if card.locator("a.source-link").count() else ""
    note(f"읽어 온 곳의 주소: {href}")
    shot(page, out, f"{tag}-1-found-card.png")
    card.get_by_role("button", name="지문 전체 보기").click()
    card.locator(".passages section").first.wait_for(timeout=20000)
    passages = card.locator(".passages section p").all_inner_texts()
    english = sum(len(re.findall(r"[A-Za-z]", p)) for p in passages)
    ok(f"[{tag}] '지문 전체 보기'로 자료함에 들어갈 지문 전체가 보인다", len(passages) >= 1 and english >= 200, f"{len(passages)}개, 영어 {english}자")
    korean = [w for p in passages for w in re.findall(r"[가-힣]+", p)]
    marks = [m for p in passages for m in re.findall(r"[\u2460-\u2473\u2776-\u2793\u24B6-\u24E9]|\bpart\s*\d*\s*$|https?://", p, flags=re.I | re.M)]
    ok(f"[{tag}] 자료함에 들어갈 지문은 영어 본문뿐이다(해석, 문장 번호, 이름표, 주소가 없다)", korean == [] and marks == [], f"한글 {korean[:5]} 표시 {marks[:5]}")
    note(f"펼친 지문 {len(passages)}개:\n" + "\n".join(f"  [{i + 1}] {len(p)}자 · {p[:160]}…" for i, p in enumerate(passages)))
    card.scroll_into_view_if_needed()
    shot(page, out, f"{tag}-2-passages-open.png")
    if not register:
        note("(--no-register: '넣기'를 누르지 않았다)")
        return
    nxt = page.locator(".card.approval.pending", has_text="만들까요")
    before, t0 = nxt.count(), time.time()      # 앞서 띄운 만들기 카드가 남아 있을 수 있다
    card.get_by_role("button", name="넣기").click()
    try:
        page.wait_for_function("(n) => [...document.querySelectorAll('.msg')].some((m) => m.innerText.includes('묶음으로 지문')) "
                               "&& [...document.querySelectorAll('.card.approval.pending')].filter((c) => c.innerText.includes('만들까요')).length > n", arg=before, timeout=300000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(1500)
    after = shown_after_last_words(page)
    note(f"'넣기'를 누른 뒤({round(time.time() - t0)}초):\n{after[-700:]}")
    ok(f"[{tag}] '넣기'를 누르면 자료함에 들어간다", "묶음으로 지문" in after and "넣었어요" in after, after[-400:])
    ok(f"[{tag}] 이어서 워크북 만들기 확인 카드가 뜬다(처음 부탁). '만들기'는 누르지 않는다", nxt.count() > before and "워크북" in nxt.last.inner_text(), after[-400:])
    if nxt.count():
        nxt.last.scroll_into_view_if_needed()
    shot(page, out, f"{tag}-3-registered-then-workbook.png")


def local(args, out: Path) -> None:
    from evals.tukddak_stub import serve

    stub, world = serve(g.STUB)
    world.item_sec = 0.3
    webs = [("found", FOUND_WEB, "found"), ("none", EMPTY_WEB, "none")] if not args.real_model else [("real", None, None)]
    app = None
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            for tag, web, expect in webs:
                if app:
                    app.terminate()
                    app.wait(timeout=20)
                more = {"LLM_PROVIDER": "openai", "BROWSER_MODE": "playwright"} if args.real_model else {"FAKE_WEB": fixture(web)}
                app = g.start_app(**more)
                page = b.new_context(viewport=PHONE, device_scale_factor=2, locale="ko-KR").new_page()
                errors: list[str] = []
                page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                g.login(page, "teacher@example.com", typed=False)      # 이 선생님의 뚝딱 폴더는 고등학교 2학년이다(그날의 선생님과 같다)
                before = len(world.user_passage_sources)
                outcome = incident(page, out, tag, expect=expect, register=not args.no_register, reply=args.reply, real=args.real_model)
                if outcome == "found" and not args.no_register:
                    src = world.user_passage_sources[-1]
                    texts = [p["passage_text"] for p in world.user_passages if p["source_id"] == src["id"]]
                    made = world.user_passage_sources[before:]
                    ok(f"[{tag}] 가짜 뚝딱의 자료함에 '넣기'를 누른 카드만큼 묶음이 들어갔다({CARDS}개)", len(made) == CARDS, str([m["source_name"] for m in made]))
                    note("자료함에 들어간 묶음: " + ", ".join(f"'{m['source_name']}' 지문 {sum(1 for p in world.user_passages if p['source_id'] == m['id'])}개" for m in made))
                    if web:
                        ok(f"[{tag}] 들어간 지문은 웹에서 읽은 글 그대로다", texts == PASSAGES, str([(len(t), len(p), t[-30:], p[-30:]) for t, p in zip(texts, PASSAGES) if t != p]))
                else:
                    ok(f"[{tag}] 자료함에 아무것도 들어가지 않았다", len(world.user_passage_sources) == before)
                ok(f"[{tag}] 크레딧이 드는 만들기는 시작되지 않았다", world.starts() == [])
                ok(f"[{tag}] 화면에 스크립트 오류가 없다", errors == [], str(errors[:3]))
                page.context.close()
            b.close()
    finally:
        if app:
            app.terminate()
        stub.shutdown()
        from sqlalchemy import create_engine, text

        with create_engine(f"postgresql+psycopg://{g.PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:      # 이 검사가 만든 DB 를 지운다
            for name in (f"agent_eval_{g.APP}", f"agent_eval_{g.APP}_dbos"):
                c.execute(text(f'drop database if exists "{name}" with (force)'))


def fixture(web: dict) -> str:
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(web, f, ensure_ascii=False)
    f.close()
    return f.name


def stage(args, out: Path) -> None:
    import httpx

    from scripts.export_stage_check import secret

    base = args.base or DEPLOYED
    html = httpx.get(base, timeout=90).text
    js = "".join(httpx.get(base + src, timeout=90).text for src in re.findall(r'src="(/assets/[^"]+\.js)"', html))
    ok("[stage] 배포된 화면에 이번 변경이 들어 있다('지문 접기')", "지문 접기" in js)
    ok("[stage] 배포된 서버의 로그인 설정이 비어 있지 않다", bool(httpx.get(base + "/api/auth/config", timeout=60).json().get("supabase_url")))
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        errors: list[str] = []
        page = b.new_context(viewport=PHONE, device_scale_factor=2, locale="ko-KR").new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/starters/seen", lambda route: route.fulfill(status=200, content_type="application/json", body='{"ok": true}'))
        page.goto(base, wait_until="domcontentloaded")
        page.get_by_role("button", name="이메일로 로그인").click(timeout=90000)      # 쉬고 있던 서버는 깨어나는 데 시간이 걸린다
        page.fill("#login-email", secret("TEST_USER_EMAIL"))
        page.fill("#login-password", secret("TEST_USER_PASSWORD"))
        page.get_by_role("button", name="로그인", exact=True).click()
        page.locator(".composer textarea").wait_for(timeout=60000)
        page.wait_for_timeout(3000)
        incident(page, out, "stage", expect=None, register=not args.no_register, reply=args.reply, real=True)
        ok("[stage] 화면에 스크립트 오류가 없다", errors == [], str(errors[:3]))
        b.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real-model", action="store_true", help="대화 모델과 웹을 진짜로(뚝딱은 흉내 서버)")
    ap.add_argument("--stage", action="store_true", help="배포된 서버에서(뚝딱 stage 의 테스트 계정)")
    ap.add_argument("--base", help="--stage 에서 볼 서버 주소(기본: 배포된 서버)")
    ap.add_argument("--range", dest="words", help=f"범위를 말하는 둘째 말(기본: \"{SECOND}\"). 그 범위가 이미 자료함에 들어가 있어 웹까지 가지 않을 때 다른 과로 본다")
    ap.add_argument("--no-register", action="store_true", help="확인 카드의 '넣기'를 누르지 않는다")
    ap.add_argument("--reply", default="고2 영어Ⅰ이에요", help="비서가 어느 교재인지 되물으면 할 답")
    ap.add_argument("--out", help="화면과 대화 기록을 둘 폴더")
    args = ap.parse_args()
    if args.words:
        globals()["SECOND"] = args.words
    out = Path(args.out) if args.out else ROOT.parent / "docs" / "demo" / "web-passage" / ("stage" if args.stage else "real" if args.real_model else "local")
    out.mkdir(parents=True, exist_ok=True)
    try:
        stage(args, out) if args.stage else local(args, out)
    finally:
        (out / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    bad = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(bad)}/{len(results)} 통과")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
