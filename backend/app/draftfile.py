"""채팅에서 글로 써 드린 자료(시험지, 워크시트, 수업 계획안, 안내문)를 PDF 로 받는다 (도구 draft_export_pdf).

뚝딱에서 만든 자료는 뚝딱 웹의 내보내기로 받는다(app/export.py). 비서가 대화에서 글로 써 드린 자료는 뚝딱에 없어서 그 길로 받을 수 없었고,
비서는 "한글에 붙여 넣은 뒤 PDF 로 저장하시면 돼요"라고 돌려보냈다(2026-12-11 stage, 이슈 #66 의 1번).

- 무엇을 찍는가: 선생님이 화면에서 본 그것이다. 보여 준 카드(show_card)는 메시지에 남은 카드 값을, 메모(note_save)는 메모의 글을 서버가 직접 읽는다.
  모델이 내용을 다시 넘기지 않는다. 넘기게 하면 옮기면서 문항과 정답이 달라질 수 있다(같은 답에서 쓴 카드와 메모도 발문이 조금씩 달랐다).
- 언제의 것인가: 받기 카드를 붙이는 그때의 것을 적어 둔다(draft_files 표). 뒤에 메모를 고치거나 같은 제목의 카드를 다시 보여 줘도 그 카드로 받는 파일은 그대로다.
- 어떻게 찍는가: 서버의 Chromium 으로 인쇄용 화면을 PDF 로 찍는다. 그 화면은 스크립트를 끄고, 밖으로 나가는 요청을 모두 막고 연다.
- 한글 파일(hwp, hwpx)은 만들지 않는다. 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다(tools.py 의 도구가 그렇게 답한다).
"""

from __future__ import annotations

import hashlib
import html
import logging
import re
import time
from typing import Any, Callable

from . import db
from .export import ExportError

log = logging.getLogger("draftfile")

LOOK_BACK = 40            # 초안을 찾아 거슬러 올라가는 답의 수
LONG_REPLY = 400          # 카드도 메모도 없을 때 초안으로 치는 답의 길이
RENDER_MS = 30_000
FMT = "pdf"
# 별도 답안 영역만 새 쪽으로 넘긴다. '정답을 고르시오' 같은 발문은 답안 제목이 아니다.
_ANSWER_LABEL = r"(?:정답(?:\s*(?:및|과|[·/])\s*해설)?|해설|답안(?:지)?|교사용)"
_ANSWER_HEADING = re.compile(rf"{_ANSWER_LABEL}(?:\s*(?:[·/-]\s*교사용|\(\s*교사용\s*\)))?\s*[:：]?")
_ANSWER_CONTENT = re.compile(rf"(?<!\w){_ANSWER_LABEL}(?:은|는)?(?:\s*[:：=]\s*\S|\s+[①-⑳]|\s+[1-9A-E](?!\w))")
_ITEM_NUMBER = re.compile(r"^(?:\d+\s*번|\d+[.)])\s*[·.]?\s*")


def _starts_answer(text: str) -> bool:
    lines = text.strip().splitlines()
    label = _ITEM_NUMBER.sub("", lines[0].strip("*[] ")) if lines else ""
    return bool(_ANSWER_HEADING.fullmatch(label) or _ANSWER_CONTENT.match(label))


# ---------------------------------------------------------------- 어느 초안인가

def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


def _note(note_id: int) -> tuple[dict | None, bool]:
    row = db.one("""select n.id, n.title, n.content, coalesce(t.tainted, false) as tainted
                    from notes n left join threads t on t.id=n.source_thread_id and t.user_id=n.user_id
                    where n.id=:i and n.user_id=:u and not n.context_hidden""", i=int(note_id), u=db.uid())
    if not row:
        return None, False
    return {"kind": "note", "title": row["title"], "text": row["content"], "source": {"note_id": row["id"]}}, row["tainted"]


def _from_card(card: dict, message_id: int | None) -> dict:
    body = {k: card[k] for k in ("title", "summary", "blocks") if card.get(k)}
    return {"kind": "card", "title": card["title"], "card": body, "source": {"message_id": message_id} if message_id else {}}


def _answers(thread_id: int | None, turn_ui: list[dict], turn_text: str) -> list[dict]:
    """초안이 있을 만한 답을 최근 것부터. 지금 쓰고 있는 답(아직 적히지 않았다)이 맨 앞이다.
    다른 이야기의 답도 본다(파일로 달라는 말이 새 이야기로 갈릴 수 있다). 닫힌 이야기는 보지 않고, 비공개 이야기는 지금 이야기 안에서만 본다."""
    from .agent import _note_dependencies

    rows = db.q("""select m.id, m.content, m.meta->'tools' as tools, m.meta->'note_context_ids' as note_context_ids,
                          m.meta->'note_writes' as note_writes, t.tainted
                   from messages m join threads t on t.id=m.thread_id
                   where t.user_id=:u and m.role='assistant' and not t.closed and (t.id = cast(:t as bigint) or not t.private)
                   order by m.id desc limit :n""", u=db.uid(), t=thread_id, n=LOOK_BACK)
    historical = [
        {"id": r["id"], "tools": r["tools"] or [], "text": r["content"] or "", "tainted": r["tainted"],
         "note_ids": _note_dependencies([{"meta": {k: r[k] or [] for k in ("tools", "note_context_ids", "note_writes")}}])}
        for r in rows
    ]
    ids = set().union(*(a["note_ids"] for a in historical))
    visible = {r["id"] for r in db.q("select id from notes where user_id=:u and id=any(:ids) and not context_hidden",
                                    u=db.uid(), ids=list(ids))} if ids else set()
    return [{"id": None, "tools": turn_ui, "text": turn_text, "tainted": False, "note_ids": set()}] + [
        a for a in historical if a["note_ids"] <= visible
    ]


def find(thread_id: int | None, note_id: int | None = None, card_title: str | None = None,
         turn_ui: list[dict] | None = None, turn_text: str = "") -> tuple[dict | None, list[str], bool, set[int]]:
    """(초안, 못 찾았을 때 제시할 제목, 제목의 신뢰 표시, 모델에 넘긴 제목이 의존하는 메모).
    note_id 면 그 메모, card_title 이면 그 제목의 가장 최근 카드, 둘 다 없으면 가장 최근 답의 카드·메모·긴 본문을 고른다."""
    if note_id:
        note, tainted = _note(note_id)
        return note, [], tainted, {note["source"]["note_id"]} if note else set()
    answers = _answers(thread_id, turn_ui or [], turn_text)
    if card_title is not None:
        shown = [(a, t["card"]) for a in answers for t in reversed(a["tools"]) if (t.get("card") or {}).get("kind") == "show"]
        want = _norm(card_title)
        exact = next(((a, card) for a, card in shown if want and _norm(card["title"]) == want), None)
        if want and not exact:
            partial = {}
            for a, card in shown:
                title = _norm(card["title"])
                if title and (want in title or title in want):
                    partial.setdefault(title, (a, card))
            if len(partial) == 1:
                exact = next(iter(partial.values()))
        if exact:
            a, card = exact
            return _from_card(card, a["id"]), [], a["tainted"], a["note_ids"]
        candidates: dict[str, dict] = {}
        for a, card in shown:
            candidates.setdefault(card["title"], a)
            if len(candidates) == 8:
                break
        return None, list(candidates), any(a["tainted"] for a in candidates.values()), set().union(*(a["note_ids"] for a in candidates.values()))
    for a in answers:      # 답 사이에는 최신순, 같은 답 안에서는 카드 → 메모 → 긴 본문
        cards = [t["card"] for t in reversed(a["tools"]) if t.get("card")]
        for card in cards:
            if card.get("kind") == "show":
                return _from_card(card, a["id"]), [], a["tainted"], a["note_ids"]
        for card in cards:
            if card.get("kind") == "note" and card.get("note_id"):
                note, tainted = _note(card["note_id"])
                if note:
                    return note, [], tainted, a["note_ids"] | {note["source"]["note_id"]}
        if len(text := a["text"].strip()) >= LONG_REPLY:
            title = text.splitlines()[0].lstrip("# ").strip()[:40] or "써 드린 글"
            source = {"message_id": a["id"]} if a["id"] else {}
            return {"kind": "note", "title": title, "text": a["text"], "source": source}, [], a["tainted"], a["note_ids"]
    return None, [], False, set()


def save(thread_id: int | None, found: dict) -> int:
    """고른 초안을 그때의 모습 그대로 적어 둔다. 받기 버튼은 이것을 찍는다."""
    doc = {"kind": found["kind"], **({"card": found["card"]} if found["kind"] == "card" else {"text": found["text"]})}
    return db.one("insert into draft_files (user_id, thread_id, title, doc, source, created_at) values (:u,:t,:title,cast(:d as jsonb),cast(:s as jsonb),:n) returning id",
                  u=db.uid(), t=thread_id, title=found["title"], d=db.jsonb(doc), s=db.jsonb(found.get("source") or {}), n=db.now())["id"]


def get(draft_id: int) -> dict:
    row = db.one("select id, title, doc from draft_files where id=:i and user_id=:u", i=int(draft_id), u=db.uid())
    if not row:
        raise ExportError("NO_MATERIAL", "그 글을 찾지 못했어요. 대화에서 파일로 달라고 다시 말씀해 주세요.")
    return row


# ---------------------------------------------------------------- 인쇄용 화면

CSS = """
@page { size: A4; margin: 18mm 17mm 18mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #111; font: 11pt/1.65 "Nanum Gothic", "NanumGothic", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Malgun Gothic", sans-serif; word-break: keep-all; overflow-wrap: anywhere; }
h1 { font-size: 17pt; line-height: 1.35; margin: 0 0 2mm; }
h2 { font-size: 13pt; margin: 6mm 0 2mm; }
h3, h4, h5, h6 { font-size: 11.5pt; margin: 5mm 0 1.5mm; }
p { margin: 0 0 3mm; }
.sub { color: #555; font-size: 10pt; margin: 0 0 5mm; padding-bottom: 3mm; border-bottom: 0.4mm solid #111; }
.block { margin: 0 0 5mm; }
.item { margin: 0 0 4mm; break-inside: avoid; }
.item > b { display: block; }
.item > div { margin-top: 0.8mm; }
.row { margin: 0 0 4mm; }
.row > h2 { margin-top: 0; }
.row > h2 small { font-weight: 400; font-size: 10pt; color: #555; }
.answers { break-before: page; }
table { border-collapse: collapse; width: 100%; margin: 0 0 3mm; break-inside: avoid; }
th, td { border: 0.2mm solid #888; padding: 1.5mm 2.5mm; text-align: left; vertical-align: top; }
th { background: #f1f1f1; }
hr { border: 0; border-top: 0.2mm solid #888; margin: 5mm 0; }
ul { margin: 0 0 3mm; padding-left: 5mm; }
li { margin: 0 0 1mm; }
code { font-family: inherit; }
"""


def _t(s: Any) -> str:
    """글자 그대로. 줄바꿈은 줄바꿈으로 찍는다."""
    return html.escape(str(s if s is not None else "")).replace("\n", "<br>")


def _block(b: dict, top: bool, first: bool) -> str:
    kind = b.get("type")
    if kind == "note":      # 정답으로 시작하는 덧붙이는 말은 문제와 다른 쪽에 찍는다
        split = top and not first and _starts_answer(b["text"])
        return f'<p class="block{" answers" if split else ""}">{_t(b["text"])}</p>'
    if kind == "table":
        head = "<thead><tr>" + "".join(f"<th>{_t(c)}</th>" for c in b["columns"]) + "</tr></thead>" if b.get("columns") else ""
        rows = "".join("<tr>" + "".join(f"<td>{_t(v)}</td>" for v in r) + "</tr>" for r in b["rows"])
        return f'<table class="block">{head}<tbody>{rows}</tbody></table>'
    if kind == "list":      # 정답으로 시작하는 목록("1번 정답 ②", "정답 및 해설")도 다른 쪽에
        split = top and not first and _starts_answer(b["items"][0]["title"])
        items = "".join(f'<div class="item"><b>{f"{i}. " if b.get("numbered") else ""}{_t(it["title"])}</b>' + (f'<div>{_t(it["text"])}</div>' if it.get("text") else "") + "</div>"
                        for i, it in enumerate(b["items"], 1))
        return f'<div class="block{" answers" if split else ""}">{items}</div>'
    if kind == "rows":      # 화면에서는 눌러야 펼쳐지는 줄이다. 종이에는 모두 펼쳐 찍는다
        out = []
        for i, it in enumerate(b["items"], 1):
            aside = " · ".join(_t(x) for x in (it.get("sub"), it.get("value")) if x)
            split = top and not (first and i == 1) and _starts_answer(it["title"])
            out.append(f'<section class="row{" answers" if split else ""}"><h2>{f"{i}. " if b.get("numbered") else ""}{_t(it["title"])}'
                       + (f" <small>{aside}</small>" if aside else "") + "</h2>"
                       + "".join(_block(d, False, False) for d in it.get("detail") or []) + "</section>")
        return "".join(out)
    return ""


def _card_html(card: dict) -> str:
    head = f"<h1>{_t(card['title'])}</h1>" + (f'<p class="sub">{_t(card["summary"])}</p>' if card.get("summary") else "")
    return head + "".join(_block(b, True, i == 0) for i, b in enumerate(card.get("blocks") or []))


_BOLD = re.compile(r"\*\*(.+?)\*\*")      # 밑줄 두 개(__)는 굵은 글씨로 보지 않는다. 시험지의 빈칸(______)이 사라진다
_CODE = re.compile(r"`([^`\n]+)`")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _inline(s: str) -> str:
    s = html.escape(s)
    spans = []

    def protect(m: re.Match) -> str:
        spans.append(m.group(1))
        return f"<code>{len(spans) - 1}</code>"

    # HTML 이스케이프 뒤 넣은 표지는 사용자 문자열과 겹치지 않는다. 코드 안쪽에는 강조를 적용하지 않는다.
    s = _BOLD.sub(lambda m: f"<strong>{m.group(1)}</strong>", _CODE.sub(protect, s))
    return re.sub(r"<code>(\d+)</code>", lambda m: f"<code>{spans[int(m.group(1))]}</code>", s)


def _cells(line: str) -> list[str]:
    line = line.strip().removeprefix("|")
    cells = [""]
    for token in re.split(r"(\\[\\|]|\|)", line):
        if token == "|":
            cells.append("")
        else:
            cells[-1] += token.removeprefix("\\") if token in (r"\|", r"\\") else token
    if len(cells) > 1 and not cells[-1]:       # 맨 끝의 이스케이프되지 않은 | 는 표 테두리다
        cells.pop()
    return [cell.strip() for cell in cells]


def _markdown_html(text: str, title: str) -> str:
    """메모의 글(마크다운)을 인쇄용 화면으로. 꾸밈 표시(#, **, -, 표)만 모양으로 바꾸고 글자는 건드리지 않는다.
    "1." 같은 번호는 목록으로 바꾸지 않고 적힌 그대로 찍는다(목록으로 바꾸면 브라우저가 번호를 다시 매긴다)."""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []
    bullets: list[str] = []
    seen_heading = False

    def flush() -> None:
        if para:
            out.append("<p>" + "<br>".join(_inline(x) for x in para) + "</p>")
            para.clear()
        if bullets:
            out.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in bullets) + "</ul>")
            bullets.clear()

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush()
            level = min(len(m.group(1)), 6)
            heading = re.sub(r"[ \t]+#+$", "", m.group(2)).strip() or m.group(2)
            split = bool(out) and level <= 2 and _starts_answer(heading)
            out.append(f'<h{level}{" class=answers" if split else ""}>{_inline(heading)}</h{level}>')
            seen_heading = True
        elif re.match(r"^\s*([-*])(\s*\1){2,}\s*$", line):      # 밑줄만 있는 줄은 답을 적는 칸이다. 가로줄로 바꾸지 않는다
            flush()
            out.append("<hr>")
        elif "|" in line and i + 1 < len(lines) and _TABLE_RULE.match(lines[i + 1]) and "-" in lines[i + 1]:
            flush()
            head, rows = _cells(line), []
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>")
            continue
        elif re.match(r"^\s*[-*+]\s+\S", line):
            if para:
                flush()
            bullets.append(re.sub(r"^\s*[-*+]\s+", "", line))
        elif not line.strip():
            flush()
        else:
            if bullets:
                flush()
            para.append(line.strip())
        i += 1
    flush()
    head = "" if seen_heading and text.lstrip().startswith("#") else f"<h1>{_t(title)}</h1>"
    return head + "".join(out)


def splits_answers(row: dict) -> bool:
    """별도 답안 영역이 다음 쪽에서 시작하고 그 앞에 명시된 정답·해설이 없는가."""
    page = page_html(row)
    body = page[page.index("<body>"):]
    split = re.search(r'<\w+ class=(?:"(?:block |row )answers"|answers)>', body)
    if not split:
        return False
    # 실제 인쇄 순서에서 새 쪽 이전에 붙은 정답·해설이 있으면 전체를 분리했다고 할 수 없다.
    prefix = html.unescape(re.sub(r"<[^>]*>", "\n", body[:split.start()]))
    return not _ANSWER_CONTENT.search(prefix)


def page_html(row: dict) -> str:
    doc = row["doc"]
    body = _card_html(doc["card"]) if doc.get("kind") == "card" else _markdown_html(doc.get("text") or "", row["title"])
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(row["title"])}</title><style>{CSS}</style></head><body>{body}</body></html>'


# ---------------------------------------------------------------- 찍기, 잠깐 두기, 내주기

def render(page: str) -> bytes:
    """인쇄용 화면을 Chromium 으로 PDF 로 찍는다. 스크립트는 끄고, 밖으로 나가는 요청은 모두 막는다(화면에는 선생님의 글만 있다)."""
    from playwright.sync_api import Error as PWError
    from playwright.sync_api import sync_playwright

    from .browser import launch

    try:
        with sync_playwright() as p:
            b = launch(p)
            try:
                ctx = b.new_context(java_script_enabled=False, locale="ko-KR", service_workers="block")
                ctx.route("**/*", lambda route: route.abort())
                pg = ctx.new_page()
                pg.set_content(page, wait_until="load", timeout=RENDER_MS)
                return pg.pdf(prefer_css_page_size=True, print_background=True)
            finally:
                b.close()
    except PWError as e:      # 오류 글에는 선생님의 글이 섞일 수 있다. 종류만 남긴다
        log.warning("draft pdf failed in the browser: %s", type(e).__name__)
        raise ExportError("WEB", "PDF 를 만들지 못했어요. 잠시 뒤에 다시 받아 주세요.") from None


def _pages(data: bytes) -> int | None:
    try:
        import pypdfium2

        from .materials import _pdf_lock

        with _pdf_lock:      # 업로드의 PDFium 호출과 같은 프로세스 잠금을 쓴다
            pdf = pypdfium2.PdfDocument(data)
            try:
                return len(pdf)
            finally:
                pdf.close()
    except Exception:  # noqa: BLE001  (쪽수는 버튼 옆에 보이는 값일 뿐이다)
        return None


def _key(draft_id: int) -> str:
    return hashlib.sha256(f"{db.uid()}\0draft\0{draft_id}".encode()).hexdigest()[:32]


def make(draft_id: int, step: Callable[[str], None] = lambda s: None) -> dict:
    """적어 둔 초안을 PDF 로 찍어 잠깐 둔다. {name, pages, bytes, sec, download}. 안 되면 ExportError."""
    from . import export

    row = get(draft_id)
    key, asked = _key(draft_id), time.monotonic()
    with export._lock(key):
        m = export._files.recent(key, asked)
        if m:      # 기다리는 사이에 같은 부탁이 먼저 끝났다(버튼을 두 번 눌렀다)
            return m
        if not export._gate.acquire(timeout=export.GATE_WAIT_SEC):
            raise ExportError("BUSY", "지금 다른 파일을 만들고 있어서 바로 하지 못했어요. 잠시 뒤에 다시 받아 주세요.")
        started = time.monotonic()
        try:
            step("PDF 로 찍는 중")
            data = render(page_html(row))
        finally:
            export._gate.release()
        if not data.startswith(b"%PDF"):
            raise ExportError("WEB", "PDF 가 온전하지 않아요. 잠시 뒤에 다시 받아 주세요.")
        meta = {"name": export.filename(row["title"], FMT), "pages": _pages(data), "bytes": len(data), "sec": round(time.monotonic() - started, 1)}
        return export._files.save((db.uid(), int(draft_id), "draft-pdf"), key, meta, data)


def fetch(draft_id: int, download: str) -> dict:
    from . import export

    get(draft_id)
    got = export._files.read((db.uid(), int(draft_id), "draft-pdf"), download)
    if not got:
        raise ExportError("DOWNLOAD_EXPIRED", "받을 파일이 없거나 시간이 지났어요. 대화의 받기 버튼을 다시 눌러 주세요.")
    return got
