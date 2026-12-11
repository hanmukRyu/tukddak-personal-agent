"""지시문과 도구 정의가 턴이 바뀌어도 입력 캐시에서 읽히는지 실제 모델로 잰다(docs/harness-review.md 의 P8).

    PA_ENV_FILE=/어딘가/.env .venv/bin/python -m evals.cache_probe      # 실제 대화 모델을 4번 부른다. DB 는 쓰지 않는다

"안녕" 한마디를 네 번 보낸다. 첫째와 둘째는 지금 상황이 같고, 셋째와 넷째는 시각과 기억이 다르다.
지시문과 도구 정의는 네 번 모두 같다. 그래서 셋째와 넷째에서도 입력의 대부분(지시문과 도구 정의)이 캐시에서 읽혀야 한다.
그렇지 않으면 바뀌는 값이 지시문 안으로 다시 들어갔거나, 모델 쪽에서 캐시를 찾는 자리가 달라진 것이다. 그때는 종료 코드 1 로 끝난다.
지금 상황에는 실행마다 다른 번호를 넣는다. 넣지 않으면 앞선 실행이 남긴 캐시에 걸려, 고장 나 있어도 읽힌 것처럼 보인다.
둘째 줄의 입력 토큰이 비서가 한마디에 답할 때마다 읽는 고정 입력의 크기다(지시문, 도구 정의, 거의 빈 지금 상황).
"""

from __future__ import annotations

import os
import sys
import time
import uuid

RUN = uuid.uuid4().hex[:8]
SITUATIONS = [      # (시각, 기억)
    ("2026-12-07 23:40 (월요일)", f"## 선호\n- [mem:1] 이번 측정의 번호는 {RUN} 이다"),
    ("2026-12-07 23:40 (월요일)", f"## 선호\n- [mem:1] 이번 측정의 번호는 {RUN} 이다"),
    ("2026-12-07 23:41 (월요일)", f"## 선호\n- [mem:1] 이번 측정의 번호는 {RUN} 이다\n- [mem:2] 아침 회의를 싫어한다"),
    ("2026-12-08 09:15 (화요일)", f"## 선호\n- [mem:1] 이번 측정의 번호는 {RUN} 이다\n- [mem:2] 아침 회의를 싫어한다\n- [mem:3] 워크북보다 변형문제를 먼저 만든다"),
]


def main() -> int:
    if os.getenv("PA_ENV_FILE"):
        from dotenv import load_dotenv

        load_dotenv(os.environ["PA_ENV_FILE"], override=False)
    from app import agent
    from app.config import settings
    from app.llm import OpenAILLM
    from app.tools import tool_definitions

    if settings.llm_provider != "openai":
        print("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY, 또는 PA_ENV_FILE).")
        return 2
    fixed = agent.SYSTEM.format(name=agent.DEFAULT_NAME, tone=agent.DEFAULT_TONE, voice=agent.VOICE)
    tools = tool_definitions()
    model = OpenAILLM()
    print(f"모델 {model.name}, 추론 수준 {settings.llm_effort or '기본'}. 지시문 {len(fixed):,}자, 도구 {len(tools)}개")
    print("| 호출 | 지금 상황 | 입력 토큰 | 캐시에서 읽은 토큰 |\n|---|---|---|---|")
    rows = []
    for n, (now, memories) in enumerate(SITUATIONS):
        situation = agent.SITUATION.format(now=now, memories=memories, notes="(없음)", exam_setups="(없음)", tasks="(없음)", recent="(없음)", head="", mac="")
        done = [p for kind, p in model.stream(instructions=fixed, input=[agent.situation_item(situation), {"role": "user", "content": "안녕"}], tools=tools)
                if kind == "done"][0]
        rows.append(done.usage or {})
        what = "앞과 같다" if n and SITUATIONS[n] == SITUATIONS[n - 1] else now + (", 기억이 다르다" if n and memories != SITUATIONS[n - 1][1] else "")
        print(f"| {n + 1} | {what} | {rows[-1].get('input', 0):,} | {rows[-1].get('cached', 0):,} |", flush=True)
        time.sleep(3)      # 방금 보낸 입력이 캐시에 놓일 틈을 준다
    reused = all(r.get("cached", 0) * 2 > r.get("input", 0) for r in rows[2:])
    print("지금 상황이 바뀌어도 지시문과 도구 정의는 캐시에서 읽힌다." if reused else "지금 상황이 바뀌자 캐시에서 읽지 못했다.")
    return 0 if reused else 1


if __name__ == "__main__":
    sys.exit(main())
