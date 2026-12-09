"""평가 대화 기록에서 뚝딱의 목소리 규칙 가운데 기계로 가릴 수 있는 것을 센다.

사용법 (backend 폴더에서):
    .venv/bin/python -m evals.voice_check tukddak-voice-terra search-agent-terra
세는 것: 합쇼체로 끝난 문장, ㅋㅋ·ㅎㅎ, 이모지와 이모티콘(:), ㅠ, ^^), "넵", 받는 말("네", "앗", "아하", "오")로 연 답, "안녕하세요"로 연 답,
"선생님" 호칭, 사람 이름 뒤의 님·씨(사용자를 이름으로 불렀는지는 사람이 본다).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import voice  # noqa: E402

NAME_CALL = re.compile(r"([가-힣]{2,4})\s?(님|씨)(?![가-힣])")
ACK_OPENER = re.compile(r"\s*(네|앗|아하|오)(?![가-힣])")      # 받는 말로 연 답
TITLES = ("선생", "팀장", "부장", "과장", "대표", "교수", "사장", "원장", "고객", "어머", "아버", "부모", "형", "누")


def check(label: str) -> dict:
    run = ROOT / "evals" / "runs" / label
    out = {"label": label, "replies": 0, "formal": [], "laugh": [], "emoji": [], "nep": [], "yes_opener": 0, "ack_opener": 0, "hello_opener": 0, "teacher": 0, "teacher_opener": 0, "names": []}
    for f in sorted(run.glob("*/*.json")):
        for t in json.loads(f.read_text()).get("transcript", []):
            if t.get("kind") != "assistant" or not t.get("text"):
                continue
            text, where = t["text"], f"{f.parent.name}#{f.stem}"
            out["replies"] += 1
            for p in voice.problems(text):
                key = "formal" if p.startswith("합쇼체") else "laugh" if "ㅋㅋ" in p else "nep" if "넵" in p else "emoji"
                out[key].append(f"{where}: {p}")
            out["yes_opener"] += bool(re.match(r"\s*네[!,.]", text))
            out["ack_opener"] += bool(ACK_OPENER.match(text))
            out["hello_opener"] += bool(re.match(r"\s*(선생님[,! ]*)?안녕하세요", text))
            out["teacher"] += "선생님" in text
            out["teacher_opener"] += bool(re.match(r"\s*선생님[,!]", text))
            for m in NAME_CALL.finditer(text):
                if not m.group(1).endswith(TITLES):
                    out["names"].append(f"{where}: {text[max(0, m.start() - 15):m.end() + 15]!r}")
    return out


def main() -> None:
    for label in sys.argv[1:]:
        r = check(label)
        print(f"\n## {label}: 비서의 답 {r['replies']}개")
        print(f"- 합쇼체로 끝난 문장 {len(r['formal'])}개, ㅋㅋ·ㅎㅎ {len(r['laugh'])}개, 이모지·이모티콘 {len(r['emoji'])}개")
        print(f"- \"넵\"을 쓴 답 {len(r['nep'])}개, 받는 말(네·앗·아하·오)로 연 답 {r['ack_opener']}개, '안녕하세요'로 연 답 {r['hello_opener']}개")
        print(f"- '선생님'이 들어간 답 {r['teacher']}개(그중 '선생님,'으로 연 답 {r['teacher_opener']}개)")
        for key in ("formal", "laugh", "emoji", "nep"):
            for line in r[key]:
                print(f"  · {line}")
        print(f"- 이름 뒤의 님·씨 {len(r['names'])}곳(사용자를 부른 것인지 사람이 본다)")
        for line in r["names"]:
            print(f"  · {line}")


if __name__ == "__main__":
    main()
