"""문제 데이터 모델.

- *Draft / Solve* : Gemini 응답 스키마(response_schema). 형식 오류를 validate.py가
  항목별로 판정할 수 있도록 길이·범위 제약을 일부러 두지 않는다.
- Question, ConversationQuestion, ReadingSet, DailySet : data/*.json에 저장하는 최종 형태.
"""

from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = 1

BLANK = "-------"

GRAMMAR_CATEGORIES = ["조동사", "시제", "수일치", "전치사/접속사", "관계사"]
VOCAB_CATEGORY = "어휘"
SENTENCE_CATEGORY = "문장 고르기"
PURPOSE_CATEGORY = "목적·주제"
DETAIL_CATEGORY = "세부 정보"

PATTERNS = {
    1: "Do you want me to + R",
    2: "How come + S + V",
    3: "When did you + R",
    4: "Have you ever + p.p.",
    5: "Do you know + Wh- + S + V",
    6: "Do you want to + R",
    7: "Are you gonna + R",
    8: "How was(were) + 명사",
    9: "Did you + R",
    10: "Are you still + V-ing·형용사",
    11: "How long does it take to + R",
}

# 회화 문항이 묻는 방식. 동사 형태 고르기로만 쏠리지 않게 문항마다 하나씩 배정한다.
FOCUS_WORD, FOCUS_FORM, FOCUS_FRAME = "표현", "형태", "질문 틀"
FOCUSES = [FOCUS_WORD, FOCUS_FORM, FOCUS_FRAME]

Theme = Literal["family", "travel", "work"]
Part = Literal["part5", "part6", "part7", "conversation"]


class VocabItem(BaseModel):
    word: str
    meaning: str


# ---------------------------------------------------------------- Gemini 응답


class QuestionDraft(BaseModel):
    """모든 파트가 공유하는 문항 초안. no는 한 번의 요청 안에서의 문항 번호."""

    no: int
    question: str
    options: list[str]
    answer_index: int
    completed_sentence: str
    formula: str
    category: str
    translation: str
    explanation: str
    wrong_tip: str
    vocab: list[VocabItem]


class ConversationDraft(QuestionDraft):
    pattern_id: int
    theme: Theme
    situation_ko: str
    sample_reply: str


class QuestionBatch(BaseModel):
    questions: list[QuestionDraft]


class ConversationBatch(BaseModel):
    questions: list[ConversationDraft]


class ReadingSetDraft(BaseModel):
    topic: str
    passage_title: str
    passage_text: str
    passage_paragraphs_ko: list[str]
    questions: list[QuestionDraft]


class SolveResult(BaseModel):
    """교차 풀이 결과. 근거를 먼저 쓰게 한 뒤 답을 고르게 한다."""

    no: int
    reason: str
    answer_index: int
    only_one_correct: bool


class SolveBatch(BaseModel):
    results: list[SolveResult]


# ---------------------------------------------------------------- 저장 형태


class Question(BaseModel):
    """공통 문항.

    Part 7에는 빈칸이 없으므로 completed_sentence에 정답의 근거가 되는 지문 문장을 담는다.
    """

    id: str
    part: Part
    question: str
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    completed_sentence: str
    formula: str
    category: str
    translation: str
    explanation: str
    wrong_tip: str
    vocab: list[VocabItem]
    audio: str | None = None
    blank_no: int | None = Field(default=None, ge=1, le=4)  # Part 6만
    reserve_id: str | None = None  # 예비 문제에서 채웠으면 원래 id


class ConversationQuestion(Question):
    part: Part = "conversation"
    pattern_id: int = Field(ge=1, le=11)
    theme: Theme
    situation_ko: str
    sample_reply: str
    sample_reply_audio: str | None = None


class ReadingSet(BaseModel):
    part: Literal["part6", "part7"]
    doc_type: str
    topic: str
    passage_title: str
    passage_text: str
    passage_paragraphs_ko: list[str]
    passage_audio: str | None = None
    voice: str | None = None
    questions: list[Question]
    reserve_id: str | None = None


class DailySet(BaseModel):
    schema_version: int = SCHEMA_VERSION
    date: str
    day_index: int
    part5: list[Question]
    reading_set: ReadingSet | None
    conversation: list[ConversationQuestion]
