"""뚝딱의 목소리: 기본 이름과 말투, 지시문에 들어가는 규칙, 기계로 가릴 수 있는 말투 규칙(합쇼체·이모티콘·이름 호칭) 검사."""

from app import agent, db, gateway, voice, workflows
from app.agent import run_turn
from tests.conftest import new_thread


def test_checker_catches_formal_endings_emoticons_and_calling_by_name():
    ok = ["내일 15시에 치과 넣었어요.", "토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로 보낼게요.",
          "그 주소가 열리지 않아서 메뉴를 읽지 못했어요. 주소를 다시 보내 주시겠어요?",
          "페이지에 \"예약은 전화로만 받습니다\"라고 적혀 있어요.", "선생님, 좋은 아침이에요. 오늘은 오후에 일정이 두 개 있어요.",
          "시청률은 14.3%까지 올랐어요.\nhttps://example.com/합니다",
          "넵 선생님! 12/16(수) 16:00–17:00에 2학년 학부모 상담 일정 넣어 뒀어요.", "앗, 불편드려서 죄송해요. 바로 확인해 볼게요!",
          "선생님이 \"잘 안 돼요ㅠㅠ :)\"라고 하신 부분부터 볼게요.", "오늘 일정이에요(예: 16:00~17:00).", "회의는 두 번이에요(10:00, 16:)."]
    for text in ok:
        assert voice.problems(text, ("민수",)) == [], text
    bad = {"초대를 준비했습니다.": "합쇼체", "곧 완료됩니다!": "합쇼체", "안내드립니다 :)": "합쇼체", "이대로 진행해도 되겠습니까?": "합쇼체",
           "넣었어요 ㅎㅎ": "ㅋㅋ", "ㅋㅋㅋ 알겠어요": "ㅋㅋ", "민수님, 좋은 아침이에요.": "이름", "김민수 선생님, 확인했어요.": "이름",
           "다 됐어요 🎉": "과장", "넣었어요 📅 ✅ 😀": "이모지", "넣어 뒀어요 ☺️": "이모지", "넣어 뒀어요 :)": "이모티콘",
           "그건 어려워요ㅠ": "이모티콘", "알겠어요^^": "이모티콘", "넣어 뒀어요 :)!": "이모티콘", "좋아요 :), 그럼 넣을게요.": "이모티콘", "불편을 드려 죄송합니다.": "합쇼체", "바로 확인해보겠습니다!": "합쇼체"}
    for text, why in bad.items():
        found = voice.problems(text, ("민수", "김민수"))
        assert found and any(why in f for f in found), (text, found)


def test_talk_sentences_count_what_is_said_and_skip_listed_lines_quotes_and_links():
    """'한 답변은 보통 1~3문장, 길어도 5문장'을 세는 방법(이슈 #66 의 8번). 한 줄에 하나씩 적은 후보·일정 줄, 따옴표 안에 옮긴 말, 링크는 세지 않는다."""
    count = lambda text: len(voice.talk_sentences(text))  # noqa: E731
    assert count("넵 선생님! 12/16(수) 16:00에 학부모 상담 넣어 뒀어요.") == 2
    assert count("시청률은 14.3%까지 올랐어요.") == 1                                   # 소수점은 문장의 끝이 아니다
    assert count("찾아봤어요.\n① 온기정 · 룸 있음. 주차 가능.\n- 12/4(금) 19:00 송년회\n2. 우동집 · 역 앞\n어디로 할까요?") == 2      # 후보 줄은 몇 개든 세지 않는다
    assert count("페이지에 \"예약은 전화로만 받습니다. 방문 전에 확인하세요.\"라고 적혀 있어요.") == 1
    assert count("[공식몰](https://shop.example.com/a.b?c=1)에서 확인했어요. 지금 품절이에요.") == 2
    assert count("넵!\n\n…\n\n- \n") == 1                                             # 낱말이 없는 토막은 문장이 아니다
    assert count("") == 0
    for mark in "-*+•":                                                                  # 리뷰(#81): 마크다운의 다른 글머리표도 후보 줄이다
        assert count(f"찾아봤어요.\n{mark} 온기정 · 룸 있음. 주차 가능.\n{mark} 우동집 · 역 앞.\n어디로 할까요?") == 2, mark
    assert count("**온기정**이 가장 가까워요. 걸어서 5분이에요.") == 2                      # 굵은 글씨로 시작하는 문장은 후보 줄이 아니다
    five = "하나예요. 둘이에요. 셋이에요. 넷이에요. 다섯이에요."
    assert count(five + "\nhttps://example.com/a.b") == 5 and count(five + "\n\"예약은 전화로만 받습니다.\"") == 5      # 리뷰(#81): 링크나 옮긴 말만 있는 줄은 문장이 아니다


def test_checker_counts_sentences_only_when_asked():
    long = "하나예요. 둘이에요. 셋이에요. 넷이에요. 다섯이에요. 여섯이에요."
    assert voice.problems(long) == []                                                   # 기본은 전과 같다. 써 드린 글의 본문에는 문장 수를 묻지 않는다
    assert voice.problems(long, max_sentences=6) == []
    assert voice.problems(long, max_sentences=5) == ["말이 6문장이다(5문장까지)"]
    assert voice.problems("확인했습니다. 둘이에요.", max_sentences=1) == ["합쇼체 문장: 확인했습니다", "말이 2문장이다(1문장까지)"]


def test_default_name_and_tone_are_tukddak_and_old_defaults_move_over():
    assert agent.DEFAULT_NAME == "뚝딱" and "선생님" in agent.DEFAULT_TONE and "해요체" in agent.DEFAULT_TONE
    assert len(agent.DEFAULT_TONE) <= 300            # persona_update 가 저장하는 길이 안에 들어야 설정 화면에서 그대로 보인다
    db.q("update settings set persona_name='모아', persona_tone=:t", t=voice.OLD_DEFAULT_TONES[1])
    agent.migrate_default_tone()
    p = agent.persona()
    assert p["persona_name"] == "뚝딱" and p["persona_tone"] == agent.DEFAULT_TONE


def test_the_tone_before_the_team_tone_moves_over_too():
    """팀의 말투로 바꾸기 직전의 기본 말투("옆자리에서 조용히 …")를 그대로 쓰던 설정도 새 기본 말투로 옮겨진다."""
    before = next(t for t in voice.OLD_DEFAULT_TONES if "이름 대신 '선생님'이라고 한다" in t and t.startswith("옆자리에서"))
    assert before != agent.DEFAULT_TONE and "이모티콘은 쓰지 않는다" in agent.DEFAULT_TONE
    db.q("update settings set persona_tone=:t", t=before)
    agent.migrate_default_tone()
    assert agent.persona()["persona_tone"] == agent.DEFAULT_TONE


def test_name_and_tone_the_user_chose_are_kept():
    db.q("update settings set persona_name='콩이', persona_tone='친구처럼 반말로'")
    try:
        agent.migrate_default_tone()
        p = agent.persona()
        assert p["persona_name"] == "콩이" and p["persona_tone"] == "친구처럼 반말로"
        text, _ = agent.build_instructions()
        assert "당신은 '콩이'이다" in text and "성격과 말투: 친구처럼 반말로" in text
        assert "사용자가 정한 쪽을 따르고" in text     # 사용자가 정한 말투가 기본 목소리보다 앞선다
        assert '반말이나 친구 같은 말투를 정했으면 호칭도 거기에 맞춘다("선생님"이라고 부르지 않는다)' in text
    finally:
        db.q("update settings set persona_name=:n, persona_tone=:t", n=agent.DEFAULT_NAME, t=agent.DEFAULT_TONE)


def test_voice_rules_reach_chat_briefing_and_cards():
    text, _ = agent.build_instructions()
    assert voice.VOICE in text and text.index("# 목소리") < text.index("# 말하는 방식")
    for rule in ('늘 "선생님"', "해요체", '"~습니다"', "ㅋㅋ", "오류나 실패를 알릴 때는 유머를 쓰지 않는다",
                 '"넵"', "이모티콘을 쓰지 않는다", "불편드려서 죄송해요", "내가 지킬 수 없는 약속은 하지 않는다"):
        assert rule in voice.VOICE, rule
    assert '"네!' not in text.split("# 말하는 방식")[1].split("# 한 일과 안 한 일")[0].replace('"네!", "오!", "와!"', "")   # 예전 받는 말이 남아 있지 않다
    assert voice.VOICE in workflows.CARD_INSTRUCTIONS


def test_fixed_lines_the_assistant_shows_follow_the_voice():
    """도구가 만드는 확인 질문, 끝낸 뒤 한 줄, 카드 제목, 한 줄 요약."""
    lines = [s for spec in gateway.REGISTRY.values() for s in (spec.ask, spec.done) if s]
    tid = new_thread()
    calls = [("calendar_add_event", {"summary": "치과", "start": "2030-01-02T15:00:00+09:00", "end": "2030-01-02T16:00:00+09:00"}),
             ("calendar_list", {}), ("memory_remember", {"content": "고수를 못 먹는다", "kind": "preference"}),
             ("note_save", {"title": "장보기", "content": "- 두부\n- 대파"}), ("routine_morning_briefing", {"time_of_day": "08:00"}),
             ("briefing_today", {}), ("note_get", {"note_id": 999}), ("calendar_invite", {"summary": "저녁", "start": "2030-01-03T19:00:00+09:00",
                                                                                           "end": "2030-01-03T21:00:00+09:00", "attendees": ["a@example.com"]})]
    for i, (name, args) in enumerate(calls):
        out, ui = gateway.call(gateway.Ctx(thread_id=tid, call_id=f"c{i}"), name, args)
        assert out["status"] in ("ok", "approval_required", "error"), (name, out)
        lines += [ui.get("summary") or "", (ui.get("card") or {}).get("title") or "", (ui.get("approval") or {}).get("title") or "",
                  (ui.get("approval") or {}).get("done_text") or "", (ui.get("approval") or {}).get("note") or ""]
    assert len([x for x in lines if x]) > 20
    for line in lines:
        assert voice.problems(line) == [], line


def test_replies_in_a_turn_follow_the_voice(clean):
    tid = new_thread()
    said = []
    for text in ("내일 오후 3시에 치과 잡아줘", "토요일 저녁에 친구 초대해서 약속 잡아줘", "안녕"):
        for ev in run_turn(tid, text):
            if ev["type"] == "done":
                said.append(ev.get("text") or "")
    said += [m["content"] for m in db.q("select content from messages where thread_id=:t and role='assistant'", t=tid)]
    assert len(said) >= 3
    for line in said:
        assert voice.problems(line) == [], line
