"""규칙 검사와 교차 풀이 판정.

모든 check_* 함수는 문제점을 한국어 문자열 목록으로 돌려준다. 빈 목록이면 통과다.
이 문자열은 재생성 프롬프트에 그대로 들어가므로 무엇을 고쳐야 하는지 드러나게 쓴다.
"""

import re
from collections import Counter
from collections.abc import Sequence

from .schemas import (
    BLANK,
    DETAIL_CATEGORY,
    FOCUS_FRAME,
    FOCUS_WORD,
    GRAMMAR_CATEGORIES,
    PATTERNS,
    PURPOSE_CATEGORY,
    SENTENCE_CATEGORY,
    VOCAB_CATEGORY,
    ConversationDraft,
    QuestionDraft,
    ReadingSetDraft,
    SolveResult,
)

PART5_WORDS = (12 - 2, 16 + 2)  # 기준 12~16단어, 여유 ±2
PASSAGE_WORDS = {"part6": (100, 130), "part7": (120, 160)}
QUESTION_COUNT = {"part6": 4, "part7": 3}

_AUX = r"(?:do|does|did|is|are|was|were|have|has|had|can|could|will|would|should)"
_PATTERN_REGEX = {
    1: r"\bdo you want me to [a-z]+",
    2: rf"\bhow come (?!{_AUX}\b)[a-z']+ [a-z']+",
    3: r"\bwhen did you [a-z]+",
    4: r"\bhave you ever [a-z]+",
    5: r"\bdo you know (?:what|where|when|who|whose|which|why|how)\b(?! (?:do|does|did)\b)",
    6: r"\bdo you want to [a-z]+",
    7: r"\bare you (?:gonna|going to) [a-z]+",
    8: r"\bhow (?:was|were) [a-z]+",
    # 앞에 의문사가 붙은 "When did you ..."와 구분하려고 문장·절의 첫머리만 인정한다.
    9: r"(?:^|[.!?,;:—-]\s*)(?:(?:so|and|hey|oh|but|wait|honey) )?did you [a-z]+",
    10: r"\bare you still [a-z]+",
    11: r"\bhow long does it take (?:[a-z]+ ){0,3}to [a-z]+",
}
# 구어 축약형 → 해설에 함께 적어야 하는 표준형
_STANDARD_FORMS = {
    "gonna": r"going to",
    "wanna": r"want to",
    "gotta": r"(?:have|has|got) (?:got )?to",
}
_BAD_ABBREVIATIONS = re.compile(r"\b(?:Adj|adj|Adv|adv|PP|pp|Vr|Ving|N|O|C|VR|RV)\b(?!\.)")
_OPTION_LETTER = re.compile(r"\([A-Da-d]\)|\b[A-D]번|보기 ?[1-4A-D]\b|[1-4]번 ?보기")


# ---------------------------------------------------------------- 텍스트 도구


def normalize(text: str) -> str:
    """따옴표 모양·공백·대소문자 차이를 없앤 비교용 문자열."""
    text = text.translate(str.maketrans("‘’“”", "''\"\""))
    return " ".join(text.split()).casefold()


def word_count(text: str) -> int:
    """공백으로 나눈 토큰 중 글자나 숫자가 든 것만 센다."""
    return sum(any(ch.isalnum() for ch in token) for token in text.split())


def paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def fill_passage(draft: ReadingSetDraft) -> str:
    """Part 6 지문의 [[n]]을 정답으로 채운다. 채울 수 없는 빈칸은 그대로 둔다."""
    text = draft.passage_text
    for q in draft.questions:
        if 0 <= q.answer_index < len(q.options):
            text = text.replace(f"[[{q.no}]]", q.options[q.answer_index])
    return text


def has_pattern(pattern_id: int, sentence: str) -> bool:
    regex = _PATTERN_REGEX.get(pattern_id)
    return bool(regex and re.search(regex, normalize(sentence)))


# ---------------------------------------------------------------- 문항 검사


def check_common(q: QuestionDraft, *, has_blank: bool = True) -> list[str]:
    errors = []

    if len(q.options) != 4:
        errors.append(f"보기가 4개여야 하는데 {len(q.options)}개다")
    if any(not o.strip() for o in q.options):
        errors.append("빈 보기가 있다")
    if len({normalize(o) for o in q.options}) != len(q.options):
        errors.append("보기가 중복된다")
    index_ok = 0 <= q.answer_index <= 3 and q.answer_index < len(q.options)
    if not index_ok:
        errors.append(f"answer_index가 0~3 범위를 벗어났다({q.answer_index})")

    for name in (
        "question", "completed_sentence", "formula", "category",
        "translation", "explanation", "wrong_tip",
    ):
        if not getattr(q, name).strip():
            errors.append(f"{name}이(가) 비어 있다")
    if not 2 <= len(q.vocab) <= 3:
        errors.append(f"vocab은 2~3개여야 하는데 {len(q.vocab)}개다")
    if any(not v.word.strip() or not v.meaning.strip() for v in q.vocab):
        errors.append("vocab에 빈 단어나 뜻이 있다")

    if has_blank:
        # 하이픈이 더 길게 이어진 것도 잘못된 빈칸이므로 연속 하이픈 덩어리로 센다.
        if re.findall(r"-{3,}", q.question) != [BLANK]:
            errors.append(f"question에 빈칸 {BLANK}이 정확히 1개 있어야 한다")
        elif index_ok:
            filled = q.question.replace(BLANK, q.options[q.answer_index])
            if normalize(filled) != normalize(q.completed_sentence):
                errors.append("빈칸에 정답을 넣은 문장이 completed_sentence와 다르다")

    if _BAD_ABBREVIATIONS.search(q.formula):
        errors.append("formula의 약어는 R, S, V, p.p.만 쓸 수 있다")
    # 보기 순서는 코드가 섞으므로 해설에서 보기를 번호로 부르면 틀린 말이 된다.
    if _OPTION_LETTER.search(q.explanation + " " + q.wrong_tip):
        errors.append("해설에서 보기를 번호나 기호로 부르지 말고 보기의 영어 표현을 직접 써야 한다")
    return errors


def check_part5(q: QuestionDraft, category: str) -> list[str]:
    errors = check_common(q)
    low, high = PART5_WORDS
    count = word_count(q.completed_sentence)
    if not low <= count <= high:
        errors.append(f"문장이 {count}단어다. 12~16단어로 써야 한다")
    if q.category != category:
        errors.append(f"category가 '{category}'여야 하는데 '{q.category}'다")
    return errors


def check_conversation(
    q: ConversationDraft,
    theme: str,
    allowed_patterns: Sequence[int],
) -> list[str]:
    errors = check_common(q)
    if q.theme != theme:
        errors.append(f"theme이 '{theme}'이어야 하는데 '{q.theme}'이다")
    if q.pattern_id not in allowed_patterns:
        names = ", ".join(f"{p}({PATTERNS[p]})" for p in allowed_patterns)
        errors.append(f"pattern_id {q.pattern_id}은(는) 쓸 수 없다. 가능한 패턴: {names}")
    elif not has_pattern(q.pattern_id, q.completed_sentence):
        errors.append(f"completed_sentence에 패턴 '{PATTERNS[q.pattern_id]}'이 없다")
    if not q.situation_ko.strip():
        errors.append("situation_ko가 비어 있다")
    if not q.sample_reply.strip():
        errors.append("sample_reply가 비어 있다")

    english = normalize(q.completed_sentence + " " + q.sample_reply)
    notes = normalize(" ".join([q.formula, q.explanation, q.wrong_tip]))
    for slang, standard in _STANDARD_FORMS.items():
        if re.search(rf"\b{slang}\b", english) and not re.search(standard, notes):
            errors.append(f"구어체 {slang}의 표준형을 explanation에 함께 적어야 한다")
    return errors


def _blanks_frame(q: ConversationDraft) -> bool:
    """빈칸이 패턴을 이루는 말 자체를 가렸는가."""
    if not has_pattern(q.pattern_id, q.question.replace(BLANK, "x")):
        return True
    # 어순을 묻는 두 패턴은 바로 뒤의 '주어 + 동사'도 패턴의 일부다.
    before = normalize(q.question.split(BLANK)[0])
    ending = {2: r"how come$", 5: r"do you know \w+$"}.get(q.pattern_id)
    return bool(ending and re.search(ending, before))


def _same_word(a: str, b: str) -> bool:
    """cook/cooked처럼 한 단어의 변화형으로 보이는가. 불규칙 변화는 잡지 못한다."""
    a, b = sorted((normalize(a), normalize(b)), key=len)
    stem = a[:-1] if len(a) > 3 and a[-1] in "ey" else a
    return b.startswith(stem) and len(b) - len(stem) <= 4


def check_focus(q: ConversationDraft, focus: str) -> list[str]:
    """배정한 '묻는 방식'대로 냈는지 본다."""
    if _blanks_frame(q) != (focus == FOCUS_FRAME):
        return [
            f"묻는 방식이 '{FOCUS_FRAME}'이니 패턴을 이루는 말 자체를 빈칸으로 만들어야 한다"
            if focus == FOCUS_FRAME
            else f"묻는 방식이 '{focus}'이니 패턴은 그대로 보여 주고 그 뒤의 말을 빈칸으로 만들어야 한다"
        ]
    if focus == FOCUS_WORD and any(
        _same_word(a, b) for i, a in enumerate(q.options) for b in q.options[i + 1:]
    ):
        return ["묻는 방식이 '표현'이니 같은 단어의 변화형 말고 뜻이 다른 단어 4개를 보기로 써야 한다"]
    return []


# ---------------------------------------------------------------- 독해 세트 검사


def check_reading_set(draft: ReadingSetDraft, part: str) -> list[str]:
    """지문과 문항 구성처럼 세트를 통째로 다시 만들어야 하는 문제를 찾는다."""
    errors = []
    for name in ("topic", "passage_title", "passage_text"):
        if not getattr(draft, name).strip():
            errors.append(f"{name}이(가) 비어 있다")

    expected = QUESTION_COUNT[part]
    if sorted(q.no for q in draft.questions) != list(range(1, expected + 1)):
        errors.append(f"문항 번호(no)가 1~{expected}로 하나씩 있어야 한다")

    categories = Counter(q.category for q in draft.questions)
    if part == "part6":
        markers = re.findall(r"\[\[(\d+)\]\]", draft.passage_text)
        if markers != ["1", "2", "3", "4"]:
            errors.append("지문에 [[1]]~[[4]]가 순서대로 한 번씩 있어야 한다")
        grammar = sum(categories[c] for c in GRAMMAR_CATEGORIES)
        if (grammar, categories[VOCAB_CATEGORY], categories[SENTENCE_CATEGORY]) != (2, 1, 1):
            errors.append("문항 구성은 문법 2, 어휘 1, 문장 고르기 1이어야 한다")
        count = word_count(fill_passage(draft))
    else:
        if (categories[PURPOSE_CATEGORY], categories[DETAIL_CATEGORY]) != (1, 2):
            errors.append("문항 구성은 목적·주제 1, 세부 정보 2여야 한다")
        count = word_count(draft.passage_text)

    low, high = PASSAGE_WORDS[part]
    if not low <= count <= high:
        errors.append(f"지문이 {count}단어다. {low}~{high}단어로 써야 한다")

    blocks = len(paragraphs(draft.passage_text))
    if blocks != len(draft.passage_paragraphs_ko):
        errors.append(
            f"지문은 {blocks}문단인데 passage_paragraphs_ko는 {len(draft.passage_paragraphs_ko)}개다"
        )
    if any(not p.strip() for p in draft.passage_paragraphs_ko):
        errors.append("비어 있는 문단 해석이 있다")
    return errors


def check_reading_question(q: QuestionDraft, part: str, passage: str) -> list[str]:
    if part == "part7":
        errors = check_common(q, has_blank=False)
        if normalize(q.completed_sentence) not in normalize(passage):
            errors.append("completed_sentence는 정답의 근거 문장을 지문에서 그대로 옮겨 적어야 한다")
        return errors

    errors = check_common(q)
    if q.category == SENTENCE_CATEGORY:
        if q.question.strip() != BLANK:
            errors.append(f"문장 고르기 문항의 question은 {BLANK}만 적어야 한다")
    elif normalize(q.question.replace(BLANK, f"[[{q.no}]]")) not in normalize(passage):
        errors.append(
            f"question은 지문에서 [[{q.no}]]이 든 문장을 그대로 옮기고 빈칸만 {BLANK}로 바꿔야 한다"
        )
    return errors


# ---------------------------------------------------------------- 교차 풀이 판정


def check_solution(q: QuestionDraft, result: SolveResult | None) -> list[str]:
    if result is None:
        return ["교차 풀이 결과가 없다"]
    errors = []
    if result.answer_index != q.answer_index:
        picked = (
            q.options[result.answer_index]
            if 0 <= result.answer_index < len(q.options)
            else f"{result.answer_index}번"
        )
        errors.append(
            f"교차 풀이 불일치: 정답은 '{q.options[q.answer_index]}'인데 "
            f"풀이는 '{picked}'를 골랐다. 이유: {result.reason}"
        )
    if not result.only_one_correct:
        errors.append(f"정답이 하나뿐이 아니다. 이유: {result.reason}")
    return errors
