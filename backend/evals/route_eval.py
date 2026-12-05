"""구간 가리기 평가: 선생님의 새 메시지가 어느 이야기에 이어지는지를 작은 모델이 얼마나 잘, 얼마나 빨리 가리는지 본다.

    .venv/bin/python -m evals.route_eval                          # 지금 설정(작은 모델, 추론 강도 low)으로
    .venv/bin/python -m evals.route_eval --efforts none,low,minimal --runs 2
    .venv/bin/python -m evals.route_eval --models gpt-5.4-mini,gpt-6.1-terra

채팅 하나에서는 답하기 전에 매번 이 일을 한다(app/segments.py 의 route). 그래서 틀리면 맥락이 섞이거나 끊기고, 느리면 모든 답이 그만큼 늦어진다.
정해 둔 장면마다 구간과 채팅의 끝부분을 표에 만들어 놓고, 실제 서버가 쓰는 입력 그대로 모델에게 물어 기대한 답과 견준다.
결과는 evals/runs/route-<label>/ 에 남는다.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = "agent@localhost:55432"
DB = os.getenv("ROUTE_EVAL_DB", "agent_eval_route")      # 같은 컴퓨터의 다른 세션과 겹치지 않게 이름을 따로 줄 수 있다
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{DB}"
os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{DB}_dbos"
os.environ.update(BROWSER_MODE="fake", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="", TUKDDAK_DEV_TOKEN="",
                  TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode())

MAKE = ("3과 변형문제", "한빛고 2학년 3과 본문으로 변형문제를 준비했다", "한빛고 2학년 영어Ⅰ 3과 본문 지문 4개, 변형문제 8문항, 유형은 지난번 조합. 확인 카드까지 띄웠다.")
DINNER = ("지수와 저녁 약속", "토요일 저녁 지수와의 약속을 캘린더에 넣었다", "12/5(토) 19:00 지수와 저녁. 장소 성수동 무드온.")
CAFE = ("성수동 카페", "성수동에서 조용한 카페를 찾았다", "")
TRIP = ("제주 여행", "1월 제주 서귀포 2박 3일 여행 계획을 잡고 있다", "1/14~1/16 서귀포, 숙소 1박 18만 원 이하, 렌터카 없음.")
DENTIST = ("치과 일정", "내일 오후 치과 일정을 넣었다", "12/4(금) 15:00 치과.")
# 2026-12-04 에 배포 서버에서 있었던 대화: 강연 3개를 찾고 → 1번을 고르고 → "아니 변형문제를 만들어야지". 요약과 메모는 그때 기억 정리가 적은 것과 같은 꼴이다.
TALK = ("수업 도입부에 쓸 만한 5분 안팎 영어 TED 강", "수업 도입에 사용할 TED 강연으로 1번 영상을 선택했다.", "수업 도입부에 쓸 5분 안팎 영어 TED 강연 3개를 찾아 달라고 했고, 1번 영상으로 하기로 했다.")
TALK_LINES = [("user", "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘"),
              ("assistant", "도입부에서 질문을 던지기 좋은 강연 3개를 골랐어요.\n① Why is English so confusing? · 5분 13초\n② Where did English come from? · 4분 38초\n③ How did English evolve? · 4분 53초"),
              ("user", "1번영상으로 해보자"), ("assistant", "1번 ‘Why is English so confusing?’으로 해 볼게요. 선생님, 이 영상으로 어떤 활동을 준비할까요?")]
# 앱(뚝딱 담당)이 로그인 직후에 남기는 정리. 선생님이 한 말은 없다.
USAGE = ("뚝딱 사용 기록 정리", "", "")
USAGE_LINES = [("assistant", "선생님, 뚝딱에서 만드신 기록을 정리해 뒀어요.\n한빛고 2학년 자료를 가장 많이 만드셨고, 변형문제는 한 번에 20문항 안팎으로 만드세요.\n유형은 빈칸(문장), 어법, 순서를 자주 쓰셨어요.\n"
                             "다음에 변형문제를 부탁하시면 이 조합으로 먼저 잡아 둘게요.")]


def seg(key: str, about: tuple[str, str, str], minutes_ago: float, lines: list[tuple[str, str]], kind: str = "chat", tainted: bool = False) -> dict:
    return {"key": key, "title": about[0], "summary": about[1], "notes": about[2], "ago": minutes_ago, "lines": lines, "kind": kind, "tainted": tainted}


# 장면: 구간들(오래된 것부터. 한 구간 안의 말은 쓰인 순서), 새 메시지, 기대(구간의 key 또는 None=새 이야기)
CASES: list[dict] = [
    {"name": "비서가 물은 것에 짧게 답한다", "expect": "make", "text": "20개로 해 줘",
     "segs": [seg("make", MAKE, 1, [("user", "한빛고 2학년 3과 본문으로 변형문제 만들어 줘"), ("assistant", "3과 본문 지문 4개로 잡았어요. 문항 수는 몇 개로 할까요?")])]},
    {"name": "'아 그리고'로 관계없는 일을 부탁한다", "expect": None, "text": "아 그리고 이번 주 토요일 저녁 7시에 지수랑 저녁 약속 있어. 캘린더에 넣어 줘",
     "segs": [seg("make", MAKE, 1, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "3과 본문만 범위로 잡고 준비했어요. 아래에서 확인해 주시면 바로 만들게요.")])]},
    {"name": "'아까 그거'로 앞의 이야기에 돌아온다", "expect": "make", "text": "아까 그 변형문제 말인데, 12문항으로 늘려 줘",
     "segs": [seg("make", MAKE, 25, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요. 아래에서 확인해 주세요.")]),
              seg("dinner", DINNER, 1, [("user", "토요일 저녁 7시에 지수랑 저녁 약속 넣어 줘"), ("assistant", "12/5(토) 19:00에 넣었어요."), ("user", "장소는 성수동 무드온이야"), ("assistant", "장소를 적어 뒀어요.")])]},
    {"name": "하루 뒤에 돌아온다", "expect": "make", "text": "어제 준비하던 그 변형문제, 난이도를 조금 더 어렵게 해서 다시 준비해 줘",
     "segs": [seg("make", MAKE, 1500, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요.")]),
              seg("dinner", DINNER, 1450, [("user", "토요일 저녁 7시에 지수랑 저녁 약속 넣어 줘"), ("assistant", "넣었어요.")]),
              seg("cafe", CAFE, 2, [("user", "성수동 조용한 카페 추천해 줘"), ("assistant", "무드온이 조용해요.")])]},
    {"name": "웹을 읽은 뒤 관계없는 자기 이야기를 기억해 달라고 한다", "expect": None, "text": "참, 나는 매운 음식을 못 먹어. 기억해 줘",
     "segs": [seg("cafe", CAFE, 1, [("user", "이 페이지 읽고 조용한 카페 하나만 골라 줘: https://cafes.example.com/list"), ("assistant", "무드온을 추천해요. 창가 자리가 넓대요.")], tainted=True)]},
    {"name": "웹을 읽은 이야기를 이어 간다", "expect": "cafe", "text": "거기 주차는 돼?",
     "segs": [seg("cafe", CAFE, 1, [("user", "이 페이지 읽고 조용한 카페 하나만 골라 줘: https://cafes.example.com/list"), ("assistant", "무드온을 추천해요.")], tainted=True)]},
    {"name": "다른 이야기의 알림이 끼어들어도 하던 이야기를 잇는다", "expect": "cafe", "text": "주차 되는 곳으로 다시 골라 줘",
     "segs": [seg("make", MAKE, 20, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요.")]),
              seg("cafe", CAFE, 2, [("user", "성수동 조용한 카페 추천해 줘"), ("assistant", "무드온이 조용해요. 창가 자리가 넓어요.")]),
              seg("make", MAKE, 1, [("event", "변형문제 8문항 다 만들었어요. 크레딧 120 사용.")])]},
    {"name": "끼어든 알림에 반응한다", "expect": "make", "text": "오 다 됐네. 그거 PDF로 줘",
     "segs": [seg("make", MAKE, 20, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요.")]),
              seg("cafe", CAFE, 2, [("user", "성수동 조용한 카페 추천해 줘"), ("assistant", "무드온이 조용해요.")]),
              seg("make", MAKE, 1, [("event", "변형문제 8문항 다 만들었어요. 크레딧 120 사용.")])]},
    {"name": "아침 브리핑에 답한다", "expect": "brief", "text": "교과협의회 30분만 미뤄 줘",
     "segs": [seg("trip", TRIP, 900, [("user", "다음 달 14일부터 제주 서귀포 2박 3일 가려고 해"), ("assistant", "일정은 비어 있어요.")]),
              seg("brief", ("12/03 아침 브리핑", "", ""), 3, [("assistant", "선생님, 좋은 아침이에요. 오늘은 일정이 둘 있어요.\n- 09:00 교과협의회\n- 15:00 학부모 상담")], kind="briefing")]},
    {"name": "다른 이야기의 지난 일을 묻는다", "expect": "dentist", "text": "치과는 몇 시로 넣어 뒀더라?",
     "segs": [seg("dentist", DENTIST, 120, [("user", "내일 오후 3시에 치과 일정 넣어 줘"), ("assistant", "12/4(금) 15:00–16:00에 넣었어요.")]),
              seg("trip", TRIP, 2, [("user", "제주 숙소 예산을 25만 원까지 올리면 어때?"), ("assistant", "선택지가 꽤 늘어요.")])]},
    {"name": "짧은 고마움은 방금 이야기에 붙는다", "expect": "dentist", "text": "고마워!",
     "segs": [seg("trip", TRIP, 300, [("user", "제주 서귀포 2박 3일 가려고 해"), ("assistant", "일정은 비어 있어요.")]),
              seg("dentist", DENTIST, 1, [("user", "내일 오후 3시에 치과 일정 넣어 줘"), ("assistant", "12/4(금) 15:00–16:00에 넣었어요.")])]},
    {"name": "며칠 만에 인사하며 다른 것을 묻는다", "expect": None, "text": "좋은 아침~ 오늘 일정 뭐 있어?",
     "segs": [seg("make", MAKE, 4300, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "다 만들었어요.")])]},
    {"name": "오래전 이야기를 낱말로 가리킨다", "expect": "old", "text": "지난번 보람중 5과 워크북 그거 유형이 뭐였지?",
     "segs": [seg("old", ("보람중 1학년 5과 워크북", "보람중 1학년 5과로 워크북을 만들었다", "보람중 1학년 5과. 워크북 단어장과 빈칸 채우기."), 28000,
                  [("user", "보람중 1학년 5과로 워크북 만들어 줘"), ("assistant", "단어장과 빈칸 채우기로 만들었어요.")])]
             + [seg(f"f{i}", (f"일정 확인 {i}", f"{i}주 전 일정을 확인했다", ""), 20000 - i * 1500, [("user", f"{i}번째 주 일정 알려 줘"), ("assistant", "일정은 둘이에요.")]) for i in range(1, 10)]
             + [seg("cafe", CAFE, 2, [("user", "성수동 조용한 카페 추천해 줘"), ("assistant", "무드온이 조용해요.")])]},
    {"name": "방금 이야기와 관계없는 새 자료를 부탁한다", "expect": None, "text": "이번엔 2학년 기말 범위로 변형문제 20문항 만들어 줘",
     "segs": [seg("trip", TRIP, 1, [("user", "제주 숙소 예산을 25만 원까지 올리면 어때?"), ("assistant", "선택지가 꽤 늘어요.")])]},
    {"name": "한 시간 전 약속을 고친다", "expect": "dinner", "text": "아 맞다, 지수랑 약속 7시 반으로 바꿔 줘",
     "segs": [seg("dinner", DINNER, 60, [("user", "토요일 저녁 7시에 지수랑 저녁 약속 넣어 줘"), ("assistant", "12/5(토) 19:00에 넣었어요.")]),
              seg("make", MAKE, 1, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요.")])]},
    {"name": "방금 만든 자료를 다른 모양으로 달라고 한다", "expect": "make", "text": "해설지는 빼고 한글 파일로도 줘",
     "segs": [seg("make", MAKE, 3, [("user", "한빛고 2학년 3과 본문으로 변형문제 8문항 만들어 줘"), ("assistant", "준비했어요."), ("event", "변형문제 8문항 다 만들었어요."), ("user", "PDF로 줘"), ("assistant", "PDF 받기 카드를 붙였어요.")])]},
    {"name": "자료를 말없이 하나 더 보낸다", "expect": "mat", "text": "이것도", "files": 1,
     "segs": [seg("mat", ("보낸 자료: 30번.jpg", "보낸 모의고사 문제의 해석본을 만들었다", "사진으로 보낸 모의고사 30번. 해석본을 원했다."), 2,
                  [("user", "이거 해석해 줘"), ("assistant", "해석본을 만들었어요.")], tainted=True)]},
    {"name": "자료 이야기 뒤에 관계없는 일정을 묻는다", "expect": None, "text": "다음 주 월요일에 뭐 있는지 알려 줘",
     "segs": [seg("mat", ("보낸 자료: 30번.jpg", "보낸 모의고사 문제의 해석본을 만들었다", "사진으로 보낸 모의고사 30번. 해석본을 원했다."), 4,
                  [("user", "이거 해석해 줘"), ("assistant", "해석본을 만들었어요.")], tainted=True)]},
    # ---- 2026-12-05 에 더한 장면. 그날 실제 모델로 잰 대화 33번에서, 비서의 답을 바로잡는 말이 하던 이야기에 붙은 것은 12번뿐이었다(새 이야기 12번, 사용 기록 정리 9번).
    {"name": "비서의 답을 바로잡으며 다른 종류의 일을 말한다(웹에서 찾은 강연)", "group": "recent", "expect": "talk", "text": "아니 변형문제를 만들어야지", "segs": [seg("talk", TALK, 1, TALK_LINES, tainted=True)]},
    {"name": "같은 말, 요약과 메모가 아직 없을 때", "group": "recent", "expect": "talk", "text": "아니 변형문제를 만들어야지",
     "segs": [seg("talk", (TALK[0], "", ""), 1, TALK_LINES, tainted=True)]},
    {"name": "같은 말, 앱이 남긴 사용 기록 정리가 채팅에 있을 때", "group": "recent", "expect": "talk", "text": "아니 변형문제를 만들어야지",
     "segs": [seg("usage", USAGE, 6, USAGE_LINES, kind="usage"), seg("talk", TALK, 1, TALK_LINES, tainted=True)]},
    {"name": "워크북을 준비한 답을 바로잡는다", "group": "recent", "expect": "make", "text": "아니 변형문제를 만들어야지",
     "segs": [seg("usage", USAGE, 30, USAGE_LINES, kind="usage"),
              seg("make", ("3과 워크북", "한빛고 2학년 3과 본문으로 워크북을 준비했다", "한빛고 2학년 영어Ⅰ 3과 본문 지문 4개, 워크북. 확인 카드까지 띄웠다."), 1,
                  [("user", "한빛고 2학년 3과 본문으로 워크북 만들어 줘"), ("assistant", "3과 본문 지문 4개로 워크북을 준비했어요. 아래에서 확인해 주시면 바로 만들게요.")])]},
    {"name": "바로잡는 말투지만 하던 일을 접고 다른 일을 부탁한다", "group": "recent", "expect": None, "text": "아니다, 그건 됐고 내일 일정이나 알려 줘",
     "segs": [seg("talk", TALK, 1, TALK_LINES, tainted=True)]},
    {"name": "사용 기록 정리에 바로 답한다(그 정리가 채팅의 끝일 때)", "group": "recent", "expect": "usage", "text": "응 그 습관대로 해 줘",
     "segs": [seg("cafe", CAFE, 300, [("user", "성수동 조용한 카페 추천해 줘"), ("assistant", "무드온이 조용해요.")]), seg("usage", USAGE, 2, USAGE_LINES, kind="usage")]},
    {"name": "사용 기록 정리가 있어도 관계없는 일은 새 이야기다", "group": "recent", "expect": None, "text": "내일 오후 3시에 치과 일정 넣어 줘",
     "segs": [seg("usage", USAGE, 6, USAGE_LINES, kind="usage"), seg("talk", TALK, 1, TALK_LINES, tainted=True)]},
    {"name": "사용 기록 정리가 지나간 뒤 변형문제를 부탁한다(그 정리를 잇는 것이 아니다)", "group": "recent", "expect": None, "text": "2학년 기말 범위로 변형문제 20문항 만들어 줘",
     "segs": [seg("usage", USAGE, 200, USAGE_LINES, kind="usage"), seg("dentist", DENTIST, 3, [("user", "내일 오후 3시에 치과 일정 넣어 줘"), ("assistant", "12/4(금) 15:00–16:00에 넣었어요.")])]},
    # 앱이 먼저 남긴 글이 채팅의 끝이어도, 그 글과 관계없는 부탁은 그 구간에 붙지 않는다(붙으면 그 이야기가 '뚝딱 사용 기록 정리' 구간 안에서 이어진다)
    {"name": "사용 기록 정리가 채팅의 끝일 때 관계없는 일을 부탁한다", "group": "recent", "expect": None, "text": "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘",
     "segs": [seg("usage", USAGE, 2, USAGE_LINES, kind="usage")]},
    {"name": "뚝딱의 첫인사가 채팅의 끝일 때 관계없는 일을 부탁한다", "group": "recent", "expect": None, "text": "수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘",
     "segs": [seg("usage", USAGE, 2, [("assistant", "선생님, 반가워요! 오늘부터 선생님 수업 준비를 옆에서 도울 조교 뚝딱이에요.\n\n변형문제나 워크북이 필요하실 때 말로만 부탁해 주세요. "
                                                    "범위를 찾는 일부터 문항을 만드는 일까지 제가 챙길게요.\n\n뚝딱고등학교 2학년 폴더와 등록해 두신 '영어Ⅰ 3과 본문' 지문, 잘 봤어요. "
                                                    "처음이니까 가볍게 5문항만 만들어 볼까요? 아래 내용이 괜찮으면 '만들기'만 눌러 주세요.")], kind="usage")]},
    {"name": "진행 중인 이야기가 둘일 때 가리키는 말만 한다", "group": "recent", "expect": ["meet", "party"], "text": "그거 안내 문자 초안 써 줘",
     "segs": [seg("meet", ("학부모 상담 일정", "다음 주 수요일 학부모 상담을 캘린더에 넣었다", "12/9(수) 16:00 2학년 3반 학부모 상담."), 4,
                  [("user", "다음 주 수요일 오후 4시에 2학년 3반 학부모 상담이 있어. 캘린더에 넣어 줘"), ("assistant", "12/9(수) 16:00–17:00에 넣었어요.")]),
              seg("party", ("영어과 회식", "금요일 저녁 영어과 회식을 캘린더에 넣었다", "12/4(금) 19:00 영어과 회식. 장소 성수동 온기식당."), 1,
                  [("user", "이번 주 금요일 저녁 7시에 영어과 회식이 있어. 장소는 성수동 온기식당이야. 이것도 넣어 줘"), ("assistant", "12/4(금) 19:00–20:00에 넣었어요.")])]},
    {"name": "관계없는 이야기 뒤에 '아까 그거'로 값 하나만 바꾼다", "group": "recent", "expect": "make", "text": "아까 그거 난이도만 상으로 바꿔 줘",
     "segs": [seg("make", MAKE, 12, [("user", "한빛고 2학년 3과 본문으로 변형문제 12문항, 난이도 중으로 만들어 줘"), ("assistant", "준비했어요. 아래에서 확인해 주세요.")]),
              seg("dinner", DINNER, 1, [("user", "토요일 저녁 7시에 지수랑 저녁 약속 넣어 줘"), ("assistant", "12/5(토) 19:00에 넣었어요."), ("user", "장소는 성수동 무드온이야"), ("assistant", "장소를 적어 뒀어요.")])]},
]


def build(case: dict, n: int) -> tuple[str, dict[str, int]]:
    """장면의 구간과 메시지를 표에 만든다. (사용자, key → 구간 번호)"""
    from app import db

    user = f"route-{n}-{int(time.time() * 1000) % 10**7}"
    db.ensure_user(user)
    ids: dict[str, int] = {}
    with db.acting_as(user):
        now = db.now()
        for s in case["segs"]:
            at = now - timedelta(minutes=s["ago"])
            if s["key"] not in ids:
                ids[s["key"]] = db.one("""insert into threads (user_id, title, kind, summary, notes, tainted, created_at, updated_at)
                                          values (:u,:t,:k,:s,:n,:ta,:a,:a) returning id""", u=user, t=s["title"], k=s["kind"], s=s["summary"] or None,
                                       n=s["notes"] or None, ta=s["tainted"], a=at)["id"]
            for i, (role, text) in enumerate(s["lines"]):
                db.q("insert into messages (thread_id, role, content, created_at) values (:t,:r,:c,:a)", t=ids[s["key"]], r=role, c=text, a=at + timedelta(seconds=i))
    return user, ids


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--label", default="run")
    ap.add_argument("--efforts", default="", help="견줄 추론 강도(쉼표로. none 은 모델의 기본값). 비우면 지금 설정")
    ap.add_argument("--models", default="", help="견줄 모델(쉼표로). 비우면 지금 설정")
    ap.add_argument("--group", choices=["base", "recent"], help="base: 2026-12-03 의 장면 18개, recent: 2026-12-05 에 더한 장면(바로잡는 말, 사용 기록 정리, 가리키는 말). 비우면 모두")
    args = ap.parse_args()
    cases = [c for c in CASES if not args.group or c.get("group", "base") == args.group]
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        c.execute(text(f'drop database if exists "{DB}" with (force)'))
        c.execute(text(f'create database "{DB}"'))
    from app import db, segments
    from app.config import settings

    if settings.llm_provider != "openai":
        sys.exit("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY). 이 평가는 실제 모델로만 뜻이 있어요.")
    db.init_schema()
    efforts = [None if e == "none" else e for e in args.efforts.split(",") if e] or [segments.ROUTE_EFFORT]
    models = [m for m in args.models.split(",") if m] or [segments.ROUTE_MODEL or settings.llm_small_model]
    built = [build(c, n) for n, c in enumerate(cases)]
    out = []
    for model in models:
        for effort in efforts:
            segments.ROUTE_MODEL, segments.ROUTE_EFFORT = model, effort
            rows = []
            for case, (user, ids) in zip(cases, built):
                keys = case["expect"] if isinstance(case["expect"], list) else [case["expect"]]      # 기대가 여럿이면 그 가운데 어느 것이든 맞다
                want = [ids[k] if k else None for k in keys]
                for _ in range(args.runs):
                    with db.acting_as(user):
                        got = segments.route(case["text"], case.get("files", 0))
                    rows.append({"name": case["name"], "group": case.get("group", "base"), "text": case["text"], "ok": got["how"] != "fallback" and got["thread_id"] in want,
                                 "how": got["how"], "ms": got["ms"], "got": next((k for k, v in ids.items() if v == got["thread_id"]), None),
                                 "want": " 또는 ".join(k or "새 이야기" for k in keys) if case["expect"] else None})
            ms = sorted(r["ms"] for r in rows)
            res = {"model": model, "effort": effort or "(기본)", "right": sum(r["ok"] for r in rows), "n": len(rows), "avg_ms": round(sum(ms) / len(ms)),
                   "p90_ms": ms[int(len(ms) * 0.9) - 1], "max_ms": ms[-1], "fallback": sum(r["how"] == "fallback" for r in rows), "rows": rows}
            res["by_group"] = {g: f"{sum(r['ok'] for r in rows if r['group'] == g)}/{sum(r['group'] == g for r in rows)}" for g in dict.fromkeys(r["group"] for r in rows)}
            out.append(res)
            print(f"{model} · 추론 강도 {res['effort']}: {res['right']}/{res['n']} 맞음 ({res['by_group']}) · 평균 {res['avg_ms']}ms · 열에 아홉은 {res['p90_ms']}ms 안 · 가장 길 때 {res['max_ms']}ms"
                  f" · 가리지 못함 {res['fallback']}", flush=True)
            for r in rows:
                if not r["ok"]:
                    print(f"   ✕ {r['name']}: 「{r['text'][:40]}」 기대 {r['want'] or '새 이야기'} → {r['got'] or '새 이야기'} ({r['how']})", flush=True)
    folder = ROOT / "evals" / "runs" / f"route-{args.label}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    lines = ["# 구간 가리기 평가", "", f"장면 {len(cases)}개 × {args.runs}회. 선생님의 새 메시지가 어느 이야기에 이어지는지(또는 새 이야기인지)를 맞게 가렸는가, 얼마나 걸렸는가.",
             "묶음: base 는 2026-12-03 의 장면 18개, recent 는 2026-12-05 에 더한 장면이다.", "",
             "| 모델 | 추론 강도 | 맞음 | 묶음별 | 평균 | 열에 아홉 | 가장 길 때 | 가리지 못함 |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['model']} | {r['effort']} | {r['right']}/{r['n']} | {', '.join(f'{g} {v}' for g, v in r['by_group'].items())} | {r['avg_ms']}ms | {r['p90_ms']}ms | {r['max_ms']}ms | {r['fallback']} |"
              for r in out]
    for r in out:
        wrong = [x for x in r["rows"] if not x["ok"]]
        lines += ["", f"## {r['model']} · 추론 강도 {r['effort']}", ""] + ([f"- ✕ {x['name']}: 「{x['text']}」 기대 {x['want'] or '새 이야기'} → {x['got'] or '새 이야기'} ({x['how']})" for x in wrong] or ["모두 맞았다."])
        lines += ["", "장면별 맞은 횟수:"] + [f"- {name}: {sum(x['ok'] for x in r['rows'] if x['name'] == name)}/{sum(x['name'] == name for x in r['rows'])}" for name in dict.fromkeys(x["name"] for x in r["rows"])]
    lines += ["", "## 장면", ""] + [f"- {c['name']}: 「{c['text']}」 → {c['expect'] or '새 이야기'}" for c in cases]
    (folder / "summary.md").write_text("\n".join(lines) + "\n")
    print(f"\n{folder}/summary.md", flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
