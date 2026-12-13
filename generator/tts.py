"""edge-tts 음성 생성.

공식 API가 아니라 언제든 막힐 수 있다. 그래서 어떤 실패도 밖으로 던지지 않고,
만들지 못한 음성만 audio=None으로 남긴다(웹앱이 브라우저 음성으로 대체한다).
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .schemas import DailySet, ReadingSet

# 억양별 (여성, 남성)
VOICES = {
    "us": ("en-US-AvaNeural", "en-US-AndrewNeural"),
    "gb": ("en-GB-SoniaNeural", "en-GB-RyanNeural"),
    "au": ("en-AU-NatashaNeural", "en-AU-WilliamMultilingualNeural"),
    "ca": ("en-CA-ClaraNeural", "en-CA-LiamNeural"),
}
ACCENTS = list(VOICES)

CONCURRENCY = 4
TRIES = 3
TIMEOUT = 30  # 초, 파일 하나당
MIN_BYTES = 1000  # 이보다 작으면 소리가 없는 파일로 본다


@dataclass
class Clip:
    """MP3 하나. assign은 성공하면 경로를, 실패하면 None을 받는다."""

    name: str
    text: str
    voice: str
    assign: Callable[[str | None], None]


# ---------------------------------------------------------------- 억양 배정


def passage_voice(index: int) -> str:
    """지문 억양은 날마다 바뀌고, Part 6과 7 모두 네 억양을 골고루 만난다."""
    half, odd = divmod(index, 2)
    accent = ACCENTS[(half + 2 * odd) % len(ACCENTS)]
    return VOICES[accent][half // len(ACCENTS) % 2]


def sentence_voice(index: int, position: int, total: int) -> tuple[str, str]:
    """(문장, 답변) 목소리. 미국 억양이 기본이고 하루 한 문항만 다른 억양이다."""
    foreign = position == index % total
    accent = ACCENTS[1 + index % 3] if foreign else "us"
    first = (index + position) % 2
    return VOICES[accent][first], VOICES[accent][1 - first]


# ---------------------------------------------------------------- 읽을 글


def passage_speech(reading: ReadingSet) -> str:
    """빈칸을 정답으로 채우고, 마침표 없는 줄(날짜·장소 목록)에서 끊어 읽게 한다."""
    text = reading.passage_text
    for q in reading.questions:
        if q.blank_no:
            text = text.replace(f"[[{q.blank_no}]]", q.options[q.answer_index])
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(line if line[-1] in ".!?,:;" else line + "." for line in lines)


def plan_clips(day: DailySet) -> list[Clip]:
    clips: list[Clip] = []

    def add(name: str, text: str, voice: str, target: object, attribute: str) -> None:
        clips.append(Clip(name, text, voice, lambda path: setattr(target, attribute, path)))

    for position, q in enumerate(day.part5):
        voice, _ = sentence_voice(day.day_index, position, len(day.part5))
        add(_short_name(q.id), q.completed_sentence, voice, q, "audio")

    if reading := day.reading_set:
        reading.voice = passage_voice(day.day_index)
        add("passage", passage_speech(reading), reading.voice, reading, "passage_audio")
        for q in reading.questions:
            add(_short_name(q.id), q.completed_sentence, reading.voice, q, "audio")

    for position, q in enumerate(day.conversation):
        voice, reply_voice = sentence_voice(day.day_index, position, len(day.conversation))
        add(_short_name(q.id), q.completed_sentence, voice, q, "audio")
        add(f"{_short_name(q.id)}_reply", q.sample_reply, reply_voice, q, "sample_reply_audio")
    return clips


def _short_name(question_id: str) -> str:
    """2026-12-14_p5_1 → p5_1"""
    return question_id.split("_", 1)[1]


# ---------------------------------------------------------------- 합성


async def _edge_save(text: str, voice: str, path: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice).save(str(path))


async def _make_clip(clip: Clip, folder: Path, limit: asyncio.Semaphore) -> str | None:
    """성공하면 None, 실패하면 이유를 돌려준다."""
    target = folder / f"{clip.name}.mp3"
    partial = folder / f"{clip.name}.part"
    reason = ""
    async with limit:
        for attempt in range(1, TRIES + 1):
            try:
                await asyncio.wait_for(_edge_save(clip.text, clip.voice, partial), TIMEOUT)
                if partial.stat().st_size >= MIN_BYTES:
                    partial.replace(target)
                    return None
                reason = "파일이 비어 있다"
            except Exception as exc:  # 라이브러리·네트워크의 어떤 오류든 이 파일만 포기한다
                reason = f"{type(exc).__name__}: {exc}"[:200]
            if attempt < TRIES:
                await asyncio.sleep(attempt)
    partial.unlink(missing_ok=True)
    target.unlink(missing_ok=True)  # 다시 만들 때 예전 문장의 음성이 남지 않게 한다
    return reason


async def _make_all(clips: list[Clip], folder: Path) -> list[str | None]:
    limit = asyncio.Semaphore(CONCURRENCY)
    return await asyncio.gather(*(_make_clip(clip, folder, limit) for clip in clips))


def synthesize_day(day: DailySet, audio_dir: Path) -> list[str]:
    """audio_dir/날짜/*.mp3를 만들고 각 audio 필드를 채운다. 실패 목록을 돌려준다."""
    clips = plan_clips(day)
    folder = audio_dir / day.date
    try:
        folder.mkdir(parents=True, exist_ok=True)
        reasons = asyncio.run(_make_all(clips, folder))
    except Exception as exc:
        reasons = [f"{type(exc).__name__}: {exc}"] * len(clips)

    failures = []
    for clip, reason in zip(clips, reasons, strict=True):
        clip.assign(None if reason else f"audio/{day.date}/{clip.name}.mp3")
        if reason:
            failures.append(f"{clip.name}: {reason}")
    return failures
