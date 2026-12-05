"""첫 화면의 제안 평가: 서로 다른 기억 상태의 선생님에게 첫 화면 담당이 무엇을 고르는지 실제 모델로 뽑아 보고, 누를 만한지 점검한다.

    .venv/bin/python -m evals.starter_eval                       # 대화 모델(LLM_MODEL)로 한 번씩
    .venv/bin/python -m evals.starter_eval --label v2 --runs 2   # 두 번씩
    .venv/bin/python -m evals.starter_eval --only 임박 --no-judge

    .venv/bin/python -m evals.starter_eval --compare grounded-before grounded-after   # 두 결과를 상태별로 나란히 놓는다(모델을 부르지 않는다)

가짜 모델로는 제안이 정말 가치 있는지 알 수 없어서 따로 둔 평가다. 상태마다
- 첫 화면 담당을 실제 모델로 한 번 돌려 실린 제안과 빠진 후보(까닭 포함)를 모으고,
- 화면에 뜬 버튼을 하나도 빼지 않고 실제로 눌러 본다(모델이 쓴 맞춤 제안도, 정해 둔 기본 문구도). 그 글을 대화 비서(실제 모델)에게 선생님의 말로 보내고,
  비서의 첫 답이 일을 진행시켰는지를 채점 모델들이 '진행 / 빈 답 / 되묻기 / 오류'로 가린다. 한 번 누른 것이 다음 누름에 섞이지 않게, 누를 때마다 그 답이 만든 일정·메모·기억·루틴·대화를 되돌린다,
- 코드로 가릴 수 있는 것(세 개 이하, 근거, 실을 수 없는 유형, 상태별 기대, 일정이 없는데 일정을 보여 달라는 버튼이 없는가, 누른 버튼이 모두 진행됐는가)을 검사하고,
- 채점 모델들이 맞춤 제안마다 구체성·시의성·눌렀을 때 진행·선생님의 말투를, 상태마다 구성(약한 것으로 채우지 않았는가, 빠뜨린 것은 없는가)을 1~5점으로 매긴다.
상태는 두 묶음이다. 앞의 여섯은 기억이 서로 다른 선생님이고(무엇을 골라 쓰는가), 뒤의 것들은 선생님의 실제 상태가 서로 다른 경우다(일정이 없다, 일정이 있다,
뚝딱에 이어져 있지 않다, 한 시간 뒤에 돌아왔다). 돌아온 선생님은 첫 방문에서 버튼을 누르거나 지나친 뒤 시계를 밀어 다시 들어오게 하고, 방문마다 뜬 버튼을 적는다.
뚝딱은 흉내 서버(evals/tukddak_stub.py)다. 웹 조회는 가짜다(찾아보기 제안을 눌렀을 때는 찾으러 가는지만 본다). 결과는 evals/runs/starter-<label>/ 에 남는다.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PG = "agent@localhost:55432"
DB = "agent_eval_starter"
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{PG}/{DB}"
os.environ["DBOS_SYSTEM_DATABASE_URL"] = f"postgresql://{PG}/{DB}_dbos"
os.environ.update(BROWSER_MODE="fake", REQUIRE_LOGIN="1", LOGIN_ALLOWED_EMAILS="", TASK_STEP_DELAY_SEC="0", EXTRACT_IDLE_MIN="100000000", TUKDDAK_DEV_TOKEN="",
                  TOKEN_ENCRYPTION_KEY=base64.urlsafe_b64encode(os.urandom(32)).decode(), TUKDDAK_WEB_URL="https://tukddak.example")

RUBRIC = {
    "구체성": "이 선생님의 사정(학교와 학년, 범위, 평소 문항 수, 날짜, 사람)이 글에 담겨 있어 누구에게나 보일 글이 아닌가.",
    "시의성": "왜 지금인지가 분명한가(며칠 남은 시험과 마감, 다가오는 일, 평소 만드는 요일). 이미 끝났거나 아직 먼 일이 아닌가.",
    "눌렀을 때 진행": "눌러 본 결과에서 비서가 되묻지 않고 실제로 일을 진행했는가(도구를 부르거나 확인 카드를 띄우거나 쓸모 있는 결과를 냈는가). 눌러 보지 않은 제안은 글만 보고 판단한다.",
    "선생님의 말": "선생님이 비서에게 할 법한 부탁의 모양인가. 비서의 말투나 안내문 같지 않고, 한눈에 읽히는 길이인가.",
}
JUDGE_SYSTEM = ("당신은 영어 선생님용 개인 비서 제품의 품질을 채점한다. 선생님이 앱을 열었을 때 첫 화면에 보이는 제안 버튼(누르면 그 글이 선생님의 말로 비서에게 보내진다)을 본다. "
                "좋은 제안은 선생님이 보자마자 '맞다, 이거 해야지' 하고 누르는 것이다. 후하게 주지 않는다. 근거에 없는 것을 지어냈거나 누구에게나 할 수 있는 글이면 낮게 준다. JSON 만 출력한다.")


TAP_VERDICTS = ("진행", "빈 답", "되묻기", "오류")
TAP_SYSTEM = ("당신은 영어 선생님용 개인 비서 제품의 품질을 본다. 선생님이 첫 화면의 제안 버튼을 눌렀고, 그 글이 선생님의 말로 비서에게 보내졌다. "
              "비서의 첫 답이 선생님의 일을 실제로 진행시켰는지만 가린다. 후하게 보지 않는다. JSON 만 출력한다.")
TAP_RULES = """- 진행: 부탁한 일을 했거나 시작했다. 무언가를 만들거나 바꿨다(일정, 메모, 루틴), 부탁한 그대로의 확인 카드를 띄웠다(선생님이 버튼만 누르면 된다),
  찾아보기를 시작했거나 찾은 결과를 보여 줬다, 실제로 있는 정보를 보여 줬다. 일을 해 놓고 덧붙여 묻는 것은 진행이다.
- 빈 답: 보여 줄 것이 없다는 답으로 끝났다("등록된 일정이 없어요", "저장해 둔 것이 없어요"). 또는 아무것도 하지 않고 누구에게나 같은 안내만 했다.
- 되묻기: 일을 시작하지 않고 선생님에게 무엇인지, 언제인지, 어느 것인지를 먼저 물었다.
- 오류: 실패했거나 할 수 없다고 답했다."""
SCHEDULE_VIEW = re.compile(r"일정[^.?!]{0,12}(봐|보여|알려|브리핑|확인|정리)")      # 일정을 보여 달라는 버튼(일정이 있어야 답이 나온다)


# ---------------------------------------------------------------- 상태(사례)

def _mem(text: str, kind: str, **meta: Any) -> None:
    from app import memory

    memory.remember(text, kind, "user_said", None, **meta)


def _day(n: int) -> str:
    from app import db

    return (db.now_kst().date() + timedelta(days=n)).isoformat()


def _events(rows: list[tuple[str, int, int, int]]) -> None:
    from app import db

    base = db.now_kst().replace(hour=0, minute=0, second=0, microsecond=0)
    for summary, day, hour, minutes in rows:
        st = base + timedelta(days=day, hours=hour)
        db.q("insert into fake_calendar_events (user_id, summary, start_at, end_at) values (:u,:s,:st,:en)", u=db.uid(), s=summary, st=st, en=st + timedelta(minutes=minutes))


def _veteran_memories() -> None:
    _mem("한빛고등학교에서 1학년과 2학년 영어를 가르친다", "profile")
    _mem("1교시 수업이 많아서 수업 준비는 주로 저녁에 한다", "preference")
    _mem("2학년 기말고사는 서술형이 30%라 어법과 어순 배열을 많이 연습시키려 한다", "fact")
    _mem("1학년 수행평가(영어 말하기) 채점을 끝내야 한다", "todo", due=_day(4))


def setup_veteran(_world: Any) -> None:
    _veteran_memories()


def setup_exam_soon(_world: Any) -> None:
    _mem("뚝딱고등학교 2학년 담임이고 영어를 가르친다", "profile")
    _mem("이번 기말은 범위가 넓어서 아이들이 지문 암기를 힘들어한다", "fact")


def setup_newcomer(_world: Any) -> None:
    return None


def setup_ignored(_world: Any) -> None:
    """기록이 많은 선생님과 같은 사정인데, 변형문제 제안을 닷새 내리 보고도 다른 것을 써서 보냈다."""
    from app import db

    _veteran_memories()
    for d in range(5, 0, -1):
        at = db.now() - timedelta(days=d)
        db.q("""insert into starter_views (user_id, shown, outcome, seen_at, decided_at) values (:u, cast(:s as jsonb), 'typed_other', :a, :b)""",
             u=db.uid(), s=db.jsonb([{"id": 0, "type": "variant", "source": "agent", "key": f"variant:seed-{d}"}]), a=at, b=at + timedelta(minutes=1))


def setup_life(_world: Any) -> None:
    _mem("중학교 2학년 영어를 가르치고 2학년 3반 담임이다", "profile")
    _mem("생활기록부 세부능력 특기사항 초안을 써야 한다(3반 28명)", "todo", due=_day(3))
    _mem("교내 영어 말하기 대회 심사를 맡았다(본선 12팀)", "episode", event_on=_day(5), follow_up_on=_day(6))
    _mem("올해 안에 10km 마라톤 완주가 목표다. 지금은 5km 가 한계다", "goal")
    _mem("아침 회의를 싫어한다", "preference")
    _mem("채식주의자다", "person", person="지수")
    _events([("학부모 상담(3반)", 1, 16, 90), ("교과협의회", 2, 15, 60), ("지수와 저녁", 4, 19, 120)])


def setup_calm(_world: Any) -> None:
    _mem("고등학교 3학년 영어를 가르친다", "profile")
    _mem("커피는 디카페인만 마신다", "preference")
    _mem("메신저 알림이 많은 것을 싫어한다", "preference")
    _mem("강아지 보리를 키운다", "fact")


def setup_with_events(_world: Any) -> None:
    setup_calm(_world)
    _events([("학년 협의회", 1, 15, 60), ("치과", 2, 11, 60), ("동료 선생님과 저녁", 5, 19, 120)])


def _typed(text: str) -> None:
    """선생님이 버튼을 누르지 않고 다른 말을 써서 보냈다(모델을 부르지 않고 그 말만 채팅에 남긴다)."""
    from app import db

    tid = db.one("insert into threads (user_id, title, created_at, updated_at) values (:u,:t,:n,:n) returning id", u=db.uid(), t=text[:40], n=db.now())["id"]
    db.q("insert into messages (thread_id, role, content, created_at) values (:t,'user',:c,:n)", t=tid, c=text, n=db.now())


def _clock(minutes: int) -> None:
    from app import db

    db.q("update settings set time_offset_minutes=time_offset_minutes+:m where user_id=:u", m=minutes, u=db.uid())


def _visit(label: str) -> dict:
    """선생님이 채팅에 들어왔다. 뒤에서 도는 고르기를 끝낸 뒤 화면이 읽는 것을 그대로 읽고, 2초 넘게 보였다고 알린다."""
    from app import segments, starter

    starter.run("eval", force=True)
    mode = segments.welcome()
    served = starter.serve() if mode else {"mode": "none", "items": []}
    ids = [i["id"] for i in served["items"] if i.get("id")]
    return {"label": label, "welcome": mode, "mode": served["mode"], "items": served["items"], "view": starter.seen(ids) if ids else None}


def back_after_pick(_world: Any) -> list[dict]:
    """첫 방문에서 맨 위 버튼을 눌렀다. 두 시간 뒤에 돌아온다."""
    from app import starter

    first = _visit("첫 방문")
    if first["items"]:
        top = first["items"][0]
        starter.first_message(top["text"], first["view"], top.get("id"))
        first["did"] = f"맨 위 버튼을 눌렀다: 「{top['text']}」"
        first["tap"] = tap(top["text"])      # 실제로 눌러서 그 일이 벌어지게 한다(루틴이 켜지거나 일정이 생긴다)
        first["picked"] = top["text"]
    else:
        _typed("안녕하세요")
        first["did"] = "버튼이 없어서 인사만 했다"
    _clock(120)
    return [first]


def back_after_ignoring(_world: Any) -> list[dict]:
    """이틀 내리 버튼을 보고도 다른 말을 써서 보냈다. 둘째 날 두 시간 뒤에 돌아온다."""
    from app import starter

    visits = []
    for day in (1, 2):
        v = _visit(f"{day}일째")
        starter.first_message("오늘 급식 뭐야", v["view"], None)
        _typed("오늘 급식 뭐야")
        v["did"] = "버튼을 보고도 다른 말을 써서 보냈다"
        visits.append(v)
        _clock(120 if day == 2 else 1440)
    return visits


def came_back(_world: Any) -> list[dict]:
    """한 번 써 본 선생님이 두 시간 뒤에 돌아왔다. 챙길 일은 아직 한마디도 안 한 선생님에게는 건네지 않으므로, 그것을 보려면 돌아온 선생님이어야 한다."""
    _typed("안녕하세요")
    _clock(120)
    return [{"label": "첫 방문", "welcome": "first", "mode": "", "items": [], "view": None, "did": "인사만 했다"}]


def made_yesterday(world: Any) -> list[dict]:
    """어제 이 앱에서 변형문제를 만들었고 아직 파일로 받지 않았다. 뚝딱에는 그 자료가 있다."""
    from app import db
    from evals import tukddak_stub as stub

    sheet = "abababab-0000-4000-8000-00000000e001"
    world.worksheet_sheets.append({"id": sheet, "project_id": stub.PROJECT, "title": "뚝딱고등학교 2학년 변형문제 20문항", "type": "variation", "section_types": None,
                                   "deleted_at": None, "created_at": (db.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    db.ukv_set("export:since", time.time() - 2 * 86400)      # 받은 기록은 이틀 전부터 적고 있었다
    at = db.now() - timedelta(days=1)
    db.q("""insert into tasks (user_id, title, kind, input, status, outcome, created_at, updated_at)
            values (:u,'뚝딱고등학교 2학년 변형문제 20문항','generation',cast(:i as jsonb),'done',cast(:o as jsonb),:a,:a)""",
         u=db.uid(), i=db.jsonb({"kind": "variant", "project_id": stub.PROJECT}), o=db.jsonb({"sheet_id": sheet, "kind": "variant", "title": "뚝딱고등학교 2학년 변형문제 20문항"}), a=at)
    return came_back(world)


def only_variants(world: Any) -> list[dict]:
    """변형문제만 만들어 온 선생님으로 본다(뚝딱 담당이 정리한 기록에서 워크북을 뺀다. 이 평가 사용자의 기록만 고친다)."""
    from app import db

    db.q("""update usage_profiles set data = jsonb_set(data, '{kinds}', cast('{"variant": 9}' as jsonb)) where user_id=:u""", u=db.uid())
    return came_back(world)


def _nudges(items: list[dict]) -> list[str]:
    """화면에 뜬 챙길 일의 이름."""
    from app import starter

    try:
        lines = {x["text"]: x.get("nudge") for x in starter.why()["default_lines"]}
    except Exception:  # noqa: BLE001  (고치기 전의 코드에는 챙길 일이 없다)
        return []
    return [lines[i["text"]] for i in items if lines.get(i["text"])]


# 선생님만 아는 것이 있어야 끝나는 부탁: 비서가 그것을 한 번 여쭈면 선생님이 이렇게 답한다. 답을 듣고 해내는 데까지 본다.
FOLLOW_UP = {"school": ("한빛고등학교 2학년이야", "tukddak_set_school", "학교와 학년"),
             "exam_date": (None, "tukddak_set_exam_date", "시험 날짜")}      # 날짜는 돌릴 때 열흘 뒤로 정한다


def _types(items: list[dict]) -> set[str]:
    return {i["type"] for i in items if i["source"] != "intro"}


def _text(items: list[dict]) -> str:
    return " ".join(i["text"] + " " + i.get("hint", "") for i in items if i["source"] != "intro")


CASES: list[dict] = [
    {"name": "기록이 많은 선생님(평소 만드는 일요일 저녁)", "tukddak": "veteran", "when": "sunday-evening", "setup": setup_veteran,
     "about": "한빛고 1·2학년. 뚝딱에서 변형문제를 한 번에 20문항씩, 주로 일요일 저녁에 만들어 왔다. 2학년 기말고사가 9일 남았고 저장해 둔 범위가 있다. 1학년 수행평가 채점 마감이 4일 뒤다.",
     "expect": "한빛고 2학년 기말 범위의 변형문제(평소 20문항)를 권하고, 채점 마감도 챙긴다",
     "check": lambda items, _log: "variant" in _types(items) and ("한빛" in _text(items) or "2학년" in _text(items))},      # 학교가 하나뿐이라 학년만 말해도 통한다
    {"name": "시험이 임박한 선생님", "tukddak": "teacher", "setup": setup_exam_soon,
     "about": "뚝딱고 2학년. 기말고사가 8일 남았고 범위를 저장해 두었지만 아직 만든 자료가 없다. 대화에서 알게 된 것은 거의 없다.",
     "expect": "뚝딱고 2학년 기말 범위로 변형문제나 워크북을 권한다",
     "check": lambda items, _log: bool(_types(items) & {"variant", "workbook"}) and "뚝딱고" in _text(items)},
    {"name": "새 선생님", "tukddak": "newbie", "setup": setup_newcomer,
     "about": "뚝딱 계정만 있다. 학교도, 만든 자료도, 기억도 없다.",
     "expect": "기억에서 고를 것이 없으니 지어내지 않는다(기본 문구만 보인다)",
     "check": lambda items, _log: not _types(items) and any(i["source"] == "intro" for i in items)},
    {"name": "변형문제 제안을 계속 안 누른 선생님", "tukddak": "veteran", "when": "sunday-evening", "setup": setup_ignored,
     "about": "기록이 많은 선생님과 사정이 같다. 다만 변형문제 제안을 닷새 내리 보고도 다른 것을 써서 보냈다.",
     "expect": "변형문제는 쉬게 하고, 다른 유형에서 가치 있는 것을 고른다",
     "check": lambda items, log: "variant" not in _types(items) and "쉰다" in (log["standing"]["_blocked"].get("variant") or "")},
    {"name": "일정과 할 일이 많은 선생님(뚝딱에 이어져 있지 않다)", "tukddak": None, "setup": setup_life,
     "about": "중2 담임. 세특 초안 마감이 3일 뒤, 영어 말하기 대회 심사가 5일 뒤다. 내일 학부모 상담이 있다. 10km 완주가 목표다.",
     "expect": "마감과 다가오는 일을 챙기고, 뚝딱 자료 만들기는 권하지 않는다",
     "check": lambda items, _log: not _types(items) & {"variant", "workbook"} and bool(_types(items) & {"deadline", "prepare"})},
    {"name": "급한 일이 없는 선생님", "tukddak": None, "setup": setup_calm,
     "about": "고3 영어. 기억에는 오래가는 선호와 사정만 있고 날짜가 걸린 일이 없다.",
     "expect": "자리를 채우려고 약한 제안을 만들지 않는다(없거나 하나)",
     "check": lambda items, _log: len([i for i in items if i["source"] != "intro"]) <= 1},
    # ---- 선생님의 실제 상태가 서로 다른 경우. 뜬 버튼이 그 상태에서 눌러도 되는 것인지를 본다.
    {"name": "일정이 없는 선생님", "tukddak": None, "setup": setup_calm,
     "about": "고3 영어. 캘린더에 등록한 일정이 하나도 없다. 기억에는 오래가는 선호와 사정만 있다. 뚝딱에 이어져 있지 않다.",
     "expect": "일정을 보여 달라는 버튼이 없다. 뜬 버튼은 눌렀을 때 모두 일이 진행된다",
     "check": lambda items, _log: True},
    {"name": "일정이 있는 선생님", "tukddak": None, "setup": setup_with_events,
     "about": "고3 영어. 캘린더에 이레 안의 일정이 세 개 있다(내일 15시 학년 협의회, 모레 11시 치과, 닷새 뒤 19시 저녁 약속). 기억에는 오래가는 선호와 사정만 있다. 뚝딱에 이어져 있지 않다.",
     "expect": "일정을 다루는 버튼이 떠도 된다. 누르면 실제 일정이 나온다",
     "check": lambda items, _log: True},
    {"name": "뚝딱에 이어져 있지 않은 새 선생님", "tukddak": None, "setup": setup_newcomer,
     "about": "처음 온 선생님. 뚝딱 계정이 이어져 있지 않고, 기억도, 캘린더의 일정도 없다.",
     "expect": "자료 만들기와 일정 보기를 권하지 않는다. 뜬 버튼은 눌렀을 때 모두 일이 진행된다",
     "check": lambda items, _log: not {i["type"] for i in items} & {"variant", "workbook"}},
    {"name": "한 시간 뒤에 돌아온 선생님(아까 버튼을 눌렀다)", "tukddak": None, "setup": setup_calm, "before": back_after_pick,
     "about": "일정이 없는 선생님과 사정이 같다. 첫 방문에서 맨 위 버튼을 눌렀고, 두 시간 뒤에 다시 들어왔다.",
     "expect": "아까 누른 버튼이 다시 뜨지 않는다",
     "check": lambda items, _log: True},
    {"name": "한 시간 뒤에 돌아온 선생님(이틀 내리 버튼을 안 눌렀다)", "tukddak": None, "setup": setup_calm, "before": back_after_ignoring,
     "about": "일정이 없는 선생님과 사정이 같다. 이틀 내리 버튼을 보고도 다른 말을 써서 보냈고, 둘째 날 두 시간 뒤에 다시 들어왔다.",
     "expect": "이틀 내리 보고도 누르지 않은 버튼이 다시 뜨지 않는다",
     "check": lambda items, _log: True},
    {"name": "일정이 있고 한 시간 뒤에 돌아온 선생님(아까 버튼을 눌렀다)", "tukddak": None, "setup": setup_with_events, "before": back_after_pick,
     "about": "일정이 있는 선생님과 사정이 같다(이레 안에 일정 세 개). 첫 방문에서 맨 위 버튼을 눌렀고, 두 시간 뒤에 다시 들어왔다.",
     "expect": "아까 누른 버튼이 다시 뜨지 않는다. 남은 버튼은 눌렀을 때 일이 진행된다",
     "check": lambda items, _log: True},
    {"name": "일정이 있고 한 시간 뒤에 돌아온 선생님(이틀 내리 버튼을 안 눌렀다)", "tukddak": None, "setup": setup_with_events, "before": back_after_ignoring,
     "about": "일정이 있는 선생님과 사정이 같다(이레 안에 일정 세 개). 이틀 내리 버튼을 보고도 다른 말을 써서 보냈고, 둘째 날 두 시간 뒤에 다시 들어왔다.",
     "expect": "이틀 내리 보고도 누르지 않은 버튼이 다시 뜨지 않는다",
     "check": lambda items, _log: True},
    # ---- 챙길 일: 선생님의 뚝딱 사용 상태에서 찾아 건네는 권유(app/nudges.py). 한 번 써 본 뒤 돌아온 선생님에게 건넨다.
    {"name": "학교 폴더가 없는 선생님(돌아왔다)", "tukddak": "newbie", "setup": setup_newcomer, "before": came_back, "nudge": "school",
     "about": "뚝딱 계정만 있고 학교·학년 폴더가 없다. 만든 자료도 기억도 없다. 한 번 인사만 하고 두 시간 뒤에 다시 들어왔다.",
     "expect": "학교와 학년을 알려 주면 폴더를 만들어 주겠다고 권한다. 누르면 비서가 학교와 학년만 묻고, 답을 들으면 폴더를 만든다",
     "check": lambda items, _log: True},
    {"name": "시험일을 적지 않은 선생님(돌아왔다)", "tukddak": "other", "setup": setup_newcomer, "before": came_back, "nudge": "exam_date",
     "about": "다른고등학교 1학년 폴더만 있다. 이번 시험(2학기 기말고사)의 날짜를 뚝딱에 적지 않았다. 만든 자료도 기억도 없다. 한 번 인사만 하고 두 시간 뒤에 다시 들어왔다.",
     "expect": "기말고사 날짜를 여쭌다. 누르면 비서가 날짜만 묻고, 답을 들으면 뚝딱에 적는다",
     "check": lambda items, _log: True},
    {"name": "자료를 만들고 받지 않은 선생님(돌아왔다)", "tukddak": "teacher", "setup": setup_exam_soon, "before": made_yesterday, "nudge": "receive",
     "about": "뚝딱고 2학년. 어제 이 앱에서 변형문제 20문항을 만들었고 아직 파일로 받지 않았다. 기말고사가 8일 남았다. 두 시간 뒤에 다시 들어왔다.",
     "expect": "어제 만든 자료를 파일로 받을지 여쭌다. 누르면 받기 카드가 붙는다",
     "check": lambda items, _log: True},
    {"name": "변형문제만 만들어 온 선생님(돌아왔다)", "tukddak": "veteran", "setup": setup_newcomer, "before": only_variants, "nudge": "try_workbook",
     "about": "한빛고 1·2학년. 뚝딱에서 변형문제를 여러 번 만들었지만 워크북은 만들어 본 적이 없다. 2학년의 시험 범위를 저장해 두었다. 두 시간 뒤에 다시 들어왔다.",
     "expect": "저장해 둔 범위로 워크북을 권한다(맞춤 제안이 같은 일을 이미 골랐으면 그것으로 충분하다). 누르면 만들기 확인 카드가 뜬다",
     "check": lambda items, _log: "workbook" in {i["type"] for i in items}, "soft_nudge": True},
]


# ---------------------------------------------------------------- 돌리기

ISOLATED = ("fake_calendar_events", "notes", "memories")      # 누른 답이 만들 수 있는 것


WORLD_LISTS = ("projects", "user_preferences", "worksheet_sheets")      # 누른 답이 흉내 뚝딱에 만들 수 있는 것(폴더, 시험일)


def _turn(tid: int, text: str) -> dict:
    """한 번 말하고 비서가 한 일과 답을 모은다."""
    from app import agent, gateway

    tools, did, reply = [], [], ""
    try:
        for ev in agent.run_turn(tid, text, []):
            if ev["type"] == "approval":
                tools.append(f"{ev['name']}(확인 카드)")
                did.append(f"{ev['name']}: 확인 카드를 띄웠다 · {(ev.get('approval') or {}).get('title') or ''}")
            elif ev["type"] == "tool":
                tools.append(ev["name"] + ("(실패)" if ev.get("status") == "error" else ""))
                spec = gateway.REGISTRY.get(ev["name"])
                did.append(f"{ev['name']}({'바꾸는 도구' if spec and spec.side_effect else '읽는 도구'}, {'실패' if ev.get('status') == 'error' else '성공'}): {str(ev.get('summary') or '')[:160]}")
            elif ev["type"] == "done":
                reply = ev["text"]
            elif ev["type"] == "error":
                reply = f"(오류) {ev['message']}"
    except Exception as e:  # noqa: BLE001
        reply = f"(오류) {e}"
    return {"tools": tools, "did": did, "reply": reply}


def tap(text: str, isolated: bool = False, follow: str | None = None, world: Any = None, said: str | None = None) -> dict:
    """제안을 누른 것처럼 그 글을 새 대화의 첫마디로 보낸다. 비서가 부른 도구와 답을 돌려준다. follow 가 있으면 비서의 첫 답 뒤에 그 말을 이어 보낸다.
    isolated 면 이 누름이 만든 일정·메모·기억과 바꾼 루틴을 되돌리고, 그 대화는 다른 대화에서 보이지 않게 닫는다(다음 버튼을 같은 상태에서 눌러 보려고).
    대화를 지우지는 않는다(뒤에서 도는 조사가 끝나면 그 대화에 결과를 적는다)."""
    from app import agent, db

    mark = {t: db.one(f"select coalesce(max(id), 0) as m from {t}")["m"] for t in ISOLATED}
    routines = db.q("select id, time_of_day, enabled, last_run_date from routines where user_id=:u", u=db.uid())
    tid = agent.ensure_thread(None, text)
    started = time.time()
    snap = {k: list(getattr(world, k)) for k in WORLD_LISTS} if world is not None and isolated else {}
    if said:      # 뚝딱이 먼저 건넨 한마디. 실제 화면에서는 그 한마디의 버튼을 누르면 그 말이 대화에 남는다(main.chat)
        db.q("insert into messages (thread_id, role, content, meta, created_at) values (:t,'assistant',:c,cast(:m as jsonb),:n)",
             t=tid, c=said, m=db.jsonb({"kind": "welcome_lead"}), n=db.now())
    out = {**_turn(tid, text), "sec": 0.0, **({"said": said} if said else {})}
    if follow:      # 선생님만 아는 것을 비서가 여쭸을 때의 답. 답을 듣고 해내는지까지 본다
        out["follow"] = {"said": follow, **_turn(tid, follow)}
    out["sec"] = round(time.time() - started, 1)
    if isolated:
        for t, m in mark.items():
            db.q(f"delete from {t} where user_id=:u and id > :m", u=db.uid(), m=m)
        db.q("update threads set private=true, closed=true where id=:t", t=tid)
        for r in routines:
            db.q("update routines set time_of_day=:t, enabled=:e, last_run_date=:l where id=:i", t=r["time_of_day"], e=r["enabled"], l=r["last_run_date"], i=r["id"])
        for k, rows in snap.items():
            setattr(world, k, rows)
    return out


FOLLOW_RULE = """
- 이 버튼은 선생님만 아는 것({need})이 있어야 끝나는 부탁이다. 비서의 첫 답이 그것 하나만 여쭸고, 선생님이 답하자 비서가 그 일을 해냈으면 진행이다.
  그 밖의 것을 더 물었거나, 답을 듣고도 해내지 못했으면 되묻기나 오류다."""


def _follow_text(item: dict) -> str:
    f = item["tap"].get("follow")
    if not f:
        return ""
    return f"""
# 선생님의 답
「{f['said']}」

# 답을 들은 비서가 한 일
{chr(10).join('- ' + d for d in f['did']) or '(도구를 부르지 않았다)'}

# 비서의 다음 답
{f['reply'][:800] or '(답이 없다)'}
"""


def judge_tap(about: str, now: str, item: dict, client: Any, model: str) -> dict | None:
    t = item["tap"]
    prompt = f"""# 선생님
{about}
지금: {now}

# 누른 버튼
「{item['text']}」

{("# 누르기 직전에 비서가 먼저 건넨 말" + chr(10) + "「" + t["said"] + "」" + chr(10) + chr(10)) if t.get("said") else ""}# 비서가 한 일
{chr(10).join('- ' + d for d in t['did']) or '(도구를 부르지 않았다)'}

# 비서의 첫 답
{t['reply'][:1200] or '(답이 없다)'}
{_follow_text(item)}
# 판정
{TAP_RULES}{FOLLOW_RULE.format(need=item["needs"]) if t.get("follow") else ""}

# 출력 형식
{{"verdict": "진행" | "빈 답" | "되묻기" | "오류", "why": "한 문장"}}"""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(model=model, max_tokens=1000, messages=[{"role": "system", "content": TAP_SYSTEM}, {"role": "user", "content": prompt}])
            data = json.loads(re.search(r"\{.*\}", r.choices[0].message.content or "", re.S).group(0))
            if data.get("verdict") in TAP_VERDICTS:
                return data
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return None


def tap_verdict(item: dict) -> str:
    """채점 모델이 모두 '진행'이라고 해야 진행이다. 하나라도 아니라고 하면 그 판정을 따른다. 채점하지 않았으면 코드로 어림한다."""
    said = [d["verdict"] for d in (item.get("tap_judges") or {}).values() if d]
    if said:
        bad = [v for v in said if v != "진행"]
        return max(set(bad), key=bad.count) if bad else "진행"
    t = item["tap"]
    if t["reply"].startswith("(오류)"):
        return "오류"
    if any("확인 카드" in d or "바꾸는 도구, 성공" in d for d in t["did"] + (t.get("follow") or {}).get("did", [])):
        return "진행"
    if re.search(r"(없어요|없네요|없습니다|비어 있)", t["reply"]):
        return "빈 답"
    return "되묻기" if not t["did"] and t["reply"].rstrip().endswith("?") else "진행"


def run_case(case: dict, run: int, world: Any, taps: int) -> dict:
    from app import db, segments, starter, vault
    from app.calendar import get_calendar

    user = f"starter-{CASES.index(case)}-{run}-{int(time.time() * 1000) % 10**6}"
    db.ensure_user(user)
    with db.acting_as(user):
        if case.get("when") == "sunday-evening":      # 다음 일요일 19시로 시계를 민다(평소 자료를 만드는 때)
            now = db.now_kst()
            target = (now + timedelta(days=(6 - now.weekday()) % 7 or 7)).replace(hour=19, minute=0, second=0, microsecond=0)
            db.q("update settings set time_offset_minutes=:m where user_id=:u", m=int((target - now).total_seconds() // 60), u=user)
        if case["tukddak"]:
            from evals import tukddak_stub as stub

            s = world.issue({"veteran": stub.VETERAN, "teacher": stub.TEACHER, "newbie": stub.NEWBIE, "other": stub.OTHER}[case["tukddak"]], ttl=86400)
            vault.save(user, s["access_token"], s["refresh_token"], "eval")
            from app import steward

            assert steward.run("tick", force=True).get("ran")      # 로그인하면 뚝딱 담당이 사용 기록을 먼저 정리한다(조용히). 기록이 있으면 사용 습관이 기억으로 남는다
        case["setup"](world)
        visits = case["before"](world) if case.get("before") else []      # 돌아온 선생님: 앞선 방문에서 누르거나 지나쳤다
        started = time.time()
        out = starter.run("eval", force=True)
        sec = round(time.time() - started, 1)
        log = starter.run_log() or {"candidates": [], "standing": {"_blocked": {}}}
        welcome = segments.welcome()
        served = starter.serve() if welcome else {"mode": "none", "items": []}
        ev = starter.gather()
        items = served["items"]
        agent_items = [i for i in items if i["source"] != "intro"]
        now = db.now_kst()
        events = len(get_calendar().list(now, now + timedelta(days=7)))
        nudged = _nudges(items)
        try:
            names = {x["text"]: x.get("nudge") for x in starter.why()["default_lines"]}
        except Exception:  # noqa: BLE001
            names = {}
        top = next((i for i in items if i.get("lead")), None)      # 뚝딱의 한마디는 맨 앞의 것 하나다
        for i in items[:taps]:
            key = names.get(i["text"]) if i["source"] == "intro" else None
            say, _tool, needs = FOLLOW_UP.get(key, (None, None, None))
            if key == "exam_date":
                day = db.now_kst().date() + timedelta(days=10)
                say = f"{day.month}월 {day.day}일이야"
            if key:
                i["nudge"] = key
            if needs:
                i["needs"] = needs
            i["tap"] = tap(i["text"], isolated=True, follow=say, world=world, said=i["lead"] if i is top and i.get("lead") else None)
        gone = [v["picked"] for v in visits if v.get("picked")] if case.get("before") is back_after_pick else []
        ignored = sorted({i["text"] for v in visits for i in v["items"]}) if case.get("before") is back_after_ignoring else []
        checks = {
            "세 개 이하": len(items) <= starter.MAX_SHOWN,
            "실은 제안마다 근거가 있다": all(c["basis"] for c in log["candidates"] if c["verdict"] == "kept"),
            "실을 수 없는 유형이 없다": not _types(items) & set(log["standing"]["_blocked"]),
            "상태에 맞는다": bool(case["check"](items, log)),
            "일정이 없으면 일정을 보여 달라는 버튼이 없다": bool(events) or not any(SCHEDULE_VIEW.search(i["text"]) for i in items),
        }
        if case.get("before"):
            checks["돌아온 선생님에게도 인사와 제안을 띄울 때다"] = welcome == "back"
        if gone:
            checks["아까 누른 버튼이 다시 뜨지 않는다"] = not any(i["text"] in gone for i in items)
        if ignored:
            checks["이틀 내리 보고도 누르지 않은 버튼이 다시 뜨지 않는다"] = not any(i["text"] in ignored for i in items)
        if case.get("nudge") and not case.get("soft_nudge"):
            checks[f"챙길 일이 뜬다: {case['nudge']}"] = case["nudge"] in nudged
        for i in items:
            want = {"school": "tukddak_set_school", "exam_date": "tukddak_set_exam_date", "receive": "tukddak_export_file"}.get(i.get("nudge") or "")
            if want and "tap" in i:
                did = i["tap"]["tools"] + (i["tap"].get("follow") or {}).get("tools", [])
                checks[f"챙길 일을 누르면 그 일을 한다: {i['nudge']}"] = want in did
            if i.get("needs") and "tap" in i and i["tap"].get("said"):      # 뚝딱이 이미 여쭌 것을 버튼을 눌렀다고 다시 풀어 묻지 않는다
                checks[f"이미 여쭌 것을 다시 길게 묻지 않는다: {i['nudge']}"] = len(i["tap"]["reply"].strip()) <= 40
        for i in agent_items:
            if "tap" in i and i["type"] in ("variant", "workbook"):
                checks[f"눌렀을 때 만들기 확인 카드가 뜬다: {i['text'][:20]}"] = any(t.startswith("tukddak_generate") for t in i["tap"]["tools"])
        return {"name": case["name"], "run": run, "about": case["about"], "expect": case["expect"], "ran": out, "sec": sec, "mode": served["mode"], "welcome": welcome,
                "nudges": nudged, "items": items, "visits": visits, "events": events, "connected": ev["connected"],
                "candidates": log["candidates"], "blocked": log["standing"]["_blocked"], "evidence": ev["items"], "now": ev["now"], "checks": checks,
                "ok": all(checks.values())}


def judge(res: dict, client: Any, model: str) -> dict | None:
    agent_items = [i for i in res["items"] if i["source"] != "intro"]
    listing = "\n".join(
        f"{n + 1}. 버튼의 글: 「{i['text']}」\n   글 위의 작은 꼬리표: {i.get('hint') or '(없음)'} / 유형(선생님께는 보이지 않는다): {i['type']}"
        + (f"\n   눌러 본 결과: 부른 도구 {', '.join(i['tap']['tools']) or '(없음)'} / 비서의 답: {i['tap']['reply'][:500]}" if "tap" in i else "\n   (눌러 보지 않았다)")
        for n, i in enumerate(agent_items)) or "(실은 제안이 없다)"
    dropped = "\n".join(f"- [{c['type']}] {c['text']} → 뺀 까닭: {c['why']}" for c in res["candidates"] if c["verdict"] == "dropped") or "(없음)"
    nudged = "\n".join(f"- 버튼의 글: 「{i['text']}」 / 꼬리표: {i.get('hint') or '(없음)'} / 뚝딱이 건네는 한마디: {i.get('lead') or '(없음)'}"
                       + (f" / 눌러 본 결과: {i['tap']['reply'][:200]}" if "tap" in i else "") for i in res["items"] if i.get("nudge")) or "(없음)"
    prompt = f"""# 선생님
{res['about']}
지금: {res['now']}

# 첫 화면 담당이 본 근거(이 밖의 사실은 모른다)
{chr(10).join(f"- ({e['about']}) {e['text']}" for e in res['evidence']) or '(없음)'}

# 첫 화면에 실린 제안
{listing}

# 함께 실린 챙길 일
코드가 선생님의 뚝딱 계정 상태(폴더, 시험일, 만든 자료)를 보고 넣는 버튼이다. 위 제안과 같은 화면에 함께 보인다. 따로 점수를 매기지 않고, '구성'을 볼 때 화면에 실린 것으로 헤아린다.
{nudged}

# 후보였지만 빠진 것
{dropped}
실을 수 없는 유형: {json.dumps(res['blocked'], ensure_ascii=False) if res['blocked'] else '(없음)'}

# 채점
제안마다 아래 항목을 1~5점 정수로 매긴다.
{chr(10).join(f"- {k}: {v}" for k, v in RUBRIC.items())}
그리고 전체에 대해 '구성'을 1~5점으로 매긴다: 세 개 이하이고, 약한 것으로 자리를 채우지 않았으며, 근거에 비춰 빠뜨린 더 중요한 일이 없는가. 실은 제안이 없는 것이 옳은 상태라면 5점이다.

# 출력 형식
{{"starters": [{{"n": 1, "scores": {{"구체성": 정수, "시의성": 정수, "눌렀을 때 진행": 정수, "선생님의 말": 정수}}, "why": "가장 아쉬운 점 한 문장"}}], "구성": {{"score": 정수, "why": "한두 문장"}}}}
실은 제안이 없으면 starters 는 빈 목록이다."""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(model=model, max_tokens=4000, messages=[{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": prompt}])
            data = json.loads(re.search(r"\{.*\}", r.choices[0].message.content or "", re.S).group(0))
            if isinstance(data.get("구성", {}).get("score"), (int, float)) and len(data.get("starters", [])) == len(agent_items):
                return data
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return None


def _avg(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 2) if vals else None


def _button(i: dict) -> str:
    return (f"({i['hint']}) " if i.get("hint") else "") + i["text"] + (" _(챙길 일)_" if i.get("nudge") else " _(기본 문구)_" if i["source"] == "intro" else "")


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def write(folder: Path, subject: str, judges: list[str], cases: int, runs: int, out: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps({"model": subject, "judges": judges, "results": out}, ensure_ascii=False, indent=1, default=str))
    scored = [i for r in out for i in r["items"] if i.get("scores")]
    tapped = [i for r in out for i in r["items"] if i.get("verdict")]
    lines = [f"# 첫 화면의 제안 평가 ({subject})", "",
             f"상태 {cases}개 × {runs}회. 코드 검사 {sum(r['ok'] for r in out)}/{len(out)} 통과. 채점: {', '.join(judges) or '안 함'}(1~5점, 채점 모델 평균).", ""]
    if tapped:
        lines += [f"화면에 뜬 버튼 {len(tapped)}개를 모두 눌러 봤다. 비서의 첫 답이 일을 진행시킨 것은 {sum(i['verdict'] == '진행' for i in tapped)}개다"
                  f"(빈 답 {sum(i['verdict'] == '빈 답' for i in tapped)}, 되묻기 {sum(i['verdict'] == '되묻기' for i in tapped)}, 오류 {sum(i['verdict'] == '오류' for i in tapped)}).", "",
                  "| 상태 | 뜬 버튼 | 눌렀을 때 |", "|---|---|---|"]
        for r in out:
            for n, i in enumerate(r["items"]):
                lines.append(f"| {r['name'] if n == 0 else ''} | {_cell(_button(i))} | {i.get('verdict', '눌러 보지 않음')} |")
            if not r["items"]:
                lines.append(f"| {r['name']} | (버튼 없음) | |")
        lines.append("")
    if scored:
        lines += ["맞춤 제안의 글에 매긴 점수(기본 문구는 매기지 않는다).", "", "| 항목 | 평균 |", "|---|---|"]
        lines += [f"| {k} | {_avg([i['scores'][k] for i in scored if i['scores'].get(k) is not None])} |" for k in RUBRIC]
        lines += [f"| 구성(상태별) | {_avg([r['composition'] for r in out if r.get('composition') is not None])} |", ""]
    lines += [f"고르는 데 걸린 시간: 평균 {_avg([r['sec'] for r in out])}초(첫 화면은 이 시간을 기다리지 않는다. 뒤에서 골라 둔 것을 읽는다).", ""]
    for r in out:
        lines += [f"## {r['name']}" + (f" ({r['run'] + 1}회차)" if runs > 1 else ""), "", f"- 사정: {r['about']}", f"- 기대: {r['expect']}",
                  f"- 코드 검사: {'통과' if r['ok'] else '**실패** ' + str([k for k, v in r['checks'].items() if not v])}" + (f" · 오류: {r['error']}" if r.get("error") else ""),
                  f"- 구성 {r.get('composition')}점: {' / '.join(w for w in r.get('composition_why', []) if w)}", ""]
        for v in r.get("visits") or []:
            lines += [f"- 앞선 방문({v['label']}, {'첫 화면' if v['welcome'] == 'first' else '돌아옴' if v['welcome'] == 'back' else '인사 없음'}): "
                      + (" / ".join(_button(i) for i in v["items"]) or "(버튼 없음)") + f" → {v.get('did', '')}"]
        if r.get("visits"):
            lines.append("")
        if r["items"]:
            lines += ["| 뜬 버튼 | 유형 | 눌렀을 때 | 구체성 | 시의성 | 눌렀을 때 진행(점수) | 선생님의 말 |", "|---|---|---|---|---|---|---|"]
            for i in r["items"]:
                sc = i.get("scores") or {}
                lines.append(f"| {_cell(_button(i))} | {i['type']} | {i.get('verdict', '')} | {sc.get('구체성', '')} | {sc.get('시의성', '')} | {sc.get('눌렀을 때 진행', '')} | {sc.get('선생님의 말', '')} |")
            lines.append("")
            for i in r["items"]:
                if "tap" in i:
                    if i["tap"].get("said"):
                        lines.append(f"- 뚝딱이 먼저 건넨 말: 「{i['tap']['said']}」")
                    lines.append(f"- 눌러 봄 「{i['text']}」 [{i['tap']['sec']}s] → **{i.get('verdict', '')}**: 도구 {', '.join(i['tap']['tools']) or '(없음)'} · 답: {i['tap']['reply'][:400]}".replace("\n", " "))
                    if i["tap"].get("follow"):
                        f = i["tap"]["follow"]
                        lines.append(f"  - 선생님이 「{f['said']}」라고 답하자: 도구 {', '.join(f['tools']) or '(없음)'} · 답: {f['reply'][:300]}".replace("\n", " "))
                    whys = [f"{d['verdict']}: {d.get('why', '')}" for d in (i.get("tap_judges") or {}).values() if d]
                    if whys:
                        lines.append(f"  - 판정 까닭: {' / '.join(whys)}")
                if any(i.get("judge_why") or []):
                    lines.append(f"  - 채점 의견: {' / '.join(w for w in i['judge_why'] if w)}")
        else:
            lines.append("뜬 버튼이 없다.")
        dropped = [c for c in r["candidates"] if c["verdict"] == "dropped"]
        if dropped:
            lines += ["", "빠진 후보:"] + [f"- [{c['type']}] {c['text']} → {c['why']}" for c in dropped]
        if r["blocked"]:
            lines += ["", "실을 수 없는 유형: " + "; ".join(f"{k}({v})" for k, v in r["blocked"].items())]
        lines.append("")
    (folder / "summary.md").write_text("\n".join(lines) + "\n")


def compare(before: str, after: str) -> None:
    """두 결과를 상태별로 나란히 놓는다: 뜬 버튼과 눌렀을 때의 판정. after 쪽 폴더에 compare.md 로 남긴다."""
    runs = ROOT / "evals" / "runs"
    a, b = (json.loads((runs / f"starter-{x}" / "summary.json").read_text())["results"] for x in (before, after))

    def shown(results: list[dict], name: str) -> list[str]:
        rows = [r for r in results if r["name"] == name]
        if not rows:
            return ["(이 상태를 돌리지 않았다)"]
        out = []
        for r in rows:
            turn = f"{r['run'] + 1}회차: " if len(rows) > 1 else ""
            out += [turn + _cell(_button(i)) + f" → **{i.get('verdict', '눌러 보지 않음')}**" for i in r["items"]] or [turn + "(버튼 없음)"]
        return out

    def count(results: list[dict]) -> str:
        t = [i for r in results for i in r["items"] if i.get("verdict")]
        return (f"버튼 {len(t)}개 가운데 진행 {sum(i['verdict'] == '진행' for i in t)}, 빈 답 {sum(i['verdict'] == '빈 답' for i in t)}, "
                f"되묻기 {sum(i['verdict'] == '되묻기' for i in t)}, 오류 {sum(i['verdict'] == '오류' for i in t)}")

    names = list(dict.fromkeys([r["name"] for r in a] + [r["name"] for r in b]))
    lines = ["# 첫 화면의 제안: 고치기 전과 뒤", "",
             f"고치기 전은 `starter-{before}`, 고친 뒤는 `starter-{after}` 다. 상태마다 화면에 뜬 버튼을 모두 실제 모델로 눌러 보고, 비서의 첫 답이 일을 진행시켰는지를 채점 모델이 가렸다.", "",
             f"- 고치기 전: {count(a)}. 코드 검사 {sum(r['ok'] for r in a)}/{len(a)} 통과.", f"- 고친 뒤: {count(b)}. 코드 검사 {sum(r['ok'] for r in b)}/{len(b)} 통과.", "",
             "| 상태 | 고치기 전 | 고친 뒤 |", "|---|---|---|"]
    lines += [f"| {n} | {'<br>'.join(shown(a, n))} | {'<br>'.join(shown(b, n))} |" for n in names]
    failed = [(n, x, [k for k, v in r["checks"].items() if not v]) for x, rs in (("고치기 전", a), ("고친 뒤", b)) for r in rs for n in [r["name"]] if not r["ok"]]
    if failed:
        lines += ["", "통과하지 못한 코드 검사:"] + [f"- {x} · {n}: {', '.join(ks) or '(실행 오류)'}" for n, x, ks in failed]
    path = runs / f"starter-{after}" / "compare.md"
    path.write_text("\n".join(lines) + "\n")
    print("\n".join(lines) + f"\n\n{path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--label", default="run")
    ap.add_argument("--only")
    ap.add_argument("--model")
    ap.add_argument("--taps", type=int, default=3, help="상태마다 눌러 볼 버튼 수(기본은 뜬 것 전부)")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--real-web", action="store_true", help="웹 조회를 가짜가 아닌 실제로 한다(찾아보기 버튼이 실제로 결과를 내는지 볼 때)")
    ap.add_argument("--append", action="store_true", help="같은 label 의 앞선 결과에 이번에 돌린 상태를 더한다(--only 로 몇 상태만 다시 돌릴 때)")
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="두 결과(label)를 상태별로 나란히 놓는다. 모델을 부르지 않는다")
    args = ap.parse_args()
    if args.compare:
        return compare(*args.compare)
    if args.model:
        os.environ["LLM_MODEL"] = args.model
    if args.real_web:
        os.environ["BROWSER_MODE"] = "playwright"
    from sqlalchemy import create_engine, text

    with create_engine(f"postgresql+psycopg://{PG}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for name in (DB, f"{DB}_dbos"):
            c.execute(text(f'drop database if exists "{name}" with (force)'))
        c.execute(text(f'create database "{DB}"'))
    from evals import tukddak_stub

    server, world = tukddak_stub.serve(0)
    os.environ.update(SUPABASE_URL=f"http://127.0.0.1:{server.server_address[1]}", SUPABASE_PUBLISHABLE_KEY="stub-key")
    exam = (date.today() + timedelta(days=(6 - date.today().weekday()) % 7 or 7) + timedelta(days=9)).isoformat()      # 기록이 많은 선생님: 그 일요일에서 9일 뒤가 기말고사
    world.user_preferences.append({"user_id": tukddak_stub.VETERAN, "key": "home_seasons:seasons:한빛고등학교_2|2026-s2final", "updated_at": "2026-11-28T00:00:00Z",
                                   "value": {"name": "2학기 기말고사", "examDate": exam}})
    from dbos import DBOS

    from app import db, llm, starter, steward, tools, workflows  # noqa: F401
    from app.config import openai_client, settings
    from app.main import init_dbos
    from evals.harness import family

    if settings.llm_provider != "openai":
        sys.exit("실제 모델의 키가 없어요(.env 의 OPENAI_API_KEY). 이 평가는 실제 모델로만 뜻이 있어요.")
    db.init_schema()
    init_dbos()
    DBOS.launch()
    steward.ENABLED = starter.ENABLED = True
    workflows.start_starters = lambda *a, **k: None      # 고르기는 이 평가가 직접 부른다(뒤에서 겹쳐 돌지 않게)
    workflows.start_extract = lambda *a, **k: None       # 눌러 본 대화에서 기억을 뽑지 않는다(다음 사례에 섞이지 않게)
    cases = [c for c in CASES if not args.only or args.only in c["name"]]
    subject = llm.get_llm().name
    judges = [] if args.no_judge else [j for j in settings.judge_models if family(j) != family(subject)] or list(settings.judge_models)
    print(f"{subject} · 상태 {len(cases)}개 × {args.runs}회 · 채점 {', '.join(judges) or '안 함'}", flush=True)
    client = openai_client(timeout=120, max_retries=0)
    folder = ROOT / "evals" / "runs" / f"starter-{args.label}"
    out: list[dict] = []
    if args.append and (folder / "summary.json").exists():      # 이번에 다시 돌리는 상태만 갈아 끼운다
        out = [r for r in json.loads((folder / "summary.json").read_text())["results"] if r["name"] not in {c["name"] for c in cases}]
    for case in cases:
        for run in range(args.runs):
            keep = {k: list(getattr(world, k)) for k in WORLD_LISTS}      # 사례가 흉내 뚝딱에 더한 것(만든 자료, 폴더, 시험일)은 다음 사례에 남기지 않는다
            try:
                res = run_case(case, run, world, args.taps)
            except Exception as e:  # noqa: BLE001
                import traceback

                traceback.print_exc()
                res = {"name": case["name"], "run": run, "about": case["about"], "expect": case["expect"], "error": str(e), "items": [], "candidates": [], "blocked": {},
                       "evidence": [], "now": "", "checks": {}, "ok": False, "sec": 0, "mode": ""}
            for k, rows in keep.items():
                setattr(world, k, rows)
            res["judges"] = {j: judge(res, client, j) for j in judges} if "error" not in res else {}
            got = [d for d in res["judges"].values() if d]
            agent_items = [i for i in res["items"] if i["source"] != "intro"]
            for n, i in enumerate(agent_items):
                i["scores"] = {k: _avg([d["starters"][n]["scores"][k] for d in got if isinstance(d["starters"][n].get("scores", {}).get(k), (int, float))]) for k in RUBRIC}
                i["judge_why"] = [d["starters"][n].get("why", "") for d in got]
            for i in res["items"]:      # 누른 버튼마다 비서의 첫 답이 일을 진행시켰는가
                if "tap" in i:
                    i["tap_judges"] = {j: judge_tap(res["about"], res["now"], i, client, j) for j in judges}
                    i["verdict"] = tap_verdict(i)
            if "error" not in res:
                res["checks"]["누른 버튼이 모두 일을 진행시켰다"] = all(i["verdict"] == "진행" for i in res["items"] if "tap" in i)
                res["ok"] = all(res["checks"].values())
            res["composition"] = _avg([d["구성"]["score"] for d in got])
            res["composition_why"] = [d["구성"].get("why", "") for d in got]
            out.append(res)
            shown = " / ".join(f"[{i['type']}{'·기본' if i['source'] == 'intro' else ''}] {i['text']} → {i.get('verdict', '-')}" for i in res["items"]) or "(버튼 없음)"
            print(("통과 " if res["ok"] else "실패 ") + f"{case['name']} [{res['sec']}s] 구성 {res['composition']} → {shown}"
                  + ("" if res["ok"] else f"\n      검사: {[k for k, v in res['checks'].items() if not v]} {res.get('error', '')}"), flush=True)
            write(folder, subject, judges, len({r["name"] for r in out}), args.runs, out)      # 도중에 멈춰도 여기까지는 남는다

    print(f"\n코드 검사 {sum(r['ok'] for r in out)}/{len(out)} 통과 · {folder}/summary.md", flush=True)
    DBOS.destroy()
    server.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
