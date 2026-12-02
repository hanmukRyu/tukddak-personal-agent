"""찍어 둔 화면(docs/demo/mockup/manifest.json)으로 한 장짜리 목업 페이지(index.html)를 만든다. scripts/shoot_mockup.py 가 부른다.

페이지는 그림 파일(shots/*.jpg)을 옆에 두고 가리킨다. 링크로 게시할 때는 index.html 과 shots/ 를 함께 올린다.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

GROUP_NOTE = {
    "보낸 자료": "사진, PDF, 한글 파일, 주소를 보내면 무엇을 해 달라는 것인지 알아채고 그 일을 한다.",
    "뚝딱 자료 만들기": "대화에서 변형문제와 워크북을 만든다. 크레딧이 드는 일은 확인 카드의 버튼을 눌러야 시작된다.",
    "파일 받기": "만든 자료를 PDF 와 한글 파일로 이 앱에서 바로 받는다.",
    "일정·기억·메모": "일정을 넣고, 말해 둔 것을 기억하고, 목록을 정리해 둔다.",
    "찾아보기": "웹에서 찾아 확인하고, 오래 걸리는 조사는 작업 카드로 맡는다.",
    "그 밖의 화면": "아래 탭의 다른 화면들.",
}
NOT_SHOWN = [
    "휴대폰의 실제 카메라 화면과 사진첩. '사진 찍기'를 누른 뒤의 화면은 휴대폰이 띄우는 것이라 찍지 못했다.",
    "진짜 휴대폰으로 찍은 사진. 여기 나오는 시험지 사진은 그려서 기울이고 그늘을 넣은 것이다.",
    "실제 뚝딱 계정의 화면. 여기의 학교, 폴더, 지문, 잔액은 흉내 서버에 넣어 둔 지어낸 값이다(뚝딱 stage 에서 따로 확인한 상황에는 표시를 달았다).",
    "구글 캘린더 연결. 여기의 일정은 앱 안의 데모 캘린더다.",
    "받은 PDF 와 한글 파일의 속 모습. 파일이 내려오는 데까지만 찍었다.",
    "카카오톡 같은 앱 안 브라우저에서의 모습.",
]

CSS = """
/* 배치: 맨 위에 기능 목차, 그 아래 기능 묶음마다 상황들. 상황 하나는 휴대폰 화면이 왼쪽에서 오른쪽으로 이어지는 한 줄이다. */
:root {
  --bg: #f4f6f3; --panel: #ffffff; --ink: #18211b; --sub: #58645b; --faint: #8b958d; --line: #dfe5df;
  --accent: #1f8a4c; --accent-soft: #e2f3e7; --stage: #2a5fb0; --stage-soft: #e4ecf8; --warn: #a2500c; --warn-soft: #fbeedd; --device: #1c211d;
  --display: 'Gowun Dodum', 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif;
  --body: 'IBM Plex Sans KR', 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #121613; --panel: #1b211c; --ink: #e9efe9; --sub: #a7b3a9; --faint: #7c887f; --line: #2c352e;
  --accent: #5fd08a; --accent-soft: #1c3526; --stage: #8fb6f2; --stage-soft: #1d2a40; --warn: #f0b070; --warn-soft: #3a2a17; --device: #050605; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #121613; --panel: #1b211c; --ink: #e9efe9; --sub: #a7b3a9; --faint: #7c887f; --line: #2c352e;
  --accent: #5fd08a; --accent-soft: #1c3526; --stage: #8fb6f2; --stage-soft: #1d2a40; --warn: #f0b070; --warn-soft: #3a2a17; --device: #050605; color-scheme: dark }
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--ink); font-family: var(--body); font-size: 15px; line-height: 1.6; }
.wrap { max-width: 1240px; margin: 0 auto; padding-block: 28px 80px; padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); display: flex; flex-direction: column; gap: 44px; }
h1, h2, h3 { font-family: var(--display); font-weight: 400; text-wrap: balance; margin: 0; letter-spacing: -.2px; }
h1 { font-size: clamp(28px, 4.4vw, 40px); line-height: 1.2; }
h2 { font-size: 25px; line-height: 1.3; }
h3 { font-size: 19px; line-height: 1.35; }
p { margin: 0; }
a { color: inherit; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; border-radius: 6px; }
.top { display: flex; flex-direction: column; gap: 14px; }
.top p { max-width: 68ch; color: var(--sub); }
.how { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 13.5px; color: var(--sub); }
.how > span { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 7px; min-width: 0; }
.tag { display: inline-flex; align-items: center; min-height: 24px; padding: 2px 10px; border-radius: 12px; font-size: 12.5px; font-weight: 500; line-height: 1.4; background: var(--accent-soft); color: var(--accent); }
.tag.stage { background: var(--stage-soft); color: var(--stage); }
.tag.warn { background: var(--warn-soft); color: var(--warn); }
.toc { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 22px 28px; padding: 22px; background: var(--panel); border: 1px solid var(--line); border-radius: 18px; }
.toc section { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.toc h3 { font-size: 17px; }
.toc h3 a { text-decoration: none; }
.toc ol { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 5px; }
.toc li a { display: block; font-size: 14px; color: var(--sub); text-decoration: none; line-height: 1.45; }
.toc li a:hover { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
.wrap > * { min-width: 0; }
.group { display: flex; flex-direction: column; gap: 26px; scroll-margin-top: 16px; min-width: 0; }
.group-head { display: flex; flex-direction: column; gap: 4px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.group-head p { color: var(--sub); max-width: 68ch; }
.scene { display: flex; flex-direction: column; gap: 12px; scroll-margin-top: 16px; min-width: 0; }
.scene-head { display: flex; flex-direction: column; gap: 6px; }
.scene-head p { color: var(--sub); max-width: 72ch; }
.tags { display: flex; flex-wrap: wrap; gap: 6px; }
.reel { position: relative; min-width: 0; }
.strip { display: flex; gap: 18px; min-width: 0; max-width: 100%; overflow-x: auto; scroll-snap-type: x mandatory; padding: 6px 2px 14px; scrollbar-width: thin; }
.step { flex: none; width: 262px; scroll-snap-align: start; display: flex; flex-direction: column; gap: 10px; margin: 0; }
.device { display: block; width: 100%; padding: 7px; border: 0; border-radius: 30px; background: var(--device); cursor: zoom-in; }
.device img { display: block; width: 100%; height: auto; aspect-ratio: 390 / 844; border-radius: 24px; background: var(--panel); }
.step figcaption { display: grid; grid-template-columns: auto 1fr; gap: 8px; font-size: 13.5px; line-height: 1.5; color: var(--ink); }
.step figcaption b { font-family: var(--display); font-weight: 400; font-size: 13px; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; background: var(--accent-soft); color: var(--accent); font-variant-numeric: tabular-nums; }
.nav { display: flex; gap: 6px; justify-content: flex-end; }
.nav button { width: 34px; height: 34px; border-radius: 50%; border: 1px solid var(--line); background: var(--panel); color: var(--ink); font-size: 16px; cursor: pointer; }
.nav button:disabled { opacity: .35; cursor: default; }
.missing { padding: 22px; background: var(--panel); border: 1px solid var(--line); border-radius: 18px; display: flex; flex-direction: column; gap: 10px; }
.missing ul { margin: 0; padding-left: 18px; color: var(--sub); display: flex; flex-direction: column; gap: 4px; max-width: 80ch; }
dialog { padding: 0; border: 0; background: transparent; max-width: min(94vw, 460px); max-height: 96vh; }
dialog::backdrop { background: rgba(0, 0, 0, .72); }
dialog img { display: block; width: 100%; max-height: 92vh; object-fit: contain; border-radius: 22px; }
dialog button { position: fixed; top: calc(12px + env(safe-area-inset-top, 0px)); right: max(12px, env(safe-area-inset-right, 0px)); width: 40px; height: 40px; border-radius: 50%; border: 0; background: var(--panel); color: var(--ink); font-size: 18px; cursor: pointer; }
@media (max-width: 520px) { .step { width: 236px; } .toc { padding: 16px; } }
@media (prefers-reduced-motion: reduce) { .strip { scroll-behavior: auto; } }
"""

JS = """
document.querySelectorAll('.reel').forEach((reel) => {
  const strip = reel.querySelector('.strip'), [prev, next] = reel.querySelectorAll('.nav button');
  const step = () => (strip.querySelector('.step')?.getBoundingClientRect().width ?? 260) + 18;
  const sync = () => { prev.disabled = strip.scrollLeft < 4; next.disabled = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 4; };
  const smooth = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  prev.addEventListener('click', () => strip.scrollBy({ left: -step() * 2, behavior: smooth }));
  next.addEventListener('click', () => strip.scrollBy({ left: step() * 2, behavior: smooth }));
  strip.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight') { e.preventDefault(); strip.scrollBy({ left: step(), behavior: smooth }); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); strip.scrollBy({ left: -step(), behavior: smooth }); }
  });
  strip.addEventListener('scroll', sync, { passive: true });
  new ResizeObserver(sync).observe(strip);
  sync();
});
const zoom = document.getElementById('zoom'), big = zoom.querySelector('img');
document.querySelectorAll('.device').forEach((b) => b.addEventListener('click', () => {
  const img = b.querySelector('img');
  big.src = img.src; big.alt = img.alt;
  zoom.showModal();
}));
zoom.addEventListener('click', (e) => { if (e.target !== big) zoom.close(); });
"""


def build(out: Path) -> None:
    data = json.loads((out / "manifest.json").read_text())
    scenes = [s for s in data["scenes"] if s.get("steps")]
    groups: dict[str, list[dict]] = {}
    for s in scenes:
        groups.setdefault(s["group"], []).append(s)
    e = html.escape
    gid = {g: f"group-{i + 1}" for i, g in enumerate(groups)}

    toc = "".join(
        f'<section><h3><a href="#{gid[g]}">{e(g)}</a></h3><ol>'
        + "".join(f'<li><a href="#{s["id"]}">{e(s["title"])}</a></li>' for s in items) + "</ol></section>"
        for g, items in groups.items())

    def scene(s: dict) -> str:
        tags = f'<span class="tag">{e(s.get("run") or "앱에서 실제로 돌림")}</span>'
        if s.get("also"):
            tags += f'<span class="tag stage">{e(s["also"])}</span>'
        if s.get("error"):
            tags += '<span class="tag warn">찍는 도중에 멈춘 상황</span>'
        steps = "".join(
            f'<figure class="step"><button type="button" class="device" aria-label="{i + 1}번 화면 크게 보기">'
            f'<img src="{e(st["img"])}" alt="{e(st["caption"])}" loading="lazy" width="390" height="844"></button>'
            f'<figcaption><b>{i + 1}</b><span>{e(st["caption"])}</span></figcaption></figure>' for i, st in enumerate(s["steps"]))
        return (f'<article class="scene" id="{s["id"]}"><div class="scene-head"><h3>{e(s["title"])}</h3><p>{e(s["about"])}</p><div class="tags">{tags}</div></div>'
                f'<div class="reel"><div class="strip" tabindex="0" role="group" aria-label="{e(s["title"])} 화면 순서">{steps}</div>'
                '<div class="nav"><button type="button" aria-label="앞 화면">‹</button><button type="button" aria-label="다음 화면">›</button></div></div></article>')

    body = "".join(
        f'<section class="group" id="{gid[g]}"><div class="group-head"><h2>{e(g)}</h2><p>{e(GROUP_NOTE.get(g, ""))}</p></div>'
        + "".join(scene(s) for s in items) + "</section>" for g, items in groups.items())
    shots = sum(len(s["steps"]) for s in scenes)
    page = f"""<title>뚝딱 비서 목업</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Dodum&family=IBM+Plex+Sans+KR:wght@400;500;600&display=swap">
<style>{CSS}</style>
<div class="wrap">
  <header class="top">
    <h1>뚝딱 비서가 하는 일, 상황별 화면</h1>
    <p>선생님이 어떤 말을 하거나 무엇을 보내면 화면에 무엇이 어떤 순서로 나오는지 모았다. 상황 {len(scenes)}개, 화면 {shots}장이다.
       화면을 누르면 크게 보인다.</p>
    <p>여기의 화면은 모두 휴대폰 크기로 띄운 실제 앱을 돌려 찍은 것이다({e(data.get("shot_on", ""))}). 코드만 보고 그린 화면은 없다.
       대화는 실제 모델이 답한 것이라 찍을 때마다 말이 조금씩 달라진다. 뚝딱은 흉내 서버를 썼다. 그래서 학교, 폴더, 지문, 잔액은 지어낸 값이고 크레딧은 나가지 않았다.</p>
    <div class="how">
      <span><span class="tag">앱에서 실제로 돌림</span>이 페이지를 만들 때 그 상황을 실제로 돌려 찍었다</span>
      <span><span class="tag stage">뚝딱 stage 에서도 확인</span>같은 흐름을 실제 뚝딱 stage 의 테스트 계정으로도 돌려 봤다</span>
    </div>
  </header>
  <nav class="toc" aria-label="기능 목차">{toc}</nav>
  {body}
  <section class="missing">
    <h2>화면으로 보여 주지 못한 것</h2>
    <ul>{"".join(f"<li>{e(x)}</li>" for x in NOT_SHOWN)}</ul>
  </section>
</div>
<dialog id="zoom" aria-label="크게 보기"><img src="" alt=""><button type="button" aria-label="닫기">×</button></dialog>
<script>{JS}</script>
"""
    (out / "index.html").write_text(page)
    used = {st["img"].split("/")[-1] for sc in scenes for st in sc["steps"]}
    for f in (out / "shots").glob("*.jpg"):      # 다시 찍으면서 쓰이지 않게 된 화면은 치운다
        if f.name not in used:
            f.unlink()
