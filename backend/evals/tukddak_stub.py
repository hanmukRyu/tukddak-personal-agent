"""뚝딱을 흉내 내는 서버. 자동 검증과 평가에서 진짜 뚝딱 대신 쓴다(크레딧이 나가지 않고 계정이 필요 없다).

흉내 내는 것: 로그인(Supabase Auth 의 user·token·logout), 표 읽기(PostgREST 의 필터 일부), 그리고 뚝딱 웹이 부르는 함수들
(credit-balance, data-query, variant-generate-starter, generate-starter, cancel-task).
접수 함수는 진짜와 같은 검사를 한다(필수 값, 지문 길이, 학년·난이도 값, 폴더 주인, 250개 상한, 종류별 단가로 선차감).
그래서 이 서버를 통과한 요청은 진짜 뚝딱의 사전 검사도 통과하는 모양이다(tests/test_tukddak_contract.py 가 진짜 코드와 견준다).

만들기는 시간이 지나면 저절로 진행된다(문항 하나에 item_sec 초). 시험에서는 world 의 손잡이로 상황을 만든다:
  fail_next = n      다음 작업에서 n 문항이 실패한다(끝나면 그만큼 환불된다)
  wrong_key = (3,)   변형문제의 그 번호 문항은 정답표가 틀리게 나온다(지문에서 나오는 답과 다른 번호). 만든 문항 확인이 잡는지 볼 때 쓴다
  solvable = True    변형문제를 실제로 풀 수 있는 서로 다른 문항(SOLVABLE)으로 낸다. 실제 모델이 풀어 보는 평가에서 쓴다
  regen_error = ("unsupported_instruction", "…")   한 문항 다시 만들기(material-item-regenerate)가 이 까닭으로 거절한다
  regen_candidate = {...}   다시 만든 후보의 칸을 이 값으로 덮는다(기본은 같은 문항에 맞는 정답과 새 해설)
  item_sec = 0.2     문항 하나가 만들어지는 시간
  expire_tokens()    지금까지 내준 접근 토큰을 모두 만료시킨다(갱신 토큰으로 새로 받아야 한다)
  revoke_refresh()   갱신 토큰도 못 쓰게 한다(다시 로그인해야 한다)
  down = True        접수 함수가 500 을 낸다(아무것도 하지 않고)
  lose_reply = True  접수 함수가 일을 다 하고(차감, 작업 생성) 답만 500 으로 준다
  cancel_down = n    cancel-task 가 n 번 500 을 낸다

    .venv/bin/python -m evals.tukddak_stub 8799      # 따로 띄워 볼 때
"""

from __future__ import annotations

import base64
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

from app import materials_fake as fake

from . import tukddak_web_stub as web_stub

RATE = {"mock": 5, "external": 15, "supplementary": 15, "workbook": 10, "webtoon": 50}
TEACHER, OTHER = "11111111-aaaa-4bbb-8ccc-000000000001", "22222222-aaaa-4bbb-8ccc-000000000002"
VETERAN, NEWBIE = "33333333-aaaa-4bbb-8ccc-000000000003", "44444444-aaaa-4bbb-8ccc-000000000004"
# teacher: 폴더와 등록 지문, 저장한 범위는 있지만 아직 만든 자료가 없다. other: 폴더만 있다.
# veteran: 두 학년에 걸쳐 자료를 만들어 온 기록이 있다(아래 _history). newbie: 뚝딱 계정만 있고 학교도 없다.
EMAILS = {"teacher@example.com": TEACHER, "other@example.com": OTHER, "veteran@example.com": VETERAN, "new@example.com": NEWBIE}
VET_A, VET_B, VET_SOURCE = (f"{p}-0000-4000-8000-000000000003" for p in ("aaaaaaaa", "aaaaaaab", "bbbbbbbb"))
PROJECT, EXT_SOURCE, MATERIAL, LESSON = (f"{p}-0000-4000-8000-000000000001" for p in ("aaaaaaaa", "bbbbbbbb", "cccccccc", "dddddddd"))
# 실제로 풀 수 있는 서로 다른 객관식 문항(world.solvable). 지문은 이 흉내 서버를 위해 새로 쓴 글이다. 정답은 지문에서 하나로 나온다.
_IDEAS = ("People often assume that a new idea arrives in a flash. In reality, most ideas grow slowly. A scientist may spend years testing a small guess "
          "before it becomes a theory, and a writer may rewrite a single chapter many times. ")
_TREES = ("City planners once treated street trees as decoration. Recent studies show they do real work. A row of mature trees can lower the temperature "
          "of a street by several degrees in summer, and their roots absorb rainwater that would otherwise flood the drains. Trees also trap dust from traffic. "
          "For these reasons, many cities now count trees as part of their basic infrastructure, like pipes and roads.")
SOLVABLE = [
    {"instruction": "다음 빈칸에 들어갈 말로 가장 적절한 것은?", "passage": _IDEAS + "What looks like sudden insight is usually the result of <u>________</u>.",
     "choices": ["sudden luck", "repeated attempts", "natural talent", "strict rules", "quiet rooms"], "answer": "2",
     "full_details": "생각은 천천히 자라고 여러 번 고쳐 쓴다고 했으므로 ②가 알맞다."},
    {"instruction": "다음 글의 제목으로 가장 적절한 것은?", "passage": _TREES,
     "choices": ["Street Trees: More Than Decoration", "Why Cities Are Removing Old Trees", "The History of City Planning", "How to Plant a Tree at Home",
                 "Traffic Problems in Modern Cities"], "answer": "1", "full_details": "가로수가 장식이 아니라 실제로 일을 한다는 글이므로 ①이 알맞다."},
    {"instruction": "다음 빈칸에 들어갈 말로 가장 적절한 것은?",
     "passage": "Electric cars produce no exhaust on the road. <u>________</u>, the electricity they use is often made by burning coal or gas, so they are not completely clean.",
     "choices": ["Therefore", "For example", "However", "In addition", "As a result"], "answer": "3", "full_details": "앞뒤 내용이 반대이므로 ③이 알맞다."},
    {"instruction": "다음 글의 내용과 일치하지 않는 것은?", "passage": _TREES,
     "choices": ["예전에는 가로수를 장식으로 여겼다.", "다 자란 나무는 여름에 거리의 기온을 낮춘다.", "나무 뿌리는 빗물을 흡수한다.", "나무는 교통에서 나오는 먼지를 늘린다.",
                 "많은 도시가 나무를 기반 시설로 본다."], "answer": "4", "full_details": "나무는 먼지를 붙잡는다고 했으므로 ④가 일치하지 않는다."},
]

SENTENCE = ("People often assume that a new idea arrives in a flash, but most of them grow slowly out of repeated attempts, "
            "small failures, and conversations that seemed unimportant at the time. ")


# 가짜 학교 시험지 한 부(25문항): 빈칸(문장) 4, 어법 3, 순서 3, 삽입 2, 어휘 2, 주제 2, 어순 배열 2, 그리고 한 번씩 나온 유형들. 영영풀이는 뚝딱이 만들지 않는 유형이다.
EXAM_TYPES = [("blank/sentence", "빈칸(문장)", 4, "중"), ("grammar/underline_standard", "어법", 3, "중"), ("order/standard_3", "순서", 3, "중"),
              ("insertion/standard", "문장 삽입", 2, "중"), ("vocabulary/underline_standard", "어휘(문맥상 낱말)", 2, "중"), ("topic/standard", "주제", 2, "하"),
              ("oe_arrangement/fixed_arrangement", "서술형 어순배열(단어 고정)", 2, "중"), ("content_match/standard", "내용불일치", 1, "하"),
              ("summary/two_blank", "요약문", 1, "중"), ("inference/implication", "함축 의미", 1, "중"), ("oe_error_correction/grammar_error", "서술형 어법오류", 1, "하"),
              ("oe_summary_blank/excerpt_fill", "서술형 요약문 빈칸", 1, "하"), ("oe_korean_translation/basic", "서술형 우리말 영작", 1, "중"), (None, "영영풀이", 1, "하")]
# 12문항짜리 시험: 유형이 모두 한두 문항이라 근거가 약하다
EXAM_TYPES_SMALL = [("blank/sentence", "빈칸(문장)", 2, "중"), ("grammar/underline_standard", "어법", 2, "중"), ("order/standard_3", "순서", 1, "중"),
                    ("insertion/standard", "문장 삽입", 1, "하"), ("topic/standard", "주제", 1, "하"), ("title/standard", "제목", 1, "하"),
                    ("content_match/standard", "내용불일치", 1, "하"), ("oe_arrangement/fixed_arrangement", "서술형 어순배열(단어 고정)", 1, "중"),
                    ("oe_error_correction/grammar_error", "서술형 어법오류", 1, "중"), ("oe_korean_translation/basic", "서술형 우리말 영작", 1, "하")]


def exam_profile(types: list[tuple], kept: int | None = None) -> dict:
    """출제 분석의 결과(우리가 읽는 칸만): 유형별 문항 수와 가늠한 난이도. kept 를 주면 앞에서부터 그만큼의 문항만 센다(일부만 읽힌 시험지)."""
    entries, left = [], kept
    for coord, label, n, diff in types:
        if left is not None:
            n = min(n, left)
            left -= n
        if n < 1:
            continue
        entries.append({"type_id": (coord or label).replace("/", "_"), "type_label_ko": label, "taxonomy_coordinates": coord, "observed_count": n,
                        "share": 0, "support_level": "enforced", "point_guides": [{"difficulty_mix": {diff: n}}]})
    total = sum(e["observed_count"] for e in entries) or 1
    for e in entries:      # 비중: 그 유형의 문항 수 / 전체 문항 수(동형모의고사가 이 비중으로 문항 수를 나눈다)
        e["share"] = round(e["observed_count"] / total, 4)
    return {"schema_version": 1, "type_entries": entries}


def passage(topic: str, n: int = 3) -> str:
    return f"{topic}. " + SENTENCE * n


def uid(prefix: str, i: int) -> str:
    return f"{prefix}-0000-4000-8000-{i:012d}"


class World:
    """가짜 뚝딱의 상태 전부. 시험이 직접 들여다보고 바꾼다."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.slow = 0.0          # 표를 읽을 때마다 이만큼 쉰다(기록을 읽는 데 시간이 걸리는 것을 흉내 낸다)
        self.off = False         # True 면 모든 요청을 거절한다(뚝딱에 이어져 있지 않은 것처럼)
        self.alias: str | None = None   # 평가용: 토큰의 주인 대신 이 선생님으로 본다(한 토큰으로 기록이 있는 선생님과 처음 온 선생님을 번갈아 본다)
        self.rest_down = False   # True 면 표 읽기가 500 을 낸다(뚝딱의 데이터베이스가 잠깐 답하지 않는 상황)
        self.item_sec, self.fail_next, self.down = 0.15, 0, False
        self.wrong_key: tuple[int, ...] = ()      # 정답표가 틀리게 나오는 문항 번호(1부터)
        self.solvable = False                     # True 면 변형문제를 SOLVABLE 의 문항으로 낸다(실제 모델이 풀 수 있다)
        self.regen_error: tuple[str, str] | None = None      # 한 문항 다시 만들기가 이 코드와 말로 거절한다
        self.regen_candidate: dict = {}                      # 다시 만든 후보에 덮어쓸 칸
        self.lose_reply = False  # True 면 접수는 하고(차감, 작업 생성) 답은 500 으로 준다. 요청이 처리된 뒤 답이 끊긴 상황이다
        self.cancel_down = 0     # 이만큼의 cancel-task 요청에 500 을 준다
        self.exempt_until: dict[str, str] = {}      # 크레딧이 차감되지 않는 계정(user → 그때까지). 뚝딱의 credit-balance 가 exempt_until 로 알려 준다
        self.payments: list[dict] = []      # 결제 기록(payment-confirm 이 적는다)
        self.pay_error: str | None = None   # 토스가 승인을 거절한 것처럼 이 오류 코드로 답한다(결제도 크레딧도 없다)
        self.pay_lose_reply = False         # True 면 결제를 기록하고 크레딧도 주지만 답은 500 으로 준다
        self.pay_defer = False              # True 면 결제는 기록하는데 크레딧 지급이 밀린다(sync_status=deferred)
        self.requests: list[tuple[str, str, dict]] = []     # (method, path, body) — 무엇이 나갔는지 시험이 확인한다
        self.web_requests: list[tuple[str, str]] = []       # 가짜 뚝딱 웹 화면(tukddak_web_stub.py)이 보낸 요청. 서버의 브라우저가 쓰기를 막는지 시험이 본다
        self.web_ready_ms = 400                             # 그 화면이 문항을 불러와 내보낼 준비가 되기까지
        self.web_settings_ms = 0
        self.web_commit_ms = 0
        self.web_settings_error = self.web_inheritance_error = self.web_cover_error = False
        self.user_preferences: list[dict] = []
        self.token_serial, self.valid_after, self.refresh_ok = 0, 0, True
        self.ended: set[int] = set()     # 로그아웃으로 끊긴 로그인(토큰 번호). 진짜 Supabase 처럼 그 접근 토큰과 갱신 토큰이 더는 통하지 않는다
        self.ledger: list[dict] = [{"id": str(uuid.uuid4()), "user_id": TEACHER, "amount": 1240, "type": "grant", "reference_id": None, "description": "시험용"},
                                   {"id": str(uuid.uuid4()), "user_id": OTHER, "amount": 100, "type": "grant", "reference_id": None, "description": "시험용"}]
        self.credit_ledger = self.ledger      # 표 이름으로도 읽힌다
        self.projects = [{"id": PROJECT, "user_id": TEACHER, "title": "뚝딱고등학교 2학년 대비", "school": "뚝딱고등학교", "grade": "2", "semester": "기타",
                          "is_shared": False, "deleted_at": None, "updated_at": "2026-11-30T00:00:00Z"},
                         {"id": uid("aaaaaaaa", 2), "user_id": OTHER, "title": "다른고등학교 1학년 대비", "school": "다른고등학교", "grade": "1", "semester": "기타",
                          "is_shared": False, "deleted_at": None, "updated_at": "2026-11-30T00:00:00Z"}]
        self.user_passage_sources = [{"id": EXT_SOURCE, "user_id": TEACHER, "source_name": "영어Ⅰ 3과 본문", "total_passages": 4, "deleted_at": None,
                                      "created_at": "2026-11-20T00:00:00Z"}]
        self.user_passages = [{"id": uid("bbbbbbbb", 10 + i), "user_id": TEACHER, "source_id": EXT_SOURCE, "passage_index": i, "question_number": str(i + 1),
                               "passage_text": passage(f"Lesson 3 paragraph {i + 1}"), "passage_text_2": None} for i in range(4)]
        self.highschools = [{"id": 101, "name": "한빛고등학교"}, {"id": 102, "name": "한빛여자고등학교"}, {"id": 201, "name": "뚝딱고등학교"},
                            {"id": 301, "name": "서울중앙고등학교"}, {"id": 302, "name": "대전중앙고등학교"}]
        self.original_exams = [{"exam_id": "2026-09-g2", "year": 2026, "month": 9, "grade": 2, "organization": "인천광역시교육청"}]
        self.original_questions = [{"question_id": uid("eeeeeeee", n), "exam_id": "2026-09-g2", "number": n, "instruction": "다음 글을 읽고 물음에 답하시오.",
                                    "passage_refined": passage(f"Mock exam question {n}"), "passage_raw": None, "passage_raw_1": None, "passage_raw_2": None,
                                    "is_excluded": False} for n in range(18, 46)]
        # 30번은 가짜 모델이 '시험지 사진'에서 읽어 내는 문항과 같은 지문이다(app/materials_fake.py). 사진으로 보낸 지문의 출처 찾기와 공식 정답을 시험한다.
        for q in self.original_questions:
            q.update(choices=None, correct_answer=None)
            if q["number"] == 30:
                q.update(instruction=fake.SAMPLE_INSTRUCTION, passage_refined=fake.SAMPLE_PASSAGE,
                         passage_raw=fake.SAMPLE_PASSAGE.replace("an evergreen tree", "<u>an evergreen tree</u>", 1), correct_answer="2",
                         choices=[{"label": c[0], "text": c[2:]} for c in fake.SAMPLE_CHOICES])
        self.agent_down = False      # True 면 지문 분석 서비스가 500 을 낸다
        self.agent_sec = 0.0         # 지문 하나를 분석하는 데 걸리는 시간
        self.question_access = [{"user_id": TEACHER, "question_id": uid("eeeeeeee", 18), "is_free": False}]      # 18번 원본은 이미 가지고 있다
        self.supplementary_materials = [{"id": MATERIAL, "material_name": "수능특강 영어", "publisher": "EBS", "series": "수능특강", "year": 2026, "grade_or_level": "고3"}]
        self.supplementary_lessons = [{"id": LESSON, "material_id": MATERIAL, "lesson_order": 3, "lesson_title": "3강 빈칸 추론"}]
        self.supplementary_passages = [{"id": uid("dddddddd", 10 + i), "material_id": MATERIAL, "lesson_id": LESSON, "passage_order": i + 1, "title": f"{i + 1}번",
                                        "passage_raw": passage(f"Workbook lesson 3 passage {i + 1}"), "passage_refined": None} for i in range(2)]
        ext_refs = [f"ext:{EXT_SOURCE}:{i}" for i in range(4)]
        self.user_preferences = [
            {"user_id": TEACHER, "key": "home_seasons:ranges:뚝딱고등학교_2|2026-s2final", "updated_at": "2026-11-28T00:00:00Z",
             "value": {"refs": ["month:2-2026-9", *[f"q:2-2026-9-{n}" for n in range(20, 25)], *ext_refs], "sources": ["2026년 9월 모의고사", "영어Ⅰ 3과 본문"]}},
            {"user_id": TEACHER, "key": "home_seasons:seasons:뚝딱고등학교_2|2026-s2final", "updated_at": "2026-11-28T00:00:00Z",
             "value": {"name": "2학기 기말고사", "examDate": (datetime.fromtimestamp(time.time(), timezone(timedelta(hours=9))).date() + timedelta(days=8)).isoformat()}},
            {"user_id": TEACHER, "key": "type_preset:exam", "updated_at": "2026-11-28T00:00:00Z",
             "value": [{"id": "1", "label": "지난 중간고사", "typeIds": [12, 10, 15, 16, 11, 22], "typeNames": ["빈칸", "어법", "순서", "삽입", "어휘", "어순 배열"]}]},
        ]
        # 학교 기출: 올린 원본, 문항 추출, 출제 분석(뚝딱의 생성 서버가 하는 일을 흉내 낸다). 시험이 exam_* 로 어떤 시험지인지 정한다.
        self.uploads: dict[str, bytes] = {}
        self.school_exam_extractions: list[dict] = []
        self.school_exam_extraction_owners: list[dict] = []
        self.school_exam_partial_consents: list[dict] = []
        self.school_exam_profiles: list[dict] = []
        self.exam_sec = 0.2                     # 추출과 분석이 각각 이만큼 걸린다
        self.exam_types = EXAM_TYPES            # 이 시험지에 나온 유형: [(좌표, 이름, 문항 수, 가늠한 난이도)]
        self.exam_missing: list[int] = []       # 읽히지 않은 문항 번호(일부만 읽힌 시험지)
        self.exam_consent_allowed = True
        self.exam_fail: str | None = None       # 추출이 이 오류 코드로 실패한다
        # 동형모의고사: 생성 서버가 적는 회차 기록과, 시험이 고르는 상황
        self.school_exam_mock_exams: list[dict] = []
        self.mock_item_sec = 0.1                # 문항 하나가 채택되는 데 걸리는 시간
        self.mock_deliver: int | None = None    # 이만큼만 만들고 끝난다(None 이면 다 만든다). 모자라면 회차는 failed 로 끝난다
        self.mock_reject: int | None = None     # 생성 서버가 이 상태 코드로 거절한다(예: 422)
        self.mock_lose_dispatch = 0             # 이만큼의 접수 요청에 503 을 주고 회차 기록을 만들지 않는다
        self.mock_assemble_fail: list[str] = [] # 문제지 묶기가 앞에서부터 이 오류 코드로 실패한다(예: ["ASSEMBLE_IN_PROGRESS"])
        self.mock_refund_down = 0               # 이만큼의 환불 요청에 500 을 준다
        self.mock_paper: dict | None = None     # 학교 시험지 양식 PDF(없으면 그 기능이 꺼져 있다)
        self.background_tasks: list[dict] = []
        self.background_task_items: list[dict] = []
        self.worksheet_sheets: list[dict] = []
        self.worksheet_sheet_items: list[dict] = []
        self.workbook_items: list[dict] = []
        self._history()

    def _history(self) -> None:
        """기록이 있는 선생님(veteran). 숫자는 테스트가 그대로 견준다.
        한빛고 2학년: 변형문제 6장 × 20문항(빈칸 낱말 8 · 어법 6 · 순서 3 · 삽입 3, 난이도 중 16 · 상 4, 지문 그대로 V1, 모의고사 15 · 등록 지문 5) + 워크북 2장(단어장 4 · 빈칸 채우기 4).
        한빛고 1학년: 변형문제 3장 × 10문항(주제 5 · 제목 5, 난이도 하, 지문 바꿔 쓰기 V5, 모두 등록 지문).
        작업 11건 가운데 7건은 일요일 21시 30분, 4건은 수요일 10시(한국 시간). 최근 30일 크레딧: 차감 6번 × 300, 환불 15."""
        self.ledger.append({"id": str(uuid.uuid4()), "user_id": NEWBIE, "amount": 500, "type": "grant", "reference_id": None, "description": "가입 크레딧",
                            "created_at": _now()})      # 처음 온 선생님: 학교도 만든 자료도 없고, 가입할 때 받은 크레딧만 있다
        self.ledger.append({"id": str(uuid.uuid4()), "user_id": VETERAN, "amount": 5000, "type": "grant", "reference_id": None, "description": "시험용",
                            "created_at": "2026-06-01T00:00:00Z"})
        for pid, grade in ((VET_A, "2"), (VET_B, "1")):
            self.projects.append({"id": pid, "user_id": VETERAN, "title": f"한빛고등학교 {grade}학년 대비", "school": "한빛고등학교", "grade": grade, "semester": "기타",
                                  "is_shared": False, "deleted_at": None, "updated_at": f"2026-11-2{grade}T00:00:00Z"})
        self.user_passage_sources.append({"id": VET_SOURCE, "user_id": VETERAN, "source_name": "한빛 2학년 기말 지문", "total_passages": 4, "deleted_at": None,
                                          "created_at": "2026-11-20T00:00:00Z"})
        self.user_passages += [{"id": uid("bbbbbbbb", 300 + i), "user_id": VETERAN, "source_id": VET_SOURCE, "passage_index": i, "question_number": str(i + 1),
                                "passage_text": passage(f"Hanbit final paragraph {i + 1}"), "passage_text_2": None} for i in range(4)]
        view = {"pageSize": "A4", "layoutType": "two_column", "fontSize": 10, "coverEnabled": False, "showGlossary": True, "showSource": True, "showType": False,
                "showAnswerSheet": True, "tocEnabled": False}
        self.user_preferences += [
            {"user_id": VETERAN, "key": "material_memory:recent", "updated_at": "2026-11-29T12:40:00Z", "value": {"view": view}},
            {"user_id": VETERAN, "key": "home_seasons:ranges:한빛고등학교_2|2026-s2final", "updated_at": "2026-11-28T00:00:00Z",
             "value": {"refs": [f"ext:{VET_SOURCE}:{i}" for i in range(4)], "sources": ["한빛 2학년 기말 지문"]}}]
        sundays = ["2026-11-29", "2026-11-22", "2026-11-15", "2026-11-08", "2026-11-01", "2026-10-25", "2026-10-18"]      # 21:30 KST = 12:30 UTC
        wednesdays = ["2026-11-25", "2026-11-18", "2026-11-11", "2026-11-04"]                                             # 10:00 KST = 01:00 UTC
        when = [f"{d}T12:30:00Z" for d in sundays] + [f"{d}T01:00:00Z" for d in wednesdays]
        plan = ([(VET_A, "variation", 20)] * 6 + [(VET_B, "variation", 10)] * 3 + [(VET_A, "workbook", 8)] * 2)
        order = [0, 1, 2, 3, 6, 7, 8, 9, 10, 4, 5]      # 일요일 7건: 2학년 변형 4장 + 1학년 변형 3장. 수요일 4건: 2학년 변형 2장 + 워크북 2장
        for n, (i, at) in enumerate(zip(order, when)):
            pid, kind, total = plan[i]
            sid = uid("f0f0f0f0", 100 + n)
            self.worksheet_sheets.append({"id": sid, "project_id": pid, "title": "워크북" if kind == "workbook" else "변형 문제", "type": None if kind == "variation" else kind,
                                          "section_types": ["vocab_test", "fill_blank"] if kind == "workbook" else None, "deleted_at": None, "created_at": at,
                                          "material_settings": {"view": view}})
            self.background_tasks.append({"id": uid("f1f1f1f1", 100 + n), "user_id": VETERAN, "task_type": "WORKBOOK" if kind == "workbook" else "VARIATION_VARIANT",
                                          "task_name": "워크북" if kind == "workbook" else "변형 문제", "status": "done", "total_count": total, "completed_count": total,
                                          "failed_count": 0, "target_type": "WORKBOOK" if kind == "workbook" else "VARIATION", "target_id": sid, "deleted_at": None,
                                          "created_at": at, "metadata": {"projectId": pid, "charges": []}})
            if kind == "workbook":
                self.workbook_items += [{"id": str(uuid.uuid4()), "sheet_id": sid, "section_type": s, "variant_id": v, "display_order": k,
                                         "generation_status": "success", "content": {"type": "vocab_rich", "entries": []}}
                                        for k, (s, v) in enumerate([("vocab_test", "vocabulary_list")] * 4 + [("fill_blank", "blank_fill_korean_hint")] * 4)]
            elif pid == VET_A:
                types = [12] * 8 + [10] * 6 + [15] * 3 + [16] * 3
                self.worksheet_sheet_items += [{"id": str(uuid.uuid4()), "sheet_id": sid, "display_order": k, "question_type_id": t, "difficulty": 3 if k % 5 else 4,
                                                "transform_type": "v1", "source_year": 2026 if k < 15 else None, "source_month": 9 if k < 15 else None,
                                                "source_grade": 2 if k < 15 else None} for k, t in enumerate(types)]
            else:
                self.worksheet_sheet_items += [{"id": str(uuid.uuid4()), "sheet_id": sid, "display_order": k, "question_type_id": 6 if k < 5 else 7, "difficulty": 2,
                                                "transform_type": "v5", "source_year": None, "source_month": None, "source_grade": None} for k in range(10)]
        now = time.time()
        stamp = lambda days: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - days * 86400))  # noqa: E731
        for days in (2, 5, 9, 12, 16, 20):
            cid = str(uuid.uuid4())
            self.ledger.append({"id": cid, "user_id": VETERAN, "amount": -300, "type": "use", "reference_id": cid, "description": "supplementary 변형 생성", "created_at": stamp(days)})
        self.ledger.append({"id": str(uuid.uuid4()), "user_id": VETERAN, "amount": 15, "type": "refund", "reference_id": None, "description": "미생성분 환불", "created_at": stamp(9)})
        self.ledger.append({"id": str(uuid.uuid4()), "user_id": VETERAN, "amount": -900, "type": "use", "reference_id": None, "description": "예전 사용", "created_at": stamp(60)})

    # ---- 손잡이
    def expire_tokens(self) -> None:
        with self.lock:
            self.valid_after = self.token_serial

    def revoke_refresh(self) -> None:
        self.refresh_ok = False

    def balance(self, user: str = TEACHER) -> int:
        return int(sum(r["amount"] for r in self.ledger if r["user_id"] == user))

    def starts(self) -> list[dict]:
        """접수 함수로 들어온 요청들."""
        return [b for m, p, b in self.requests if p.endswith(("variant-generate-starter", "/generate-starter"))]

    # ---- 토큰
    def reset(self, **knobs) -> None:
        """처음 상태로 돌린다(평가에서 장면마다). 이미 내준 토큰은 그대로 통한다."""
        serial, valid_after, ended = self.token_serial, self.valid_after, self.ended
        self.__init__()
        self.token_serial, self.valid_after, self.ended = serial, valid_after, ended
        for k, v in knobs.items():
            setattr(self, k, v)

    def issue(self, user: str, ttl: int = 3600) -> dict:
        with self.lock:
            self.token_serial += 1
            n = self.token_serial
        part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
        email = next(e for e, u in EMAILS.items() if u == user)
        access = f"{part({'alg': 'none'})}.{part({'sub': user, 'email': email, 'exp': int(time.time()) + ttl, 'n': n})}.stub"
        return {"access_token": access, "refresh_token": f"refresh.{user}.{n}", "token_type": "bearer", "expires_in": 3600,
                "expires_at": int(time.time()) + 3600, "user": {"id": user, "email": email, "aud": "authenticated", "role": "authenticated",
                                                             "app_metadata": {}, "user_metadata": {}, "created_at": "2026-01-01T00:00:00Z"}}

    def who(self, header: str) -> str | None:
        try:
            body = header.split(" ", 1)[1].split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        except Exception:  # noqa: BLE001
            return None
        if (self.off or claims.get("n", 0) <= self.valid_after or claims.get("n") in self.ended or claims.get("exp", 0) < time.time()
                or claims.get("sub") not in EMAILS.values()):
            return None
        return self.alias or claims["sub"]

    # ---- 학교 기출의 진행: 읽을 때마다 시간이 지났으면 추출과 분석을 끝낸다
    def advance_exams(self) -> None:
        with self.lock:
            for x in self.school_exam_extractions:
                if x["status"] != "queued" or time.time() - x["_started"] < self.exam_sec:
                    continue
                if self.exam_fail:
                    x.update(status="failed", error={"code": self.exam_fail, "message": "stub"})
                    continue
                total = sum(n for _, _, n, _ in self.exam_types)
                numbers = [n for n in range(1, total + 1) if n not in self.exam_missing]
                partial = {"missing_question_count": len(self.exam_missing), "expected_question_count": total, "extracted_question_count": len(numbers),
                           "missing_question_numbers": list(self.exam_missing), "missing_page_count": 1, "consent_allowed": self.exam_consent_allowed} if self.exam_missing else None
                x.update(status="succeeded", progress={"phase": "checking", "questions_seen": len(numbers)},
                         result={"is_valid": not self.exam_missing, "exam_meta": {"school_name": "한빛고등학교", "grade": 2, "declared_question_count": total},
                                 "questions": [{"number": n} for n in numbers], "partial": partial, "warnings": []})
            for pf in self.school_exam_profiles:
                if pf["status"] not in ("queued", "running") or time.time() - pf["_started"] < self.exam_sec:
                    continue
                pf.update(status="succeeded", progress_phase="finalize", progress_done=2, progress_total=2, profile=exam_profile(self.exam_types, pf["_kept"]),
                          history_question_count=pf["_kept"])

    # ---- 동형모의고사의 진행: 읽을 때마다 지난 시간만큼 문항이 채택된다. 뒤처리(묶기, 환불, 닫기)는 하지 않는다(부르는 쪽의 일이다)
    def advance_mocks(self) -> None:
        with self.lock:
            for m in self.school_exam_mock_exams:
                if m["status"] not in ("queued", "running"):
                    continue
                limit = m["target_count"] if self.mock_deliver is None else min(self.mock_deliver, m["target_count"])
                got = min(limit, int((time.time() - m["_started"]) / max(self.mock_item_sec, 0.001)))
                m.update(delivered_count=got, status="running", updated_at=_now())
                if got >= limit:
                    short = limit < m["target_count"]
                    types = [t["type_id"] for t in m["_types"] for _ in range(t["count"])]
                    m.update(status="failed" if short else "succeeded", error=f"shortfall: delivered {got}/{m['target_count']}" if short else None,
                             result={"requested_types": {"requested": m["_types"], "missing": [{"type_id": t, "count": types[got:].count(t)} for t in dict.fromkeys(types[got:])],
                                                         "unresolved": [{"kind": "requested_type", "type_id": t, "count": types[got:].count(t), "reason": "no_feasible_passage"}
                                                                        for t in dict.fromkeys(types[got:])]}} if short else {"requested_types": {"requested": m["_types"], "missing": []}})

    def mock_assemble(self, user: str, mock_exam_id: str, task_id: str | None, school_name: str | None) -> tuple[int, dict]:
        """문제지로 묶는다(진짜 뚝딱의 school-mock-assemble). 같은 회차를 다시 부르면 같은 문제지를 돌려준다."""
        err = lambda code: (409, {"success": False, "error": {"code": code, "message": code}})  # noqa: E731
        with self.lock:
            m = next((x for x in self.school_exam_mock_exams if x["mock_exam_id"] == mock_exam_id and x["_user"] == user), None)
            t = next((x for x in self.background_tasks if x["id"] == task_id and x["user_id"] == user), None) if task_id else None
            if not m:
                return err("MOCK_NOT_READY")
            done = next((p for p in self.projects if p.get("source_mock_exam_id") == mock_exam_id), None)
            if done:
                sheet = next(s for s in self.worksheet_sheets if s["project_id"] == done["id"])
                n = sum(1 for i in self.worksheet_sheet_items if i["sheet_id"] == sheet["id"])
                return 200, {"success": True, "already_assembled": True, "project_id": done["id"], "sheet_id": sheet["id"], "item_count": n}
            if task_id and (not t or t["status"] not in ("loading", "finalizing")):
                return err("TASK_NOT_ACTIVE" if t else "TASK_NOT_FOUND")
            if self.mock_assemble_fail:
                return err(self.mock_assemble_fail.pop(0))
            if m["status"] not in ("succeeded", "failed") and not (t and (t["metadata"] or {}).get("cancelled_at")):
                return err("MOCK_NOT_READY")
            got = int(m["delivered_count"])
            if got < 1:
                return err("NO_RENDERABLE_QUESTIONS")
            proj = {"id": str(uuid.uuid4()), "user_id": user, "title": f"{school_name or '학교'} 동형모의고사", "school": school_name, "grade": None, "semester": "기타",
                    "is_shared": False, "deleted_at": None, "updated_at": _now(), "created_at": _now(), "source_mock_exam_id": mock_exam_id}
            sheet = {"id": str(uuid.uuid4()), "project_id": proj["id"], "title": proj["title"], "type": "mock", "section_types": None, "deleted_at": None, "created_at": _now()}
            self.projects.append(proj)
            self.worksheet_sheets.append(sheet)
            types = [t["type_id"] for t in m["_types"] for _ in range(t["count"])]
            for n in range(got):
                self.worksheet_sheet_items.append({
                    "id": str(uuid.uuid4()), "sheet_id": sheet["id"], "display_order": n, "type": types[n] if n < len(types) else "유형", "question_type_id": None,
                    "difficulty": 3, "instruction": "다음 글의 빈칸에 들어갈 말로 가장 적절한 것은?", "passage": f"Mock exam passage {n + 1} " + SENTENCE + " <u>________</u>.",
                    "passage_sub": None, "choices": ["sudden luck", "repeated attempts", "natural talent", "strict rules", "quiet rooms"], "answer": "2",
                    "full_details": "앞 문장에서 생각이 천천히 자란다고 했으므로 ②가 알맞다.", "word_bank": None, "condition_text": None, "answer_space": None, "answer_text": None})
            if t:
                t["status"] = "finalizing"
            return 200, {"success": True, "already_assembled": False, "project_id": proj["id"], "sheet_id": sheet["id"], "item_count": got}

    def mock_refund(self, user: str, charge_id: str, kind: str, kept) -> dict:
        """실제로 실린 수만 남기고 돌려준다(진짜 뚝딱의 refund_generation_credits). 같은 차감에 환불이 이미 있으면 다시 하지 않는다."""
        with self.lock:
            charge = next((r for r in self.ledger if r["id"] == charge_id and r["user_id"] == user and r["type"] == "use"), None)
            if kind != "school_mock":
                return {"success": False, "error": "INVALID_KIND"}
            if not isinstance(kept, int) or kept < 0:
                return {"success": False, "error": "INVALID_ACTUAL_COUNT"}
            if not charge:
                return {"success": False, "error": "CHARGE_NOT_FOUND"}
            before = next((r for r in self.ledger if r["reference_id"] == charge_id and r["type"] == "refund"), None)
            if before:
                return {"success": True, "refunded_amount": before["amount"], "remaining_balance": self.balance(user), "idempotent": True}
            expected = int(-charge["amount"] // MOCK_RATE)
            if kept > expected:
                return {"success": False, "error": "ACTUAL_EXCEEDS_EXPECTED"}
            back = (expected - kept) * MOCK_RATE
            if back > 0:      # 돌려줄 것이 없으면 원장에 아무것도 남기지 않는다(진짜 뚝딱도 그렇다)
                self.ledger.append({"id": str(uuid.uuid4()), "user_id": user, "amount": back, "type": "refund", "reference_id": charge_id,
                                    "description": f"school_mock 미생성분 환불 ({expected - kept}개)", "created_at": _now()})
            return {"success": True, "refunded_amount": back, "remaining_balance": self.balance(user)}

    def web_settles(self, mock_exam_id: str, user: str = TEACHER) -> None:
        """열려 있는 뚝딱 웹이 먼저 뒤처리한 상황: 묶고 → 실린 수로 환불하고 → 작업을 닫는다."""
        with self.lock:
            t = next(x for x in self.background_tasks if (x["metadata"] or {}).get("mock_exam_id") == mock_exam_id)
            code, out = self.mock_assemble(user, mock_exam_id, t["id"], t["metadata"].get("schoolName"))
            assert code == 200, out
            self.mock_refund(user, t["metadata"]["charge_id"], "school_mock", min(out["item_count"], t["total_count"]))
            t.update(status="done", completed_count=out["item_count"], completed_at=_now())

    # ---- 만들기의 진행: 읽을 때마다 지난 시간만큼 문항을 끝낸다
    def advance(self) -> None:
        self.advance_exams()
        self.advance_mocks()
        with self.lock:
            for t in self.background_tasks:
                if t["status"] != "loading" or t["task_type"] == "SCHOOL_EXAM_MOCK":      # 동형모의고사는 회차 기록(advance_mocks)이 따로 간다
                    continue
                items = [i for i in self.background_task_items if i["task_id"] == t["id"]]
                due = int((time.time() - t["_started"]) / max(self.item_sec, 0.001))
                for k, it in enumerate(items):
                    if it["status"] == "pending" and k < due:
                        it["status"] = "error" if k < t["_fail"] else "success"
                        if it["status"] == "error":
                            it["error_msg"] = "material_unrealizable"
                            it["reason"] = "이 지문으로는 이 유형의 문항을 만들 수 없어요. 다른 유형을 고르거나 지문을 바꿔 보세요."
                t["completed_count"] = sum(1 for i in items if i["status"] == "success")
                t["failed_count"] = sum(1 for i in items if i["status"] == "error")
                if t["completed_count"] + t["failed_count"] >= t["total_count"]:
                    self.finalize(t)

    def finalize(self, t: dict) -> None:
        """끝난(또는 그만둔) 작업을 문제지로 묶고, 못 만든 몫을 환불한다. 진짜 뚝딱에서는 generate-callback 과 cancel-task 가 하는 일."""
        items = [i for i in self.background_task_items if i["task_id"] == t["id"]]
        ok = [i for i in items if i["status"] == "success"]
        workbook = t["task_type"] == "WORKBOOK"
        if ok or workbook:
            sheet = {"id": str(uuid.uuid4()), "project_id": t["metadata"]["projectId"], "title": t["task_name"], "type": "workbook" if workbook else "variation",
                     "section_types": t["metadata"].get("section_types"), "deleted_at": None, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            self.worksheet_sheets.append(sheet)
            t["target_id"], t["target_type"] = sheet["id"], "WORKBOOK" if workbook else "VARIATION"
            seen_passage: dict[str, int] = {}
            for n, i in enumerate(ok):
                item = i["metadata"]["item"]
                if workbook:
                    self.workbook_items.append({"id": str(uuid.uuid4()), "sheet_id": sheet["id"], "section_type": item["section_type"], "variant_id": item["variant_id"],
                                                "display_order": n, "generation_status": "success", "content": self._workbook_content(item)})
                else:
                    # 같은 지문으로 만든 문항이 글자까지 같지는 않게, 빈칸의 자리를 문항마다 달리한다(진짜 뚝딱은 문항마다 다른 곳을 묻는다)
                    again = seen_passage.get(item["passage"], 0)
                    seen_passage[item["passage"]] = again + 1
                    made = {"instruction": "다음 글의 빈칸에 들어갈 말로 가장 적절한 것은?", "passage": item["passage"][:max(60, 160 - 12 * again)] + " <u>________</u>.",
                            "choices": ["sudden luck", "repeated attempts", "natural talent", "strict rules", "quiet rooms"], "answer": "2",
                            "full_details": "앞 문장에서 생각이 천천히 자란다고 했으므로 ②가 알맞다."}
                    if self.solvable:
                        made = dict(SOLVABLE[n % len(SOLVABLE)])
                    if n + 1 in self.wrong_key:
                        made["answer"] = "5" if made["answer"] != "5" else "1"
                    self.worksheet_sheet_items.append({
                        "id": str(uuid.uuid4()), "sheet_id": sheet["id"], "display_order": n, "type": f"유형 {item['question_type_id']}",
                        "question_type_id": item["question_type_id"], "difficulty": 3, **made, "passage_sub": None,
                        "word_bank": None, "condition_text": None, "answer_space": None,
                        "answer_text": None, **(item.get("source") or {})})
        t["status"] = "done" if ok or workbook else "error"
        # 종류별로, 실제로 만든 수만큼만 남기고 나머지를 돌려준다.
        for c in t["metadata"]["charges"]:
            made = sum(1 for i in ok if i["metadata"]["billing_kind"] == c["charge_kind"] and i["metadata"].get("billable", True))
            back = (c["expected_units"] - made) * RATE[c["charge_kind"]]
            if back > 0:
                self.ledger.append({"id": str(uuid.uuid4()), "user_id": t["user_id"], "amount": back, "type": "refund", "reference_id": c["charge_id"],
                                    "description": f"{c['charge_kind']} 미생성분 환불 ({c['expected_units'] - made}개)"})

    @staticmethod
    def _workbook_content(item: dict) -> dict:
        if item["variant_id"] == "vocabulary_list":
            return {"type": "vocab_rich", "entries": [{"word": "assume", "meaning": "가정하다"}, {"word": "attempt", "meaning": "시도"}]}
        if item["variant_id"] == "line_translation":
            return {"type": "line_translation", "blocks": [{"questionNumber": 1, "sentences": [{"en": "People often assume that a new idea arrives in a flash.",
                                                                                              "ko": "사람들은 흔히 새 생각이 번쩍 떠오른다고 여긴다."}]}]}
        return {"type": "agent_question", "variantId": item["variant_id"], "sourcePassage": item["source_passage"][:200], "instructionKo": "빈칸에 알맞은 말을 쓰시오.",
                "payload": {"items": [{"blank_id": "b1", "anchor": {"source_text": "repeated attempts"}, "hint_ko": "거듭된 시도"}]},
                "answer": {"items": [{"blank_id": "b1", "answer_text": "repeated attempts"}]}, "explanation": "본문에 그대로 나온다."}


GRADES, DIFFS, STEPS = {"고1", "고2", "고3"}, {"하", "중", "상"}, {"V1", "V2", "V3", "V4", "V5", "V6", "VC"}


def invalid_variant_item(item: dict) -> str | None:
    """진짜 접수 함수의 validateVariantItem 과 같은 검사."""
    if not isinstance(item.get("passage"), str):
        return "지문이 없어요"
    n = len(item["passage"].strip())
    if n < 200:
        return f"지문이 너무 짧아요 ({n}자, 최소 200자)"
    if n > 6000:
        return f"지문이 너무 길어요 ({n}자, 최대 6000자)"
    if not item.get("l1") or not item.get("l2"):
        return "유형 주소(l1/l2)가 없어요"
    q = item.get("question_type_id")
    if q is not None and (not isinstance(q, int) or q <= 0):
        return "유형 id 값이 올바르지 않아요"
    if item.get("grade") not in GRADES:
        return f"학년 값이 올바르지 않아요 ({item.get('grade')})"
    if item.get("difficulty") not in DIFFS:
        return f"난이도 값이 올바르지 않아요 ({item.get('difficulty')})"
    if item.get("variation_step") is not None and item["variation_step"] not in STEPS:
        return "변형 수준 값이 올바르지 않아요"
    if item.get("variation_step") != "VC" and item.get("rewrite_ratio") is not None:
        return "문장 비율은 직접 조절하는 수준에서만 쓸 수 있어요"
    return None


MOCK_RATE = 20      # 동형모의고사 한 문항의 크레딧(school_mock)
MOCK_RPCS = ("prepare_school_exam_mock_task", "mark_school_exam_mock_task_dispatched", "reject_school_exam_mock_task", "cancel_school_exam_mock_task",
             "refund_generation_credits", "read_folder_exam_extractions")
MOCK_BODY_KEYS = ("mock_exam_id", "extraction_ids", "accepted_partial_extraction_ids", "passages", "school_id", "school_grade", "exam_kind", "grade", "target_count",
                  "profile_document", "school_track", "instructions", "teacher_constraints", "task_id", "charge_id")
MOCK_META_KEYS = ("schoolId", "examFolder", "schoolGrade", "schoolName", "examKind", "instructions", "input_passages", "dispatch_request")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _cell(row: dict, col: str):
    """칸의 값. 'metadata->>cancelled_at' 처럼 JSON 안을 가리킬 수 있다."""
    path = re.split(r"->>?", col)
    cur = row.get(path[0])
    for k in path[1:]:
        cur = cur.get(k) if isinstance(cur, dict) else None
    return cur


def _project(row: dict, select: str) -> dict:
    """select 의 'alias:col->key' 를 그대로 계산한다(화살표가 있는 select 를 쓰는 표에만 쓴다)."""
    out = {}
    for part in select.split(","):
        alias, _, expr = part.rpartition(":")
        out[alias or re.split(r"->>?", expr)[-1]] = _cell(row, expr)
    return out


def _match(row: dict, col: str, cond: str) -> bool:
    """PostgREST 의 필터 한 개: eq. / in.( ) / like. / ilike. / is.null / or=(a.eq.1,b.eq.2)"""
    if col == "or":
        return any(_match(row, c, v) for c, _, v in (x.partition(".") for x in cond.strip("()").split(",")))
    op, _, val = cond.partition(".")
    cur = _cell(row, col)
    if op == "eq":
        return str(cur).lower() == val.lower() if isinstance(cur, bool) else str(cur) == val
    if op == "in":
        return str(cur) in [v.strip().strip('"') for v in val.strip("()").split(",")]
    if op in ("like", "ilike"):
        pat = re.escape(val).replace("%", ".*").replace(r"\*", ".*")
        return bool(re.fullmatch(pat, str(cur or ""), (re.I if op == "ilike" else 0) | re.S))      # % 는 줄바꿈도 넘는다
    if op == "is":
        return cur is None if val == "null" else bool(cur) is (val == "true")
    if op == "gte":
        return cur is not None and str(cur) >= val
    return True


def make_handler(world: World):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # noqa: D401
            pass

        def _send(self, code: int, body=None, headers: dict | None = None) -> None:
            data = json.dumps(body, ensure_ascii=False).encode() if body is not None else b""
            self.send_response(code)
            for k, v in {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "GET,POST,OPTIONS",
                         "content-type": "application/json", "content-length": str(len(data)), **(headers or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _raw(self, code: int, data: bytes, content_type: str, headers: dict | None = None) -> None:
            self.send_response(code)
            for k, v in {"content-type": content_type, "content-length": str(len(data)), "cache-control": "no-store", **(headers or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _from_web(self, method: str, path: str) -> None:
            if self.headers.get("x-from-web"):
                world.web_requests.append((method, path))

        def do_OPTIONS(self):  # noqa: N802
            self._send(204)

        def _web_hwpx(self, user: str, sheet_id: str, answers: bool = False, explanations: bool = False) -> None:
            """가짜 뚝딱 웹의 한글 파일. 그 선생님의 문제지가 아니면 없다."""
            sheet = next((s for s in world.worksheet_sheets if s["id"] == sheet_id and self._mine("worksheet_sheets", s, user)), None)
            if not sheet:
                return self._send(404, {"msg": "not found"})
            project = next(p for p in world.projects if p["id"] == sheet["project_id"])
            items = sorted((i for i in world.worksheet_sheet_items if i["sheet_id"] == sheet_id), key=lambda i: i["display_order"])
            name = re.sub(r"[\s_]+", "_", f"{project['title']}_{sheet['title']}") + ".hwpx"
            lines = [f"{i['display_order'] + 1}. {i['instruction']} {i['passage']}" for i in items]
            self._raw(200, web_stub.hwpx(sheet["title"], lines, answers, explanations),
                      "application/hwp+zip", {"x-filename": quote(name)})

        def _user(self) -> str | None:
            return world.who(self.headers.get("authorization", ""))

        def do_GET(self):  # noqa: N802
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/auth/v1/authorize":
                return self._send(302, None, {"location": f"{q['redirect_to']}?code=stub-code"})
            if u.path in ("/worksheet", "/login"):      # 가짜 뚝딱 웹(로그인은 화면이 localStorage 에서 읽는다)
                return self._raw(200, (web_stub.page(world.web_ready_ms, world.web_commit_ms) if u.path == "/worksheet" else web_stub.LOGIN_PAGE).encode(), "text/html; charset=utf-8")
            self._from_web("GET", u.path)
            user = self._user()
            if u.path == "/fake-web/hwpx":
                return (self._web_hwpx(user, q.get("sheet", ""), q.get("answers") == "1", q.get("explanations") == "1") if user
                        else self._send(401, {"message": "JWT expired"}))
            if u.path.startswith("/storage/v1/object/sign/uploads/covers/") and q.get("token") == "stub-cover":
                world.web_requests.append(("GET", u.path))  # <img> does not use the stub fetch wrapper
                if world.web_cover_error:
                    return self._send(404)
                return self._raw(200, b'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20"><rect width="30" height="20" fill="purple"/></svg>', "image/svg+xml")
            if u.path == "/auth/v1/user":
                return self._send(200, world.issue(user)["user"]) if user else self._send(401, {"msg": "invalid JWT"})
            if not user:
                return self._send(401, {"message": "JWT expired"})
            if u.path == "/api/v1/school-exam/format/options":      # 학교 시험지 양식으로 짠 PDF 가 있는지
                world.requests.append(("GET", u.path, q))
                return self._send(200, {"enabled": world.mock_paper is not None, "presets": [], "paper": world.mock_paper})
            if u.path.startswith("/rest/v1/"):
                table = u.path.split("/rest/v1/", 1)[1]
                world.requests.append(("GET", u.path, q))
                world.advance()
                if world.slow:
                    time.sleep(world.slow)
                rows = getattr(world, table, None)
                if table == "worksheet_sheet_items":      # 진짜 표에는 고친 때(updated_at)와 편집기의 상태(edit_state)가 있다
                    with world.lock:
                        for r in rows:
                            r.setdefault("updated_at", _now())
                            r.setdefault("edit_state", None)
                settings_read = table == "worksheet_sheets" and q.get("select") == "material_settings"
                inheriting = settings_read and str(q.get("id")).startswith("neq.")
                if settings_read:
                    time.sleep(world.web_settings_ms / 1000)
                    failed = world.web_inheritance_error if inheriting else world.web_settings_error
                    if failed:
                        return self._send(500, {"message": "settings unavailable"})
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                if rows is None:
                    return self._send(404, {"code": "PGRST205", "message": f"no table {table}"})
                with world.lock:
                    out = [r for r in rows if self._mine(table, r, user)
                           and all(_match(r, c, v) for c, v in q.items() if c not in ("select", "order", "limit", "offset"))]
                    if inheriting:
                        out = [r for r in out if r["id"] != q["id"][4:] and isinstance(r.get("material_settings"), dict)]
                    if q.get("order"):
                        col, _, direction = q["order"].partition(".")
                        out.sort(key=lambda r: str(r.get(col) or ""), reverse=direction == "desc")
                    start = int(q.get("offset", 0))
                    out = [{k: v for k, v in r.items() if not k.startswith("_")} for r in out[start: start + int(q.get("limit", 1000))]]
                    if table == "school_exam_extractions" and "->" in q.get("select", ""):
                        out = [_project(r, q["select"]) for r in out]
                    if settings_read:
                        out = [{"material_settings": r.get("material_settings", {"view": {
                            "coverEnabled": True, "showAnswerSheet": True, "showExplanationSheet": True,
                            "hwpxAnswerEndnotes": False,
                        }})} for r in out]
                return self._send(200, out)
            self._send(404, {"msg": "not found"})

        def do_PATCH(self):  # noqa: N802
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0)) or 0) or b"{}")
            self._from_web("PATCH", u.path)
            user = self._user()
            if not user:
                return self._send(401, {"message": "JWT expired"})
            world.requests.append(("PATCH", u.path, body))
            table = u.path.removeprefix("/rest/v1/")
            if table == "background_tasks" and not world.rest_down:      # 동형모의고사의 작업 기록만, 정해진 칸만 고칠 수 있다
                if q.get("task_type") != "eq.SCHOOL_EXAM_MOCK" or q.get("status") != "in.(loading,finalizing)" or not set(body) <= {"status", "completed_count", "completed_at", "metadata"}:
                    return self._send(403, {"code": "42501", "message": "not allowed"})
                with world.lock:
                    hit = [t for t in world.background_tasks if t["user_id"] == user and all(_match(t, c, v) for c, v in q.items())]
                    for t in hit:
                        t.update(body)
                    return self._send(200, [{k: v for k, v in t.items() if not k.startswith("_")} for t in hit])
            if table == "worksheet_sheet_items" and not world.rest_down:      # 문항 한 줄 고치기. RLS 흉내: 자기 문제지의 문항만. 조건이 안 맞으면 빈 목록(뚝딱 웹의 조건부 갱신)
                with world.lock:
                    hit = [i for i in world.worksheet_sheet_items if self._mine(table, i, user) and all(_match(i, c, v) for c, v in q.items())]
                    for i in hit:
                        i.update({k: v for k, v in body.items() if k not in ("id", "sheet_id", "display_order")})
                    return self._send(200, [dict(i) for i in hit])
            if table not in ("projects", "user_passages", "user_passage_sources") or world.rest_down:
                return self._send(500 if world.rest_down else 404, {"code": "XX000", "message": "not available"})
            with world.lock:      # RLS 흉내: 자기 행만 고쳐진다(남의 행은 없는 것처럼 빈 목록)
                hit = [p for p in getattr(world, table) if p["user_id"] == user and all(_match(p, c, v) for c, v in q.items())]
                for p in hit:
                    p.update({k: v for k, v in body.items() if k not in ("id", "user_id")}, updated_at=_now())
            return self._send(200, hit)

        @staticmethod
        def _mine(table: str, r: dict, user: str) -> bool:
            """RLS 흉내: 자기 행만 보인다."""
            if "user_id" in r:
                return r["user_id"] == user
            if "_user" in r:      # 학교 기출의 추출·분석 행
                return r["_user"] == user
            if table in ("worksheet_sheets",):
                return any(p["id"] == r["project_id"] and p["user_id"] == user for p in world.projects)
            if table in ("worksheet_sheet_items", "workbook_items"):
                return any(s["id"] == r["sheet_id"] and any(p["id"] == s["project_id"] and p["user_id"] == user for p in world.projects) for s in world.worksheet_sheets)
            if table == "background_task_items":
                return any(t["id"] == r["task_id"] and t["user_id"] == user for t in world.background_tasks)
            return True

        def do_POST(self):  # noqa: N802
            u = urlparse(self.path)
            raw = self.rfile.read(int(self.headers.get("content-length", 0)) or 0)
            if u.path.startswith("/storage/v1/object/uploads/"):      # 파일 올리기(본문이 곧 파일이다). 뚝딱의 저장소처럼 자기 것만, 같은 자리에 두 번은 못 올린다
                user, path = self._user(), unquote(u.path.removeprefix("/storage/v1/object/uploads/"))
                if not user:
                    return self._send(401, {"message": "JWT expired"})
                world.requests.append(("POST", u.path, {"bytes": len(raw), "content_type": self.headers.get("content-type", "")}))
                if world.rest_down:
                    return self._send(500, {"message": "storage unavailable"})
                with world.lock:
                    if path in world.uploads:
                        return self._send(409, {"error": "Duplicate", "message": "The resource already exists"})
                    world.uploads[path] = raw
                return self._send(200, {"Key": f"uploads/{path}"})
            body = json.loads(raw or b"{}")
            grant = parse_qs(u.query).get("grant_type", [""])[0]
            self._from_web("POST", u.path)
            if u.path.startswith("/storage/v1/object/sign/uploads/covers/") and self._user():
                return self._send(200, {"signedURL": u.path.removeprefix("/storage/v1") + "?token=stub-cover"})
            if u.path.startswith("/storage/v1/object/sign/uploads/school-exams/") and self._user():
                if unquote(u.path.removeprefix("/storage/v1/object/sign/uploads/")) not in world.uploads or body.get("expiresIn") != 3600:
                    return self._send(400, {"error": "not_found"})
                world.requests.append(("POST", u.path, body))
                return self._send(200, {"signedURL": u.path.removeprefix("/storage/v1") + "?token=stub-exam"})
            if u.path == "/auth/v1/token" and grant == "password":
                if body.get("email") in EMAILS and body.get("password") == "right-password":      # 시험용으로 정해 둔 값(실제 계정이 아니다)
                    return self._send(200, world.issue(EMAILS[body["email"]]))
                return self._send(400, {"code": "invalid_credentials", "msg": "Invalid login credentials"})
            if u.path == "/auth/v1/token" and grant == "pkce":
                return self._send(200, world.issue(TEACHER))
            if u.path == "/auth/v1/token" and grant == "refresh_token":
                world.requests.append(("POST", u.path, {"grant_type": grant}))
                parts = str(body.get("refresh_token", "")).split(".")
                if not world.refresh_ok or len(parts) != 3 or parts[1] not in EMAILS.values() or int(parts[2]) in world.ended:
                    return self._send(400, {"error_code": "refresh_token_not_found", "msg": "Invalid Refresh Token"})
                return self._send(200, world.issue(parts[1]))
            if u.path == "/auth/v1/logout":      # 그 로그인을 끊는다(scope=local 이어도). 브라우저가 이것을 부르면 서버가 보관한 토큰이 죽는다
                try:
                    body_part = self.headers.get("authorization", "").split(" ", 1)[1].split(".")[1]
                    world.ended.add(json.loads(base64.urlsafe_b64decode(body_part + "=" * (-len(body_part) % 4)))["n"])
                except Exception:  # noqa: BLE001
                    pass
                world.requests.append(("POST", u.path, {}))
                return self._send(204)
            user = self._user()
            if not user:
                return self._send(401, {"success": False, "error": {"code": "UNAUTHORIZED", "message": "인증이 필요해요."}})
            if self.headers.get("origin"):       # 서버끼리의 요청에는 Origin 이 없어야 한다(있으면 진짜 뚝딱은 허용 목록을 본다)
                return self._send(403, {"success": False, "error": {"code": "FORBIDDEN", "message": "허용되지 않은 출처예요."}})
            name = u.path.rsplit("/", 1)[-1]
            world.requests.append(("POST", u.path, body))
            world.advance()
            if u.path == "/api/v1/school-exam/extract/background":      # 문항 추출 접수(뚝딱 웹의 '기출 올리기'가 부르는 곳)
                if world.agent_down:
                    return self._send(503, {"detail": "backend_failure"})
                req = body.get("request") or {}
                urls = req.get("content") if isinstance(req.get("content"), list) else [req.get("content")]
                if (set(body) != {"extraction_id", "school_id", "grade", "storage_path", "request"} or req.get("input_type") not in ("pdf", "image", "hwpx")
                        or not all(isinstance(x, str) and "/storage/v1/object/sign/uploads/school-exams/" in x and "token=stub-exam" in x for x in urls)
                        or (req["input_type"] != "image" and len(urls) != 1)):
                    return self._send(422, {"detail": "invalid request"})
                with world.lock:
                    world.school_exam_extractions.append({"id": body["extraction_id"], "_user": user, "school_id": body["school_id"], "grade": body["grade"],
                                                          "storage_path": body["storage_path"], "status": "queued", "progress": {"phase": "reading", "questions_seen": 0}, "created_at": _now(),
                                                          "result": None, "error": None, "_started": time.time()})
                return self._send(202, {"extraction_id": body["extraction_id"], "status": "queued"})
            if u.path == "/api/v1/school-exam/mock-generate":      # 동형모의고사 접수(생성 서버)
                if world.agent_down:
                    return self._send(503, {"detail": "backend_failure"})
                if world.mock_lose_dispatch > 0:
                    world.mock_lose_dispatch -= 1
                    return self._send(503, {"detail": "upstream timeout"})
                if world.mock_reject:
                    return self._send(world.mock_reject, {"detail": "rejected"})
                asked = ((body.get("teacher_constraints") or {}).get("requested_types")) or []
                ok = (set(body) <= set(MOCK_BODY_KEYS) and all(k in body for k in ("mock_exam_id", "extraction_ids", "passages", "school_grade", "exam_kind", "grade", "target_count",
                                                                                 "task_id", "charge_id"))
                      and isinstance(body["target_count"], int) and 1 <= body["target_count"] <= 60 and body["extraction_ids"] and body["passages"]
                      and all(p.get("passage_id") and p.get("text") for p in body["passages"]) and len({p["passage_id"] for p in body["passages"]}) == len(body["passages"])
                      and re.fullmatch(r"고[1-3]", str(body["grade"])) and body["exam_kind"] in ("중간", "기말")
                      and (not asked or sum(int(t["count"]) for t in asked) == body["target_count"]))
                with world.lock:
                    task = next((t for t in world.background_tasks if t["id"] == body.get("task_id") and t["user_id"] == user), None)
                    if not ok or not task or task["metadata"].get("charge_id") != body.get("charge_id") or task["metadata"].get("mock_exam_id") != body.get("mock_exam_id"):
                        return self._send(422, {"detail": "invalid request"})
                    if {k: v for k, v in body.items() if k not in ("task_id", "charge_id")} != task["metadata"].get("dispatch_request"):
                        return self._send(422, {"detail": "request differs from the prepared one"})
                    world.school_exam_mock_exams[:] = [m for m in world.school_exam_mock_exams if m["mock_exam_id"] != body["mock_exam_id"]] + [{
                        "mock_exam_id": body["mock_exam_id"], "_user": user, "status": "queued", "delivered_count": 0, "target_count": body["target_count"], "error": None,
                        "result": None, "created_at": _now(), "updated_at": _now(), "_started": time.time(), "_types": asked, "_body": body}]
                return self._send(202, {"mock_exam_id": body["mock_exam_id"], "status": "queued"})
            if u.path.startswith("/rest/v1/rpc/") and name in MOCK_RPCS:
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                return self._send(*self.rpc_mock(user, name, body, u))
            if u.path == "/functions/v1/school-mock-assemble":
                return self._send(*world.mock_assemble(user, body.get("mock_exam_id"), body.get("task_id"), body.get("school_name")))
            if u.path == "/api/v1/school-exam/profile/start":      # 출제 분석 접수
                if world.agent_down:
                    return self._send(503, {"detail": "backend_failure"})
                if not set(body) <= {"extraction_ids", "accepted_partial_extraction_ids", "exam_kind", "grade", "school_track"} or body.get("exam_kind") not in ("중간", "기말") \
                        or not re.fullmatch(r"고[1-3]", str(body.get("grade") or "")):
                    return self._send(422, {"detail": "invalid request"})
                with world.lock:
                    mine = [x for x in world.school_exam_extractions if x["id"] in (body.get("extraction_ids") or []) and x["_user"] == user and x["status"] == "succeeded"]
                    if len(mine) != len(body.get("extraction_ids") or []) or not mine:
                        return self._send(422, {"detail": "extraction input integrity failure"})
                    accepted = set(body.get("accepted_partial_extraction_ids") or [])
                    consented = {c["extraction_id"] for c in world.school_exam_partial_consents if c["user_id"] == user}
                    if any(x["result"]["partial"] and not (x["id"] in accepted and x["id"] in consented) for x in mine):
                        return self._send(422, {"detail": "partial_extraction_unconsented"})
                    kept = sum(len(x["result"]["questions"]) for x in mine)
                    job = str(uuid.uuid4())
                    row = {"id": job, "_user": user, "status": "running", "progress_phase": "labeling", "progress_done": 0, "progress_total": 1, "error": None,
                           "profile": None, "history_question_count": None, "extraction_ids": [x["id"] for x in mine], "_started": time.time(), "_kept": kept}
                    if kept < 10:
                        row.update(status="failed", error="insufficient_history_questions: need at least 10")
                    world.school_exam_profiles.append(row)
                return self._send(202, {"profile_job_id": job, "status": "queued", "result": None, "error": None})
            if u.path in ("/rest/v1/school_exam_extraction_owners", "/rest/v1/school_exam_partial_consents"):
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                if body.get("user_id") != user and not world.alias:      # (평가에서 다른 선생님으로 볼 때는 토큰의 주인과 보이는 선생님이 다르다)
                    return self._send(403, {"code": "42501", "message": "new row violates row-level security policy"})
                table = u.path.removeprefix("/rest/v1/")
                if table.endswith("consents") and (parse_qs(u.query).get("on_conflict") != ["extraction_id"] or "merge-duplicates" not in self.headers.get("prefer", "")):
                    return self._send(409, {"code": "23505", "message": "duplicate key value violates unique constraint"})
                with world.lock:
                    rows = getattr(world, table)
                    rows[:] = [r for r in rows if r["extraction_id"] != body.get("extraction_id")] + [{**body, "user_id": user if world.alias else body["user_id"]}]
                    if body.get("scope_key"):      # 학교 목록에 없는 학교의 기출은 폴더 이름으로 찾는다(read_folder_exam_extractions)
                        for x in world.school_exam_extractions:
                            if x["id"] == body.get("extraction_id"):
                                x["_scope_key"] = body["scope_key"]
                return self._send(201)
            if u.path.startswith("/api/v1/passage/"):      # 뚝딱의 지문 분석 서비스(뚝딱 웹이 외부 지문을 넣을 때 부른다)
                if world.agent_down:
                    return self._send(500, {"detail": "analysis failed"})
                if name == "extract":
                    if body.get("input_type") != "text" or not isinstance(body.get("content"), str) or not body["content"].strip():
                        return self._send(422, {"detail": "content required"})
                    time.sleep(world.agent_sec)
                    text = body["content"].strip()
                    one = {"question_number": None, "question_type": [], "instruction": "", "passage_text": text, "passage_text_2": None,
                           "has_blanks": "____" in text, "has_underlines": False, "is_complete": True, "choices": None, "score": None, "glossary": None,
                           "source": "text_no_split", "source_metadata": {}, "analysis": {"style_category": "E2", "core_message_en": text[:60]}}
                    return self._send(200, {"success": True, "passages": [one], "total_passages": 1, "extraction_method": "text_no_split",
                                            "content_detection": {"content_type": "pure_passage", "confidence": 0.9, "reasoning": "", "detected_features": {},
                                                                  "detection_method": "stub"}, "structuring_notes": "", "detection_summary": "", "classification_stats": None})
                if name == "select-types":
                    return self._send(200, {"success": True, "total_passages": len(body.get("passages") or []), "recommendations": [
                        {"passage_index": p.get("passage_index", i), "style_category": "E2", "style_description": "인문/사회 설명문", "style_reasoning": "",
                         "mcq_recommendations": [{"question_type": "빈칸_단어", "label": "빈칸 (단어)"}], "open_ended_recommendations": [],
                         "total_mcq_types": 1, "total_open_ended_types": 0} for i, p in enumerate(body.get("passages") or [])]})
                return self._send(404, {"detail": "not found"})
            if u.path == "/rest/v1/rpc/create_passage_extraction":      # 묶음과 지문을 한 번에 저장한다. 같은 묶음 id 로 다시 오면 다시 넣지 않고 지금 것을 돌려준다
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                src, ps = body.get("p_source") or {}, body.get("p_passages")
                if src.get("user_id") != user:
                    return self._send(403, {"code": "42501", "message": "upload owner changed"})
                if not isinstance(ps, list) or not ps:
                    return self._send(400, {"code": "22023", "message": "expected at least one passage"})
                with world.lock:
                    old = next((x for x in world.user_passage_sources if x["id"] == src.get("id") and x["user_id"] == user), None)
                    if old:
                        if old.get("deleted_at"):
                            return self._send(400, {"code": "PT410", "message": "upload no longer available"})
                        return self._send(200, {"source_name": old["source_name"],
                                                "passages": sorted((p for p in world.user_passages if p["source_id"] == old["id"]), key=lambda p: p["passage_index"])})
                    world.user_passage_sources.append({"id": src["id"], "user_id": user, "source_name": src.get("source_name"), "input_type": src.get("input_type"),
                                                       "raw_content": src.get("raw_content"), "content_detection": src.get("content_detection"),
                                                       "total_passages": len(ps), "deleted_at": None, "created_at": _now()})
                    for i, p in enumerate(ps):
                        world.user_passages.append({**p, "user_id": user, "source_id": src["id"], "passage_index": i})
                return self._send(200, {"created": True})
            if u.path == "/rest/v1/user_preferences":      # 사용자 설정 쓰기(뚝딱 웹의 upsert 와 같다: user_id 와 key 가 같으면 값을 바꾼다)
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                if body.get("user_id") != user and not world.alias:
                    return self._send(403, {"code": "42501", "message": "new row violates row-level security policy"})
                if parse_qs(u.query).get("on_conflict") != ["user_id,key"] or "merge-duplicates" not in self.headers.get("prefer", ""):
                    return self._send(409, {"code": "23505", "message": "duplicate key value violates unique constraint"})
                key = str(body.get("key") or "")
                if key.startswith(("home_seasons:ranges:", "home_seasons:usedScopes:")):      # 뚝딱은 이 둘을 서버 함수로만 쓰게 막아 둔다
                    return self._send(403, {"code": "42501", "message": "guarded preference"})
                with world.lock:
                    world.user_preferences = [r for r in world.user_preferences if not (r["user_id"] == user and r["key"] == key)]
                    row = {"user_id": user, "key": key, "value": body.get("value"), "updated_at": _now()}
                    world.user_preferences.append(row)
                return self._send(201, [row])
            if u.path == "/rest/v1/projects":      # 폴더(프로젝트) 만들기. RLS 흉내: 자기 이름으로만 만들 수 있다
                if world.rest_down:
                    return self._send(500, {"code": "XX000", "message": "database unavailable"})
                if body.get("user_id") != user and not world.alias:      # (평가에서 다른 선생님으로 볼 때는 토큰의 주인과 보이는 선생님이 다르다)
                    return self._send(403, {"code": "42501", "message": "new row violates row-level security policy"})
                with world.lock:
                    row = {"id": str(uuid.uuid4()), "is_shared": False, "deleted_at": None, "updated_at": _now(), **body, "user_id": user}
                    world.projects.append(row)
                return self._send(201, [row])
            handler = {"credit-balance": self.fn_balance, "data-query": self.fn_query, "variant-generate-starter": self.fn_variant,
                       "generate-starter": self.fn_workbook, "cancel-task": self.fn_cancel, "payment-confirm": self.fn_payment,
                       "material-item-regenerate": self.fn_item_regenerate}.get(name)
            if not handler or not u.path.startswith("/functions/v1/"):
                return self._send(404, {"msg": "not found"})
            code, out = handler(user, body)
            if world.lose_reply and name.endswith("generate-starter") and code == 200 and out.get("success"):
                code, out = 500, {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "생성 요청 처리 중 문제가 발생했어요."}}
            self._send(code, out)

        # ---- 동형모의고사의 서버 함수(RPC)
        def rpc_mock(self, user: str, name: str, body: dict, u) -> tuple[int, Any]:
            with world.lock:
                if name == "read_folder_exam_extractions":      # 학교 목록에 없는 학교의 기출: 폴더 이름을 열쇠로 찾는다
                    q = {k: v[0] for k, v in parse_qs(u.query).items()}
                    out = [x for x in world.school_exam_extractions if x["_user"] == user and x.get("_scope_key") == body.get("p_scope_key")
                           and str(x["grade"]) == str(body.get("p_grade"))]
                    out.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
                    return 200, [_project(r, q["select"]) if "->" in q.get("select", "") else {k: v for k, v in r.items() if not k.startswith("_")} for r in out]
                if name == "prepare_school_exam_mock_task":
                    meta, n, mid = body.get("p_metadata") or {}, body.get("p_target_count"), body.get("p_mock_exam_id")
                    if not isinstance(n, int) or not 1 <= n <= 60 or not mid or not body.get("p_task_name") or not isinstance(meta.get("dispatch_request"), dict) \
                            or meta["dispatch_request"].get("mock_exam_id") != mid or not set(meta) <= set(MOCK_META_KEYS):
                        return 200, {"success": False, "error": "INVALID_REQUEST"}
                    before = next((t for t in world.background_tasks if (t["metadata"] or {}).get("mock_exam_id") == mid and t["user_id"] == user), None)
                    if before:      # 같은 회차로 다시 불렀다. 두 번 차감하지 않는다
                        return 200, {"success": True, "task_id": before["id"], "charge_id": before["metadata"]["charge_id"], "idempotent": True}
                    need = n * MOCK_RATE
                    if world.balance(user) < need:
                        return 200, {"success": False, "error": "INSUFFICIENT_CREDITS", "balance": world.balance(user), "required": need}
                    charge, task = str(uuid.uuid4()), str(uuid.uuid4())
                    world.ledger.append({"id": charge, "user_id": user, "amount": -need, "type": "use", "reference_id": charge,
                                         "description": f"school_mock 변형 생성 ({n}개 예상)", "created_at": _now()})
                    world.background_tasks.append({"id": task, "user_id": user, "task_type": "SCHOOL_EXAM_MOCK", "task_name": body["p_task_name"], "status": "loading",
                                                   "total_count": n, "completed_count": 0, "failed_count": 0, "target_type": None, "target_id": None,
                                                   "metadata": {**meta, "mock_exam_id": mid, "charge_id": charge, "dispatch_state": "prepared"},
                                                   "created_at": _now(), "_started": time.time(), "_fail": 0})
                    return 200, {"success": True, "task_id": task, "charge_id": charge}
                if name == "refund_generation_credits":
                    if world.mock_refund_down > 0:
                        world.mock_refund_down -= 1
                        return 500, {"code": "XX000", "message": "database unavailable"}
                    return 200, world.mock_refund(user, body.get("p_charge_id"), body.get("p_kind"), body.get("p_actual_units"))
                t = next((x for x in world.background_tasks if x["id"] == body.get("p_task_id") and x["user_id"] == user and x["task_type"] == "SCHOOL_EXAM_MOCK"), None)
                if not t:
                    return 200, {"success": False, "error": "TASK_NOT_FOUND"}
                if name == "mark_school_exam_mock_task_dispatched":
                    t["metadata"]["dispatch_state"] = "dispatched"
                    return 200, {"success": True}
                # reject_school_exam_mock_task, cancel_school_exam_mock_task: 전액 환불하고 닫는다. 이미 닫히는 중이면 건드리지 않는다
                if t["status"] != "loading":
                    return 200, {"success": True, "cancelled": False, "status": t["status"]}
                world.mock_refund(user, t["metadata"]["charge_id"], "school_mock", 0)
                t.update(status="error", completed_at=_now())
                return 200, {"success": True, "cancelled": True}

        # ---- 함수들
        def fn_payment(self, user: str, body: dict):
            """뚝딱의 payment-confirm 흉내: 주문 번호에서 팩과 수량을 읽고, 금액을 견주고, 결제를 기록하고, 크레딧을 준다(토스 승인은 늘 된 것으로 친다)."""
            prices = {"pack3000": (30000, 3000), "pack7000": (60000, 7000), "pack13000": (100000, 13000)}
            m = re.match(r"^([a-z0-9]+)-q(\d+)_", str(body.get("orderId") or ""))
            if not body.get("paymentKey") or not m or not body.get("amount"):
                return 400, {"success": False, "error": {"code": "BAD_REQUEST", "message": "필수 파라미터가 누락됐어요."}}
            plan, qty = m.group(1), int(m.group(2))
            if plan not in prices:
                return 400, {"success": False, "error": {"code": "INVALID_PLAN", "message": "유효하지 않은 플랜이에요."}}
            if int(body["amount"]) != prices[plan][0] * qty:
                return 400, {"success": False, "error": {"code": "AMOUNT_MISMATCH", "message": "결제 금액이 일치하지 않아요."}}
            if world.pay_error:
                return 400, {"success": False, "error": {"code": world.pay_error, "message": "카드사에서 결제를 거절했어요."}}
            with world.lock:
                if any(p["order_id"] == body["orderId"] for p in world.payments):      # 진짜 뚝딱은 토스 승인부터 다시 하므로 이미 처리된 결제로 거절된다
                    return 400, {"success": False, "error": {"code": "ALREADY_PROCESSED_PAYMENT", "message": "이미 처리된 결제예요."}}
                grant = 0 if world.pay_defer else prices[plan][1] * qty
                world.payments.append({"id": str(uuid.uuid4()), "user_id": user, "toss_payment_key": body["paymentKey"], "order_id": body["orderId"],
                                       "amount": int(body["amount"]), "plan_id": plan, "status": "confirmed", "credits_to_grant": prices[plan][1] * qty,
                                       "credits_granted": bool(grant), "quantity": qty, "created_at": _now()})
                if grant:
                    world.ledger.append({"id": str(uuid.uuid4()), "user_id": user, "amount": grant, "type": "purchase", "reference_id": body["orderId"],
                                         "description": "크레딧 구매", "created_at": _now()})
            if world.pay_lose_reply:
                return 500, {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "결제를 처리하지 못했어요"}}
            return 200, {"success": True, "payment": {"orderId": body["orderId"], "paymentKey": body["paymentKey"], "amount": body["amount"], "method": "카드"},
                         "billing": {"planTier": plan, "creditsAdded": grant, "creditBalance": world.balance(user),
                                     "sync_status": "ok" if grant else "deferred", "partial": not grant}}

        def fn_balance(self, user: str, body: dict):
            return 200, {"success": True, "balance": world.balance(user), "plan_tier": "free", "exempt_until": world.exempt_until.get(user)}

        def fn_query(self, user: str, body: dict):
            rows = getattr(world, body.get("table", ""), None)
            if rows is None or body.get("table") not in ("original_exams", "original_questions", "question_types", "supplementary_materials", "highschools",
                                                         "supplementary_lessons", "supplementary_passages"):
                return 400, {"data": None, "error": {"code": "TABLE_NOT_ALLOWED", "message": "허용되지 않은 표예요."}}
            if "*" in body.get("select", "") or "(" in body.get("select", ""):
                return 400, {"data": None, "error": {"code": "INVALID_SELECT", "message": "select 가 올바르지 않아요."}}

            def ok(r: dict, f: dict) -> bool:
                cur, v = r.get(f["column"]), f["value"]
                return {"eq": lambda: cur == v, "in": lambda: cur in v, "is": lambda: cur is v,
                        "ilike": lambda: bool(re.fullmatch(re.escape(str(v)).replace("%", ".*"), str(cur or ""), re.I | re.S))}.get(f["op"], lambda: True)()
            out = [r for r in rows if all(ok(r, f) for f in body.get("filters") or [])]
            if body.get("order"):
                out.sort(key=lambda r: r.get(body["order"]["column"]) or 0, reverse=not body["order"].get("ascending", True))
            cols = [c.strip() for c in body["select"].split(",")]
            return 200, {"data": [{c: r.get(c) for c in cols} for r in out[: body.get("limit", 500)]], "error": None}

        def _start(self, user: str, body: dict, task_type: str, kinds: list[str], billable: list[bool]):
            if world.down:
                return 500, {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "생성 요청 처리 중 문제가 발생했어요."}}
            items = body["items"]
            if not any(p["id"] == body["projectId"] and p["user_id"] == user for p in world.projects):
                return (404, {"success": False, "error": {"code": "PROJECT_NOT_FOUND", "message": "자료를 찾지 못했어요."}}) if task_type != "WORKBOOK" else \
                       (403, {"success": False, "error": {"code": "FORBIDDEN", "message": "권한이 없어요."}})
            buckets: dict[str, int] = {}
            for k, b in zip(kinds, billable):
                if b:
                    buckets[k] = buckets.get(k, 0) + 1
            need = sum(RATE[k] * n for k, n in buckets.items())
            with world.lock:
                if need > world.balance(user):
                    return 200, {"success": False, "error": {"code": "INSUFFICIENT_CREDITS", "message": "크레딧이 부족해요."}}
                charges = []
                for k, n in buckets.items():
                    cid = str(uuid.uuid4())
                    world.ledger.append({"id": cid, "user_id": user, "amount": -RATE[k] * n, "type": "use", "reference_id": cid, "description": f"{k} 생성 ({n}개)"})
                    charges.append({"charge_id": cid, "charge_kind": k, "expected_units": n})
                job = str(uuid.uuid4())
                world.background_tasks.append({
                    "id": job, "user_id": user, "task_type": task_type, "task_name": body["taskName"], "status": "loading", "total_count": len(items),
                    "completed_count": 0, "failed_count": 0, "target_type": None, "target_id": None, "deleted_at": None,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "metadata": {"projectId": body["projectId"], "charges": charges, "section_types": body.get("sectionTypes")},
                    "_started": time.time(), "_fail": world.fail_next})
                world.fail_next = 0
                for item, k, b in zip(items, kinds, billable):
                    world.background_task_items.append({"id": str(uuid.uuid4()), "task_id": job, "status": "pending", "error_msg": None,
                                                        "metadata": {"item": item, "billing_kind": k, "billable": b}})
            return 200, {"success": True, "job_id": job, "total_count": len(items), "dispatch_scheduled": True, "dispatch_concurrency": 8}

        def fn_variant(self, user: str, body: dict):
            items = body.get("items")
            if not isinstance(body.get("projectId"), str) or not isinstance(body.get("taskName"), str) or not isinstance(items, list) or not items:
                return 400, {"success": False, "error": {"code": "INVALID_PARAMS", "message": "생성 요청 파라미터가 올바르지 않아요."}}
            if len(items) > 250:
                return 200, {"success": False, "error": {"code": "GENERATION_LIMIT_EXCEEDED", "message": "한 번에 만들 수 있는 개수를 초과했어요.", "limit": 250}}
            bad = [(i, invalid_variant_item(it)) for i, it in enumerate(items)]
            bad = [(i, r) for i, r in bad if r]
            if bad:
                return 200, {"success": False, "error": {"code": "INVALID_ITEM", "message": f"만들 수 없는 항목이 {len(bad)}개 있어요. ({bad[0][1]})"}}
            owned = {a["question_id"] for a in world.question_access if a["user_id"] == user and not a["is_free"]}
            kinds = ["external" if it.get("passage_id") else "mock" if it.get("original_question_id") else "supplementary" for it in items]
            billable = [not (k == "mock" and it.get("original_question_id") in owned) for k, it in zip(kinds, items)]
            return self._start(user, body, "VARIATION_VARIANT", kinds, billable)

        def fn_workbook(self, user: str, body: dict):
            items = body.get("items")
            if body.get("taskType") != "WORKBOOK":
                return 400, {"success": False, "error": {"code": "UNSUPPORTED_TASK_TYPE", "message": "지원하지 않는 작업이에요."}}
            if not isinstance(body.get("projectId"), str) or not isinstance(body.get("taskName"), str) or not isinstance(items, list) or not items:
                return 400, {"success": False, "error": {"code": "INVALID_PARAMS", "message": "생성 요청 파라미터가 올바르지 않아요."}}
            if len(items) > 250:
                return 200, {"success": False, "error": {"code": "EXTERNAL_GENERATION_LIMIT_EXCEEDED", "message": "한 번에 만들 수 있는 개수를 초과했어요.", "limit": 250}}
            if any(not it.get("section_type") or not it.get("variant_id") or not it.get("source_passage") for it in items):
                return 400, {"success": False, "error": {"code": "INVALID_PARAMS", "message": "워크북 항목이 올바르지 않아요."}}
            kinds = ["webtoon" if it["section_type"].startswith("webtoon") else "workbook" for it in items]
            return self._start(user, body, "WORKBOOK", kinds, [True] * len(items))

        def fn_item_regenerate(self, user: str, body: dict):
            """한 문항 다시 만들기(뚝딱의 material-item-regenerate). 후보만 돌려주고 아무것도 쓰지 않는다. 크레딧도 들지 않는다.
            진짜 함수처럼 실패도 200 에 {success:false, error} 로 준다. 요청은 진짜 함수의 validateRegenerationRequest 와 같은 조건으로 본다."""
            def no(code: str, message: str):
                return 200, {"success": False, "error": {"code": code, "message": message}}
            text, spec, item = body.get("instructions"), body.get("spec"), body.get("item")
            if not isinstance(text, str) or not text.strip() or len(text) > 8000:
                return no("invalid_request", "수정 요청을 8,000자 이내로 입력해 주세요.")
            if not isinstance(spec, dict) or spec.get("count") != 1 or not all(isinstance(spec.get(k), str) and spec[k].strip() for k in ("l1", "l2")):
                return no("invalid_request", "한 문항의 유형을 지정해 주세요.")
            if spec.get("grade") not in GRADES or spec.get("difficulty") not in DIFFS:
                return no("invalid_request", "학년과 난이도를 확인해 주세요.")
            if not isinstance(item, dict) or not str(item.get("passage") or "").strip() or not isinstance(body.get("context"), dict):
                return no("invalid_request", "재생성할 문항을 확인해 주세요.")
            if world.regen_error:
                return no(*world.regen_error)
            right = next((x["answer"] for x in SOLVABLE if x["passage"] == item["passage"] and x["instruction"] == item.get("instruction")), "2")
            cand = {"instruction": item.get("instruction") or "", "passage": item["passage"], "passage_sub": item.get("passage_sub"),
                    "choices": item.get("choices"), "answer": right, "answer_text": item.get("answer_text"), "condition_text": item.get("condition_text"),
                    "word_bank": item.get("word_bank"), "answer_space": item.get("answer_space"),
                    "full_details": f"(다시 만든 해설) 지문의 내용으로 보면 {right}번이 알맞다.", "difficulty": spec["difficulty"], **world.regen_candidate}
            return 200, {"success": True, "model": "stub", "candidate": cand, "summary": "요청에 맞춰 정답과 해설을 다시 맞췄어요.", "warnings": []}

        def fn_cancel(self, user: str, body: dict):
            if world.cancel_down > 0:
                world.cancel_down -= 1
                return 500, {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "정지 처리 중 문제가 발생했어요."}}
            with world.lock:
                t = next((t for t in world.background_tasks if t["id"] == body.get("task_id")), None)
                if not t:
                    return 404, {"success": False, "error": {"code": "TASK_NOT_FOUND", "message": "작업을 찾지 못했어요."}}
                if t["user_id"] != user:
                    return 403, {"success": False, "error": {"code": "FORBIDDEN", "message": "권한이 없어요."}}
                if t["status"] != "loading":
                    return 200, {"success": True, "cancelled": False}
                pending = [i for i in world.background_task_items if i["task_id"] == t["id"] and i["status"] == "pending"]
                for i in pending:
                    i["status"] = "error"
                    i["error_msg"] = "cancelled"
                t["failed_count"] += len(pending)
                world.finalize(t)
            return 200, {"success": True, "cancelled": True, "cancelled_count": len(pending), "refund": {}}

    return Handler


def serve(port: int, world: World | None = None) -> tuple[ThreadingHTTPServer, World]:
    world = world or World()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(world))
    threading.Thread(target=server.serve_forever, name=f"tukddak-stub-{port}", daemon=True).start()
    return server, world


if __name__ == "__main__":
    import sys

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    srv, w = serve(port)
    if len(sys.argv) > 2:
        w.item_sec = float(sys.argv[2])
    print(f"가짜 뚝딱: http://localhost:{port}  (teacher@example.com 으로 로그인. 비밀번호는 이 파일의 do_POST 참고)", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.shutdown()
