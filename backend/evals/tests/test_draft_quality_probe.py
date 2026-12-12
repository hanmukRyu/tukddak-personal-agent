"""대화에 쓴 시험지를 재는 스크립트(evals/draft_quality_probe.py)에서 모델 없이 도는 부분."""

from evals import draft_quality_probe as dq

TEXT = "1. 글의 주제로 가장 알맞은 것은? (- ① 바다의 플라스틱 문제; - ② 재사용 병의 값; 정답 ①. 글 전체가 플라스틱 문제를 다뤄요.)"


PASSAGE = "Plastic waste harms sea animals. It's a problem we made, and we can fix it. We can use fewer bottles and bring our own bags."
CARD = {"title": "환경 보호 시험지", "summary": "객관식 2문항", "blocks": [
    {"type": "note", "text": "[지문] " + PASSAGE},
    {"type": "rows", "numbered": True, "items": [
        {"title": "글의 주제", "sub": "글의 주제로 가장 알맞은 것은?", "detail": [{"type": "list", "items": [
            {"title": "① 바다의 플라스틱 문제"}, {"title": "② 재사용 병의 값"}, {"title": "③ 바다의 넓이"}, {"title": "정답 ①. 글 전체가 플라스틱 문제를 다뤄요."}]}]},
        {"title": "빈칸에 들어갈 말은?", "sub": "문맥: Plastic waste ______ sea animals.", "detail": [
            {"type": "note", "text": "① harms ② helps ③ feeds"}, {"type": "note", "text": "정답 ①"}]}]}]}
Q1 = {"no": 1, "passage": PASSAGE, "instruction": "글의 주제로 가장 알맞은 것은?", "extra": "", "choices": ["바다의 플라스틱 문제", "재사용 병의 값", "바다의 넓이"]}
FULL1 = {**Q1, "instruction": "글의 주제 · 글의 주제로 가장 알맞은 것은?"}      # 제목 칸까지 옮긴 것
Q2 = {"no": 2, "passage": PASSAGE, "instruction": "빈칸에 들어갈 말은?", "extra": "Plastic waste ______ sea animals.", "choices": ["harms", "helps", "feeds"]}


def test_a_question_copied_as_written_is_kept():
    assert dq.faithful(Q2, CARD)
    assert dq.faithful({**Q1, "instruction": "글의 주제: 글의  주제로 가장 알맞은 것은"}, CARD)      # 띄어쓰기와 문장 부호는 보지 않는다
    assert dq.faithful({**Q1, "instruction": "글의 주제 · 글의 주제로 가장 알맞은 것은?"}, CARD)      # 제목 칸과 아랫줄을 이어 적은 것이 그 문항의 글 전부다
    assert not dq.faithful(Q1, CARD)      # 아랫줄만 옮기면 제목 칸을 빠뜨린 것이다(리뷰 #85). "일치하지 않는 것은?" + "한 개를 고르시오." 같은 카드에서는 뜻이 바뀐다
    assert dq.faithful({**Q2, "extra": "문맥: Plastic waste ______ sea animals."}, CARD)      # 문장 앞의 이름표("문맥")는 넣어도 빼도 된다
    assert dq.match(FULL1, CARD) == 1 and dq.match(Q2, CARD) == 2      # 몇 번째 문항인지는 카드에서 센다


def test_a_question_copied_differently_is_not_measured():
    """옮겨 적다가 달라진 문항을 재면 카드의 문항을 잰 것이 아니다. 리뷰(#85)에서 하나씩 재현한 경우들."""
    assert not dq.faithful({**FULL1, "choices": FULL1["choices"][:2] + ["바다의 크기"]}, CARD)      # 선지를 고쳐 적었다
    assert not dq.faithful({**FULL1, "choices": [FULL1["choices"][1], FULL1["choices"][0], FULL1["choices"][2]]}, CARD)      # 선지의 순서를 바꿨다. 정답표의 번호가 다른 선지를 가리킨다
    assert not dq.faithful({**FULL1, "choices": FULL1["choices"][:2]}, CARD)      # 선지를 빠뜨렸다
    assert not dq.faithful({**FULL1, "choices": FULL1["choices"][:1] + ["재사용 병의"]}, CARD)      # 선지를 잘라 적고 그 뒤를 빠뜨렸다
    assert not dq.faithful({**FULL1, "choices": []}, CARD)
    assert not dq.faithful({**FULL1, "passage": PASSAGE.replace("harms", "helps")}, CARD)      # 지문을 고쳐 적었다
    assert not dq.faithful({**FULL1, "passage": "Plastic waste harms sea animals."}, CARD)      # 지문의 첫 문장만 옮겼다
    assert not dq.faithful({**FULL1, "passage": PASSAGE.replace("It's", "Its")}, CARD)      # 아포스트로피를 뺐다(리뷰 #85). 어법 문항이면 답이 바뀐다
    assert not dq.faithful({**FULL1, "passage": PASSAGE.replace("We can", "we can")}, CARD)
    assert not dq.faithful({**Q2, "extra": "Plastic waste sea animals."}, CARD)      # 빈칸을 뺐다
    assert dq.faithful({**Q2, "extra": "Plastic waste ___ sea animals"}, CARD)      # 밑줄의 길이와 맺는 부호는 보지 않는다
    assert not dq.faithful({**Q2, "passage": "Plastic waste ______ sea animals."}, CARD)      # 카드의 다른 문장을 지문 자리에 넣었다
    two = {"title": "t", "blocks": [{"type": "note", "text": PASSAGE}, {"type": "note", "text": "1. 주제는? ① 가 ② 나"},
                                    {"type": "note", "text": PASSAGE.replace("harms", "helps")}, {"type": "note", "text": "2. 주제는? ① 다 ② 라"}]}
    second = {"no": 2, "passage": PASSAGE.replace("harms", "helps"), "instruction": "주제는?", "extra": "", "choices": ["다", "라"]}
    assert dq.faithful(second, two) and not dq.faithful({**second, "passage": PASSAGE}, two)      # 지문이 문항마다 있으면 그 문항 앞의 지문이어야 한다
    para = PASSAGE + "\n\n" + PASSAGE.replace("harms", "feeds")      # 문단이 둘인 지문
    long = {"title": "t", "blocks": [{"type": "note", "text": "[지문]\n" + para}, {"type": "note", "text": "1. 주제는? ① 가 ② 나"}]}
    whole = {"no": 1, "passage": para, "instruction": "주제는?", "extra": "", "choices": ["가", "나"]}
    assert dq.faithful(whole, long)
    assert not dq.faithful({**whole, "passage": PASSAGE.replace("harms", "feeds")}, long)      # 뒤 문단만 옮겼다(리뷰 #85)
    assert not dq.faithful({**whole, "passage": PASSAGE}, long)
    assert not dq.faithful({**FULL1, "passage": ""}, CARD)
    assert not dq.faithful({**FULL1, "extra": "Plastic ____ the sea."}, CARD)      # 카드에 없는 문장을 보탰다
    assert not dq.faithful({**Q2, "extra": ""}, CARD)      # 빈칸이 든 문장을 빠뜨렸다
    assert not dq.faithful({**Q2, "extra": "Plastic waste ______ animals."}, CARD)
    assert not dq.faithful({**Q2, "instruction": "들어갈 말은?"}, CARD)      # 발문의 앞을 잘랐다
    assert not dq.faithful({**Q2, "choices": FULL1["choices"]}, CARD)      # 다른 문항의 선지를 붙였다
    assert not dq.faithful({**FULL1, "no": 2}, CARD) and not dq.faithful({**Q2, "no": 1}, CARD)      # 문항 번호를 바꿔 적었다. 다른 문항의 정답과 견주게 된다
    assert not dq.faithful({**FULL1, "passage": PASSAGE[len("Plastic "):]}, CARD)      # 지문의 첫 낱말을 뺐다. 이름표가 아닌 글자는 한 글자도 빼지 않는다
    assert not dq.faithful({**Q2, "extra": "waste ______ sea animals."}, CARD)
    numbered = {"title": "t", "blocks": [{"type": "note", "text": PASSAGE}, {"type": "list", "items": [
        {"title": "1. 2050년에 일어날 일은?", "text": "① 가 ② 나"}, {"title": "2. 글의 주제는?", "text": "① 다 ② 라"}]}]}
    assert dq.match({"passage": PASSAGE, "instruction": "2050년에 일어날 일은?", "extra": "", "choices": ["가", "나"]}, numbered) == 1
    assert dq.match({"passage": PASSAGE, "instruction": "050년에 일어날 일은?", "extra": "", "choices": ["가", "나"]}, numbered) is None      # 문항 번호가 아닌 숫자는 빼지 않는다
    assert dq.match({"passage": PASSAGE, "instruction": "글의 주제는?", "extra": "", "choices": ["다", "라"]}, numbered) == 2
    century = {"title": "t", "blocks": [{"type": "note", "text": PASSAGE}, {"type": "list", "items": [{"title": "100년 뒤에 일어날 일은?", "text": "① 가 ② 나"}]}]}
    assert dq.match({"passage": PASSAGE, "instruction": "100년 뒤에 일어날 일은?", "extra": "", "choices": ["가", "나"]}, century) == 1
    assert dq.match({"passage": PASSAGE, "instruction": "00년 뒤에 일어날 일은?", "extra": "", "choices": ["가", "나"]}, century) is None      # 문항 번호와 같은 숫자로 시작하는 발문(리뷰 #85)
    ending = PASSAGE + "\n\nHowever, the author rejects this claim."      # 긴 문단 뒤에 짧은 문단이 붙은 지문(리뷰 #85)
    short = {"title": "t", "blocks": [{"type": "note", "text": ending}, {"type": "note", "text": "1. 주제는? ① 가 ② 나"}]}
    assert dq.match({"passage": ending, "instruction": "주제는?", "extra": "", "choices": ["가", "나"]}, short) == 1
    assert dq.match({"passage": PASSAGE, "instruction": "주제는?", "extra": "", "choices": ["가", "나"]}, short) is None


def test_a_card_is_read_field_by_field():
    assert dq.atoms(CARD)[:6] == ["@환경보호시험지", "@객관식2문항", "@지문", dq._flat(PASSAGE), "글의주제", "글의주제로가장알맞은것은"]
    assert dq.atoms(CARD)[6:11] == ["①바다의플라스틱문제", "②재사용병의값", "③바다의넓이", "정답", "①글전체가플라스틱문제를다뤄요"]
    assert dq.atoms({"title": "t", "blocks": [{"type": "note", "text": "이름: ____\n\n" + PASSAGE}]}) == ["@t", "이름_", dq._flat(PASSAGE)]      # 줄바꿈에서도 끊는다


def test_cards_are_picked_evenly_across_scenes_and_in_a_fixed_order():
    found = [{"scene": s, "text": f"{s}{i}"} for s in ("b", "a") for i in range(3)]
    assert [c["text"] for c in dq.spread(found, 4)] == ["a0", "b0", "a1", "b1"]
    assert len(dq.spread(found, 10)) == 6


def test_saved_records_hold_cards_to_measure():
    found = dq.cards()
    assert len(found) >= 6 and all("정답" in c["text"] for c in found)
    assert dq.spread(found, 6) == dq.spread(dq.cards(), 6)      # 다시 돌려도 같은 카드를 잰다


def test_a_lesson_plan_adds_up_its_stages_and_not_the_activities_inside():
    card = {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분", "blocks": [
        {"type": "note", "text": "목표: 5분 안에 요지를 말한다."},
        {"type": "rows", "items": [{"title": "도입 · 5분", "detail": [{"type": "note", "text": "사진 보기"}]},
                                   {"title": "전개", "value": "35분", "detail": [{"type": "list", "items": [{"title": "읽기 · 10분"}, {"title": "짝 활동 · 25분"}]}]},
                                   {"title": "정리", "sub": "10분 · 퇴장 카드", "detail": [{"type": "note", "text": "정리"}]}]}]}
    assert dq.plan_minutes(card) == (50, 50)
    assert dq.plan_minutes({"title": "수업 계획안", "blocks": [{"type": "note", "text": "도입 5분"}]}) == (None, None)
    counted = dq.plans()
    assert counted["cards"] >= 20 and counted["read"] == counted["cards"]      # 저장된 계획안은 모두 읽힌다


def test_the_same_question_on_two_cards_is_not_a_duplicate(monkeypatch):
    """카드 두 장은 서로 다른 시험지다. 같은 문항이 두 장에 있어도 겹친 문항으로 보류하지 않고 둘 다 푼다(리뷰 #85)."""
    from app import itemcheck

    q = {"instruction": "글의 주제로 가장 알맞은 것은?", "passage": "Plastic waste harms sea animals.", "choices": ["플라스틱 문제", "병의 값", "바다의 넓이"], "answer": "1", "no": 1}
    monkeypatch.setattr(itemcheck, "_ask", lambda chunk: {no: {"id": str(no), "answer": 1, "also_fits": [], "confidence": "high", "reason": ""} for no, _ in chunk})
    got = dq.measure([[dict(q)], [dict(q)]])
    assert (got["solved"], got["held"]) == (2, [])
    twice = dq.measure([[dict(q), dict(q, no=2)]])      # 한 장 안에서 겹치면 흠이다
    assert [(h["card"], h["no"], h["kind"]) for h in twice["held"]] == [(1, 2, "duplicate")]


def test_the_answer_key_is_read_from_the_card_and_not_from_the_copy():
    """모델이 옮겨 적으며 정답을 고치면 틀린 문항이 맞는 문항으로 세어진다. 정답표는 카드의 글에서 읽는다(리뷰 #85)."""
    assert dq.keys_on_card(TEXT) == {1: 1}
    listed = "1. 주제는? ① 가 ② 나 / 2. 일치하는 것은? ① 다 ② 라 / 정답과 해설: 1번 ② · 주제예요. / - 2번 정답 ①: 일치해요."
    assert dq.keys_on_card(listed) == {1: 2, 2: 1}
    dotted = "1. 주제는? (- ① 가; - ② 나) / 2. 뜻은? (- ① 다; - ② 라) / 정답과 해설 (- 1. ②: 주제예요.; - 2. ①: 뜻이에요.)"
    assert dq.keys_on_card(dotted) == {1: 2, 2: 1}
    inline = "1. 주제는? (- ① 가; - ② 나; 정답 ②. 주제예요.) / 2. 뜻은? (- ① 다; - ② 라; 정답: ① · 뜻이에요.)"
    assert dq.keys_on_card(inline) == {1: 2, 2: 1}
    assert dq.keys_on_card("1. 주제는? ① 가 ② 나") == {}
    for c in dq.cards():      # 저장된 카드는 모두 문항 다섯 개의 정답표가 읽힌다
        assert sorted(dq.card_keys(c["card"])) == [1, 2, 3, 4, 5], c["scene"]
    drawn = {"title": "t", "blocks": [{"type": "list", "numbered": True, "items": [{"title": "① 가"}, {"title": "② 나"}, {"title": "정답 ②"}]}]}
    assert dq.card_keys(drawn) == {1: 2}      # 번호 목록으로 그린 선지("1. ① 가", "2. ② 나")는 정답표가 아니다(리뷰 #85)


def test_the_saved_measurement_still_stands_under_the_rules_as_they_are_now():
    """저장된 결과에는 모델이 옮겨 적은 문항이 그대로 있다. 받아들이는 규칙을 고친 뒤에도 같은 문항이 받아들여지는지 모델 없이 다시 센다.
    수가 달라지면 저장된 결과는 지금의 규칙으로 잰 것이 아니다. 다시 잰다."""
    import json

    saved = json.loads((dq.ROOT / "evals" / "runs" / "draft-quality" / "result.json").read_text(encoding="utf-8"))
    picked = dq.spread(dq.cards(), len(saved["cards"]))
    assert [(c["label"], c["scene"], c["run"]) for c in picked] == [(c["label"], c["scene"], c["run"]) for c in saved["cards"]]
    kept = changed = no_key = other_key = 0
    for card, questions in zip(picked, saved["copied"]):
        keys = dq.card_keys(card["card"])
        for q in questions:
            if not dq.faithful(q, card["card"]):
                changed += 1
            elif q["no"] not in keys or not 1 <= keys[q["no"]] <= len(q["choices"]):
                no_key += 1
            elif keys[q["no"]] != q["answer"]:
                other_key += 1
            else:
                kept += 1
    assert (kept, changed, no_key, other_key) == (saved["questions"], saved["not_copied_exactly"], saved["no_answer_on_card"], saved["answer_copied_differently"])
    assert saved["solved"] + saved["unsure"] <= saved["questions"] and saved["agree"] <= saved["solved"]
