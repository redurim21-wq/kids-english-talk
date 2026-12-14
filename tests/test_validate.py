"""규칙 검사. 정상 문항 하나를 조금씩 망가뜨려 해당 규칙이 잡아내는지 본다."""

import json

import pytest

from generator import validate as v
from generator.generate_daily import DATA_DIR
from generator.schemas import (
    ConversationDraft,
    QuestionDraft,
    ReadingSetDraft,
    SolveResult,
)


def part5(**changes) -> QuestionDraft:
    data = {
        "no": 1,
        "question": "All visitors must ------- their identification cards at the front desk before entering.",
        "options": ["present", "presents", "presented", "presenting"],
        "answer_index": 0,
        "completed_sentence": "All visitors must present their identification cards at the front desk before entering.",
        "formula": "조동사(must) + R",
        "category": "조동사",
        "translation": "모든 방문객은 들어가기 전에 안내 데스크에서 신분증을 제시해야 합니다.",
        "explanation": "must 뒤에는 동사원형이 온다.",
        "wrong_tip": "presents는 조동사 뒤에 올 수 없다.",
        "vocab": [{"word": "present", "meaning": "제시하다"}, {"word": "visitor", "meaning": "방문객"}],
    }
    return QuestionDraft.model_validate(data | changes)


def conversation(**changes) -> ConversationDraft:
    data = part5().model_dump() | {
        "question": "Are you gonna ------- us for dinner?",
        "options": ["join", "joins", "joined", "joining"],
        "completed_sentence": "Are you gonna join us for dinner?",
        "formula": "Are you gonna + R",
        "explanation": "gonna는 going to의 구어체이고 뒤에 동사원형이 온다.",
        "pattern_id": 7,
        "theme": "family",
        "situation_ko": "가족에게 저녁을 같이 먹을지 묻는 상황",
        "sample_reply": "Sure, I'll be there.",
    }
    return ConversationDraft.model_validate(data | changes)


def joined(errors: list[str]) -> str:
    return "\n".join(errors)


def test_valid_question_passes():
    assert v.check_part5(part5(), "조동사") == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"options": ["present", "presents", "presented"]}, "보기가 4개"),
        ({"options": ["present", "Present ", "presented", "presenting"]}, "중복"),
        ({"options": ["present", "", "presented", "presenting"]}, "빈 보기"),
        ({"answer_index": 4}, "answer_index"),
        ({"answer_index": -1}, "answer_index"),
        ({"answer_index": 1}, "completed_sentence와 다르다"),
        ({"question": "All visitors must present their cards."}, "정확히 1개"),
        ({"question": "All ------- must ------- their cards."}, "정확히 1개"),
        ({"question": "All visitors must ---------- their cards."}, "정확히 1개"),
        ({"explanation": " "}, "explanation"),
        ({"wrong_tip": ""}, "wrong_tip"),
        ({"formula": ""}, "formula"),
        ({"translation": ""}, "translation"),
        ({"vocab": []}, "vocab"),
        ({"vocab": [{"word": "present", "meaning": ""}] * 2}, "빈 단어"),
        ({"formula": "must + Vr"}, "약어"),
        ({"wrong_tip": "(B)는 조동사 뒤에 올 수 없다."}, "번호나 기호"),
        ({"category": "시제"}, "category"),
    ],
)
def test_broken_question_is_rejected(changes, message):
    assert message in joined(v.check_part5(part5(**changes), "조동사"))


@pytest.mark.parametrize(("count", "ok"), [(9, False), (10, True), (18, True), (19, False)])
def test_part5_word_range_allows_two_extra(count, ok):
    tail = " ".join(["word"] * (count - 2))
    q = part5(question=f"We ------- {tail}", completed_sentence=f"We present {tail}")
    assert (v.check_part5(q, "조동사") == []) is ok


def test_completed_sentence_ignores_quote_shape_and_first_letter_case():
    q = part5(
        question="------- don't forget the visitor’s badge when you enter the main office building.",
        options=["please", "pleased", "pleasing", "pleases"],
        completed_sentence="Please don’t forget the visitor's badge when you enter the main office building.",
    )
    assert v.check_common(q) == []


def test_word_count_skips_bare_punctuation():
    assert v.word_count("Check-in – 3 P.M. & free Wi-Fi") == 5


@pytest.mark.parametrize(
    ("pattern_id", "good", "bad"),
    [
        (1, "Do you want me to call her?", "Do you want to call her?"),
        (2, "How come you didn't call?", "How come did you call?"),
        (3, "When did you get home?", "When do you get home?"),
        (4, "Have you ever been to Busan?", "Have you been to Busan?"),
        (5, "Do you know where the car is?", "Do you know how does it work?"),
        (6, "Do you want to eat out?", "Do you want me to eat out?"),
        (7, "Are you gonna come?", "Are you coming?"),
        (8, "How was your trip?", "How is your trip?"),
        (9, "Did you lock the door?", "When did you lock the door?"),
        (10, "Are you still hungry?", "Are you hungry?"),
        (11, "How long does it take you to get there?", "How long did you stay there?"),
    ],
)
def test_pattern_detection(pattern_id, good, bad):
    assert v.has_pattern(pattern_id, good)
    assert not v.has_pattern(pattern_id, bad)


def test_conversation_rules():
    assert v.check_conversation(conversation(), "family", [7]) == []
    assert "theme" in joined(v.check_conversation(conversation(), "work", [7]))
    assert "쓸 수 없다" in joined(v.check_conversation(conversation(), "family", [1, 2]))
    wrong_label = conversation(pattern_id=8)
    assert "패턴" in joined(v.check_conversation(wrong_label, "family", [8]))


def test_slang_needs_standard_form():
    q = conversation(explanation="gonna 뒤에는 동사원형이 온다.")
    assert "표준형" in joined(v.check_conversation(q, "family", [7]))


@pytest.mark.parametrize(
    ("pattern_id", "question", "options", "focus"),
    [
        (1, "Do you want me to ------- the kids up?", ["pick", "drop", "wake", "hang"], "표현"),
        (3, "When did you ------- the room?", ["book", "books", "booked", "booking"], "형태"),
        (8, "How was the ------- this morning?", ["meeting", "meet", "met", "meets"], "형태"),
        (2, "------- you left so early?", ["How come", "Why did", "What time", "How long"], "질문 틀"),
        (2, "How come ------- so early?", ["you left", "did you leave", "you leaving", "left you"], "질문 틀"),
        (5, "Do you know where ------- the paper?", ["they keep", "do they keep", "keep they", "they keeping"], "질문 틀"),
        (8, "How ------- your flight?", ["was", "were", "did", "is"], "질문 틀"),
        (11, "How ------- does it take to get there?", ["long", "far", "many", "often"], "질문 틀"),
    ],
)
def test_focus(pattern_id, question, options, focus):
    q = conversation(
        pattern_id=pattern_id, question=question, options=options, answer_index=0,
        completed_sentence=question.replace("-------", options[0]),
    )
    assert v.has_pattern(pattern_id, q.completed_sentence)
    assert v.check_focus(q, focus) == []
    assert v.check_focus(q, "표현" if focus == "질문 틀" else "질문 틀") != []
    if focus == "형태":
        assert "변화형" in joined(v.check_focus(q, "표현"))


def solved(**changes) -> SolveResult:
    data = {"no": 1, "reason": "근거", "answer_index": 0, "only_one_correct": True}
    return SolveResult.model_validate(data | changes)


def test_check_solution():
    assert v.check_solution(part5(), solved()) == []
    assert "불일치" in joined(v.check_solution(part5(), solved(answer_index=2)))
    assert "불일치" in joined(v.check_solution(part5(), solved(answer_index=9)))
    assert "하나뿐" in joined(v.check_solution(part5(), solved(only_one_correct=False)))
    assert v.check_solution(part5(), None) != []


# ---------------------------------------------------------------- 독해 세트 · 예비 문제


def reserve(name: str) -> list[dict]:
    return json.loads((DATA_DIR / "reserve" / f"{name}.json").read_text(encoding="utf-8"))


def reading_draft(part: str) -> ReadingSetDraft:
    data = reserve(part)[0]
    for no, q in enumerate(data["questions"], 1):
        q["no"] = no
    return ReadingSetDraft.model_validate(data)


@pytest.mark.parametrize("part", ["part6", "part7"])
def test_reserve_reading_sets_pass(part):
    for data in reserve(part):
        for no, q in enumerate(data["questions"], 1):
            q["no"] = no
        draft = ReadingSetDraft.model_validate(data)
        assert v.check_reading_set(draft, part) == []
        for q in draft.questions:
            assert v.check_reading_question(q, part, draft.passage_text) == []


def test_reserve_part5_passes():
    for data in reserve("part5"):
        q = QuestionDraft.model_validate(data | {"no": 1})
        assert v.check_part5(q, q.category) == []


def test_reserve_conversation_passes_and_covers_every_pattern():
    items = [ConversationDraft.model_validate(d | {"no": 1}) for d in reserve("conversation")]
    for q in items:
        assert v.check_conversation(q, q.theme, [q.pattern_id]) == []
    assert {q.pattern_id for q in items} == set(range(1, 12))


def test_reading_set_structure_errors():
    draft = reading_draft("part6")
    draft.passage_text = draft.passage_text.replace("[[4]]", "[[3]]")
    assert "순서대로" in joined(v.check_reading_set(draft, "part6"))

    draft = reading_draft("part6")
    draft.questions[0].category = "어휘"
    assert "문항 구성" in joined(v.check_reading_set(draft, "part6"))

    draft = reading_draft("part7")
    draft.passage_paragraphs_ko.pop()
    assert "문단" in joined(v.check_reading_set(draft, "part7"))

    draft = reading_draft("part7")
    draft.passage_text += " extra" * 60
    assert "120~160단어" in joined(v.check_reading_set(draft, "part7"))


def test_reading_question_must_match_passage():
    draft = reading_draft("part6")
    draft.questions[0].question = "The job ------- at 8 A.M."
    errors = v.check_reading_question(draft.questions[0], "part6", draft.passage_text)
    assert "그대로 옮기고" in joined(errors)

    draft = reading_draft("part7")
    draft.questions[0].completed_sentence = "This sentence is not in the passage."
    errors = v.check_reading_question(draft.questions[0], "part7", draft.passage_text)
    assert "근거 문장" in joined(errors)
