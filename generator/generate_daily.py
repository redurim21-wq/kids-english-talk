"""하루치 문제를 생성·검증해 data/에 저장한다.

    python -m generator.generate_daily --date 2026-12-14 --dry-run

--dry-run은 같은 구조의 파일을 .dry-run/(git 제외)에만 쓴다. 연속 날짜를 돌리면
.dry-run/state.json이 이어지므로 패턴 순환과 피할 목록도 실제처럼 동작한다.
"""

import argparse
import json
import os
import random
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypeVar
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pydantic import BaseModel

from . import prompts, tts, validate
from .prompts import Avoid, Slot
from .schemas import (
    DETAIL_CATEGORY,
    FOCUSES,
    GRAMMAR_CATEGORIES,
    PATTERNS,
    PURPOSE_CATEGORY,
    SCHEMA_VERSION,
    SENTENCE_CATEGORY,
    VOCAB_CATEGORY,
    ConversationBatch,
    ConversationDraft,
    ConversationQuestion,
    DailySet,
    Question,
    QuestionBatch,
    QuestionDraft,
    ReadingSet,
    ReadingSetDraft,
    SolveBatch,
)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DRY_RUN_DIR = ROOT / ".dry-run"
KST = ZoneInfo("Asia/Seoul")

START_DATE = date(2026, 12, 14)  # day_index 0. 서비스 시작 뒤에는 바꾸지 않는다.
MAX_RETRIES = 3  # 첫 시도 뒤 다시 만드는 횟수
RECENT_DAYS = 14
MAX_CALLS = 20  # 모델마다 한 번 실행할 때의 호출 상한. 무료 등급 한도(프로젝트·모델당 하루 20회)와 같다.
MIN_CALL_INTERVAL = 6.0  # 초. 무료 등급의 분당 호출 제한을 피한다.
API_TRIES = 3  # 일시적인 API 오류에 대한 모델별 시도 횟수
API_TIMEOUT_MS = 150_000
# 초. 이 시간이 지나면 새로 부르지 않고 예비 문제로 채운다. 마지막 호출과 음성·배포까지
# 워크플로우 제한 시간(20분) 안에 끝나야 그날 문제가 통째로 빠지지 않는다.
TIME_BUDGET = 600

DOC_TYPES = {
    "part6": ["사내 공지", "고객 안내 이메일", "일정 변경 통보"],
    "part7": ["예약 확인서", "행사 일정표", "영수증 또는 쿠폰", "짧은 기사"],
}

T = TypeVar("T", bound=BaseModel)


# ---------------------------------------------------------------- 날짜와 배정


def today_kst() -> date:
    return datetime.now(KST).date()


def day_index(day: date, start: date = START_DATE) -> int:
    return (day - start).days


def reading_part(index: int) -> str:
    return "part6" if index % 2 == 0 else "part7"


def doc_type(index: int) -> str:
    types = DOC_TYPES[reading_part(index)]
    return types[index // 2 % len(types)]


def grammar_split(index: int) -> tuple[list[str], list[str]]:
    """문법 범주 5개를 Part 5용 3개와 Part 6용 2개로 나눈다. 시작점이 날마다 한 칸씩 돈다."""
    start = index % len(GRAMMAR_CATEGORIES)
    rotated = GRAMMAR_CATEGORIES[start:] + GRAMMAR_CATEGORIES[:start]
    return rotated[:3], rotated[3:]


def part5_slots(index: int) -> list[Slot]:
    grammar, _ = grammar_split(index)
    return [Slot(no, category=c) for no, c in enumerate([*grammar, VOCAB_CATEGORY], 1)]


def reading_slots(index: int) -> list[Slot]:
    if reading_part(index) == "part6":
        _, grammar = grammar_split(index)
        categories = [*grammar, VOCAB_CATEGORY, SENTENCE_CATEGORY]
    else:
        categories = [PURPOSE_CATEGORY, DETAIL_CATEGORY, DETAIL_CATEGORY]
    return [Slot(no, category=c) for no, c in enumerate(categories, 1)]


def conversation_slots(index: int, required: Sequence[int]) -> list[Slot]:
    """가족 2 + 여행·직장 3(날마다 번갈아 2:1). 필수 패턴 3개가 주제마다 하나씩 간다.

    묻는 방식 3가지는 2:2:1로 나누고, 하나만 나오는 방식은 날마다 바뀐다.
    """
    extra = "travel" if index % 2 == 0 else "work"
    free = tuple(p for p in PATTERNS if p not in required)
    themes = ["family", "travel", "work", "family", extra]
    patterns = [(p,) for p in required] + [free, free]
    return [
        Slot(no, theme=t, patterns=p, focus=FOCUSES[(index + no) % len(FOCUSES)])
        for no, (t, p) in enumerate(zip(themes, patterns), 1)
    ]


# ---------------------------------------------------------------- state.json


def empty_state() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "pattern_counts": {str(p): 0 for p in PATTERNS},
        "pattern_last_used": {},
        "recent_words": {},  # 날짜 → 단어 목록
        "recent_topics": {},  # 날짜 → 지문 주제
        "reserve_used": {},  # 예비 문제 id → 마지막 사용 날짜
    }


def required_patterns(state: dict, count: int = 3) -> list[int]:
    """누적 출제가 가장 적은 패턴. 횟수가 같으면 오래 안 나온 순서다."""
    counts, last = state["pattern_counts"], state["pattern_last_used"]
    return sorted(PATTERNS, key=lambda p: (counts.get(str(p), 0), last.get(str(p), ""), p))[:count]


def recent(state: dict, day: date) -> Avoid:
    def in_window(key: str) -> bool:
        return 0 < (day - date.fromisoformat(key)).days <= RECENT_DAYS

    words = {w for d, ws in state["recent_words"].items() if in_window(d) for w in ws}
    topics = [t for d, t in state["recent_topics"].items() if in_window(d)]
    return Avoid(words=sorted(words), topics=topics)


def forget_day(state: dict, old: DailySet) -> None:
    """--force로 덮어쓸 날짜의 패턴 횟수를 되돌려 두 번 세지 않게 한다."""
    for q in old.conversation:
        key = str(q.pattern_id)
        state["pattern_counts"][key] = max(0, state["pattern_counts"].get(key, 0) - 1)


def remember_day(state: dict, day: DailySet) -> None:
    for q in day.conversation:
        key = str(q.pattern_id)
        state["pattern_counts"][key] = state["pattern_counts"].get(key, 0) + 1
        state["pattern_last_used"][key] = max(state["pattern_last_used"].get(key, ""), day.date)

    reading = day.reading_set
    questions = [*day.part5, *(reading.questions if reading else []), *day.conversation]
    words = {v.word.lower() for q in questions for v in q.vocab}
    # despite처럼 같은 전치사·접속사가 날마다 정답이 되지 않게 함께 기억한다.
    words |= {q.options[q.answer_index].lower() for q in questions if q.category == "전치사/접속사"}
    state["recent_words"][day.date] = sorted(words)
    if reading:
        state["recent_topics"][day.date] = reading.topic
    for item in [*questions, *([reading] if reading else [])]:
        if item.reserve_id:
            state["reserve_used"][item.reserve_id] = day.date

    newest = max(state["recent_words"])
    cutoff = (date.fromisoformat(newest) - timedelta(days=RECENT_DAYS)).isoformat()
    for key in ("recent_words", "recent_topics"):
        state[key] = {d: v for d, v in sorted(state[key].items()) if d >= cutoff}


# ---------------------------------------------------------------- 파일


def read_json(path: Path) -> dict | list | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write_json(path: Path, data: object) -> None:
    """임시 파일에 다 쓴 뒤 바꿔치기해서, 중간에 멈춰도 깨진 JSON이 남지 않게 한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def load_day(path: Path) -> DailySet | None:
    data = read_json(path)
    return DailySet.model_validate(data) if data else None


def refresh_today(out_dir: Path) -> None:
    """오늘까지의 문제 중 가장 최근 것을 today.json에 쓴다. 미리 만든 앞날 문제는 건너뛴다."""
    today = today_kst().isoformat()
    ready = [p for p in (out_dir / "history").glob("*.json") if p.stem <= today]
    if ready:
        write_json(out_dir / "today.json", read_json(max(ready)))


def is_complete(day: DailySet) -> bool:
    """빠진 문항도 예비 문제도 없는가."""
    reading = {"part6": 4, "part7": 3}[reading_part(day.day_index)]
    return generated_count(day) >= 4 + reading + 5


def next_target(out_dir: Path, today: date) -> date | None:
    """날짜를 주지 않았을 때 만들 날. 오늘 → 내일 순서이고, 둘 다 온전하면 None이다.

    내일 것에 예비 문제가 섞였으면 공개 전이므로 다시 만들어 본다. 오늘 것은 이미 풀고
    있을 수 있어 바꾸지 않는다.
    """
    if not load_day(out_dir / "history" / f"{today}.json"):
        return today
    tomorrow = today + timedelta(days=1)
    existing = load_day(out_dir / "history" / f"{tomorrow}.json")
    return None if existing and is_complete(existing) else tomorrow


def save_day(out_dir: Path, day: DailySet, state: dict) -> None:
    write_json(out_dir / "history" / f"{day.date}.json", day.model_dump())

    index = read_json(out_dir / "index.json") or {"schema_version": SCHEMA_VERSION, "days": []}
    entry = {
        "date": day.date,
        "day_index": day.day_index,
        "part5": len(day.part5),
        "reading_part": day.reading_set.part if day.reading_set else None,
        "reading": len(day.reading_set.questions) if day.reading_set else 0,
        "conversation": len(day.conversation),
    }
    days = [d for d in index["days"] if d["date"] != day.date] + [entry]
    index["days"] = sorted(days, key=lambda d: d["date"], reverse=True)
    write_json(out_dir / "index.json", index)
    write_json(out_dir / "state.json", state)
    refresh_today(out_dir)


# ---------------------------------------------------------------- Gemini


class GeminiUnavailable(Exception):
    """이번 실행에서 Gemini를 더 부를 수 없다(한도 소진, 잘못된 키 등)."""


class GeminiCallFailed(Exception):
    """이번 호출만 실패했다. 다음 시도는 해 볼 수 있다."""


class GeminiClient:
    """model이 붐비면 fallback(쉼표로 여러 개)의 다음 모델로 넘어가고, 한 바퀴 돌면 잠시 쉰다.

    한도를 다 썼거나 없는 모델은 이번 실행에서 뺀다.
    """

    def __init__(self, api_key: str, model: str, fallback: str = "", max_calls: int = MAX_CALLS):
        from google import genai
        from google.genai import types

        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=API_TIMEOUT_MS,
                # SDK가 몰래 재시도하면 호출 횟수가 틀어지므로 재시도는 여기서만 한다.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        names = [model, *(name.strip() for name in fallback.split(","))]
        self.models = list(dict.fromkeys(name for name in names if name))  # 맨 앞이 지금 쓰는 모델
        self._model_calls: dict[str, int] = {}
        self.max_calls = max_calls
        self.calls: dict[str, int] = {}
        self._last_call = 0.0
        self._deadline = time.monotonic() + TIME_BUDGET

    @property
    def total_calls(self) -> int:
        return sum(self.calls.values())

    def generate(self, prompt: str, schema: type[T], *, kind: str, temperature: float) -> T:
        import httpx2
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=schema,
        )
        tries = API_TRIES * len(self.models)
        for attempt in range(1, tries + 1):
            self._before_call(kind)
            model = self.models[0]
            try:
                response = self._client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
            except errors.APIError as exc:
                # 어떤 한도(분당·일일)에 걸렸는지 로그에서 바로 보이게 한다.
                quota = re.findall(r"'quota(?:Id|Value)': '([^']*)'", str(exc))
                detail = " ".join([f"{exc.code} {exc.status}", *quota])
                retryable = exc.code == 429 or exc.code >= 500
                daily = exc.code == 429 and "PerDay" in str(exc)
                if (daily or exc.code == 404) and len(self.models) > 1:
                    log(f"  {model} 제외({detail})")
                    self.models.pop(0)
                    continue
                if not retryable or daily:
                    raise GeminiUnavailable(f"{detail}: {str(exc.message)[:200]}") from exc
                delay = _retry_delay(str(exc)) or 15
            except httpx2.TransportError as exc:
                detail, delay = type(exc).__name__, 15
            else:
                if isinstance(response.parsed, schema):
                    return response.parsed
                reason = response.candidates[0].finish_reason if response.candidates else "응답 없음"
                raise GeminiCallFailed(f"응답을 해석하지 못했다({reason})")
            log(f"  {model} 오류({detail}) {attempt}/{tries}")
            self.models.append(self.models.pop(0))
            if attempt < tries and attempt % len(self.models) == 0:
                time.sleep(delay)
        raise GeminiCallFailed(detail)

    def _before_call(self, kind: str) -> None:
        while self._model_calls.get(self.models[0], 0) >= self.max_calls and len(self.models) > 1:
            self.models.pop(0)
        if self._model_calls.get(self.models[0], 0) >= self.max_calls:
            raise GeminiUnavailable(f"하루 호출 상한 {self.max_calls}회에 도달했다")
        if time.monotonic() > self._deadline:
            raise GeminiUnavailable(f"생성 제한 시간 {TIME_BUDGET // 60}분이 지났다")
        wait = self._last_call + MIN_CALL_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        self._model_calls[self.models[0]] = self._model_calls.get(self.models[0], 0) + 1
        self.calls[kind] = self.calls.get(kind, 0) + 1


def _retry_delay(message: str) -> float | None:
    """429 응답의 retryDelay('37s')를 읽는다."""
    match = re.search(r"retryDelay\W+(\d+(?:\.\d+)?)s", message)
    return min(float(match.group(1)) + 1, 90) if match else None


# ---------------------------------------------------------------- 생성 공통


@dataclass
class PartReport:
    """파트별 통계. attempts는 생성 요청 횟수라서 재시도 = attempts - 1이다."""

    questions: int = 0
    attempts: int = 0
    first_pass: int = 0
    regenerated: int = 0
    reserve: int = 0
    missing: int = 0
    rejections: list[str] = field(default_factory=list)

    def reject(self, attempt: int, no: int, errors: Sequence[str]) -> None:
        where = "세트 전체" if no == 0 else f"{no}번"
        self.rejections.append(f"시도 {attempt} {where}: " + " / ".join(errors))

    def accept(self, attempt: int, count: int = 1) -> None:
        if attempt == 1:
            self.first_pass += count
        else:
            self.regenerated += count


def tidy(q: QuestionDraft, seed: str) -> None:
    """모양만 다른 빈칸을 통일하고, 정답이 앞 번호에 몰리지 않게 보기를 섞는다."""
    q.question = re.sub(r"_{3,}|-{3,}|—{2,}", "-------", q.question)
    q.options = [o.strip() for o in q.options]
    if len(q.options) == 4 and 0 <= q.answer_index <= 3:
        order = list(range(4))
        random.Random(seed).shuffle(order)
        q.options = [q.options[i] for i in order]
        q.answer_index = order.index(q.answer_index)


def tidy_passage(draft: ReadingSetDraft) -> None:
    """글자로 적힌 \\n을 줄바꿈으로 바꾸고, 문장 고르기 빈칸 뒤의 군더더기 마침표를 지운다.

    보기가 마침표로 끝나는 완전한 문장이라, 남겨 두면 정답을 넣었을 때 마침표가 겹친다.
    """
    text = draft.passage_text.replace("\\n", "\n").strip()
    for q in draft.questions:
        if q.category == SENTENCE_CATEGORY:
            text = re.sub(rf"(\[\[{q.no}\]\])\s*\.", r"\1", text)
    draft.passage_text = text


def cross_check(client, questions: Sequence[QuestionDraft], passage: str = "") -> dict[int, list[str]]:
    """문항 번호 → 탈락 사유. 풀이 호출이 실패하면 검증되지 않았으므로 모두 탈락이다."""
    if not questions:
        return {}
    try:
        batch = client.generate(
            prompts.solve_prompt(questions, passage), SolveBatch, kind="교차 풀이", temperature=0.0
        )
    except (GeminiCallFailed, GeminiUnavailable) as exc:
        return {q.no: [f"교차 풀이 호출 실패: {exc}"] for q in questions}
    results = {r.no: r for r in batch.results}
    return {q.no: validate.check_solution(q, results.get(q.no)) for q in questions}


# ---------------------------------------------------------------- Part 5 · 회화


def generate_items(
    client,
    slots: Sequence[Slot],
    make_prompt: Callable[[Sequence[Slot], dict[int, list[str]]], str],
    schema: type[BaseModel],
    check: Callable[[QuestionDraft, Slot], list[str]],
    report: PartReport,
    seed: str,
    narrow: Callable[[Slot, dict[int, QuestionDraft]], Slot] = lambda slot, done: slot,
) -> dict[int, QuestionDraft]:
    """자리마다 문항을 채운다. 탈락한 자리만 다시 요청한다.

    narrow: 이미 통과한 문항을 보고 남은 자리의 조건을 좁힌다(회화 패턴 중복 방지).
    """
    done: dict[int, QuestionDraft] = {}
    feedback: dict[int, list[str]] = {}
    for attempt in range(1, MAX_RETRIES + 2):
        pending = [narrow(s, done) for s in slots if s.no not in done]
        if not pending:
            break
        report.attempts += 1
        try:
            batch = client.generate(
                make_prompt(pending, feedback), schema, kind="생성", temperature=1.0
            )
        except GeminiUnavailable as exc:
            report.reject(attempt, 0, [f"Gemini 사용 불가: {exc}"])
            break  # 이미 통과한 문항은 살린다
        except GeminiCallFailed as exc:
            report.reject(attempt, 0, [str(exc)])
            continue

        feedback = {}
        drafts = {q.no: q for q in batch.questions}
        passed: dict[int, QuestionDraft] = {}
        for slot in pending:
            draft = drafts.get(slot.no)
            if draft is None:
                feedback[slot.no] = ["문항이 빠졌다"]
                continue
            tidy(draft, f"{seed}-{slot.no}-{attempt}")
            # 같은 응답 안에서 먼저 통과한 문항과도 겹치면 안 된다.
            errors = check(draft, narrow(slot, done | passed))
            if errors:
                feedback[slot.no] = errors
            else:
                passed[slot.no] = draft

        for no, errors in cross_check(client, list(passed.values())).items():
            if errors:
                feedback[no] = errors
            else:
                done[no] = passed[no]
                report.accept(attempt)
        for no, errors in sorted(feedback.items()):
            report.reject(attempt, no, errors)
    return done


def narrow_patterns(slot: Slot, done: dict[int, QuestionDraft]) -> Slot:
    used = {q.pattern_id for q in done.values() if isinstance(q, ConversationDraft)}
    return replace(slot, patterns=tuple(p for p in slot.patterns if p not in used))


# ---------------------------------------------------------------- 독해 세트


def generate_reading(
    client,
    part: str,
    kind_of_doc: str,
    slots: Sequence[Slot],
    avoid: Avoid,
    report: PartReport,
    seed: str,
) -> ReadingSetDraft | None:
    """지문이 문제면 세트 전체를, 문항이 문제면 그 문항만 다시 만든다."""
    draft: ReadingSetDraft | None = None
    verified: set[int] = set()
    feedback: dict[int, list[str]] = {}

    for attempt in range(1, MAX_RETRIES + 2):
        report.attempts += 1
        try:
            if draft is None:
                verified = set()
                candidate = client.generate(
                    prompts.reading_set_prompt(part, kind_of_doc, slots, avoid, feedback),
                    ReadingSetDraft, kind="생성", temperature=1.0,
                )
                tidy_passage(candidate)
                fresh = candidate.questions
            else:
                todo = [Slot(q.no, category=q.category) for q in draft.questions if q.no not in verified]
                batch = client.generate(
                    prompts.reading_question_prompt(part, draft, todo, feedback),
                    QuestionBatch, kind="생성", temperature=1.0,
                )
                categories = {s.no: s.category for s in todo}
                fresh = [q for q in batch.questions if q.no in categories]
                for q in fresh:
                    q.category = categories[q.no]
                replaced = {q.no: q for q in draft.questions} | {q.no: q for q in fresh}
                candidate = draft.model_copy(update={"questions": list(replaced.values())})
        except GeminiUnavailable as exc:
            report.reject(attempt, 0, [f"Gemini 사용 불가: {exc}"])
            return None
        except GeminiCallFailed as exc:
            report.reject(attempt, 0, [str(exc)])
            continue

        for q in fresh:
            tidy(q, f"{seed}-{q.no}-{attempt}")
        candidate.questions.sort(key=lambda q: q.no)

        errors = validate.check_reading_set(candidate, part)
        if errors:
            feedback = {0: errors}
            report.reject(attempt, 0, errors)
            # 문항만 바꿨는데 세트가 깨졌다면 지문은 멀쩡하므로 직전 세트를 유지한다.
            continue

        draft, feedback = candidate, {}
        to_solve = []
        for q in draft.questions:
            if q.no in verified:
                continue
            errors = validate.check_reading_question(q, part, draft.passage_text)
            if errors:
                feedback[q.no] = errors
            else:
                to_solve.append(q)
        for no, errors in cross_check(client, to_solve, draft.passage_text).items():
            if errors:
                feedback[no] = errors
            else:
                verified.add(no)
                report.accept(attempt)
        for no, errors in sorted(feedback.items()):
            report.reject(attempt, no, errors)
        if len(verified) == len(slots):
            return draft
    return None


# ---------------------------------------------------------------- 예비 문제


def pick_reserve(pool: Sequence[BaseModel], state: dict, taken: set[str]) -> BaseModel | None:
    """아직 안 쓴 것, 그다음 쓴 지 오래된 것 순서로 고른다."""
    free = [item for item in pool if item.reserve_id not in taken]
    if not free:
        return None
    chosen = min(free, key=lambda i: (state["reserve_used"].get(i.reserve_id, ""), i.reserve_id))
    taken.add(chosen.reserve_id)
    return chosen.model_copy(deep=True)


def load_reserve(name: str, model: type[T]) -> list[T]:
    """검수해 둔 예비 문제. 파일의 id가 그대로 reserve_id가 된다."""
    items = read_json(DATA_DIR / "reserve" / f"{name}.json") or []
    return [model.model_validate(d | {"reserve_id": d["id"]}) for d in items]


# ---------------------------------------------------------------- 하루치 조립


def finished(items: Sequence[Question], count: int) -> list:
    """빠진 문항도 예비 문제도 없으면 그대로, 아니면 빈 목록."""
    return list(items) if len(items) == count and not any(q.reserve_id for q in items) else []


def build_day(
    client, day: date, state: dict, existing: DailySet | None = None
) -> tuple[DailySet, dict[str, PartReport]]:
    """existing을 주면 그중 온전한 파트는 남기고 나머지 파트만 새로 만든다."""
    index = day_index(day)
    date_str = day.isoformat()
    part = reading_part(index)
    avoid = recent(state, day)
    taken: set[str] = set()
    reports = {name: PartReport() for name in ("part5", part, "conversation")}
    kept5 = finished(existing.part5, 4) if existing else []
    kept_c = finished(existing.conversation, 5) if existing else []
    kept_reading = existing.reading_set if existing else None
    if kept_reading and kept_reading.reserve_id:
        kept_reading = None

    # Part 5
    slots5 = part5_slots(index)
    report = reports["part5"]
    log(f"[{date_str}] part5 생성")
    drafts = {} if kept5 else generate_items(
        client, slots5,
        lambda s, fb: prompts.part5_prompt(s, avoid, fb),
        QuestionBatch,
        lambda q, s: validate.check_part5(q, s.category),
        report, f"{date_str}-p5",
    )
    pool5 = load_reserve("part5", Question)
    part5 = kept5
    for slot in [] if kept5 else slots5:
        new_id = f"{date_str}_p5_{slot.no}"
        if slot.no in drafts:
            part5.append(Question(id=new_id, part="part5", **drafts[slot.no].model_dump(exclude={"no"})))
        elif q := pick_reserve([q for q in pool5 if q.category == slot.category], state, taken):
            part5.append(q.model_copy(update={"id": new_id}))
            report.reserve += 1
        else:
            report.missing += 1
    report.questions = len(part5)

    # Part 6 또는 7
    report = reports[part]
    slots = reading_slots(index)
    prefix = {"part6": "p6", "part7": "p7"}[part]
    log(f"[{date_str}] {part} 생성")
    draft = None if kept_reading else generate_reading(
        client, part, doc_type(index), slots, avoid, report, f"{date_str}-{prefix}"
    )
    reading: ReadingSet | None = kept_reading
    if kept_reading:
        pass
    elif draft:
        reading = ReadingSet(
            part=part,
            doc_type=doc_type(index),
            questions=[
                Question(
                    id=f"{date_str}_{prefix}_{q.no}", part=part,
                    blank_no=q.no if part == "part6" else None,
                    **q.model_dump(exclude={"no"}),
                )
                for q in draft.questions
            ],
            **draft.model_dump(exclude={"questions"}),
        )
    else:
        report.first_pass = report.regenerated = 0  # 통과한 문항이 있어도 세트째 버렸다
        if chosen := pick_reserve(load_reserve(part, ReadingSet), state, taken):
            for no, q in enumerate(chosen.questions, 1):
                q.id = f"{date_str}_{prefix}_{no}"
            reading = chosen
            report.reserve = len(chosen.questions)
        else:
            report.missing = len(slots)
    report.questions = len(reading.questions) if reading else 0

    # 회화
    report = reports["conversation"]
    slots_c = conversation_slots(index, required_patterns(state))
    log(f"[{date_str}] conversation 생성")
    drafts = {} if kept_c else generate_items(
        client, slots_c,
        lambda s, fb: prompts.conversation_prompt(s, avoid, fb),
        ConversationBatch,
        lambda q, s: validate.check_conversation(q, s.theme, s.patterns)
        or validate.check_focus(q, s.focus),
        report, f"{date_str}-cv", narrow_patterns,
    )
    pool_c = load_reserve("conversation", ConversationQuestion)
    filled: dict[int, ConversationQuestion] = {
        no: ConversationQuestion(
            id=f"{date_str}_cv_{no}",
            **(d.model_dump(exclude={"no"}) | {"category": PATTERNS[d.pattern_id]}),
        )
        for no, d in drafts.items()
    }
    filled |= dict(enumerate(kept_c, 1))
    for slot in slots_c:
        if slot.no in filled:
            continue
        allowed = set(slot.patterns) - {q.pattern_id for q in filled.values()}
        usable = [q for q in pool_c if q.pattern_id in allowed]
        # 패턴 순환이 먼저이고, 같은 주제의 예비 문제가 있으면 그것을 쓴다.
        usable = [q for q in usable if q.theme == slot.theme] or usable
        if q := pick_reserve(usable, state, taken):
            filled[slot.no] = q.model_copy(update={"id": f"{date_str}_cv_{slot.no}"})
            report.reserve += 1
        else:
            report.missing += 1
    conversation = [filled[no] for no in sorted(filled)]
    report.questions = len(conversation)

    result = DailySet(
        date=date_str, day_index=index, part5=part5, reading_set=reading, conversation=conversation
    )
    return result, reports


# ---------------------------------------------------------------- 실행


def log(message: str) -> None:
    print(message, flush=True)


def generated_count(day: DailySet) -> int:
    """예비 문제가 아닌, 새로 만든 문항 수."""
    reading = day.reading_set
    from_set = reading.questions if reading and not reading.reserve_id else []
    return sum(not q.reserve_id for q in [*day.part5, *from_set, *day.conversation])


def add_audio(day: DailySet, out_dir: Path) -> None:
    """실제 음성은 저장소 루트의 audio/에, dry-run 음성은 .dry-run/audio/에 둔다."""
    audio_dir = (ROOT if out_dir == DATA_DIR else out_dir) / "audio"
    log(f"[{day.date}] 음성 생성")
    total = len(tts.plan_clips(day))
    failures = tts.synthesize_day(day, audio_dir)
    log(f"음성: {total - len(failures)}/{total}개 생성")
    for line in failures:
        log(f"    실패 {line}")


def heal_audio(data_dir: Path, audio_root: Path, today: date, limit: int = 3) -> None:
    """최근 30일 중 음성 파일이 빠진 날짜를 최신순으로 limit개까지 다시 만든다(캐시가 사라진 경우 등)."""
    oldest = (today - timedelta(days=29)).isoformat()
    for path in sorted((data_dir / "history").glob("*.json"), reverse=True):
        if limit == 0 or path.stem < oldest:
            return
        day = load_day(path)
        folder = audio_root / "audio" / day.date
        linked = 'audio":null' not in day.model_dump_json()  # 파일만 있고 연결이 비어 있을 수도 있다
        if linked and all((folder / f"{clip.name}.mp3").exists() for clip in tts.plan_clips(day)):
            continue
        add_audio(day, data_dir)
        write_json(path, day.model_dump())
        limit -= 1


def print_report(day: DailySet, reports: dict[str, PartReport], client) -> None:
    log(f"\n== {day.date} (day_index {day.day_index}) ==")
    for name, r in reports.items():
        log(
            f"{name}: {r.questions}문항 | 첫 시도 통과 {r.first_pass}, 재생성 통과 {r.regenerated}, "
            f"예비 {r.reserve}, 빠짐 {r.missing} | 재시도 {max(0, r.attempts - 1)}회"
        )
        for line in r.rejections:
            log(f"    탈락 {line}")
    log(f"Gemini 호출 {client.total_calls}회 {client.calls}")


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="하루치 영어 문제 생성")
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="YYYY-MM-DD (기본: 오늘이 없으면 오늘, 있으면 내일)")
    parser.add_argument("--dry-run", action="store_true", help=".dry-run/에만 저장")
    parser.add_argument("--force", action="store_true", help="이미 있는 날짜를 덮어쓴다")
    parser.add_argument("--audio-only", action="store_true", help="이미 있는 날짜의 음성만 다시 만든다")
    args = parser.parse_args(argv)
    code = run(args)
    if code == 0 and not args.date and not args.dry_run:
        heal_audio(DATA_DIR, ROOT, today_kst())
        refresh_today(DATA_DIR)
    return code


def run(args: argparse.Namespace) -> int:
    out_dir = DRY_RUN_DIR if args.dry_run else DATA_DIR
    # 만드는 동안 자정이 지나도 대상 날짜가 바뀌지 않게 여기서 한 번만 정한다.
    day = args.date or next_target(out_dir, today_kst())
    if day is None:
        log("오늘과 내일 문제가 모두 있어 건너뛴다")
        refresh_today(out_dir)
        return 0
    existing = load_day(out_dir / "history" / f"{day.isoformat()}.json")
    if args.audio_only:
        if not existing:
            log(f"{day} 문제가 없어 음성을 만들 수 없다")
            return 1
        add_audio(existing, out_dir)
        write_json(out_dir / "history" / f"{day}.json", existing.model_dump())
        refresh_today(out_dir)
        return 0
    if existing and args.date and not args.force:
        log(f"{day} 문제가 이미 있어 건너뛴다. 다시 만들려면 --force")
        refresh_today(out_dir)
        return 0

    load_dotenv(ROOT / ".env")
    api_key, model = os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_MODEL")
    if not api_key or not model:
        log("GEMINI_API_KEY와 GEMINI_MODEL을 .env나 환경변수에 설정해야 한다")
        return 2

    state = empty_state() | (
        read_json(out_dir / "state.json") or read_json(DATA_DIR / "state.json") or {}
    )
    if existing:
        forget_day(state, existing)

    client = GeminiClient(api_key, model, os.getenv("GEMINI_FALLBACK_MODEL", ""))
    # 날짜를 직접 주고 --force면 전부 새로, 자동 실행이면 내일 것의 모자란 파트만 만든다.
    result, reports = build_day(client, day, state, None if args.date else existing)
    print_report(result, reports, client)
    if not (result.part5 or result.reading_set or result.conversation):
        log("만들어진 문항이 없어 저장하지 않는다")
        return 1

    if existing and not args.date and generated_count(result) <= generated_count(existing):
        log("내일 문제가 나아지지 않아 그대로 둔다. 다음 실행에서 다시 해 본다")
        refresh_today(out_dir)
        return 0
    if existing and generated_count(result) < generated_count(existing):
        log("새 결과에 예비 문제가 더 많아 기존 파일을 그대로 둔다(Gemini 한도나 오류를 확인할 것)")
        return 1

    add_audio(result, out_dir)
    remember_day(state, result)
    save_day(out_dir, result, state)
    if args.dry_run:
        write_json(
            out_dir / "reports" / f"{day}.json",
            {"calls": client.calls, "parts": {k: vars(r) for k, r in reports.items()}},
        )
    log(f"저장: {out_dir / 'history' / (day.isoformat() + '.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
