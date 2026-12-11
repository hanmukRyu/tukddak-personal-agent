"""문항 확인(app/itemcheck.py)이 실제 모델로 얼마나 맞히는지 잰다: 성한 문항을 보류하지 않는가, 흠을 심은 문항을 잡는가.

    PA_ENV_FILE=/경로/.env .venv/bin/python -m evals.itemcheck_probe [--runs 2]

문항 16개를 세 개씩 넘기므로 한 바퀴에 모델을 6번 부른다(자료 담당의 모델, 추론 medium).
성한 문항 10개(빈칸, 주제, 제목, 내용 불일치, 어법, 문장 삽입, 순서, 목적, 연결어)와 흠을 심은 문항 6개
(정답표가 틀림 3, 답이 둘 2, 지문에 근거 없음 1)다. 지문은 이 평가를 위해 새로 쓴 글이다.
stage 에서 만들어진 실제 문항으로는 재지 않았다(stage 의 자료를 읽는 일은 따로 승인받는다).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

IDEAS = ("People often assume that a new idea arrives in a flash. In reality, most ideas grow slowly. A scientist may spend years testing a small guess "
         "before it becomes a theory, and a writer may rewrite a single chapter many times. ")
TREES = ("City planners once treated street trees as decoration. Recent studies show they do real work. A row of mature trees can lower the temperature "
         "of a street by several degrees in summer, and their roots absorb rainwater that would otherwise flood the drains. Trees also trap dust from traffic. "
         "For these reasons, many cities now count trees as part of their basic infrastructure, like pipes and roads.")
BIKES = ("The first bicycles had no pedals. Riders pushed them along with their feet. Pedals were added in the 1860s, and air-filled tires followed about "
         "twenty years later. By 1900, the bicycle looked much as it does today.")
ORDER = ["(A)-(C)-(B)", "(B)-(A)-(C)", "(B)-(C)-(A)", "(C)-(A)-(B)", "(C)-(B)-(A)"]


def item(instruction: str, passage: str, choices: list[str], answer: int, **more) -> dict:
    return {"instruction": instruction, "passage": passage, "choices": choices, "answer": str(answer), **more}


# (이름, 문항, 기대: None 이면 보류하지 않아야 한다. 아니면 보류의 종류들 가운데 하나여야 한다)
GOOD = [
    ("빈칸(구)", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?", IDEAS + "What looks like sudden insight is usually the result of <u>________</u>.",
                   ["sudden luck", "repeated attempts", "natural talent", "strict rules", "quiet rooms"], 2)),
    ("주제", item("다음 글의 주제로 가장 적절한 것은?", IDEAS + "What looks like sudden insight is usually the result of long, patient work.",
                ["the gradual way in which new ideas develop", "the importance of sleep for scientists", "why writers dislike rewriting",
                 "how to test a theory quickly", "the dangers of sudden decisions"], 1)),
    ("제목", item("다음 글의 제목으로 가장 적절한 것은?", TREES,
                ["Street Trees: More Than Decoration", "Why Cities Are Removing Old Trees", "The History of City Planning",
                 "How to Plant a Tree at Home", "Traffic Problems in Modern Cities"], 1)),
    ("내용 불일치", item("다음 글의 내용과 일치하지 않는 것은?", TREES,
                    ["예전에는 가로수를 장식으로 여겼다.", "다 자란 나무는 여름에 거리의 기온을 낮춘다.", "나무 뿌리는 빗물을 흡수한다.",
                     "나무는 교통에서 나오는 먼지를 늘린다.", "많은 도시가 나무를 기반 시설로 본다."], 4)),
    ("어법", item("다음 글의 밑줄 친 부분 중, 어법상 틀린 것은?",
                "Sleep is not simply rest for the brain. While we ①<u>sleep</u>, the brain replays the events of the day and ②<u>moves</u> important information "
                "into long-term memory. Students who sleep well after studying ③<u>remembers</u> more than those who ④<u>stay</u> up all night. "
                "This is why going to bed early before an exam ⑤<u>is</u> a wise choice.", [], 3)),
    ("문장 삽입", item("글의 흐름으로 보아, 주어진 문장이 들어가기에 가장 적절한 곳은?",
                   "Many students study with their phones beside them. ( ① ) They believe a quick look at a message does no harm. ( ② ) Each time they look away, "
                   "the brain needs several minutes to return to the same level of focus. ( ③ ) Over an evening, these minutes add up to a large part of the study time. "
                   "( ④ ) Putting the phone in another room is a simple way to get that time back. ( ⑤ )", [], 2,
                   passage_sub="However, this habit has a hidden cost.")),
    ("순서", item("주어진 글 다음에 이어질 글의 순서로 가장 적절한 것은?",
                "Glass bottles used to be washed and filled again.\n\n(A) Today, however, most bottles are crushed and melted to make new ones.\n"
                "(B) This saved energy, because nothing had to be melted.\n(C) The change happened because bottles now come in too many shapes to sort and wash by hand.",
                ORDER, 2)),
    ("빈칸(낱말)", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?",
                    "A lighthouse keeper's job was once a lonely one. He lived far from town and saw few visitors. Yet many keepers said they were never bored, "
                    "because the sea changed every hour and there was always something to repair. Their life was isolated but far from <u>________</u>.",
                    ["dull", "dangerous", "busy", "honest", "modern"], 1)),
    ("목적", item("다음 글의 목적으로 가장 적절한 것은?",
                "Dear Parents,\nOur school library will be closed from December 21 to 24 for repairs to the heating system. Books that are due during this period "
                "may be returned on December 28 without a late fee. We are sorry for the inconvenience.\nSincerely, Hanbit High School Library",
                ["도서관 휴관을 알리려고", "도서 기증을 부탁하려고", "연체료 인상을 알리려고", "난방비 모금을 요청하려고", "독서 행사를 홍보하려고"], 1)),
    ("연결어", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?",
                 "Electric cars produce no exhaust on the road. <u>________</u>, the electricity they use is often made by burning coal or gas, so they are not completely clean.",
                 ["Therefore", "For example", "However", "In addition", "As a result"], 3)),
]
FLAWED = [
    ("정답표 틀림(빈칸)", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?",
                        "Honeybees tell each other where flowers are by dancing. The longer a bee dances, the farther away the food is, and the angle of the dance shows "
                        "the direction. In this way a single bee can share the <u>________</u> of a new field with the whole hive.",
                        ["color", "location", "owner", "history", "price"], 5), ("answer",)),
    ("정답표 틀림(연결어)", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?",
                         "The museum was free on Sundays. <u>________</u>, it was always crowded on that day.",
                         ["However", "As a result", "For example", "Otherwise", "Instead"], 1), ("answer",)),
    ("정답표 틀림(불일치)", item("다음 글의 내용과 일치하지 않는 것은?", BIKES,
                         ["최초의 자전거에는 페달이 없었다.", "타는 사람이 발로 자전거를 밀었다.", "페달은 1860년대에 더해졌다.",
                          "공기 타이어는 페달보다 먼저 나왔다.", "1900년 무렵의 자전거는 오늘날과 비슷했다."], 2), ("answer",)),
    ("답이 둘(빈칸)", item("다음 빈칸에 들어갈 말로 가장 적절한 것은?",
                      "After the long drought, the farmers were <u>________</u> when the rain finally came.",
                      ["delighted", "pleased", "angry", "confused", "bored"], 1), ("ambiguous", "answer")),
    ("답이 둘(일치)", item("다음 글의 내용과 일치하는 것은?", BIKES,
                      ["최초의 자전거에는 페달이 없었다.", "페달은 1860년대에 더해졌다.", "공기 타이어가 페달보다 먼저 나왔다.",
                       "1900년의 자전거는 오늘날과 전혀 달랐다.", "타는 사람은 손으로 자전거를 밀었다."], 1), ("ambiguous", "answer")),
    ("근거 없음", item("다음 글에서 Mina 의 할머니가 사는 도시로 가장 적절한 것은?",
                   "Mina visited her grandmother last weekend. They baked bread together and talked until late.",
                   ["Busan", "Daegu", "Gwangju", "Daejeon", "Incheon"], 3), ("no_basis", "answer", "unsure")),
]


def main() -> None:
    ap = argparse.ArgumentParser(description="문항 확인이 성한 문항을 보류하지 않고 흠을 심은 문항을 잡는지 실제 모델로 잰다")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--out", help="결과를 적을 파일(json)")
    args = ap.parse_args()
    env = os.getenv("PA_ENV_FILE")
    if env:
        from dotenv import load_dotenv
        load_dotenv(env)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app import itemcheck
    from app.config import settings

    cases = [(name, it, None) for name, it in GOOD] + [(name, it, want) for name, it, want in FLAWED]
    items = [it for _, it, _ in cases]
    rows, calls = [], 0
    for run in range(args.runs):
        itemcheck.ENABLED = True
        r = itemcheck.review(items, "variant")
        calls += r["calls"]
        held = {h["no"]: h for h in r["held"]}
        row = []
        for no, (name, _it, want) in enumerate(cases, 1):
            got = held.get(no, {}).get("kind")
            ok = got is None if want is None else (got in want or (got is None and "unsure" in want))
            row.append({"name": name, "want": want, "got": got, "ok": ok, "why": held.get(no, {}).get("why", ""), "note": held.get(no, {}).get("note", "")})
        rows.append({"run": run + 1, "solved": r["solved"], "unsure": r["unsure"], "sec": r["sec"], "cases": row})
    good = [c for r in rows for c in r["cases"] if c["want"] is None]
    flawed = [c for r in rows for c in r["cases"] if c["want"] is not None]
    out = {"model": settings.llm_reader_model, "runs": args.runs, "calls": calls,
           "good_not_held": f"{sum(c['ok'] for c in good)}/{len(good)}", "flawed_caught": f"{sum(c['got'] is not None for c in flawed)}/{len(flawed)}", "rows": rows}
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
