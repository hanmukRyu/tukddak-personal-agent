"""선생님 대화 케이스(evals/data/teacher_chat_*.json)가 형식에 맞고 기존 하니스의 Scenario 로 불러와지는지 본다.
모델을 부르지 않는다. 원본 대화 파일과의 대조는 evals/teacher_chat_check.py 가 한다(원본은 저장소 밖에 있다)."""

from evals import teacher_chat as tc
from evals.harness import RUBRIC, Say, Scenario


def test_cases_are_well_formed():
    assert tc.validate(tc.load_cases(), tc.load_excluded(), tc.load_set_aside()) == []


def test_eval_cases_hold_only_answers_that_are_still_right():
    cases, aside = tc.load_cases(), tc.load_set_aside()
    assert cases and all(c["status"] == "current" for c in cases)
    assert aside and all(c["status"] in ("outdated", "check") and c["status_note"] for c in aside)
    assert not {c["id"] for c in cases} & {c["id"] for c in aside}


def test_validate_rejects_a_case_in_the_wrong_file():
    cases, aside = tc.load_cases(), tc.load_set_aside()
    assert any("평가 케이스인데" in e for e in tc.validate(cases + aside[:1]))
    assert any("평가에서 뺀 케이스인데" in e for e in tc.validate(cases[1:], None, cases[:1]))


def test_every_case_becomes_a_scenario():
    cases = tc.load_cases()
    made = [tc.to_scenario(c) for c in cases]
    assert len(made) == len(cases) > 0
    assert len({s.id for s in made}) == len(made)
    for s in made:
        assert isinstance(s, Scenario)
        assert s.steps and all(isinstance(step, Say) and step.text.strip() for step in s.steps)
        assert all(k in RUBRIC for k in s.rubric)
        assert "담아야 할 핵심" in s.expect and "뚝딱팀이 실제로 한 답" in s.reference
        assert s.tukddak == {}      # 뚝딱 흉내 서버에 이어진 채로 답한다


def test_teacher_turns_between_answers_are_sent_together():
    case = {"turns": [{"role": "teacher", "text": "가"}, {"role": "teacher", "text": "나"}, {"role": "team", "text": "답"},
                      {"role": "teacher", "text": "다"}, {"role": "team", "text": "답2"}]}
    assert tc.teacher_says(case) == ["가\n나", "다"]
    assert tc.team_answer(case) == "답\n\n답2"


def test_select_by_topic_needs_and_chat():
    everything = tc.select()
    assert len(everything) == len(tc.load_cases())
    for topic in {c["topic"] for c in everything}:
        assert all(c["topic"] == topic for c in tc.select(topic=topic))
    for need in tc.NEEDS:
        assert all(need in c["needs"] for c in tc.select(needs=need))
    for chat in tc.CHATS:
        assert all(c["chat"] == chat for c in tc.select(chat=chat))
    assert len(tc.scenarios()) == len(everything)
    assert not {s.id for s in tc.scenarios()} & {c["id"] for c in tc.load_set_aside()}
