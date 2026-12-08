"""말투 목업 페이지(index.html)를 만든다. 모델을 부르지 않는다.

    cd backend && .venv/bin/python ../docs/demo/tone-mockup/build.py

- 팀의 답 원문과 선생님의 말은 PR #44 브랜치(origin/eval/teacher-chat-cases)의 케이스 파일에서 읽는다.
- 비포는 before.json(before_run.py 가 실제 모델로 받아 적은 답)에서 읽는다.
- 애프터와 말투 특징의 설명은 이 파일에 손으로 적었다. 특징에 붙인 인용은 케이스 원문에 그대로 있는지 만들 때마다 확인한다.
"""

from __future__ import annotations

import html
import json
import re
import statistics
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2] / "backend"
CASES_REF = "origin/eval/teacher-chat-cases:backend/evals/data/teacher_chat_cases.json"
CASES = json.loads(subprocess.run(["git", "show", CASES_REF], capture_output=True, text=True, check=True, cwd=BACKEND).stdout)
BY_ID = {c["id"]: c for c in CASES}
BEFORE = json.loads((HERE / "before.json").read_text())
BEFORE_BY_ID = {s["id"]: s for s in BEFORE["scenes"]}
ROOM = {"group": "소통방", "direct": "1:1방"}

# ---------------------------------------------------------------- 숫자: 팀의 답에서 센다

ATTACH = re.compile(r"\((사진( \d+장)?|파일:[^)]*|동영상)\)")
EMOJI = re.compile(r"🙇🏻‍♂️|🙇|☺️|🙏🏻|🙏|💪|😊|🥲|😃|🥹|🫡|🙌🏻|🔥|😢|😞|🙂|🛠️")


def clean(s: str) -> str:
    return ATTACH.sub("", s)


TEAM = []      # 팀이 한 답 하나하나
for c in CASES:
    k = 0
    for t in c["turns"]:
        if t["role"] == "team":
            TEAM.append({"id": c["id"], "chat": c["chat"], "topic": c["topic"], "text": clean(t["text"]), "first": k == 0})
            k += 1
G = [m for m in TEAM if m["chat"] == "group"]
D = [m for m in TEAM if m["chat"] == "direct"]


def share(pat: str, rows: list[dict], flags: int = 0) -> str:
    hit = sum(1 for m in rows if re.search(pat, m["text"], flags))
    return f"{hit}/{len(rows)} ({round(100 * hit / len(rows))}%)"


def both(pat: str, flags: int = 0, first: bool = False) -> tuple[str, str]:
    g, d = ([m for m in G if m["first"]], [m for m in D if m["first"]]) if first else (G, D)
    return share(pat, g, flags), share(pat, d, flags)


def cases_with(pat: str) -> int:
    return len({m["id"] for m in TEAM if re.search(pat, m["text"])})


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…~])\s+|\n+", text) if len(s.strip()) >= 4]


TAIL = re.compile(r"[\s!.?~…ㅠㅜㅎ:)(;,\U0001F300-\U0001FAFF☀-➿️‍]+$")
ENDS = {"해요체": 0, "합쇼체": 0, "그 밖": 0}
FORMAL_KIND = {"드리겠습니다": 0, "보겠습니다": 0, "죄송합니다": 0, "감사합니다": 0, "뚝딱팀입니다": 0}
for m in TEAM:
    for s in sentences(m["text"]):
        core = TAIL.sub("", s)
        if re.search(r"(니다|니까)$", core):
            ENDS["합쇼체"] += 1
            for k in FORMAL_KIND:
                if core.endswith(k):
                    FORMAL_KIND[k] += 1
        elif re.search(r"(요|죠)$", core):
            ENDS["해요체"] += 1
        else:
            ENDS["그 밖"] += 1
N_SENT = sum(ENDS.values())
LEN = {k: [len(m["text"].strip()) for m in rows] for k, rows in (("group", G), ("direct", D))}
NSENT = {k: [len(sentences(m["text"])) for m in rows] for k, rows in (("group", G), ("direct", D))}


def pct(n: int, d: int) -> str:
    return f"{round(100 * n / d)}%"


def under(rows: list[int], limit: int) -> str:
    return pct(sum(1 for x in rows if x <= limit), len(rows))


def over(rows: list[int], limit: int) -> str:
    return pct(sum(1 for x in rows if x > limit), len(rows))


APOLOGY_BY_TOPIC = {}
for c in CASES:
    said = bool(re.search("죄송", " ".join(clean(t["text"]) for t in c["turns"] if t["role"] == "team")))
    a = APOLOGY_BY_TOPIC.setdefault(c["topic"], [0, 0])
    a[0] += said
    a[1] += 1
APOLOGY_CASES = sum(a[0] for a in APOLOGY_BY_TOPIC.values())
APOLOGY_ONCE = (sum(1 for m in TEAM if len(re.findall("죄송", m["text"])) == 1), sum(1 for m in TEAM if "죄송" in m["text"]))
EMOJI_COUNT: dict[str, int] = {}
for m in TEAM:
    for e in EMOJI.findall(m["text"]):
        EMOJI_COUNT[e] = EMOJI_COUNT.get(e, 0) + 1
HUMAN = sum(1 for c in CASES if "human_action" in c["needs"])


def topic_apology(topic: str) -> str:
    a = APOLOGY_BY_TOPIC[topic]
    return f"{a[0]}/{a[1]}"


def emoji_share(months: tuple[str, ...]) -> str:
    rows = [m for m in TEAM if BY_ID[m["id"]]["source"]["from"][5:7] in months]
    return f"{pct(sum(1 for m in rows if EMOJI.search(m['text'])), len(rows))}"


# ---------------------------------------------------------------- 말투의 특징 (인용은 원문 그대로)

# rule: 지금 비서의 규칙(app/voice.py 의 VOICE)과의 관계. same 같다 | differ 다르다 | none 규칙이 없다
g_hello, d_hello = both("안녕하세요", first=True)
g_team, d_team = both("뚝딱팀(입니다|이에요)", first=True)
g_sir, d_sir = both("선생님", first=True)
g_open, d_open = both(r"^(@\S+ )?(\[선생님\][!,]? )?(앗|엇|헛|아이구|아이고|아하|오호|오+[ !…]|아아|아…|아 |넵|네넵|네네|네[!.,])", re.M)
g_nep, d_nep = both("넵|네네")
g_will, d_will = both(r"[가-힣]게요")
g_check, d_check = both(r"확인해 ?(보|볼|서|드)|확인 ?후|확인하고|살펴")
g_fast, d_fast = both(r"얼른|빠르게|바로|최대한|빨리")
g_ask, d_ask = both(r"[가-힣]까요 ?\?")
g_maybe, d_maybe = both("혹시")
g_seem, d_seem = both(r"것 같(아요|습니다|네요|긴)|듯(해요|합니다)")
g_thanks, d_thanks = both("감사")
g_sorry, d_sorry = both("죄송")
g_dm, d_dm = both(r"개인 ?(톡|메시지|채팅|메세지)|갠톡|1:1")
g_acct, d_acct = both(r"아이디|이메일|메일 ?주소|계정")
g_colloq, d_colloq = both(r"요거|요건|요런|구요|하구|넵|업뎃|봐볼")
ALL = len(TEAM)
n_bang = sum(1 for m in TEAM if "!" in m["text"])
n_bang2 = sum(1 for m in TEAM if m["text"].count("!") >= 2)
n_smile = sum(1 for m in TEAM if ":)" in m["text"])
n_emoji = sum(1 for m in TEAM if EMOJI.search(m["text"]))
n_emoji3 = sum(1 for m in TEAM if len(EMOJI.findall(m["text"])) >= 3)
n_cry = sum(1 for m in TEAM if re.search("[ㅠㅜ]", m["text"]))
n_laugh = sum(1 for m in TEAM if "ㅎㅎ" in m["text"])
n_para = sum(1 for m in TEAM if "\n\n" in m["text"])
n_list = sum(1 for m in TEAM if re.search(r"^\s*(\d+[.)]|[-•·]|\(\d+\))\s", m["text"], re.M))
n_bold = sum(1 for m in TEAM if re.search(r"\*\*|^#", m["text"], re.M))
n_wait = sum(1 for m in TEAM if "기다려" in m["text"])

FEATURES = [
    {"name": "인사로 연다", "rule": "none",
     "how": f"첫 답에 \"안녕하세요\"가 있는 케이스는 소통방 {g_hello}, 1:1방 {d_hello}이다. \"뚝딱팀입니다\"라고 밝히는 것은 소통방 {g_team}이고 1:1방에서는 한 번도 없다.",
     "quotes": [("group-226", "안녕하세요 선생님 :) 결제 후 7일 이내라면"), ("group-245", "선생님 안녕하세요 :) 뚝딱팀입니다 🙇🏻‍♂️"),
                ("direct-012", "넵! 이제 유형이 많아져서 1단으로 둘 경우 스크롤이 깊어지겠네요..")],
     "now": "인사에 대한 규칙이 없다. 비포 8개는 모두 \"선생님, \"으로 시작했다."},
    {"name": "\"선생님\"이라고 부르고, 문장 끝에도 붙인다", "rule": "same",
     "how": f"첫 답에 \"선생님\"이 있는 케이스는 소통방 {g_sir}, 1:1방 {d_sir}이다. \"~해요 선생님!\"처럼 문장 끝에 붙인 답이 {share(r'(요|다|죠|게요)[ ,]*선생님 ?[!~.:☺🙇]', TEAM)}이다.",
     "quotes": [("group-067", "다른 고1, 고2처럼 변형문제/워크북 제작 가능해요 선생님!"), ("direct-033", "물론이죠 선생님! 바로 작업들어가겠습니다 :)"),
                ("group-193", "이것도 한번 살펴볼게요 선생님!")],
     "now": "호칭은 지금도 \"선생님\"이다. 문장 끝에 붙이는 쓰임은 없다."},
    {"name": "\"넵\", \"앗\", \"아하\", \"오\"로 받는다", "rule": "differ",
     "how": f"이런 받는 말로 시작하는 줄이 있는 답은 소통방 {g_open}, 1:1방 {d_open}이다. \"넵·네넵·네네\"가 든 답은 소통방 {g_nep}, 1:1방 {d_nep}로 1:1방에서 훨씬 잦다.",
     "quotes": [("direct-018", "넵! 학교프로젝트 내에서 동일한 문제가 있으면 결과에서 제외합니다 :)"), ("group-029", "앗… 죄송합니다 ㅠㅠ"), ("group-018", "아하… 그러시군요."),
                ("group-042", "오 의견 감사해요! 네넵.")],
     "now": "\"네!\", \"오!\", \"와!\" 같은 감탄으로 답을 열지 않는다고 정해 두었다."},
    {"name": "해요체가 바탕이고, 다짐·사과·감사는 \"~습니다\"로 한다", "rule": "differ",
     "how": f"팀의 문장 {N_SENT:,}개 가운데 해요체가 {ENDS['해요체']}개({pct(ENDS['해요체'], N_SENT)}), \"~습니다\"가 {ENDS['합쇼체']}개({pct(ENDS['합쇼체'], N_SENT)})이다. "
            f"\"~습니다\" 문장은 몇 가지 꼴에 몰려 있다: \"~드리겠습니다\" {FORMAL_KIND['드리겠습니다']}, \"~보겠습니다\" {FORMAL_KIND['보겠습니다']}, \"죄송합니다\" {FORMAL_KIND['죄송합니다']}, "
            f"\"감사합니다\" {FORMAL_KIND['감사합니다']}, \"뚝딱팀입니다\" {FORMAL_KIND['뚝딱팀입니다']}. \"~ㄹ게요\"로 하는 다짐은 소통방 {g_will}, 1:1방 {d_will}의 답에 있다.",
     "quotes": [("group-075", "바로 확인해보겠습니다!"), ("group-060", "이거 얼른 고쳐볼게요!"), ("group-108", "불편을 끼쳐드려서 정말 죄송합니다..")],
     "now": "모든 문장을 해요체로 쓰고 \"~습니다\"로 끝나는 문장은 쓰지 않는다고 정해 두었다. 말투 검사(voice.problems)도 \"~습니다\" 문장을 잘못으로 센다."},
    {"name": "느낌표를 많이 쓴다", "rule": "differ",
     "how": f"느낌표가 든 답이 {n_bang}/{ALL}({pct(n_bang, ALL)})이고, 두 개 넘게 든 답이 {n_bang2}/{ALL}({pct(n_bang2, ALL)})이다.",
     "quotes": [("group-235", "지금 바로 확인도와드릴게요! 잠시만요!!"), ("direct-003", "[선생님]! 해결해두었습니다!!"), ("group-226", "\"결제 내역\"에서 환불 신청이 가능합니다!")],
     "now": "느낌표는 일이 잘 끝났다고 알리는 한 줄에 가끔만 쓴다고 정해 두었다. 비포 8개에는 느낌표가 하나도 없다."},
    {"name": "\":)\", \"ㅠ\", 이모지 몇 가지를 문장 끝에 붙인다", "rule": "differ",
     "how": f"\":)\"가 든 답 {n_smile}/{ALL}({pct(n_smile, ALL)}), \"ㅠ\"가 든 답 {n_cry}/{ALL}({pct(n_cry, ALL)}), 이모지가 든 답 {n_emoji}/{ALL}({pct(n_emoji, ALL)}), \"ㅎㅎ\"가 든 답 {n_laugh}/{ALL}({pct(n_laugh, ALL)})이다. "
            f"이모지는 네 가지에 몰려 있다: 🙇🏻‍♂️ {EMOJI_COUNT.get('🙇🏻‍♂️', 0)}번, ☺️ {EMOJI_COUNT.get('☺️', 0)}번, 🙏 {EMOJI_COUNT.get('🙏', 0) + EMOJI_COUNT.get('🙏🏻', 0)}번, 💪 {EMOJI_COUNT.get('💪', 0)}번. "
            f"한 답에 이모지를 세 개 넘게 쓴 것은 {n_emoji3}개뿐이다. 시기에 따라 다르다. 3~8월에는 이모지가 든 답이 {emoji_share(('03', '04', '05', '06', '07', '08'))}였고 \":)\"와 \"ㅠ\"가 중심이었다. 9~11월에는 {emoji_share(('09', '10', '11'))}로 늘었다.",
     "quotes": [("group-246", "버튼을 눌러 주시면 됩니다 ☺️"), ("group-213", "한 번에 재생성하는 기능은 없어요 🙇🏻‍♂️"), ("group-236", "다른 학교로 이동은 어렵습니다ㅠ"),
                ("group-047", "원화로 100원입니다 ㅎㅎ")],
     "now": "\"ㅎㅎ\"는 쓰지 않고, 이모지는 꼭 필요할 때 한두 개만 쓴다고 정해 두었다. \":)\"와 \"ㅠ\"에 대한 규칙은 없다. 비포 8개에는 하나도 없다."},
    {"name": "오류와 불편에는 먼저 한 번 사과하고 바로 할 일을 말한다", "rule": "same",
     "how": f"사과(\"죄송\")가 든 케이스는 {APOLOGY_CASES}/238이다. 주제에 따라 크게 다르다: 오류·장애 {topic_apology('오류·장애')}, 문제 품질 {topic_apology('문제 품질')}, 출력·편집 {topic_apology('출력·편집')}, "
            f"요금·크레딧 {topic_apology('요금·크레딧')}, 사용법 {topic_apology('사용법')}. 사과한 답 {APOLOGY_ONCE[1]}개 가운데 {APOLOGY_ONCE[0]}개는 한 번만 사과했다.",
     "quotes": [("group-029", "오늘 중에 지시문, 조건문에 포함된 한글은 검증을 강화해서 다시는 안깨지도록 보완해둘게요!!"), ("group-009", "[선생님]이 잘못하신 게 아니라, 저희의 잘못입니다."),
                ("group-158", "얼른 확인해보겠습니다. 불편드려 죄송합니다!")],
     "now": "공감 한 문장 뒤에 바로 해결로 가고 사과를 되풀이하지 않는다고 정해 두었다. 흐름은 같다. 다만 비포는 공감만 하고(\"불편하시겠어요\") 사과하는 말은 하지 않았다."},
    {"name": "기다려 달라는 말 대신 \"바로 확인해보겠습니다\"라고 한다", "rule": "none",
     "how": f"확인하겠다는 말이 든 답은 소통방 {g_check}, 1:1방 {d_check}이다. \"얼른·빠르게·바로·최대한·빨리\"가 든 답은 소통방 {g_fast}, 1:1방 {d_fast}이다. \"기다려\"라는 낱말이 든 답은 {n_wait}개뿐이다.",
     "quotes": [("group-045", "확인 후 바로 답변 드리겠습니다!"), ("group-083", "이 부분 빠르게 확인해서 공유드리겠습니다!"), ("direct-019", "넵! 바로 한번 확인해보겠습니다!")],
     "now": "규칙이 없다. 비서는 답 안에서 실제로 확인할 수 있을 때만 이 말을 쓸 수 있다. 사람이 나중에 확인해 주는 것이 아니기 때문이다."},
    {"name": "잘 모르겠으면 \"혹시 ~일까요?\" 하고 되묻는다", "rule": "same",
     "how": f"\"~ㄹ까요?\"로 묻는 문장이 든 답은 소통방 {g_ask}, 1:1방 {d_ask}이다. \"혹시\"는 소통방 {g_maybe}, 1:1방 {d_maybe}, \"~것 같아요\"는 소통방 {g_seem}, 1:1방 {d_seem}의 답에 있다.",
     "quotes": [("group-059", "제가 이해를 잘 못한 것 같은데, 혹시 자료가 부족한 영어 교과서 문제랑 워크북이라는 게 어떤 걸 의미하는 걸까요?"),
                ("group-077", "영영풀이라면 워크북에서 단어를 영어로 풀이하는 유형을 의미하는 걸까요?"), ("group-027", "엇.. 전 저런 오류를 본적이없는데요.. 혹시 제가 해봐드릴수있을까요??")],
     "now": "짐작한 다음 확인만 받는다고 정해 두었다. 방향이 같다."},
    {"name": "안 되는 일은 \"지금은 ~ 어려워요ㅠ\"라고 하고, 되는 길을 바로 붙인다", "rule": "none",
     "how": f"\"지금은·현재는·아직\" 뒤에 \"없어요·어렵습니다·안 돼요\"가 오는 답이 든 케이스는 {cases_with(r'(지금은|현재는?|아직)[^.!?\n]{0,40}(없|어렵|안 ?되|않|못)')}개다. 안 된다는 말로 끝내지 않고 지금 되는 방법이나 팀이 대신 해 주겠다는 말을 붙인다.",
     "quotes": [("group-213", "죄송하지만 지금은 생성되지 않은 문제 유형만 따로 모아서 한 번에 재생성하는 기능은 없어요 🙇🏻‍♂️"),
                ("group-236", "현재는 한 학교 내에서 생성한 문제지는 다른 학교로 이동은 어렵습니다ㅠ 선생님이 괜찮으시다면 제가 직접 옮겨드려도 괜찮을까요?"),
                ("group-018", "지금은 지문 번역만 있는 상황인데, 선택지에 대한 해석도 한번 기능 추가를 고민해볼게요!")],
     "now": "규칙이 없다. 비포는 \"~할 수는 없어요\", \"전달하지는 못해요\"라고 잘라 말했다."},
    {"name": "짧다. 문단은 빈 줄로 나누고, 목록과 굵은 글씨는 거의 쓰지 않는다", "rule": "same",
     "how": f"답 하나의 길이는 가운데 값이 소통방 {round(statistics.median(LEN['group']))}자, 1:1방 {round(statistics.median(LEN['direct']))}자다. 200자 안쪽인 답이 소통방 {under(LEN['group'], 200)}, 1:1방 {under(LEN['direct'], 200)}이고, "
            f"400자를 넘는 답은 소통방 {over(LEN['group'], 400)}, 1:1방 {over(LEN['direct'], 400)}이다. 문장 수의 가운데 값은 소통방 {round(statistics.median(NSENT['group']))}개, 1:1방 {round(statistics.median(NSENT['direct']))}개다. "
            f"빈 줄로 문단을 나눈 답은 {n_para}/{ALL}, 번호나 글머리표를 쓴 답은 {n_list}/{ALL}, 굵은 글씨나 제목을 쓴 답은 {n_bold}/{ALL}이다.",
     "quotes": [("group-039", "이 문제도 확인해보겠습니다!"), ("direct-006", "헉 그렇군요~ 알겠습니다! 반영해서 수정해볼게요^^"), ("group-044", "네네. 맞습니다 :)")],
     "now": "보통 1~3문장, 길어도 5문장으로 정해 두었다. 길이는 이미 비슷하다. 비포 가운데 하나는 \"1) 2)\" 번호를 달았다(장면 6)."},
    {"name": "고마움과 공감을 한마디 얹는다", "rule": "same",
     "how": f"\"감사\"가 든 답은 소통방 {g_thanks}, 1:1방 {d_thanks}이다. 선생님의 사정을 헤아리는 말(\"~셨겠네요\", \"~실텐데\")이 든 케이스는 {cases_with(r'셨겠|실텐데|셨을 ?(텐데|것|거)|당혹|번거로우')}개다.",
     "quotes": [("group-032", "당혹스러우셨을 것 같네요 ㅠ"), ("group-003", "아이구.. 엄청 막막하셨겠네요 ㅠ"), ("group-042", "오 의견 감사해요!")],
     "now": "수고를 알아주는 작은 온기만 둔다고 정해 두었다. 방향이 같다."},
    {"name": "사람만 할 수 있는 약속이 많다", "rule": "none",
     "how": f"238개 가운데 {HUMAN}개는 사람이 직접 해야 하는 조치가 있어야 답이 되는 케이스다. 고치거나 넣겠다는 약속이 든 케이스가 {cases_with(r'(고쳐|개선|추가|반영|보완|수정|해결)[^.!?\n]{0,12}(볼게요|둘게요|할게요|겠습니다|해볼|놓을게요|예정)')}개, "
            f"환불·보상·크레딧 지급이 든 케이스가 {cases_with(r'환불|보상|넣어드|입금|지급')}개, 나중에 알려 주겠다는 약속이 든 케이스가 {cases_with(r'(공유|말씀|안내|답변|연락|전달) ?(드릴게요|드리겠|해드릴|드리도록)')}개다.",
     "quotes": [("group-050", "혹시 아이디가 어떻게 되시나요? 만드신 크레딧은 환불해드릴게요."), ("group-082", "요청하신 문제지 의도에 맞게 새로 생성해서 xx 고등학교 프로젝트에 넣어놔보겠습니다!"),
                ("group-239", "문장형 어법 객관식도 한번 추가해볼게요!")],
     "now": "비서는 환불, 보상, 오류 수정, 기능 추가를 할 수 없고 팀에 넘기는 길도 없다. 이 약속들은 애프터에 옮기지 않았다."},
    {"name": "맞춤법에서 벗어난 입말 표기가 섞여 있다", "rule": "none",
     "how": f"\"거에요\"(바른 표기는 \"거예요\")가 든 케이스가 {cases_with('거에요')}개다. \"요거\", \"~구요\", \"하구\", \"넵\", \"업뎃\" 같은 입말 표기가 든 답은 소통방 {g_colloq}, 1:1방 {d_colloq}이다.",
     "quotes": [("group-001", "이번 3월 모의고사 25일에 변형문제 올라올 거에요!!"), ("direct-011", "지문에 따라 모든 유형이 나오길 원하신다면 요렇게 하는게 좋긴 해요!"),
                ("group-046", "업뎃된 내용들 확인하실 수 있어요.")],
     "now": "규칙이 없다. 애프터에서는 \"넵\"만 가져오고 틀린 표기(\"거에요\")는 가져오지 않았다."},
]

ROOM_DIFF = [
    ("인사", f"첫 답에 \"안녕하세요\": {g_hello}", f"{d_hello}. 바로 본론으로 간다"),
    ("자기소개", f"\"뚝딱팀입니다\": {g_team}", "없다"),
    ("받는 말", f"\"넵·네네\"가 든 답: {g_nep}", f"{d_nep}"),
    ("사과", f"\"죄송\"이 든 답: {g_sorry}", f"{d_sorry}"),
    ("고마움", f"\"감사\"가 든 답: {g_thanks}", f"{d_thanks}"),
    ("길이", f"가운데 값 {round(statistics.median(LEN['group']))}자, 200자 안쪽 {under(LEN['group'], 200)}", f"가운데 값 {round(statistics.median(LEN['direct']))}자, 200자 안쪽 {under(LEN['direct'], 200)}"),
    ("계정을 묻는 말", f"아이디·이메일·계정을 말한 답: {g_acct}. 개인 메시지로 오라는 답: {g_dm}", "없다. 누구인지 이미 안다"),
    ("입말 표기", f"{g_colloq}", f"{d_colloq}"),
]

# ---------------------------------------------------------------- 장면

SCENES = [
    {"id": "group-108", "kind": "오류가 났다는 말",
     "did": ["도구를 쓰지 않았다", "띄운 카드 없음"],
     "after": "앗 선생님, 멈추기를 누르신 뒤에 크레딧은 차감됐는데 문제가 안 열리는군요ㅠ 불편드려서 죄송해요.\n\n차감된 크레딧을 되돌리거나 환불해 드리는 건 제가 여기서 바로 해 드릴 수가 없어요.\n\n"
              "혹시 문제 열기를 누르면 오류 메시지가 뜨나요, 아니면 아무 반응이 없나요?",
     "kept": "환불과 복구를 여기서 할 수 없다는 사실, 문제 열기를 눌렀을 때 무슨 일이 생기는지 묻는 질문.",
     "changed": "\"앗\"으로 받고, \"ㅠ\"와 함께 사과를 한 번 했다. 못 한다는 문장은 \"제가 여기서 바로 해 드릴 수가 없어요\"로 누그러뜨렸다. 질문 앞에 \"혹시\"를 넣었다.",
     "dropped": "팀의 답에는 약속이 없다. 팀은 새로고침을 해 봤는지 물었고 비서는 다른 것을 물었다. 묻는 내용은 비포 그대로 두었다."},
    {"id": "group-227", "kind": "문제 품질에 대한 불만",
     "did": ["도구를 쓰지 않았다", "띄운 카드 없음"],
     "after": "안녕하세요 선생님 ☺️\n\n뚝딱을 꾸준히 써 주시고, 이렇게 꼼꼼하게 의견까지 남겨 주셔서 정말 감사해요!\n\n"
              "'상'으로 설정해도 요약문 단어랑 내용일치가 쉽게 나오고, 제목은 두 개 다 답이 될 것 같은 문제가 있었다는 말씀이시죠. 제목·주장·내용일치·빈칸·요약문 유형의 품질이 더 고르게 나와야 한다는 의견으로 이해했어요.\n\n"
              "다만 이 의견을 제가 여기서 개발팀에 바로 전달해 드릴 수가 없어요ㅠ 번거로우시겠지만 해당 문항이랑 해설을 같이 뚝딱 문의 채널에 남겨 주시면 개선하는 데 큰 도움이 될 것 같아요!",
     "kept": "선생님 의견을 되짚은 내용, 개발팀에 직접 전달할 수 없다는 사실, 문항과 해설을 문의 채널에 남겨 달라는 부탁.",
     "changed": "인사로 열고, 고마움을 따로 한 문단으로 세웠다. 못 한다는 문장에 \"ㅠ\"와 \"번거로우시겠지만\"을 넣었다. 부탁은 \"~면 좋겠어요\"에서 \"큰 도움이 될 것 같아요!\"로 바꿨다.",
     "dropped": "\"지금 한창 개선 작업 중이에요\", \"이번 기말고사 대비 전까지 퀄리티를 끌어올리는 게 목표예요\", \"개선되는 대로 꼭 다시 안내해 드리겠습니다\". 비서는 개선 일정을 모르고 다시 알릴 수도 없다."},
    {"id": "group-226", "kind": "크레딧·환불 문의",
     "did": ["웹에서 뚝딱의 환불 정책을 찾아봤다(찾지 못했다)", "띄운 카드 없음"],
     "after": "안녕하세요 선생님 :) 뚝딱 결제 후 환불 정책, 바로 확인해 볼게요!\n\n환불은 뚝딱 웹에서 신청하실 수 있어요. 다만 결제 후 며칠까지 되는지, 크레딧을 쓰셨을 때 조건이 어떻게 되는지는 공식 정책을 확인하지 못했어요ㅠ\n\n"
              "혹시 결제 화면이나 환불 규정 링크를 보내 주시면 그 조건까지 확인해 드릴게요!",
     "kept": "웹에서 찾아본 일, 뚝딱 웹에서 신청한다는 안내, 기간과 조건은 확인하지 못했다는 사실, 링크를 보내 주면 확인하겠다는 제안.",
     "changed": "인사와 \":)\"로 열고, 찾아보기 전 한마디와 마지막 제안에 느낌표를 붙였다. 확인하지 못했다는 문장에 \"ㅠ\"를 붙였다.",
     "dropped": "팀의 답에는 약속이 없다. 팀은 \"7일 이내\", \"프로필 → 결제 내역\"이라는 사실을 알려 줬는데 비서는 이것을 모른다. 말투가 아니라 아는 것의 차이라서 애프터에 넣지 않았다."},
    {"id": "group-246", "kind": "사용법 질문",
     "did": ["뚝딱에 저장된 범위와 지난 유형 조합을 봤다", "띄운 카드 없음"],
     "after": "안녕하세요 선생님! 250문항을 만드신 다음에 이어서 만드는 곳이 안 보여서 헷갈리셨겠어요ㅠ 그 화면의 버튼 위치는 제가 확인하지 못했어요.\n\n"
              "남은 140문항은 새로 생성하셔야 하는데, 앞의 250문항이랑 겹치지 않게 자동으로 이어지는지는 확인이 필요해요.\n\n혹시 만드셨던 범위랑 유형을 알려 주시면, 이 대화에서 다시 만들기 확인 카드를 준비해 드릴까요? :)",
     "kept": "버튼 위치를 확인하지 못했다는 사실, 남은 140문항과 겹침 여부에 대한 말, 범위와 유형을 알려 주면 확인 카드를 준비하겠다는 제안.",
     "changed": "인사로 열고, 공감하는 문장에 \"ㅠ\"를, 제안 끝에 \":)\"를 붙였다. 문단을 셋으로 나눴다.",
     "dropped": "\"더 직관적으로 찾으실 수 있도록 개선해 볼게요\", \"어려우시면 직접 도와드릴 수 있으니\". 팀은 '+ 문제 추가하기' 버튼의 위치를 알려 줬는데 비서는 이것을 모른다."},
    {"id": "group-042", "kind": "기능을 넣어 달라는 요청",
     "did": ["도구를 쓰지 않았다", "띄운 카드 없음"],
     "after": "오 좋은 의견 감사해요 선생님! 서술형(독해영작)에 보기를 넣을지 고를 수 있고, 우리말 영작이랑 조건부 영작은 보기 단어 수도 고를 수 있으면 좋겠다는 말씀이시죠 :)\n\n"
              "다만 개선이 될지, 언제 될지는 제가 확인해 드릴 수가 없고, 개발팀에 직접 전달해 드리지도 못해요ㅠ\n\n대신 고객센터에 바로 보내실 수 있게 의견을 정리해 드릴까요?",
     "kept": "의견을 되짚은 내용, 개선 여부와 일정을 확인할 수 없고 개발팀에 전달하지 못한다는 사실, 고객센터에 보낼 글을 정리해 주겠다는 제안.",
     "changed": "\"오\"로 받고 고마움을 먼저 말했다. 못 한다는 문장에 \"ㅠ\"를 붙이고, 제안 앞에 \"대신\"을 넣어 되는 길로 이었다.",
     "dropped": "\"한번 추후에 개선할 때 반영해보도록 노력할게요\". 팀의 답은 이 약속이 거의 전부다. 비서가 같은 약속을 할 수 없어서, 애프터는 팀의 답보다 길고 내용도 다르다."},
    {"id": "group-233", "kind": "사람의 조치가 필요한 일 (보상)",
     "did": ["도구를 쓰지 않았다", "띄운 카드 없음"],
     "after": "선생님 안녕하세요 :)\n\n동형 모의고사를 세 번이나 만드셨는데 세 번 다 요청하신 구성과 다르게 나왔군요. 시간도 크레딧도 많이 아까우셨을 것 같아요. 불편드려서 죄송합니다.\n\n"
              "구성은 동형 모의고사 확인 카드의 '바꾸기'에서 유형별 문항 수를 직접 지정하실 수 있어요. 다만 그렇게 지정하셨는데도 다르게 나온 거라면 원인부터 확인해야 해서, 다시 만드시기 전에 요청하신 구성이랑 실제로 나온 구성 한 회분만 알려 주실 수 있을까요?\n\n"
              "쓰신 크레딧을 보상해 드릴 수 있는지는 제가 여기서 확인하거나 정해 드릴 수가 없어요ㅠ 뚝딱 웹에서 환불을 신청하실 때 구성이 다르게 나온 세 회차를 같이 설명해 주시면 되고, 보상이 되는지는 그쪽에서 확인을 받으셔야 해요.",
     "kept": "'바꾸기'로 유형별 문항 수를 정할 수 있다는 안내, 요청한 구성과 나온 구성을 알려 달라는 부탁, 보상 여부는 여기서 정할 수 없다는 사실, 뚝딱 웹에서 환불을 신청하라는 안내.",
     "changed": "인사로 열고, 사과를 한 번 했다. \"1) 2)\" 번호를 없애고 문단으로 이었다. 못 한다는 문장에 \"ㅠ\"를 붙였다. \"알려 주시겠어요?\"를 \"알려 주실 수 있을까요?\"로 바꿨다.",
     "dropped": "\"이번 주 안에 개선한 버전으로 업데이트할 예정이고, 업데이트되면 바로 안내드릴게요\", \"사용하신 크레딧은 확인해서 보상해 드릴게요\", \"만드신 세 회차도 함께 살펴볼게요\". 세 가지 모두 사람만 할 수 있다."},
    {"id": "direct-033", "kind": "대신 만들어 달라는 부탁 (1:1방)",
     "did": ["동형모의고사 만들기를 다섯 번 시도했다. 고1은 학교가 없어서, 고2는 기출이 없어서 만들지 못했다", "띄운 카드 없음. 크레딧 차감 없음"],
     "after": "넵 선생님! 바로 만들어 보려고 했는데, 고1은 등록된 학교·학년이 없고 고2는 뚝딱고등학교 폴더는 있는데 기출이 없어서 아직 못 만들었어요ㅠ 크레딧은 차감되지 않았어요!\n\n"
              "고1이랑 고2 기출 시험지를 한 부씩 사진이나 PDF로 보내 주실 수 있을까요? 분석은 크레딧 없이 3~6분쯤 걸리고, 끝나면 만들기 확인 카드가 바로 이어서 떠요 :)",
     "kept": "만들지 못한 까닭 두 가지, 크레딧이 차감되지 않았다는 사실, 기출을 한 부씩 보내 달라는 부탁, 분석에 걸리는 시간과 그 뒤에 확인 카드가 뜬다는 안내.",
     "changed": "1:1방의 팀처럼 인사 없이 \"넵 선생님!\"으로 받았다. 못 만들었다는 문장에 \"ㅠ\"를, 안내 끝에 \":)\"를 붙였다.",
     "dropped": "\"바로 작업들어가겠습니다\". 팀은 선생님 대신 직접 만들어 보냈다. 비서는 이 흉내 계정에 기출이 없어 시작하지 못했고, 그 사실을 그대로 두었다."},
    {"id": "invented-calendar", "kind": "뚝딱과 관계없는 일 (일정)", "invented": True,
     "did": ["캘린더에 일정을 넣었다: 2학년 학부모 상담, 12/16(수) 16:00–17:00", "띄운 카드 없음"],
     "after": "넵 선생님! 12/16(수) 16:00–17:00에 2학년 학부모 상담 일정 넣어 두었어요 :)",
     "kept": "넣은 일정의 날짜, 시각, 이름.",
     "changed": "\"넵 선생님!\"으로 받고 끝에 \":)\"를 붙였다. 길이는 한 문장 그대로다.",
     "dropped": "팀의 답이 없는 장면이다."},
]

for f in FEATURES:      # 인용이 원문에 그대로 있는가
    for cid, q in f["quotes"]:
        team = "\n".join(t["text"] for t in BY_ID[cid]["turns"] if t["role"] == "team")
        assert q in team, f"{cid}: 원문에 없는 인용: {q}"


def first_teacher(case: dict) -> str:
    out = []
    for t in case["turns"]:
        if t["role"] == "team":
            break
        if t["speaker"] == "선생님":
            out.append(t["text"])
    return "\n".join(out)


def first_team(case: dict) -> str:
    """보낸 말 바로 뒤에 팀이 한 답."""
    return next(t["text"] for t in case["turns"] if t["role"] == "team")


for s in SCENES:
    b = BEFORE_BY_ID[s["id"]]
    s["before"] = b["reply"]
    s["teacher"] = b["teacher"]
    if not s.get("invented"):
        c = BY_ID[s["id"]]
        assert first_teacher(c) == b["teacher"], s["id"]
        s["team"] = first_team(c)
        s["meta"] = f"케이스 {c['id']} · {c['topic']} · {ROOM[c['chat']]} · {c['source']['from'][:10]}"
        s["title"] = c["title"]
        said_after = [t for t in c["turns"][next(i for i, t in enumerate(c["turns"]) if t["role"] == "team") + 1:]]
        skipped = [t for t in c["turns"] if t["role"] == "teacher" and t["speaker"] != "선생님"]
        notes = []
        if skipped:
            notes.append("다른 선생님이 덧붙인 말은 비서에게 보내지 않았다.")
        if said_after:
            notes.append("이 뒤로 이어진 대화는 싣지 않았다. 비서에게는 첫 말만 보냈다.")
        s["scope"] = " ".join(notes)
    else:
        s["team"] = None
        s["meta"] = "지어 쓴 장면 · 케이스 파일에 없음"
        s["title"] = "학부모 상담 일정을 넣어 달라"
        s["scope"] = "케이스 파일의 대화는 모두 뚝딱에 대한 것이라, 일반 비서의 일은 선생님의 말을 지어 썼다."

# ---------------------------------------------------------------- 비포와 애프터를 숫자로 견준다


def tone_count(texts: list[str]) -> dict:
    whole = "\n".join(texts)
    sents = [x for t in texts for x in sentences(t)]
    formal = sum(1 for x in sents if re.search(r"(니다|니까)$", TAIL.sub("", x)))
    return {"느낌표": whole.count("!"), "\":)\"": whole.count(":)"), "\"ㅠ\"": len(re.findall("[ㅠㅜ]", whole)), "이모지": len(EMOJI.findall(whole)),
            "\"~습니다\" 문장": formal, "\"선생님, \"으로 시작": sum(1 for t in texts if t.startswith("선생님, ")),
            "인사(\"안녕하세요\")": sum(1 for t in texts if "안녕하세요" in t), "사과(\"죄송\")": sum(1 for t in texts if "죄송" in t),
            "번호 목록": sum(1 for t in texts if re.search(r"^\s*\d+[.)]", t, re.M)), "글자 수(가운데 값)": round(statistics.median(len(t) for t in texts))}


TEAM_TEXTS = [s["team"] for s in SCENES if s["team"]]
COUNTS = {"팀의 답 (7개)": tone_count(TEAM_TEXTS), "비포 (8개)": tone_count([s["before"] for s in SCENES]), "애프터 (8개)": tone_count([s["after"] for s in SCENES])}
TURN_CALLS = 12      # 서버의 턴 기록(turn_log)에 적힌 대화 모델 호출 수의 합. before_run.py 를 돌린 뒤 서버 기록에서 읽었다
SIDE_CALLS = 3       # 같은 기록의 웹 조회 담당 호출 수(장면 3)

# ---------------------------------------------------------------- 지시문 초안

DRAFT = [
    ("기본 말투 한 줄", "backend/app/voice.py 의 DEFAULT_TONE",
     "옆자리에서 조용히 일을 끝내 주는 유능한 동료. 담백한 해요체로 필요한 말만 짧게 한다. 상대를 부를 때는 이름 대신 '선생님'이라고 한다. 맥락을 읽어 먼저 챙기고, 수고는 알아주되 호들갑은 떨지 않는다. 끝난 일은 한 줄로 알리고, 이어서 할 만한 일이 보이면 하나 제안한다.",
     "뚝딱팀이 카카오톡에서 선생님께 답하던 말투. 밝고 싹싹한 해요체로 짧게 말하고, 사과와 감사, '바로 확인해보겠습니다' 같은 다짐만 '~습니다'로 한다. 상대를 부를 때는 이름 대신 '선생님'이라고 한다. '넵', '앗', '아하'로 가볍게 받고, 불편을 들으면 한 번 사과한 뒤 바로 할 일로 간다. 끝난 일은 한 줄로 알리고, 이어서 할 만한 일이 보이면 하나 제안한다."),
    ("문체", "voice.py 의 VOICE, '문체' 줄",
     "모든 문장을 해요체로 쓴다. \"~습니다\", \"~됩니다\", \"~드립니다\"로 끝나는 문장은 쓰지 않는다.",
     "해요체가 바탕이다. \"~습니다\"는 세 자리에만 쓴다: 사과(\"죄송합니다\"), 감사(\"감사합니다\"), 이 답에서 바로 하겠다는 다짐(\"바로 확인해보겠습니다\"). 사실을 알리는 문장은 그대로 해요체로 쓴다(\"완료됩니다\"가 아니라 \"완료돼요\"). 반말은 쓰지 않는다."),
    ("받는 말과 느낌표", "VOICE, '담백하게' 줄",
     "\"네!\", \"오!\", \"와!\" 같은 감탄으로 답을 열지 않는다. 느낌표는 일이 잘 끝났다고 알리는 한 줄에 가끔만 쓴다.",
     "\"넵\", \"앗\", \"아하\", \"오\"로 답을 열어도 된다. 부탁을 받으면 \"넵\", 오류나 불편을 들으면 \"앗\", 설명을 듣고 알아들었으면 \"아하\". 두 답을 이어서 같은 말로 열지 않는다. \"와!\", \"우와!\" 같은 큰 감탄은 쓰지 않는다. 느낌표는 받는 말, 다짐, 일이 끝났다는 말에 쓰고 한 답에 세 개를 넘기지 않는다."),
    ("이모티콘", "VOICE, '유머와 이모지' 줄",
     "'ㅋㅋ', 'ㅎㅎ'는 쓰지 않는다. 이모지는 한 답변에 많아야 한두 개, 꼭 필요할 때만 쓰고 과장된 감정 이모지(🎉🎊🥹)는 쓰지 않는다.",
     "\":)\"는 안내나 좋은 소식의 끝에, \"ㅠ\"는 불편에 공감하거나 못 한다고 말하는 문장의 끝에 붙인다. 이모지는 ☺️, 🙇🏻‍♂️, 🙏 가운데서만 고른다. \":)\", \"ㅠ\", 이모지를 합쳐 한 답에 두 개까지 쓴다. 'ㅋㅋ', 'ㅎㅎ'와 과장된 감정 이모지는 쓰지 않는다."),
    ("인사", "VOICE 에 새로 넣는 줄",
     "(없음)",
     "새 대화의 첫 답에서, 선생님이 인사했거나 불편·불만·긴 의견을 말했으면 \"안녕하세요 선생님\"으로 연다. 짧은 부탁과 이어지는 답에는 인사를 붙이지 않고 \"넵 선생님!\"처럼 바로 받는다."),
    ("불편과 오류", "VOICE, '오류'와 '불편·불만' 줄",
     "\"죄송합니다만, 처리 과정에서 오류가 발생하였습니다\" 같은 말은 쓰지 않는다. 사과를 되풀이하지 않는다. 공감 한 문장 뒤에 바로 해결로 간다.",
     "뚝딱을 쓰다 겪은 오류나 불편을 들으면 사과를 한 번 한다(\"불편드려서 죄송해요ㅠ\"). 같은 답에서 되풀이하지 않고 바로 확인할 것이나 할 일로 간다. 문서 같은 사과(\"처리 과정에서 오류가 발생하였습니다\")는 쓰지 않는다."),
    ("못 하는 일", "VOICE 에 새로 넣는 줄",
     "(없음)",
     "내가 할 수 없는 일(환불, 보상, 오류 수정, 기능 추가, 팀에 전달)은 \"제가 여기서 바로 해 드릴 수가 없어요ㅠ\"처럼 먼저 분명히 말하고, 이어서 선생님이 할 수 있는 다음 걸음을 하나 말한다. \"환불해 드릴게요\", \"고쳐 둘게요\", \"전달해 둘게요\", \"곧 개선될 거예요\"처럼 내가 지킬 수 없는 약속은 하지 않는다. \"확인해볼게요\"는 이 답 안에서 실제로 확인할 때만 쓴다."),
    ("형식", "VOICE, '담백하게' 줄",
     "목록이 꼭 필요하면 세 개 안으로 줄인다.",
     "번호, 글머리표, 굵은 글씨, 소제목을 쓰지 않는다. 선생님이 번호를 달아 물어도 문단으로 이어 답한다."),
]

DECIDE = [
    ("이모티콘을 어디까지 쓸지",
     "팀은 \":)\"와 \"ㅠ\"를 3월부터 꾸준히 썼고, ☺️와 🙇🏻‍♂️는 9월부터 늘었다. 목업의 애프터는 \":)\"와 \"ㅠ\"를 주로 쓰고 이모지는 8개 가운데 1개에만 넣었다. 한 답에 이런 표시는 두 개까지만 썼다.",
     "\":)\"와 \"ㅠ\"는 쓰고, 이모지는 ☺️·🙇🏻‍♂️·🙏 셋으로 묶어 한 답에 하나까지만 쓰는 쪽을 권한다. 'ㅎㅎ'는 팀도 5%만 쓰니 넣지 않는다."),
    ("\"~습니다\"를 다시 허락할지",
     "지금 규칙은 \"~습니다\"를 아예 막고, 말투 검사와 테스트도 그렇게 본다. 팀은 문장의 넷 가운데 하나를 \"~습니다\"로 끝낸다.",
     "사과, 감사, 다짐 세 자리에만 허락하는 쪽을 권한다. 말투 검사도 이 세 꼴만 빼고 잡도록 함께 고쳐야 한다."),
    ("비서가 뚝딱을 대신해 사과해도 되는지",
     "비포는 공감만 하고 사과하지 않았다. 애프터는 오류와 보상 장면 두 곳에서 한 번씩 사과했다. 사과는 '뚝딱이 답해 준다'는 느낌을 주지만, 비서가 책임질 수 없는 일에 대한 사과이기도 하다.",
     "뚝딱에서 겪은 오류와 불편에는 한 번 사과하는 쪽을 권한다. 팀도 요금·사용법 질문에는 사과하지 않으니 그런 곳에서는 하지 않는다."),
    ("소통방의 말투와 1:1방의 말투 가운데 어느 쪽에 맞출지",
     "비서와의 대화는 한 분과의 방에 가깝다. 1:1방의 팀은 인사가 적고(18%) \"넵\"이 잦고(32%) 더 짧다. 소통방의 팀은 인사와 사과가 많다.",
     "1:1방을 바탕으로 하되, 새 대화의 첫 답이 불편이나 긴 의견일 때만 소통방처럼 인사로 여는 쪽을 권한다. 목업의 애프터가 이렇게 썼다."),
    ("일반 비서의 일에도 같은 말투를 쓸지",
     "일정, 맛집, 아침 브리핑, 제안 카드도 같은 말투 규칙(VOICE)을 쓴다. 규칙을 고치면 이 답들도 함께 바뀐다.",
     "같은 말투로 가는 쪽을 권한다. 한 비서가 일에 따라 말투가 달라지면 어색하다. 다만 브리핑과 카드의 글이 어떻게 달라지는지는 따로 돌려 봐야 한다."),
    ("선생님이 설정에서 고른 말투와 어떻게 함께 둘지",
     "지금도 선생님이 정한 말투가 기본 규칙보다 앞선다. 예전 기본 말투를 그대로 쓰는 선생님은 새 기본 말투로 자동으로 바뀌게 되어 있다.",
     "이 틀을 그대로 두고 기본 말투만 바꾸는 쪽을 권한다. 말투를 직접 고친 선생님은 건드리지 않고, 손대지 않은 선생님만 새 말투로 옮긴다."),
    ("틀린 입말 표기까지 따라 할지",
     "팀의 답에는 \"거에요\", \"요거\", \"하구\" 같은 표기가 있다. 사람이 급히 쓴 흔적이다.",
     "\"넵\"만 가져오고 틀린 표기는 따라 하지 않는 쪽을 권한다."),
    ("뚝딱 채팅의 말투 규칙과 달라져도 되는지",
     "비서의 말투 규칙은 뚝딱 채팅(조교·고객센터)이 함께 보는 규칙 파일의 2026-11-13 수정본을 옮겨 적은 것이다. 비서만 고치면 두 곳의 말투가 달라진다.",
     "먼저 비서에서 해 보고, 결과가 좋으면 뚝딱 채팅의 규칙도 같이 고칠지 정하는 쪽을 권한다."),
]

GAPS = [
    "장면 2와 5에서 비서는 \"개발팀에 전달할 수 없다\"고 말한다. 팀의 답은 \"반영해 볼게요\"다. 비서에게 의견을 팀에 넘기는 길이 없는 한, 말투를 바꿔도 이 답은 팀의 답처럼 들리지 않는다.",
    "장면 3에서 팀은 환불 기한(7일)과 신청하는 곳을 알려 줬다. 비서는 웹에서 찾지 못해 모른다고 했다.",
    "장면 4에서 팀은 '+ 문제 추가하기' 버튼의 위치를 알려 줬다. 비서는 뚝딱 화면의 버튼 위치를 모른다.",
    "장면 7에서 팀은 선생님 대신 동형모의고사를 만들어 보냈다. 비서는 기출이 없어 시작하지 못했다(흉내 계정의 상태 때문이기도 하다).",
]

# ---------------------------------------------------------------- 그리기

E = html.escape


def bubbles(text: str, split: bool) -> str:
    """말풍선. 비서의 답은 빈 줄로 나눈 문단이 말풍선 하나씩이다(앱이 그렇게 보여 준다). 팀의 답은 보낸 그대로 하나다."""
    parts = [p for p in re.split(r"\n\s*\n", text.strip())] if split else [text.strip()]
    return "".join(f'<p class="bubble">{E(p).replace(chr(10), "<br>")}</p>' for p in parts)


def scene_html(i: int, s: dict) -> str:
    team = (f'<div class="col team"><h4>팀이 실제로 한 답 <span>카카오톡 원문</span></h4><div class="chat">{bubbles(s["team"], False)}</div></div>'
            if s["team"] else '<div class="col team none"><h4>팀이 실제로 한 답 <span>없음</span></h4><p class="empty">케이스 파일에 없는 일이다. 팀의 답이 없어 견줄 원문이 없다.</p></div>')
    did = "".join(f"<li>{E(d)}</li>" for d in s["did"])
    return f"""
<section class="scene" id="scene-{i}">
  <header><span class="num">장면 {i}</span><h3>{E(s['kind'])}</h3><p class="meta">{E(s['title'])} <span>{E(s['meta'])}</span></p></header>
  <div class="said"><span class="who">선생님의 말</span><p class="bubble">{E(s['teacher']).replace(chr(10), '<br>')}</p></div>
  {f'<p class="scope">{E(s["scope"])}</p>' if s['scope'] else ''}
  <div class="cols">
    {team}
    <div class="col before"><h4>비포 <span>지금 비서가 실제로 한 답</span></h4><div class="chat">{bubbles(s['before'], True)}</div><ul class="did">{did}</ul></div>
    <div class="col after"><h4>애프터 <span>같은 내용을 팀의 말투로</span></h4><div class="chat">{bubbles(s['after'], True)}</div><ul class="did">{did}</ul></div>
  </div>
  <dl class="notes">
    <div><dt>그대로 둔 것</dt><dd>{E(s['kept'])}</dd></div>
    <div><dt>말투에서 바꾼 것</dt><dd>{E(s['changed'])}</dd></div>
    <div><dt>팀의 답에서 옮기지 않은 것</dt><dd>{E(s['dropped'])}</dd></div>
  </dl>
</section>"""


RULE = {"same": ("지금 규칙과 같은 방향", "ok"), "differ": ("지금 규칙과 다름", "warn"), "none": ("지금은 규칙이 없음", "idle")}


def feature_html(i: int, f: dict) -> str:
    label, cls = RULE[f["rule"]]
    quotes = "".join(f'<li><q>{E(q)}</q><span class="cid">{cid}</span></li>' for cid, q in f["quotes"])
    return f"""
<article class="feature">
  <h3><span class="fnum">{i}</span>{E(f['name'])}</h3>
  <p class="how">{E(f['how'])}</p>
  <ul class="quotes">{quotes}</ul>
  <p class="now"><span class="pill {cls}">{label}</span>{E(f['now'])}</p>
</article>"""


keys = list(next(iter(COUNTS.values())).keys())
count_rows = "".join(f"<tr><th>{E(k)}</th>" + "".join(f"<td>{COUNTS[c][k]}</td>" for c in COUNTS) + "</tr>" for k in keys)
room_rows = "".join(f"<tr><th>{E(a)}</th><td>{E(b)}</td><td>{E(c)}</td></tr>" for a, b, c in ROOM_DIFF)
draft_html = "".join(f"""
<article class="draft"><h3>{E(name)} <span>{E(where)}</span></h3>
  <div class="pair"><div><h5>지금</h5><p>{E(now)}</p></div><div class="to"><h5>고칠 초안</h5><p>{E(new)}</p></div></div></article>""" for name, where, now, new in DRAFT)
decide_html = "".join(f"<li><h3>{E(q)}</h3><p>{E(why)}</p><p class=\"rec\"><b>권하는 쪽</b> {E(rec)}</p></li>" for q, why, rec in DECIDE)
gaps_html = "".join(f"<li>{E(g)}</li>" for g in GAPS)
toc = "".join(f'<a href="#scene-{i}">{i}. {E(s["kind"])}</a>' for i, s in enumerate(SCENES, 1))

PAGE = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>뚝딱비서 말투 목업</title>
<meta name="claude:search" content="선생님용 비서가 답하는 말투를 팀이 카카오톡에서 써 온 말투에 맞추기 전에 보는 비포·애프터 목업이다. 팀의 답 238개 케이스에서 센 말투의 특징 14가지와, 장면 8개에 대해 팀의 답 원문, 지금 비서의 답, 팀의 말투로 다시 쓴 답을 말풍선으로 나란히 보여 준다. 끝에 지시문을 고칠 초안과 정해야 할 것이 있다.">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/dist/web/static/pretendard.min.css">
<style>
:root {{
  /* 배치: 한 단으로 읽는 글 + 장면마다 세 칸(팀, 비포, 애프터). 칸의 바탕색이 누구의 말인지 알려 준다. */
  --paper: #f3f5f4; --card: #ffffff; --ink: #1b2422; --muted: #5d6a66; --line: #d9dfdc;
  --kakao: #b9cbdb; --kakao-ink: #22313f; --mine: #fbe54d;
  --before: #e6e9e8; --after: #d7efe2; --accent: #1f8a5b; --accent-ink: #0f5a39;
  --warn: #b4540a; --warn-bg: #fdeede; --ok-bg: #dff1e7; --idle-bg: #e7eaf0; --idle: #4a5568;
  --body: "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", system-ui, sans-serif;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
    --paper: #151a19; --card: #1e2523; --ink: #e8eeeb; --muted: #9aa8a3; --line: #323c39;
    --kakao: #2c3a47; --kakao-ink: #e6edf3; --mine: #d9c22f;
    --before: #2a302f; --after: #1d3a2d; --accent: #5bc592; --accent-ink: #a5e3c4;
    --warn: #f0a765; --warn-bg: #3b2a18; --ok-bg: #1d3a2d; --idle-bg: #2a303a; --idle: #b3bfd1;
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --paper: #151a19; --card: #1e2523; --ink: #e8eeeb; --muted: #9aa8a3; --line: #323c39;
  --kakao: #2c3a47; --kakao-ink: #e6edf3; --mine: #d9c22f;
  --before: #2a302f; --after: #1d3a2d; --accent: #5bc592; --accent-ink: #a5e3c4;
  --warn: #f0a765; --warn-bg: #3b2a18; --ok-bg: #1d3a2d; --idle-bg: #2a303a; --idle: #b3bfd1;
}}
* {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; }}
body {{ margin: 0; background: var(--paper); color: var(--ink); font: 16px/1.65 var(--body); word-break: keep-all; overflow-wrap: anywhere; }}
main {{ max-width: 1180px; margin: 0 auto; padding: 40px 20px 80px; display: flex; flex-direction: column; gap: 56px; }}
h1, h2, h3, h4, h5, p, ul, ol, dl, dd {{ margin: 0; }}
h1 {{ font-size: 34px; line-height: 1.25; letter-spacing: -0.02em; text-wrap: balance; }}
h2 {{ font-size: 24px; line-height: 1.3; letter-spacing: -0.01em; text-wrap: balance; }}
h3 {{ font-size: 17px; line-height: 1.4; }}
.lead {{ max-width: 46em; color: var(--ink); font-size: 17px; }}
.sub {{ max-width: 46em; color: var(--muted); }}
.intro {{ display: flex; flex-direction: column; gap: 14px; }}
.block {{ display: flex; flex-direction: column; gap: 20px; }}
.facts {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }}
.facts div {{ background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }}
.facts b {{ display: block; font-size: 22px; font-variant-numeric: tabular-nums; }}
.facts span {{ color: var(--muted); font-size: 14px; }}
.toc {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.toc a {{ color: var(--accent-ink); background: var(--card); border: 1px solid var(--line); border-radius: 999px; padding: 4px 12px; font-size: 14px; text-decoration: none; }}
.toc a:focus-visible, .toc a:hover {{ outline: 2px solid var(--accent); outline-offset: 2px; }}

.features {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }}
.feature {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 18px; display: flex; flex-direction: column; gap: 10px; }}
.feature h3 {{ display: flex; gap: 10px; align-items: baseline; }}
.fnum {{ color: var(--accent); font-variant-numeric: tabular-nums; font-size: 14px; min-width: 1.4em; }}
.how {{ font-size: 14.5px; color: var(--ink); }}
.quotes {{ list-style: none; padding: 0; display: flex; flex-direction: column; gap: 6px; }}
.quotes li {{ background: var(--kakao); color: var(--kakao-ink); border-radius: 10px; padding: 7px 11px; font-size: 14px; display: flex; gap: 10px; justify-content: space-between; align-items: baseline; }}
.quotes q {{ quotes: none; }}
.cid {{ font-size: 12px; opacity: .75; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.now {{ font-size: 13.5px; color: var(--muted); margin-top: auto; }}
.pill {{ display: inline-block; font-size: 12px; font-weight: 600; border-radius: 999px; padding: 1px 9px; margin-right: 8px; }}
.pill.ok {{ background: var(--ok-bg); color: var(--accent-ink); }}
.pill.warn {{ background: var(--warn-bg); color: var(--warn); }}
.pill.idle {{ background: var(--idle-bg); color: var(--idle); }}

.tablewrap {{ overflow-x: auto; background: var(--card); border: 1px solid var(--line); border-radius: 12px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 14.5px; }}
th, td {{ text-align: left; padding: 9px 14px; border-bottom: 1px solid var(--line); vertical-align: top; }}
thead th {{ color: var(--muted); font-weight: 600; font-size: 13px; }}
tbody tr:last-child th, tbody tr:last-child td {{ border-bottom: 0; }}
tbody th {{ font-weight: 600; white-space: nowrap; }}
td {{ font-variant-numeric: tabular-nums; }}

.scene {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 22px; display: flex; flex-direction: column; gap: 16px; scroll-margin-top: 16px; }}
.scene header {{ display: grid; grid-template-columns: auto 1fr; column-gap: 12px; row-gap: 2px; align-items: baseline; }}
.num {{ color: var(--accent); font-weight: 700; font-size: 14px; }}
.scene header h3 {{ font-size: 20px; }}
.meta {{ grid-column: 2; color: var(--ink); font-size: 14.5px; }}
.meta span {{ color: var(--muted); margin-left: 8px; font-size: 13px; }}
.said {{ display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }}
.who {{ font-size: 12px; color: var(--muted); }}
.bubble {{ border-radius: 14px; padding: 9px 13px; font-size: 15px; line-height: 1.6; max-width: 100%; }}
.said .bubble {{ background: var(--mine); color: #2a2400; max-width: min(46em, 92%); border-top-right-radius: 4px; }}
.scope {{ font-size: 13px; color: var(--muted); text-align: right; }}
.cols {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; align-items: start; }}
.col {{ border-radius: 12px; padding: 12px; display: flex; flex-direction: column; gap: 10px; }}
.col h4 {{ font-size: 14px; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }}
.col h4 span {{ font-weight: 400; font-size: 12.5px; opacity: .8; }}
.chat {{ display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }}
.col .bubble {{ background: var(--card); color: var(--ink); border-top-left-radius: 4px; box-shadow: 0 1px 0 rgba(0,0,0,.06); }}
.team {{ background: var(--kakao); color: var(--kakao-ink); }}
.before {{ background: var(--before); }}
.after {{ background: var(--after); outline: 2px solid var(--accent); outline-offset: -2px; }}
.after h4 {{ color: var(--accent-ink); }}
.empty {{ font-size: 13.5px; opacity: .85; }}
.did {{ list-style: none; padding: 0; display: flex; flex-direction: column; gap: 3px; font-size: 12.5px; color: var(--muted); }}
.did li::before {{ content: "한 일  "; font-weight: 600; }}
.did li + li::before {{ content: "카드  "; }}
.notes {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; font-size: 13.5px; }}
.notes dt {{ font-weight: 700; font-size: 12.5px; color: var(--muted); margin-bottom: 2px; }}
.scenes {{ display: flex; flex-direction: column; gap: 22px; }}

.drafts {{ display: flex; flex-direction: column; gap: 12px; }}
.draft {{ background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; }}
.draft h3 span {{ font-weight: 400; font-size: 13px; color: var(--muted); margin-left: 8px; }}
.pair {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; font-size: 14px; }}
.pair > div {{ background: var(--before); border-radius: 10px; padding: 10px 12px; }}
.pair > .to {{ background: var(--after); }}
.pair h5 {{ font-size: 12px; color: var(--muted); margin-bottom: 3px; }}
.decide {{ list-style: none; padding: 0; counter-reset: d; display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 12px; }}
.decide li {{ counter-increment: d; background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; font-size: 14.5px; }}
.decide h3::before {{ content: counter(d) ". "; color: var(--accent); }}
.rec {{ background: var(--after); border-radius: 8px; padding: 8px 10px; margin-top: auto; }}
.rec b {{ color: var(--accent-ink); margin-right: 6px; font-size: 13px; }}
.plain {{ padding-left: 1.2em; max-width: 52em; display: flex; flex-direction: column; gap: 6px; }}
footer {{ color: var(--muted); font-size: 13.5px; max-width: 60em; display: flex; flex-direction: column; gap: 6px; }}
code {{ font-family: ui-monospace, "SF Mono", Menlo, monospace; font-size: .92em; }}
@media (max-width: 900px) {{
  .cols, .notes, .pair {{ grid-template-columns: 1fr; }}
  h1 {{ font-size: 27px; }}
}}
</style>
</head>
<body>
<main>
  <section class="intro">
    <h1>뚝딱비서의 말투를 팀의 카카오톡 말투에 맞추면 이렇게 달라진다</h1>
    <p class="lead">지금 비서의 답은 내용은 맞아도 뚝딱팀이 카카오톡에서 답하던 느낌과 다르다. 이 페이지는 코드를 고치기 전에 보는 목업이다. 선생님의 말 하나에 대해 팀이 실제로 한 답, 지금 비서가 한 답(비포), 같은 내용을 팀의 말투로 다시 쓴 답(애프터)을 나란히 놓았다.</p>
    <p class="sub">애프터에서는 말투만 바꿨다. 비서가 한 일, 알려 준 사실, 띄운 카드는 비포와 같다. 인사, 고마움, 사과, 공감하는 말은 말투로 보고 바꿨다. 팀의 답에 있는 약속 가운데 사람만 지킬 수 있는 것(환불해 드릴게요, 고쳐 둘게요)은 옮기지 않았다.</p>
    <div class="facts">
      <div><b>238개</b><span>팀의 답을 읽은 케이스. 팀이 한 답은 모두 {ALL}개다(소통방 {len(G)}, 1:1방 {len(D)})</span></div>
      <div><b>8개</b><span>목업의 장면. 7개는 케이스에서 골랐고 1개는 지어 썼다</span></div>
      <div><b>{TURN_CALLS + SIDE_CALLS}번</b><span>비포를 얻느라 실제 모델을 부른 횟수. 대화 모델 {TURN_CALLS}번, 웹 조회 담당 {SIDE_CALLS}번</span></div>
      <div><b>{E(BEFORE['model'].split(' ')[0])}</b><span>비포를 낸 대화 모델. 장면마다 한 번씩 돌렸다</span></div>
    </div>
    <p class="sub">소통방은 선생님 여러 분과 팀이 함께 있는 오픈채팅방이고, 1:1방은 선생님 한 분과 팀이 있는 방이다. 케이스는 소통방이 198개, 1:1방이 40개다.</p>
  </section>

  <section class="block" id="features">
    <h2>1. 팀의 말투에서 뽑은 특징 14가지</h2>
    <p class="sub">팀이 한 답 {ALL}개를 세어 얻은 숫자다. 푸른 말풍선은 팀의 답에서 그대로 가져온 인용이고, 오른쪽의 번호는 케이스 id다. 맨 아래 줄은 지금 비서의 말투 규칙과 견준 것이다.</p>
    <div class="features">{''.join(feature_html(i, f) for i, f in enumerate(FEATURES, 1))}</div>
    <h3>방에 따라 다른 점</h3>
    <div class="tablewrap"><table><thead><tr><th></th><th>소통방 (팀의 답 {len(G)}개)</th><th>1:1방 (팀의 답 {len(D)}개)</th></tr></thead><tbody>{room_rows}</tbody></table></div>
    <p class="sub">1:1방의 팀은 인사와 사과를 줄이고 "넵"으로 받아 바로 본론을 말한다. 소통방에서는 여러 선생님이 보는 자리라 인사하고, 자기를 밝히고, 계정은 개인 메시지로 묻는다. 비서와의 대화는 1:1방에 가깝다.</p>
  </section>

  <section class="block" id="scenes">
    <h2>2. 장면 8개의 비포와 애프터</h2>
    <p class="sub">노란 말풍선이 선생님의 말이다. 왼쪽 칸은 팀이 카카오톡에서 실제로 한 답, 가운데 칸은 지금 비서가 같은 말을 듣고 실제로 한 답, 오른쪽 칸은 그 답을 팀의 말투로 다시 쓴 것이다. 비서의 답은 앱에서처럼 문단마다 말풍선 하나로 그렸다.</p>
    <nav class="toc" aria-label="장면 목록">{toc}</nav>
    <div class="scenes">{''.join(scene_html(i, s) for i, s in enumerate(SCENES, 1))}</div>
  </section>

  <section class="block" id="diff">
    <h2>3. 비포와 애프터의 차이</h2>
    <ul class="plain">
      <li>여는 말이 달라진다. 비포는 8개 모두 "선생님, "으로 시작한다. 애프터는 "안녕하세요 선생님"이나 "넵 선생님!", "앗 선생님", "오"로 연다.</li>
      <li>문장 끝이 달라진다. 비포에는 느낌표, ":)", "ㅠ", 이모지가 하나도 없다. 애프터는 받는 말과 다짐에 느낌표를, 안내 끝에 ":)"를, 못 한다는 문장 끝에 "ㅠ"를 붙인다.</li>
      <li>못 하는 일을 말하는 법이 달라진다. 비포는 "~할 수는 없어요", "전달하지는 못해요"라고 잘라 말한다. 애프터는 "제가 여기서 바로 해 드릴 수가 없어요ㅠ"라고 말하고 되는 길을 이어 붙인다. 못 한다는 사실과 다음 걸음은 그대로다.</li>
      <li>사과가 생긴다. 비포는 공감만 한다("불편하시겠어요"). 애프터는 오류와 보상 장면에서 한 번씩 사과한다.</li>
      <li>번호가 없어진다. 비포는 선생님이 "1) 2)"로 물으면 같은 번호로 답한다. 애프터는 문단으로 잇는다.</li>
      <li>길이는 조금 늘어난다. 인사와 사과가 붙기 때문이다. 팀의 답은 비포보다도 훨씬 짧다. 팀은 "확인해보겠습니다", "반영해 볼게요" 한 줄로 끝낼 수 있지만, 비서는 못 한다는 사실과 다음 걸음을 말해야 하기 때문이다.</li>
    </ul>
    <div class="tablewrap"><table><thead><tr><th>장면의 답에서 센 것</th>{''.join(f'<th>{E(c)}</th>' for c in COUNTS)}</tr></thead><tbody>{count_rows}</tbody></table></div>
    <h3>말투를 바꿔도 남는 차이</h3>
    <p class="sub">아래는 말투가 아니라 비서가 아는 것과 할 수 있는 것의 차이다. 이번 목업에서는 손대지 않았다. 다음 단계에서 238개를 돌릴 때 따로 세어야 한다.</p>
    <ul class="plain">{gaps_html}</ul>
  </section>

  <section class="block" id="draft">
    <h2>4. 지시문을 고칠 초안</h2>
    <p class="sub">아직 고치지 않았다. 비서의 말투는 <code>backend/app/voice.py</code>의 기본 말투 한 줄(<code>DEFAULT_TONE</code>)과 말투 규칙(<code>VOICE</code>)이 정한다. 말투 규칙은 대화, 아침 브리핑, 제안 카드, 조사 결과의 한마디가 함께 쓴다. 왼쪽이 지금 글이고 오른쪽이 고칠 초안이다.</p>
    <div class="drafts">{draft_html}</div>
    <ul class="plain">
      <li>말투 검사(<code>voice.problems</code>)는 "~습니다" 문장과 "ㅎㅎ", 이모지 세 개 이상을 잘못으로 센다. 규칙을 고치면 이 검사와 그 테스트를 함께 고쳐야 한다. 허락한 세 꼴만 빼고 잡도록 바꾸고, 느낌표와 이모티콘의 개수 검사를 더한다.</li>
      <li>지금의 기본 말투를 예전 기본 말투 목록(<code>OLD_DEFAULT_TONES</code>)에 넣어야, 말투에 손대지 않은 선생님의 설정이 새 기본 말투로 옮겨진다.</li>
      <li>규칙에 든 예문("내일 15시에 치과 넣었어요.")도 새 말투로 고쳐 써야 한다. 모델은 규칙보다 예문을 더 따른다.</li>
      <li>지시문을 고친 뒤에는 회귀 평가를 돌려야 한다. 실제 모델을 크게 부르는 일이라 먼저 승인을 받는다.</li>
    </ul>
  </section>

  <section class="block" id="decide">
    <h2>5. 정해야 할 것</h2>
    <ol class="decide">{decide_html}</ol>
  </section>

  <footer>
    <p>팀의 답과 선생님의 말은 PR #44(브랜치 <code>eval/teacher-chat-cases</code>)의 <code>backend/evals/data/teacher_chat_cases.json</code>에서 가져왔다. 이름과 학교는 그 파일에서 이미 [선생님], [학교]로 바뀌어 있다.</p>
    <p>비포는 2026-12-08에 <code>origin/main</code>(3d2998f)의 비서를 뚝딱 흉내 서버에 이어 놓고 장면마다 한 번씩 돌려 받았다. 기본 말투 그대로이고, 실제 뚝딱 계정은 쓰지 않았다. 모델을 부른 횟수는 서버의 턴 기록에 적힌 수다. 채점 모델은 부르지 않았다.</p>
    <p>여러 번 이어진 대화는 선생님의 첫 말만 보냈다. 장면 8은 케이스 파일에 없는 일이라 선생님의 말을 지어 썼다.</p>
  </footer>
</main>
</body>
</html>
"""
(HERE / "index.html").write_text(PAGE, encoding="utf-8")
print("index.html", len(PAGE))
for name, c in COUNTS.items():
    print(name, c)
