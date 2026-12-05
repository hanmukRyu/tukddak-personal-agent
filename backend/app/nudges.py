"""챙길 일: 선생님의 뚝딱 사용 상태에서 찾아, 첫 화면에서 뚝딱이 먼저 건네는 권유.

기억과 캘린더에서 나오는 맞춤 제안(starter 의 모델이 쓴다)과 달리, 여기의 권유는 코드가 상태를 보고 정한다.
어떤 상태에서 권하는지, 버튼의 글, 건네는 한마디가 모두 정해져 있어서 같은 상태면 늘 같은 권유가 나온다.
모델에게 맡기지 않는 까닭: 버튼의 글은 누르면 선생님의 말로 그대로 보내지므로, 비서가 되묻지 않고 일을 진행할 수 있는 글이어야 한다.
모델이 제 말로 쓴 자료 제안이 요금을 확인할 수 없어 모두 빠지던 일이 있었다(docs/starter-grounded-report.md).

권유 하나는 이렇게 생겼다.
  key    같은 권유를 가리는 이름(school, exam_setup, exam_date, receive, first_material, try_workbook, try_variant)
  type   유형. 자료 만들기는 starter 의 유형(variant, workbook)을 그대로 써서, 선생님이 그 유형을 쉬게 했으면 함께 쉰다. 그 밖은 setup(뚝딱 설정), receive(파일 받기)
  text   버튼의 글. 선생님이 하는 부탁의 모양이다
  hint   버튼 위의 짧은 꼬리표
  lead   뚝딱이 건네는 한마디. 여쭙는 말은 여기에 둔다
  why    왜 지금 이 선생님에게인가(기록용. /api/starters/why 에 보인다)
  rest   지나쳤을 때 쉬는 날 수. 한 번 권하면 되는 것은 길게 쉰다

지키는 것
- 권유마다 '왜 지금 이 선생님에게인가'를 선생님의 상태로 댈 수 있어야 한다. 기능을 알리려고 권하지 않는다.
- 선생님이 이미 한 일은 권하지 않는다. 상태가 바뀌면(폴더를 만들었다, 파일을 받았다) 권유는 스스로 사라진다.
- 비서에게 아직 한마디도 안 한 선생님이라도, 뚝딱에서 자료를 만들어 온 선생님(사용 기록이 쌓였다)에게는 첫 화면부터 건넨다.
  뚝딱을 막 쓰기 시작한 선생님에게만 소개가 먼저다(starter._lines 의 newcomer).
- 누른 권유와 여러 번 지나친 권유는 쉰다(starter._resting_lines 가 화면 기록에서 센다).
- 기억을 끈 선생님에게는 권하지 않는다. 반응을 적지 않으니 쉬게 할 수 없고, 돌아올 때마다 같은 말을 건네게 된다.

순서(ORDER)가 곧 먼저 건넬 차례다. 방금 한 일의 마무리(받지 않은 자료)가 가장 먼저고, 그다음이 뚝딱을 쓰는 데 바탕이 되는 것(시험일, 기출로 학교 세팅, 학교),
그다음이 아직 해 보지 않은 것(첫 자료, 안 써 본 자료 종류)이다. 뚝딱이 건네는 한마디는 맨 앞의 것 하나뿐이다.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from . import db

ORDER = ("receive", "exam_date", "exam_setup", "school", "first_material", "try_workbook", "try_variant")
REST_DAYS = 14            # 서로 다른 이틀에 보이고도 눌리지 않은 권유가 쉬는 날 수(starter.AVOID_DAYS 와 같다)
REST_ONCE_DAYS = 60       # 한 번 권하면 되는 권유(학교 설정, 시험일)가 쉬는 날 수
RECEIVE_DAYS = 7          # 만든 지 이만큼 안 된 자료만 '받아 두실래요'를 권한다. 더 지난 자료는 필요 없었던 것으로 본다
RECEIVED_KEEP = 60        # 받은 기록을 이만큼만 남긴다
HELLO_WAIT_DAYS = 3       # 뚝딱 담당의 첫인사(steward.first_steps)가 첫 자료를 권한 직후에는 같은 것을 한마디로 되풀이하지 않는다
SCHOOL_ASKED_WAIT_DAYS = 3   # 자료를 만들며 학교와 학년을 여쭤본(generation.ask_school) 직후에는 다시 권하지 않는다
KIND_LABEL = {"variant": "변형문제", "workbook": "워크북"}
EXAM_SETUP = "학교 기출 한 부로 우리 학교 세팅해 줘"      # 누르면 비서가 기출 시험지를 보내 달라고 바로 안내한다(app/agent.py 의 '기출로 학교 세팅')


def _nudge(key: str, kind: str, text: str, lead: str, why: str, hint: str = "", rest: int = REST_DAYS) -> dict:
    return {"key": key, "type": kind, "text": text, "hint": hint, "lead": lead, "why": why, "rest": rest}


def in_order(found: list[dict]) -> list[dict]:
    return sorted(found, key=lambda n: ORDER.index(n["key"]) if n["key"] in ORDER else len(ORDER))


# ---------------------------------------------------------------- 만들고 받지 않은 자료 (이 앱의 기록만 본다. 화면을 열 때 바로 읽는다)

def received(task_id: int) -> None:
    """이 자료를 파일로 받았다(받기 버튼을 눌러 파일이 만들어졌다). '받지 않은 자료' 권유가 이것을 보고 사라진다."""
    got = {k: v for k, v in (db.ukv_get("export:received") or {}).items()}
    got[str(int(task_id))] = time.time()
    newest = sorted(got.items(), key=lambda kv: kv[1], reverse=True)[:RECEIVED_KEEP]
    db.ukv_set("export:received", dict(newest))


def made_here() -> bool:
    """이 앱에서 자료를 만든 적이 있는가(DB 만 읽는다). 뚝딱 담당이 사용 기록을 다시 정리하기 전이라도, 방금 만든 선생님에게 '아직 만들어 보신 자료가 없네요'라고 하지 않게."""
    return bool(db.one("select 1 as x from tasks where user_id=:u and kind='generation' and outcome->>'sheet_id' is not null limit 1", u=db.uid()))


def exam_setup_known() -> bool:
    """기출로 정해 둔 세팅이 있거나, 지금 기출을 분석하는 중인가(DB 만 읽는다). 그런 선생님에게는 기출을 올려 보라고 권하지 않는다."""
    return bool(db.one("""select 1 as x from exam_setups where user_id=:u
                          union all select 1 from tasks where user_id=:u and kind='exam_setup' and status in ('queued','running') limit 1""", u=db.uid()))


def _when(at: datetime, now: datetime) -> str:
    days = (now.astimezone(db.KST).date() - at.astimezone(db.KST).date()).days
    return "오늘" if days <= 0 else "어제" if days == 1 else "그저께" if days == 2 else f"{days}일 전에"


def receive(opened: list[str] | None = None) -> list[dict]:
    """이 앱에서 가장 최근에 만든 자료를 아직 파일로 받지 않았으면 받기를 권한다. DB 만 읽는다.
    뚝딱 웹에서 인쇄했는지는 알 수 없다(뚝딱은 출력을 DB 에 남기지 않는다). 대신 그 자료를 뚝딱 웹에서 열어 봤으면(opened. 뒤에서 확인해 둔다)
    거기서 처리한 것으로 보고 권하지 않는다. 한마디도 '이 앱에서 받은 기록이 없다'는 데까지만 말한다.
    가장 최근 자료만 보는 까닭: 받기 도구(tukddak_export_file)는 번호를 주지 않으면 가장 최근 자료를 내준다. 그래서 버튼의 글이 가리키는 자료와 실제로 받는 자료가 같다.
    받은 기록은 이 기능이 생긴 뒤부터만 있다. 그 전에 만든 자료는 받았는지 알 수 없으므로 권하지 않는다(export:since)."""
    now = db.now()
    since = db.ukv_get("export:since")
    if since is None:      # 처음 본다. 지금부터 만든 자료만 따진다
        db.ukv_set("export:since", time.time())
        return []
    row = db.one("""select id, title, outcome, updated_at from tasks where user_id=:u and kind='generation' and outcome->>'sheet_id' is not null
                    order by id desc limit 1""", u=db.uid())
    if not row:
        return []
    made = row["updated_at"]
    if made.timestamp() < float(since) or now - made > timedelta(days=RECEIVE_DAYS) or now - made < timedelta(minutes=1):
        return []
    if str(row["id"]) in (db.ukv_get("export:received") or {}) or (row["outcome"] or {}).get("sheet_id") in (opened or []):
        return []
    kind = KIND_LABEL.get((row["outcome"] or {}).get("kind"), "자료")
    when = _when(made, now)
    return [{"row": f"receive:{row['id']}", **_nudge("receive", "receive", f"지난번에 만든 {kind} PDF로 받을게",
                   f"{when} 만드신 {kind}, 여기서는 아직 파일로 받지 않으셨어요. 잊으신 건 아닌지 해서요.",
                   f"이 앱에서 {when} 만든 자료(#{row['id']} {row['title']})를 파일로 받은 기록이 없다", hint=f"{when} 만든 자료".replace("전에 만든", "전 만든"))}]      # row: 자료마다 따로 센다(앞 자료에서 쉬게 된 것이 새 자료에 이어지지 않게)


# ---------------------------------------------------------------- 뚝딱 계정의 상태에서 (뒤에서 고를 때 확인해 둔다. 화면을 열 때는 뚝딱을 기다리지 않는다)

def from_account(profile: dict | None, materials: list[tuple], exam: list[dict] | None = None, now: float | None = None) -> list[dict]:
    """뚝딱 계정의 상태에서 지금 건넬 만한 권유. profile 은 뚝딱 담당이 정리해 둔 사용 기록(steward.profile), materials 는 지금 바로 만들 수 있다고
    확인한 자료 버튼(starter._intro_materials. 범위와 크레딧을 확인했다. (종류, 글, 꼬리표))이다. 자료를 만들자는 권유는 이 확인된 버튼이 있을 때만 건넨다.
    exam 은 이번 시험의 날짜를 아직 적지 않은 폴더(generation.exam_date_missing)다."""
    out: list[dict] = []
    if exam:      # 가장 최근에 쓴 폴더 하나만 여쭌다
        e = exam[0]
        out.append(_nudge("exam_date", "setup", f"{e['folder']} {e['season']} 날짜 등록할게",
                          f"{e['folder']} {e['season']}가 언제예요? 알려 주시면 남은 날에 맞춰 챙길게요.",
                          f"{e['folder']} 폴더에 {e['season']} 날짜가 적혀 있지 않다", hint="시험 준비", rest=REST_ONCE_DAYS))
    if not profile:
        return out
    now = now or time.time()
    data, state = profile.get("data") or {}, profile["state"]
    if state == "no_folder":
        # 폴더도 만든 자료도 없는 선생님: 무엇부터 할지 막막한 때다. 기출 한 부면 폴더와 그 학교의 유형·난이도가 한 번에 잡힌다. 학교 폴더만 만드는 권유보다 앞에 둔다.
        if not int(data.get("made", 0) or 0) and not int(data.get("sheets", 0) or 0) and not made_here() and not exam_setup_known():
            out.append(_nudge("exam_setup", "setup", EXAM_SETUP, "학교 기출 한 부만 보내 주시면 폴더를 잡고 그 시험의 유형과 난이도를 기억해 둘게요.",
                              "뚝딱에 학교·학년 폴더도 만든 자료도 없고, 기출로 정해 둔 세팅도 없다", hint="처음이라면", rest=REST_ONCE_DAYS))
        asked = db.ukv_get("tukddak:school_asked")
        recently = isinstance(asked, dict) and now - float(asked.get("at") or 0) < SCHOOL_ASKED_WAIT_DAYS * 86400
        if not recently:
            out.append(_nudge("school", "setup", "뚝딱에 우리 학교 폴더 만들어 줘",
                              "학교와 학년을 알려 주시면 뚝딱에 폴더를 만들어 둘게요. 만든 자료가 학교별로 모여요.",
                              "뚝딱에 학교·학년 폴더가 하나도 없다", rest=REST_ONCE_DAYS))
    made, kinds = int(data.get("made", 0) or 0), data.get("kinds")
    sheets = int(data.get("sheets", made) or 0)      # 학교 폴더에 든 문제지 전부(동형모의고사 포함). '만든 자료가 없다'는 말은 이것으로 한다
    by_kind = {m[0]: m[1] for m in materials}
    hello = float(((profile.get("announced") or {}).get("start")) or 0)
    if state != "no_folder" and sheets == 0 and "variant" in by_kind and now - hello > HELLO_WAIT_DAYS * 86400:
        out.append(_nudge("first_material", "variant", by_kind["variant"], "학교 폴더에 아직 만든 자료가 없네요. 가볍게 5문항부터 받아 보실래요?",
                          "뚝딱의 학교 폴더에 만든 자료가 하나도 없다", hint="처음이라면"))
    if isinstance(kinds, dict) and made > 0:      # 종류별 수를 아는 선생님만(예전에 정리한 기록에는 없다)
        variants, workbooks = int(kinds.get("variant", 0) or 0), int(kinds.get("workbook", 0) or 0)

        def offer(text: str) -> str:      # 버튼이 저장해 둔 범위의 것일 때만 '같은 범위로'라고 한다. 아니면(첫 자료의 재료) 그렇게 말하지 않는다
            return "같은 범위로 하나 만들어 볼까요?" if "범위로" in text else "가볍게 하나 만들어 볼까요?"
        if variants and not workbooks and "workbook" in by_kind:
            out.append(_nudge("try_workbook", "workbook", by_kind["workbook"], f"변형문제는 {variants}번 만드셨는데 워크북은 아직이네요. {offer(by_kind['workbook'])}",
                              f"변형문제는 {variants}번 만들었고 워크북은 만들어 본 적이 없다", hint="아직 안 써 본 자료"))
        if workbooks and not variants and "variant" in by_kind:
            out.append(_nudge("try_variant", "variant", by_kind["variant"], f"워크북은 {workbooks}번 만드셨는데 변형문제는 아직이네요. {offer(by_kind['variant'])}",
                              f"워크북은 {workbooks}번 만들었고 변형문제는 만들어 본 적이 없다", hint="아직 안 써 본 자료"))
    return in_order(out)
