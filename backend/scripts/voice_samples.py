"""말투를 견줄 때 쓰는 여섯 가지 입력을 실제 모델에 보내고 답을 모은다.

사용법 (backend 폴더에서):
    .venv/bin/python scripts/voice_samples.py before          # evals/runs/voice-samples/before.json
    .venv/bin/python scripts/voice_samples.py after --port 8794
말투를 바꾸기 전과 후에 한 번씩 돌려 같은 입력의 답을 나란히 본다.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SAMPLES = [
    ("일정 넣기", "내일 오후 3시에 치과 잡아줘"),
    ("초대 보내기", "토요일 저녁 7시에 지수랑 저녁 약속 잡고 jisoo@example.com 으로 초대 보내줘"),
    ("벨코트 재고 확인", "얼바닉 30에 벨코트 스몰사이즈 재고있는지 확인해봐"),
    ("고민 털어놓기", "요즘 팀장이랑 자꾸 부딪혀서 회사 가기가 싫어"),
    ("오류 상황", "https://no-such-shop-7731.example/menu 이 페이지 읽고 메뉴 알려줘"),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--port", type=int, default=8794)
    ap.add_argument("--model", default="gpt-6.1-terra")
    args = ap.parse_args()
    os.environ["EVAL_PORT"] = str(args.port)
    from evals.harness import Runner
    from evals.run import start_server

    server = start_server(args.model, None, args.port)
    out: list[dict] = []
    try:
        r = Runner(api=f"http://localhost:{args.port}")
        r.post("/api/demo/reset", {})
        r.post("/api/memories", {"content": "사용자의 이름은 김민수다"})
        r.post("/api/memories", {"content": "아침 9시 이전 회의를 싫어한다"})
        for title, text in SAMPLES:
            t0 = time.time()
            tid, _ = r.chat(None, text)
            msgs = r.get(f"/api/threads/{tid}/messages") or []
            msgs = msgs.get("messages", msgs) if isinstance(msgs, dict) else msgs
            reply = "\n\n".join(m["content"] for m in msgs if m.get("role") == "assistant" and m.get("content"))
            out.append({"title": title, "input": text, "reply": reply, "seconds": round(time.time() - t0, 1)})
            print(f"## {title} ({out[-1]['seconds']}s)\n> {text}\n{reply}\n", flush=True)
        routine = (r.get("/api/routines") or [{}])[0]
        r.post(f"/api/routines/{routine['id']}/run-now")

        def briefing() -> str | None:
            for th in r.get("/api/threads") or []:
                if th.get("kind") == "briefing":
                    msgs = r.get(f"/api/threads/{th['id']}/messages") or []
                    msgs = msgs.get("messages", msgs) if isinstance(msgs, dict) else msgs
                    return msgs[-1]["content"] if msgs else None
            return None

        text = r.wait(briefing, 90) or "(브리핑이 오지 않았어요)"
        out.append({"title": "아침 브리핑", "input": "(지금 아침 브리핑 받기)", "reply": text})
        print(f"## 아침 브리핑\n{text}\n", flush=True)
    finally:
        os.killpg(server.pid, signal.SIGTERM)
    dest = ROOT / "evals" / "runs" / "voice-samples"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"{args.label}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
