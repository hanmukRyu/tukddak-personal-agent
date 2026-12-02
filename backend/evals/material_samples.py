"""검증에 쓰는 시험용 자료를 만든다: 시험지를 찍은 것 같은 사진, PDF, 한글 파일(.hwpx), 옛 한글 파일(.hwp)의 앞머리.

실제 선생님의 자료가 아니라 이 파일이 그려 낸 것이다. 사진은 종이를 조금 기울이고 그늘을 넣어 휴대폰으로 찍은 것처럼 만든다
(진짜 휴대폰 사진과 같지는 않다. README 의 '확인하지 못한 것' 참고).
"""

from __future__ import annotations

import io
import textwrap
import zipfile
from pathlib import Path

FONTS = {
    "latin": ["/System/Library/Fonts/Supplemental/Times New Roman.ttf", "/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"],
    "korean": ["/System/Library/Fonts/AppleSDGothicNeo.ttc", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
               "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
}


def _font(kind: str, size: int):
    from PIL import ImageFont

    for path in FONTS[kind]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _hangul(text: str) -> bool:
    return any("가" <= c <= "힣" or c in "①②③④⑤" for c in text)


def page_image(blocks: list[dict], width: int = 1240, title: str = "", underline: str = ""):
    """문항들을 시험지 한 쪽처럼 그린다. blocks: [{number, instruction, passage, choices}]. underline 의 글귀에는 밑줄을 긋는다."""
    from PIL import Image, ImageDraw

    size, pad = 30, 70
    latin, korean, bold = _font("latin", size), _font("korean", size - 2), _font("korean", size)
    img = Image.new("RGB", (width, 3200), "white")
    d = ImageDraw.Draw(img)
    y = pad
    if title:
        d.text((pad, y), title, font=_font("korean", 34), fill="black")
        y += 64
        d.line((pad, y, width - pad, y), fill="black", width=3)
        y += 34
    wrap = int((width - 2 * pad) / (size * 0.47))
    for b in blocks:
        if b.get("instruction") or b.get("number"):
            head = f"{b['number']}. " if b.get("number") else ""
            for line in textwrap.wrap(head + (b.get("instruction") or ""), int(wrap * 0.58)) or [head]:
                d.text((pad, y), line, font=bold, fill="black")
                y += size + 14
            y += 8
        for para in (b.get("passage") or "").split("\n"):
            for line in textwrap.wrap(para, wrap) or [""]:
                d.text((pad + 16, y), line, font=korean if _hangul(line) else latin, fill="black")
                if underline and underline in line:
                    x0 = pad + 16 + d.textlength(line[: line.index(underline)], font=latin)
                    d.line((x0, y + size + 4, x0 + d.textlength(underline, font=latin), y + size + 4), fill="black", width=2)
                y += size + 12
            y += 6
        y += 10
        for c in b.get("choices") or []:
            d.text((pad + 16, y), c, font=korean if _hangul(c[1:]) else latin, fill="black")
            if not _hangul(c[1:]):
                d.text((pad + 16, y), c[0], font=korean, fill="black")
            y += size + 16
        y += 36
    return img.crop((0, 0, width, min(3200, y + pad)))


def photo(blocks: list[dict], title: str = "", underline: str = "", tilt: float = 1.6, quality: int = 78) -> bytes:
    """시험지를 책상 위에 놓고 휴대폰으로 찍은 것 같은 사진(JPEG)."""
    from PIL import Image, ImageDraw, ImageFilter

    page = page_image(blocks, title=title, underline=underline)
    w, h = page.size
    desk = Image.new("RGB", (w + 220, h + 260), (118, 104, 92))
    turned = page.convert("RGBA").rotate(tilt, expand=True, resample=Image.BICUBIC)
    desk.paste(turned, (110, 120), turned)
    shade = Image.new("L", desk.size, 0)      # 한쪽에서 드리운 그늘
    sd = ImageDraw.Draw(shade)
    for i in range(0, desk.size[0], 8):
        sd.rectangle((i, 0, i + 8, desk.size[1]), fill=int(70 * i / desk.size[0]))
    desk = Image.composite(Image.new("RGB", desk.size, (40, 40, 44)), desk, shade.filter(ImageFilter.GaussianBlur(30)))
    desk = desk.filter(ImageFilter.GaussianBlur(0.6))
    out = io.BytesIO()
    desk.save(out, "JPEG", quality=quality)
    return out.getvalue()


def picture(blocks: list[dict], **kw) -> bytes:
    """기울이지 않은 깨끗한 그림(화면 캡처 같은 것)."""
    out = io.BytesIO()
    page_image(blocks, **kw).save(out, "PNG")
    return out.getvalue()


def image_pdf(pages: list[bytes]) -> bytes:
    """그림만 든 PDF(스캔본처럼 글자층이 없다)."""
    from PIL import Image

    imgs = [Image.open(io.BytesIO(p)).convert("RGB") for p in pages]
    out = io.BytesIO()
    imgs[0].save(out, "PDF", save_all=True, append_images=imgs[1:], resolution=150)
    return out.getvalue()


def text_pdf(blocks: list[dict], title: str = "", underline: str = "", repeat: int = 1) -> bytes:
    """글자층이 있는 PDF. 브라우저(Chromium)로 찍는다. repeat 로 같은 쪽을 여러 번 넣어 긴 PDF 를 만든다."""
    import html as _html

    from playwright.sync_api import sync_playwright

    def para(text: str) -> str:
        t = _html.escape(text)
        return t.replace(_html.escape(underline), f"<u>{_html.escape(underline)}</u>") if underline else t

    one = "".join(
        f"<div class=q><p class=h><b>{_html.escape(str(b.get('number') or ''))}{'. ' if b.get('number') else ''}</b>{_html.escape(b.get('instruction') or '')}</p>"
        + "".join(f"<p>{para(x)}</p>" for x in (b.get("passage") or "").split("\n"))
        + "".join(f"<p class=c>{_html.escape(c)}</p>" for c in b.get("choices") or []) + "</div>" for b in blocks)
    doc = ("<meta charset=utf-8><style>body{font:13pt 'Times New Roman',serif;margin:18mm}h1{font:16pt sans-serif}.q{margin-bottom:9mm}"
           ".h{font-family:sans-serif}.c{margin:2mm 0}section{page-break-after:always}</style>"
           + "".join(f"<section>{f'<h1>{_html.escape(title)}</h1>' if title else ''}{one}</section>" for _ in range(repeat)))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(doc)
        data = page.pdf(format="A4")
        browser.close()
    return data


def hwpx(paragraphs: list[str], underline: str = "") -> bytes:
    """한글 파일(.hwpx). 문단마다 한 줄. underline 의 글귀는 밑줄 친 글자 모양으로 넣는다."""
    from xml.sax.saxutils import escape

    def run(text: str, pr: int = 0) -> str:
        return f'<hp:run charPrIDRef="{pr}"><hp:t>{escape(text)}</hp:t></hp:run>'

    body = []
    for i, text in enumerate(paragraphs):
        if underline and underline in text:
            a, b = text.split(underline, 1)
            runs = run(a) + run(underline, 1) + run(b)
        else:
            runs = run(text)
        body.append(f'<hp:p id="{i}" paraPrIDRef="0" styleIDRef="0">{runs}</hp:p>')
    ns = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head"'
    section = f'<?xml version="1.0" encoding="UTF-8"?><hs:sec {ns}>{"".join(body)}</hs:sec>'
    header = (f'<?xml version="1.0" encoding="UTF-8"?><hh:head {ns}><hh:refList><hh:charProperties itemCnt="2">'
              '<hh:charPr id="0" height="1000"><hh:underline type="NONE" shape="SOLID" color="#000000"/></hh:charPr>'
              '<hh:charPr id="1" height="1000"><hh:underline type="BOTTOM" shape="SOLID" color="#000000"/></hh:charPr>'
              '</hh:charProperties></hh:refList></hh:head>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip")
        z.writestr("version.xml", '<?xml version="1.0" encoding="UTF-8"?><hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" tagetApplication="WORDPROCESSOR" major="5" minor="1"/>')
        z.writestr("Contents/header.xml", header)
        z.writestr("Contents/section0.xml", section)
        z.writestr("Contents/content.hpf", '<?xml version="1.0" encoding="UTF-8"?><opf:package xmlns:opf="http://www.idpf.org/2007/opf/"/>')
    return out.getvalue()


def old_hwp() -> bytes:
    """옛 한글 파일(.hwp)의 앞머리만 흉내 낸 것. 읽지 못하는 형식을 어떻게 알리는지 볼 때 쓴다."""
    return b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 40 + "HWP Document File".encode() + b"\x00" * 600


def docx() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", "<w:document/>")
    return out.getvalue()
