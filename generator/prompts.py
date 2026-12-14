"""Gemini 프롬프트. 출제 기준은 PLAN.md '최종 출제 기준표'를 따른다."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .schemas import (
    BLANK,
    DETAIL_CATEGORY,
    FOCUS_FORM,
    FOCUS_FRAME,
    FOCUS_WORD,
    PATTERNS,
    PURPOSE_CATEGORY,
    SENTENCE_CATEGORY,
    VOCAB_CATEGORY,
    QuestionDraft,
    ReadingSetDraft,
)

THEME_KO = {"family": "가족·가정", "travel": "여행·외출", "work": "직장·동료"}


@dataclass(frozen=True)
class Slot:
    """한 번의 요청에서 채워야 할 문항 한 자리."""

    no: int
    category: str = ""
    theme: str = ""
    patterns: tuple[int, ...] = ()
    focus: str = ""


@dataclass
class Avoid:
    """최근 14일간 쓴 단어와 지문 주제."""

    words: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)


_COMMON = f"""당신은 한국인 학습자를 위한 토익·생활 영어 출제 위원이다.
학습자 수준은 토익 650~750점을 목표로 하는 초중급이다.

[문항 공통 규칙]
- 보기(options)는 정확히 4개이고 서로 달라야 한다. answer_index는 0부터 3이다.
- 정답은 반드시 하나뿐이어야 한다. 나머지 보기 세 개를 하나씩 빈칸에 넣어 보고, 문법이나 의미로 분명히 틀린지 확인한다.
  조금 어색한 정도의 오답은 쓰지 않는다. 시제 문제는 시간 표현 같은 단서를 문장 안에 꼭 넣는다.
- 빈칸은 하이픈 7개({BLANK})로 쓰고 문항마다 정확히 1개다.
- completed_sentence는 question의 빈칸에 정답을 그대로 넣은 문장이다. 다른 글자를 바꾸지 않는다.
- 빈칸이 문장 맨 앞이면 보기의 첫 글자를 대문자로 쓴다.
- 실제 인물·회사 이름 대신 흔한 가상의 이름을 쓴다.

[해설 규칙] 한국어로 쓴다.
- formula: 한 줄 공식. 약어는 R(동사원형), S(주어), V(동사), p.p.(과거분사)만 쓰고 나머지 품사는 한국어(명사, 형용사 등)로 쓴다.
- explanation: 정답인 이유 1~2문장.
- wrong_tip: 가장 헷갈리는 오답 하나가 왜 틀렸는지 1문장.
- 보기 순서는 나중에 섞이므로 (A), 1번처럼 번호로 부르지 말고 보기의 영어 표현을 직접 쓴다.
- vocab: 문항에 나온 650~750점대 필수 단어 2~3개. word는 영어 원형, meaning은 한국어 뜻.
- translation: 자연스러운 한국어 해석.
- 문체: explanation과 wrong_tip은 '~다'체로 짧게 쓴다.
"""

_PART5_EXAMPLE = {
    "no": 1,
    "question": "All visitors must ------- their identification cards at the front desk before entering the building.",
    "options": ["present", "presents", "presented", "presenting"],
    "answer_index": 0,
    "completed_sentence": "All visitors must present their identification cards at the front desk before entering the building.",
    "formula": "조동사(must) + R",
    "category": "조동사",
    "translation": "모든 방문객은 건물에 들어가기 전에 안내 데스크에서 신분증을 제시해야 합니다.",
    "explanation": "조동사 must 뒤에는 주어와 관계없이 동사원형이 온다.",
    "wrong_tip": "presents는 3인칭 단수 현재형이라 조동사 뒤에 올 수 없다.",
    "vocab": [
        {"word": "present", "meaning": "제시하다"},
        {"word": "identification", "meaning": "신분증, 신원 확인"},
    ],
}

_CONVERSATION_EXAMPLE = {
    "no": 1,
    "question": "Do you want me to ------- the kids up from school today?",
    "options": ["pick", "picking", "picked", "picks"],
    "answer_index": 0,
    "completed_sentence": "Do you want me to pick the kids up from school today?",
    "formula": "Do you want me to + R",
    "category": "Do you want me to + R",
    "translation": "오늘 내가 학교에서 아이들을 데려올까요?",
    "explanation": "Do you want me to 뒤에는 동사원형이 온다. 답변의 gonna는 going to의 구어체다.",
    "wrong_tip": "picking은 want me to 뒤의 to부정사 자리에 올 수 없다.",
    "vocab": [
        {"word": "pick up", "meaning": "(차로) 데리러 가다"},
        {"word": "be stuck", "meaning": "꼼짝 못 하다"},
    ],
    "pattern_id": 1,
    "theme": "family",
    "situation_ko": "퇴근이 늦어지는 배우자에게 아이들을 대신 데려오겠다고 제안하는 상황",
    "sample_reply": "That would be great. I'm gonna be stuck at work until six.",
}

_PART6_QUESTION_RULES = f"""[Part 6 문항 규칙]
- 문항의 no는 지문의 빈칸 번호 [[no]]와 같다.
- 문법·어휘 문항의 question은 지문에서 [[no]]가 든 문장을 그대로 옮기고 [[no]]만 {BLANK}로 바꾼 것이다.
- '{SENTENCE_CATEGORY}' 문항은 보기가 완전한 영어 문장 4개다. question은 {BLANK} 하나만 쓰고, completed_sentence는 정답 문장과 똑같이 쓴다.
  정답 문장은 앞뒤 문장과 지시어·연결어·내용으로 분명히 이어져야 하고, 오답 문장은 지문 내용과 어긋나거나 흐름을 끊어야 한다.
- '{VOCAB_CATEGORY}' 문항은 품사가 같은 단어 4개를 보기로 하고, 앞뒤 문맥을 읽어야 풀 수 있게 한다.
"""

_PART7_QUESTION_RULES = f"""[Part 7 문항 규칙]
- question은 빈칸이 없는 영어 질문이다. 위의 빈칸 규칙은 적용하지 않는다.
- '{PURPOSE_CATEGORY}' 문항은 글의 목적이나 주제를 묻는다. '{DETAIL_CATEGORY}' 문항은 본문에서 바로 찾을 수 있는 사실을 묻는다.
- completed_sentence에는 정답의 근거가 되는 지문 문장(또는 한 줄)을 지문에서 글자 그대로 옮겨 적는다.
- 정답 보기는 지문 표현을 조금 바꿔 쓰고, 오답은 지문에 나온 다른 정보를 활용해 그럴듯하지만 분명히 틀리게 만든다.
- formula에는 풀이 단서를 한 줄로 쓴다. 예: "목적 문제 → I am writing to + R 문장 찾기"
- translation은 question의 한국어 해석이다.
"""

_CATEGORY_GUIDE = """[문법 범주]
- 조동사: 조동사 + R, 조동사의 의미 구별
- 시제: 시간 표현에 맞는 동사 시제
- 수일치: 주어와 동사의 단수·복수 일치
- 전치사/접속사: 뜻과 뒤따르는 구조(명사구/절)에 따른 선택
- 관계사: 선행사와 격에 맞는 관계대명사·관계부사
"""

_FOCUS_GUIDE = f"""[묻는 방식] 문항마다 위에 적힌 방식을 지킨다.
- '{FOCUS_WORD}': 상황에 맞는 동사·구동사·명사를 고른다. 보기 4개는 뜻이 서로 다른 단어이고 문법 형태는 모두 같다.
  같은 단어의 변화형(cook/cooked)을 보기에 섞지 않는다. 예: Do you want me to ------- the kids up? → pick / drop / wake / hang
- '{FOCUS_FORM}': 패턴 뒤에 오는 말의 형태를 고른다. 보기 4개는 한 단어의 변화형이다. 실제로 있는 형태만 쓴다.
- '{FOCUS_FRAME}': 패턴을 이루는 말 자체를 빈칸으로 만든다. 빈칸 앞뒤만 남기면 패턴이 보이지 않아야 한다.
  예: ------- you left so early? → How come / Why did / What time / How long
  "How come"과 "Do you know + Wh-"는 그 뒤의 '주어 + 동사' 어순을 통째로 물어도 된다.
  오답은 뒤에 오는 말과 문법이 맞지 않거나 상황과 분명히 어긋나야 한다.
"""


def _json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


def _avoid_block(avoid: Avoid, *, topics: bool = False) -> str:
    lines = []
    if avoid.words:
        lines.append("- 최근에 다룬 단어(정답과 vocab에 쓰지 말 것): " + ", ".join(avoid.words))
    if topics and avoid.topics:
        lines.append("- 최근에 쓴 지문 주제(비슷한 주제도 피할 것): " + " / ".join(avoid.topics))
    return "[피할 목록]\n" + "\n".join(lines) + "\n" if lines else ""


def _feedback_block(feedback: Mapping[int, Sequence[str]]) -> str:
    """직전 시도의 탈락 사유. 키 0은 세트 전체에 대한 사유다."""
    if not any(feedback.values()):
        return ""
    lines = [
        f"- {'전체' if no == 0 else f'{no}번 문항'}: {reason}"
        for no, reasons in sorted(feedback.items())
        for reason in reasons
    ]
    return (
        "[직전 시도가 탈락한 이유] 같은 문제가 생기지 않게 새로 만든다.\n" + "\n".join(lines) + "\n"
    )


# ---------------------------------------------------------------- 생성


def part5_prompt(
    slots: Sequence[Slot], avoid: Avoid, feedback: Mapping[int, Sequence[str]]
) -> str:
    wanted = "\n".join(f"- no {s.no}: category '{s.category}'" for s in slots)
    return f"""{_COMMON}
[과제] 토익 Part 5 단문 빈칸 문제를 아래 {len(slots)}문항 만든다.
{wanted}

- 완성된 문장은 12~16단어다. 쓰고 나서 단어 수를 센다.
- 비즈니스나 일상 장면을 쓰고, 문항마다 장면을 다르게 한다.
- category는 위에 적힌 글자 그대로 쓴다.
- '{VOCAB_CATEGORY}' 문항은 품사가 같은 서로 다른 단어 4개를 보기로 하고, 문맥상 하나만 맞게 한다.

{_CATEGORY_GUIDE}
[좋은 예시]
{_json(_PART5_EXAMPLE)}

{_avoid_block(avoid)}{_feedback_block(feedback)}"""


def conversation_prompt(
    slots: Sequence[Slot], avoid: Avoid, feedback: Mapping[int, Sequence[str]]
) -> str:
    wanted = "\n".join(
        f"- no {s.no}: theme '{s.theme}'({THEME_KO[s.theme]}), 묻는 방식 '{s.focus}', pattern_id "
        + (
            f"{s.patterns[0]} ({PATTERNS[s.patterns[0]]})"
            if len(s.patterns) == 1
            else "다음 중 하나: " + ", ".join(f"{p} ({PATTERNS[p]})" for p in s.patterns)
        )
        for s in slots
    )
    return f"""{_COMMON}
[과제] 원어민이 실제로 쓰는 생활 회화 빈칸 문제를 아래 {len(slots)}문항 만든다.
{wanted}

- 문항마다 pattern_id를 다르게 하고, completed_sentence는 그 패턴의 의문문을 그대로 써야 한다.
- 저녁 식사, 영화, 보고서처럼 뻔한 소재만 쓰지 말고 문항마다 장면과 동사를 다르게 한다.
- situation_ko: 누가 누구에게 어떤 상황에서 하는 말인지 한국어 한 문장. 이 상황만 보고도 정답이 하나로 정해져야 한다.
- sample_reply: 질문에 대한 자연스러운 영어 대답 1~2문장.
- 문장은 6~14단어의 짧은 구어체로 쓴다. gonna, wanna, gotta를 쓰면 explanation에 표준형(going to, want to, have to)을 함께 적는다.
- "How come" 뒤는 의문문 어순이 아니라 S + V다. "Do you know + Wh-" 뒤도 S + V다.
- category에는 패턴 이름을 쓴다.

{_FOCUS_GUIDE}
[좋은 예시]
{_json(_CONVERSATION_EXAMPLE)}

{_avoid_block(avoid)}{_feedback_block(feedback)}"""


def reading_set_prompt(
    part: str,
    doc_type: str,
    slots: Sequence[Slot],
    avoid: Avoid,
    feedback: Mapping[int, Sequence[str]],
) -> str:
    if part == "part6":
        grammar = [s.category for s in slots if s.category not in (VOCAB_CATEGORY, SENTENCE_CATEGORY)]
        task = f"""[과제] 토익 Part 6 장문 빈칸 문제 한 세트를 만든다. 글의 종류: {doc_type}
- 지문은 빈칸을 정답으로 채웠을 때 100~130단어다. 115단어를 목표로 쓰고 나서 단어 수를 센다.
- 지문에 빈칸 [[1]], [[2]], [[3]], [[4]]를 순서대로 한 번씩 넣는다. 한 문장에 빈칸은 하나만 둔다.
- 문항 4개의 category는 '{grammar[0]}' 1개, '{grammar[1]}' 1개, '{VOCAB_CATEGORY}' 1개, '{SENTENCE_CATEGORY}' 1개다. 순서는 자유다.
- passage_paragraphs_ko는 빈칸을 채운 지문의 해석이다.

{_PART6_QUESTION_RULES}
{_CATEGORY_GUIDE}"""
    else:
        task = f"""[과제] 토익 Part 7 단일 지문 독해 한 세트를 만든다. 글의 종류: {doc_type}
- 지문은 120~160단어다. 140단어를 목표로 쓰고 나서 단어 수를 센다.
- 실제 {doc_type}처럼 보이게 날짜, 시간, 장소, 금액 같은 구체적 정보를 넣는다. 표는 쓰지 말고 줄바꿈으로 정리한다.
- 문항 3개: no 1은 category '{PURPOSE_CATEGORY}', no 2와 3은 '{DETAIL_CATEGORY}'.

{_PART7_QUESTION_RULES}"""
    return f"""{_COMMON}
{task}
[지문 공통]
- passage_text의 문단은 빈 줄(\\n\\n)로 나누고 2~4문단으로 쓴다. 제목은 passage_title에만 쓴다.
- passage_paragraphs_ko는 문단마다 하나씩, 문단 수와 개수가 같아야 한다.
- topic은 지문 주제를 나타내는 짧은 영어 구(3~6단어)다.

{_avoid_block(avoid, topics=True)}{_feedback_block(feedback)}"""


def reading_question_prompt(
    part: str,
    draft: ReadingSetDraft,
    slots: Sequence[Slot],
    feedback: Mapping[int, Sequence[str]],
) -> str:
    """지문은 그대로 두고 탈락한 문항만 다시 만들게 한다."""
    nos = {s.no for s in slots}
    wanted = "\n".join(f"- no {s.no}: category '{s.category}'" for s in slots)
    kept = [
        {"no": q.no, "question": q.question, "answer": q.options[q.answer_index]}
        for q in draft.questions
        if q.no not in nos
    ]
    rules = _PART6_QUESTION_RULES if part == "part6" else _PART7_QUESTION_RULES
    return f"""{_COMMON}
[과제] 아래 지문은 고치지 말고, 다음 문항만 새로 만든다.
{wanted}

{rules}
[지문] {draft.passage_title}
{draft.passage_text}

[이미 확정된 문항] 겹치지 않게 한다.
{_json(kept)}

{_feedback_block(feedback)}"""


# ---------------------------------------------------------------- 교차 풀이


def solve_prompt(questions: Sequence[QuestionDraft], passage: str = "") -> str:
    """정답·해설을 뺀 문항만 보여 주고 풀게 한다."""
    items = []
    for q in questions:
        item = {"no": q.no, "question": q.question, "options": q.options}
        situation = getattr(q, "situation_ko", "")
        if situation:
            item["situation"] = situation
        items.append(item)
    passage_block = f"\n[지문]\n{passage}\n" if passage else ""
    return f"""당신은 까다로운 영어 시험 검수자다. 아래 문제를 직접 풀고 결함을 찾는다.

각 문항마다:
1. 보기 네 개를 하나씩 대입해(질문형이면 지문과 대조해) 맞는지 따진다.
2. reason: 판단 근거를 한국어 1~2문장으로 쓴다.
3. answer_index: 가장 알맞은 보기의 번호(0~3).
4. only_one_correct: 원어민이 문법과 의미 모두 자연스럽다고 볼 보기가 정확히 하나면 true.
   다른 보기도 충분히 정답이 될 수 있거나, 맞는 보기가 하나도 없으면 false.

지문의 [[n]]은 n번 문항의 빈칸이다. question이 {BLANK}뿐이면 그 자리에 들어갈 문장을 고르는 문제다.
situation이 있으면 그 상황에 맞아야 정답이다.
{passage_block}
[문항]
{_json(items)}
"""
