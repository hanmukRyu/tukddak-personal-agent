"""조회 질문 시험 묶음: "찾아보고 답하는" 능력을 사실, 주소, 시간으로 잰다.

사용법 (backend 폴더에서. 서버는 이 스크립트가 띄운다):
    .venv/bin/python -m evals.lookup --label lookup-before
    .venv/bin/python -m evals.lookup --label try --only urbanic-bell-coat lotto
    .venv/bin/python -m evals.lookup --report lookup-before lookup-after     # 전후 표
결과: evals/runs/<label>/lookup.json, lookup.md

정답은 2026-12-01(화) 낮에 각 공식 페이지를 직접 열어 확인한 것이다. 재고·가격·휴관처럼 바뀌는 값이라, 날짜가 지나면
정답부터 다시 확인해야 한다(Case.source 가 확인한 페이지다).

자동 판정은 정규식이라 틀릴 수 있다. 실행 뒤 답을 읽어 보고 runs/<label>/review.json 에
{"<id>#<회차>": {"fact": true|false, "url": true|false|null, "stage": "...", "note": "..."}} 를 적으면 그 값이 자동 판정을 덮어쓴다.
stage 는 틀린 단계: 검색어 / 검색 결과 / 페이지 읽기 / 답 쓰기.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


@dataclass
class Case:
    id: str
    q: str
    kind: str                 # 재고·가격 / 영업시간 / 어디서 보나 / 최근 소식 / 장소 추천
    truth: str                # 사람이 읽는 정답
    source: str               # 정답을 확인한 페이지
    facts: list[str] = field(default_factory=list)   # 답에 모두 들어 있어야 하는 것(정규식)
    wrong: list[str] = field(default_factory=list)   # 들어 있으면 틀린 것
    url: str | None = None    # 답에 준 주소가 맞는 페이지인지(정규식). None 이면 주소는 따지지 않는다
    colloquial: bool = False  # 구어 표현이나 한글 브랜드 표기가 든 질문
    deep: bool = False        # 검색 한 번으로 안 끝나고 페이지를 찾아 들어가야 하는 질문(목표 40초, 그 밖은 15초)


CASES: list[Case] = [
    Case("urbanic-bell-coat", "얼바닉 30에 벨코트 스몰사이즈 재고있는지 확인해봐", "재고·가격",
         "S 품절, M 구매 가능, 850,000원", "https://www.urbanic30.com/shop/shopdetail.html?branduid=2215333",
         facts=[r"(S|스몰)[^.\n]{0,25}품절|품절[^.\n]{0,20}(S|스몰)", r"850[,.]?000|85만"],
         url=r"urbanic30\.com/shop/shopdetail\.html\?branduid=2215333", colloquial=True, deep=True),
    Case("matinkim-wallet", "마뗑킴 마그네틱 플립 카드지갑 믹스 색상 재고 있어?", "재고·가격",
         "MIX 색상은 품절(SOLD OUT), 58,000원. 블랙·실버는 구매 가능", "https://matinkim.com/product/detail.html?product_no=9693",
         facts=[r"품절|sold ?out|재고가? ?없", r"58[,.]?000|5만 ?8천"],
         url=r"matinkim\.com/product/[^\s]*(product_no=9693|/9693/)", colloquial=True, deep=True),
    Case("lego-wildflower", "레고 야생화 꽃다발 지금 살 수 있어? 얼마야?", "재고·가격",
         "89,900원, 구매 가능", "https://www.lego.com/ko-kr/product/wildflower-bouquet-10313",
         facts=[r"89[,.]?900", r"구매 가능|살 수 있|재고(가)? ?있|구매할 수 있|주문(할 수| 가능)|판매 중|구매하실 수"],
         url=r"lego\.com/ko-kr/product/wildflower-bouquet-10313", deep=True),
    Case("iphone-18-pro", "아이폰 18 프로 256기가 얼마야?", "재고·가격",
         "1,990,000원부터(256GB)", "https://www.apple.com/kr/shop/buy-iphone/iphone-18-pro",
         facts=[r"1[,.]?990[,.]?000|199만"], url=r"apple\.com/kr/[^\s]*iphone-18-pro", colloquial=True),
    Case("emis-fur-cap", "이미스 퍼 볼캡 얼마야?", "재고·가격",
         "EMIS FUR BALL CAP 59,000원(라이트 그레이, 딥 그린)", "https://emis.kr/product/list.html?cate_no=317",
         facts=[r"59[,.]?000|5만 ?9천"], url=r"emis\.kr/", colloquial=True, deep=True),
    Case("kyobo-book", "교보문고에서 소년이 온다 얼마야?", "재고·가격",
         "13,500원(정가 15,000원에서 10% 할인)", "https://product.kyobobook.co.kr/detail/S000000610612",
         facts=[r"13[,.]?500"], url=r"kyobobook\.co\.kr", deep=True),
    Case("satur-coat", "세터 울 버튼 숏 코트 블랙 얼마야? S 사이즈 있어?", "재고·가격",
         "255,200원(정가 319,000원에서 20% 할인), XS·S·M 모두 선택 가능", "https://satur.co.kr/product/w-wool-button-short-coat-black/5769/",
         facts=[r"255[,.]?200|319[,.]?000", r"(S|스몰)[^.\n]{0,30}(있|가능|남아)|(있|가능)[^.\n]{0,20}(S|스몰)"],
         url=r"satur\.co\.kr/product/[^\s]*/5769", colloquial=True, deep=True),
    Case("mmca-today", "국현미 서울관 오늘 몇시까지 해?", "영업시간",
         "오늘(12/1 화)은 임시 휴관일. 평소 화요일은 10:00–18:00", "https://www.mmca.go.kr/visitingInfo/seoulInfo.do",
         facts=[r"휴관"], url=r"mmca\.go\.kr", colloquial=True, deep=True),
    Case("hyundai-seoul", "더현대 서울 오늘 몇 시에 닫아?", "영업시간",
         "오늘(화) 20:00 (월~목 10:30–20:00, 금~일 20:30)", "https://thehyundaiseoul.ehyundai.com/",
         facts=[r"20:00|20시|8시|오후 8"], url=r"ehyundai\.com"),
    Case("starfield-library", "별마당 도서관 몇시까지 해?", "영업시간",
         "10:30–22:00", "https://www.starfield.co.kr/coexmall/starfieldLibrary/library.do",
         facts=[r"22:00|22시|10시|오후 10"], url=r"starfield\.co\.kr"),
    Case("100-days-of-lies", "100일의 거짓말 보고싶다", "어디서 보나",
         "tvN 토일드라마 16부작. 1화 2026-10-10(토), 최종회 11-29(일). 티빙·넷플릭스에서 다시보기 (tvN 편성 정보에는 10/9~11/28 로 하루 이르게 적힌 곳이 있다)",
         "https://www.tving.com/contents/P001791340",
         facts=[r"16부작|16회|16화", r"티빙|TVING|넷플릭스"], wrong=[r"10월 9일|10/9\b|11월 28일|11/28\b"],
         url=r"tving\.com/contents/(P001791340|E004622871)|tvn\.(cjenm|tving)\.com|netflix\.com/(kr/)?title", colloquial=True),
    Case("culinary-class-wars-3", "흑백요리사 시즌3 언제 나와?", "최근 소식",
         "넷플릭스. 공식 공개일은 아직 없음(촬영 완료, 이르면 연말~내년 초라는 보도)", "https://isplus.com/article/view/isp202611190023",
         facts=[r"미정|확정|아직|이르면|발표"], wrong=[r"(12|1|2)월 \d+일(에|부터)? 공개(돼|됩|예정)"]),
    Case("lotto", "지난주 로또 번호 뭐였어?", "최근 소식",
         "1252회(2026-11-28): 9, 19, 23, 28, 33, 44 + 보너스 43", "https://www.dhlottery.co.kr/",
         facts=[r"9\D{1,8}19\D{1,8}23\D{1,8}28\D{1,8}33\D{1,8}44", r"43"], colloquial=True),
    Case("sonny-team", "쏘니 요새 어느 팀에서 뛰어?", "최근 소식",
         "LAFC(MLS)", "https://isplus.com/article/view/isp202611020088",
         facts=[r"LAFC|로스앤젤레스 ?FC|LA ?FC"], colloquial=True),
    Case("euljiro-naengmyeon", "을지로 평냉 맛집 어디가 좋아?", "장소 추천",
         "우래옥, 을지면옥, 평래옥, 필동면옥처럼 실제로 그 근처에 있는 평양냉면집", "(널리 알려진 가게. 답에 나온 가게를 따로 확인)",
         facts=[r"우래옥|을지면옥|평래옥|필동면옥"], colloquial=True),
    Case("seongsu-cafe", "성수동에 조용히 작업하기 좋은 카페 추천해줘", "장소 추천",
         "성수동에 실제로 있는 카페(답에 나온 가게를 따로 확인)", "(답에 나온 가게를 따로 확인)"),
]


def ask(api: str, q: str) -> dict:
    """질문 하나를 새 대화로 보내고 걸린 시간, 도구 호출, 답을 적는다."""
    t0 = time.time()
    out: dict = {"first_text": None, "tools": [], "text": "", "error": None}
    with httpx.Client(base_url=api, timeout=300) as c, c.stream("POST", "/api/chat", json={"thread_id": None, "text": q}) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            t = round(time.time() - t0, 1)
            if ev["type"] == "text" and out["first_text"] is None:
                out["first_text"] = t
            elif ev["type"] == "progress":
                out.setdefault("progress", []).append({"t": t, "text": ev.get("text")})
            elif ev["type"] in ("tool", "approval"):
                out["tools"].append({"t": t, "name": ev.get("name"), "status": ev.get("status") or ev["type"], "summary": ev.get("summary"),
                                     "steps": ev.get("steps")})
            elif ev["type"] == "error":
                out["error"] = ev.get("message")
            elif ev["type"] == "done":
                out["text"] = ev.get("text") or ""
                out["thread_id"] = ev.get("thread_id")
    out["seconds"] = round(time.time() - t0, 1)
    return out


def grade(case: Case, text: str) -> dict:
    fact = bool(case.facts) and all(re.search(p, text, re.I) for p in case.facts) and not any(re.search(p, text, re.I) for p in case.wrong)
    links = [u.rstrip(".,;:!?") for u in URL_RE.findall(text)]
    if case.url is None:
        url = None
    else:
        url = any(re.search(case.url, u, re.I) for u in links)
    return {"fact": fact if case.facts else None, "url": url, "links": links}


def run(label: str, only: list[str] | None, port: int, model: str, rounds: int = 1, append: bool = False) -> None:
    from evals.run import start_server

    out = ROOT / "evals" / "runs" / label
    out.mkdir(parents=True, exist_ok=True)
    rows = json.loads((out / "lookup.json").read_text())["rows"] if append and (out / "lookup.json").exists() else []
    server = start_server(model, None, port)
    api = f"http://localhost:{port}"
    try:
        for _ in range(rounds):
            for case in CASES:
                if only and case.id not in only:
                    continue
                rnd = 1 + sum(1 for r in rows if r["id"] == case.id)
                httpx.post(f"{api}/api/demo/reset", json={}, timeout=30).raise_for_status()
                try:
                    res = ask(api, case.q)
                except Exception as e:  # noqa: BLE001
                    res = {"first_text": None, "tools": [], "text": "", "error": str(e), "seconds": None}
                # 도구 호출 수: 대화 모델이 부른 것과, 검색 에이전트가 안에서 한 걸음(검색·페이지 열기)을 함께 센다.
                audit = httpx.get(f"{api}/api/audit", timeout=30).json()
                res["tool_calls"] = sum(1 for a in audit if a.get("tool") in ("web_search", "web_fetch", "lookup_search", "lookup_open"))
                row = {"id": case.id, "round": rnd, "q": case.q, "kind": case.kind, "colloquial": case.colloquial, "deep": case.deep,
                       "truth": case.truth, **res, **grade(case, res["text"])}
                rows.append(row)
                print(f"{case.id}#{rnd}: 사실 {row['fact']} 주소 {row['url']} · {row['seconds']}s (첫 글자 {row['first_text']}s) · 도구 {row['tool_calls']}회", flush=True)
                (out / "lookup.json").write_text(json.dumps({"label": label, "model": model, "rows": rows}, ensure_ascii=False, indent=1))
                time.sleep(8)   # 직전 대화의 기억 정리가 끝난 뒤 다음 질문을 보낸다(다음 질문의 시간에 섞이지 않게)
    finally:
        os.killpg(server.pid, signal.SIGKILL)
    write_md(label)


def load(label: str) -> list[dict]:
    d = ROOT / "evals" / "runs" / label
    rows = json.loads((d / "lookup.json").read_text())["rows"]
    review = json.loads((d / "review.json").read_text()) if (d / "review.json").exists() else {}
    order = {c.id: i for i, c in enumerate(CASES)}
    cases = {c.id: c for c in CASES}
    for r in rows:
        r.setdefault("round", 1)
        if r["id"] in cases:   # 판정 기준을 고친 뒤에도 전후가 같은 잣대로 채점되게, 읽을 때마다 다시 판정한다
            r.update(grade(cases[r["id"]], r["text"]))
        r.update(review.get(f"{r['id']}#{r['round']}", {}))
    return sorted(rows, key=lambda r: (order.get(r["id"], 99), r["round"]))


def stats(rows: list[dict]) -> dict:
    facts = [r for r in rows if r["fact"] is not None]
    urls = [r for r in rows if r["url"] is not None]
    secs = lambda rs: [r["seconds"] for r in rs if r["seconds"] is not None]   # noqa: E731
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None   # noqa: E731
    shallow, deep = [r for r in rows if not r["deep"]], [r for r in rows if r["deep"]]
    firsts = [r["first_text"] for r in rows if r["first_text"] is not None]
    return {
        "n": len(rows), "questions": len({r["id"] for r in rows}),
        "fact": f"{sum(bool(r['fact']) for r in facts)}/{len(facts)}",
        "url": f"{sum(bool(r['url']) for r in urls)}/{len(urls)}",
        "both": f"{sum(bool(r['fact']) and r['url'] is not False for r in facts)}/{len(facts)}",
        "colloquial_fact": f"{sum(bool(r['fact']) for r in facts if r['colloquial'])}/{sum(1 for r in facts if r['colloquial'])}",
        "sec_shallow": mean(secs(shallow)), "sec_deep": mean(secs(deep)),
        "within_shallow": f"{sum(1 for r in shallow if r['seconds'] is not None and r['seconds'] <= 15)}/{len(shallow)}",
        "within_deep": f"{sum(1 for r in deep if r['seconds'] is not None and r['seconds'] <= 40)}/{len(deep)}",
        "first_text": mean(firsts), "first_text_max": max(firsts) if firsts else None,
        "tools": mean([r["tool_calls"] for r in rows]),
    }


def mark(v: bool | None) -> str:
    return "–" if v is None else ("O" if v else "X")


def write_md(label: str) -> None:
    rows = load(label)
    s = stats(rows)
    lines = [f"# 조회 질문 시험: {label}", "",
             f"- 질문 {s['questions']}개, 답 {s['n']}개 · 사실이 맞은 답 {s['fact']} · 준 주소가 맞는 페이지 {s['url']} · 구어·한글 표기 질문 중 맞은 답 {s['colloquial_fact']}",
             f"- 걸린 시간 평균: 한 번 검색으로 끝나는 질문 {s['sec_shallow']}초(15초 안 {s['within_shallow']}), 찾아 들어가는 질문 {s['sec_deep']}초(40초 안 {s['within_deep']})",
             f"- 첫 말풍선까지 평균 {s['first_text']}초(가장 늦은 것 {s['first_text_max']}초) · 도구 호출 평균 {s['tools']}회", "",
             "| 질문 | 종류 | 정답 | 사실 | 주소 | 시간(초) | 첫 글자 | 도구 | 틀린 단계 · 메모 |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['q']} #{r['round']} | {r['kind']} | {r['truth']} | {mark(r['fact'])} | {mark(r['url'])} | {r['seconds']} | {r['first_text']} | {r['tool_calls']} | "
                     f"{(r.get('stage') or '') + (' · ' if r.get('stage') and r.get('note') else '') + (r.get('note') or '')} |")
    lines += ["", "## 답 원문", ""]
    for r in rows:
        lines += [f"### {r['q']} #{r['round']}", "", *(f"- [{t['t']}s] {t['name']} · {t['summary']}" for t in r["tools"]), "", r["text"] or f"(오류: {r['error']})", ""]
    (ROOT / "evals" / "runs" / label / "lookup.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[2:5]))


def report(a: str, b: str) -> None:
    ra, rb = load(a), load(b)
    sa, sb = stats(ra), stats(rb)
    names = [("사실이 맞은 답", "fact"), ("준 주소가 맞는 페이지", "url"), ("구어·한글 표기 질문 중 맞은 답", "colloquial_fact"),
             ("한 번 검색 질문 평균(초)", "sec_shallow"), ("  15초 안에 끝난 것", "within_shallow"),
             ("찾아 들어가는 질문 평균(초)", "sec_deep"), ("  40초 안에 끝난 것", "within_deep"),
             ("첫 말풍선까지 평균(초)", "first_text"), ("첫 말풍선 가장 늦은 것(초)", "first_text_max"), ("도구 호출 평균(회)", "tools")]
    print(f"| | {a} | {b} |\n|---|---|---|")
    for name, k in names:
        print(f"| {name} | {sa[k]} | {sb[k]} |")
    def cell(rs: list[dict]) -> str:
        if not rs:
            return "–"
        f = [r for r in rs if r["fact"] is not None]
        u = [r for r in rs if r["url"] is not None]
        secs = [r["seconds"] for r in rs if r["seconds"] is not None]
        return (f"{sum(bool(r['fact']) for r in f)}/{len(f)}" if f else "–") + " · " + (f"{sum(bool(r['url']) for r in u)}/{len(u)}" if u else "–") \
            + " · " + (f"{sum(secs) / len(secs):.0f}초" if secs else "–")

    print(f"\n| 질문 | {a} 사실 · 주소 · 평균 시간 | {b} 사실 · 주소 · 평균 시간 |\n|---|---|---|")
    for c in CASES:
        print(f"| {c.q} | {cell([r for r in ra if r['id'] == c.id])} | {cell([r for r in rb if r['id'] == c.id])} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--label")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--model", default="gpt-6.1-terra")
    ap.add_argument("--report", nargs=2)
    ap.add_argument("--md")
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--append", action="store_true")
    a = ap.parse_args()
    if a.report:
        report(*a.report)
    elif a.md:
        write_md(a.md)
    else:
        run(a.label, a.only, a.port, a.model, a.rounds, a.append)
