"""음성 생성 (로드맵 2단계에서 구현)."""

from pathlib import Path

from .schemas import DailySet


def synthesize_day(day: DailySet, audio_dir: Path) -> None:
    """하루치 MP3를 만들고 각 문항의 audio 필드를 채운다. 아직 아무 일도 하지 않는다."""
