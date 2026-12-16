"""음성 배정과 실패 처리. 네트워크 대신 가짜 합성 함수를 쓴다."""

import json
from datetime import date, timedelta

import pytest

from generator import generate_daily as g
from generator import tts
from generator.schemas import ConversationQuestion, DailySet, Question, ReadingSet


def make_day(index=0, part="part6") -> DailySet:
    def load(name, model):
        path = g.DATA_DIR / "reserve" / f"{name}.json"
        return [model.model_validate(d) for d in json.loads(path.read_text(encoding="utf-8"))]

    day = DailySet(
        date="2026-12-14", day_index=index,
        part5=load("part5", Question)[:4],
        reading_set=load(part, ReadingSet)[0],
        conversation=load("conversation", ConversationQuestion)[:5],
    )
    groups = {"p5": day.part5, "rd": day.reading_set.questions, "cv": day.conversation}
    for prefix, questions in groups.items():
        for no, q in enumerate(questions, 1):
            q.id = f"2026-12-14_{prefix}_{no}"
    return day


@pytest.fixture
def fake_edge(monkeypatch):
    """bad에 든 글자가 포함된 문장은 실패한다."""
    bad: set[str] = set()

    async def save(text, voice, path):
        if any(b in text for b in bad):
            raise ConnectionError("403")
        path.write_bytes(b"x" * 5000)

    async def no_sleep(_):
        return None

    monkeypatch.setattr(tts, "_edge_save", save)
    monkeypatch.setattr(tts.asyncio, "sleep", no_sleep)
    return bad


def test_every_field_is_filled(tmp_path, fake_edge):
    day = make_day()
    assert tts.synthesize_day(day, tmp_path) == []
    assert day.part5[0].audio == "audio/2026-12-14/p5_1.mp3"
    assert day.reading_set.passage_audio == "audio/2026-12-14/passage.mp3"
    assert day.conversation[0].sample_reply_audio == "audio/2026-12-14/cv_1_reply.mp3"
    assert len(list((tmp_path / "2026-12-14").glob("*.mp3"))) == 4 + 1 + 4 + 5 * 2


def test_one_failure_leaves_only_that_field_empty(tmp_path, fake_edge):
    day = make_day()
    old = tmp_path / "2026-12-14" / "p5_2.mp3"
    old.parent.mkdir()
    old.write_bytes(b"old" * 1000)
    fake_edge.add(day.part5[1].completed_sentence)
    failures = tts.synthesize_day(day, tmp_path)
    assert len(failures) == 1 and failures[0].startswith("p5_2")
    assert day.part5[1].audio is None and day.part5[0].audio
    assert not old.exists()


def test_total_outage_does_not_raise(tmp_path, fake_edge):
    fake_edge.add("")
    day = make_day()
    assert len(tts.synthesize_day(day, tmp_path)) == 19
    assert day.part5[0].audio is None and day.reading_set.passage_audio is None


def test_day_without_reading_set(tmp_path, fake_edge):
    day = make_day()
    day.reading_set = None
    assert tts.synthesize_day(day, tmp_path) == []


def test_passage_speech_fills_blanks_and_ends_lines():
    text = tts.passage_speech(make_day().reading_set)
    assert "[[" not in text and "will begin at 8 A.M." in text
    reading = make_day(part="part7").reading_set
    reading.passage_text = "Room: Hall B\nDate: October 14\n\nThank you."
    assert tts.passage_speech(reading) == "Room: Hall B.\nDate: October 14.\nThank you."


def test_passage_accent_changes_daily_and_covers_both_parts():
    voices = [tts.passage_voice(i) for i in range(16)]
    accents = [v[:5] for v in voices]
    assert all(a != b for a, b in zip(accents, accents[1:]))
    assert len(set(accents[0:8:2])) == len(set(accents[1:8:2])) == 4
    assert len(set(voices[::2])) == 8  # 16일 동안 남녀 목소리도 모두 나온다


@pytest.mark.parametrize("index", range(12))
def test_sentences_are_mostly_american(index):
    pairs = [tts.sentence_voice(index, p, 5) for p in range(5)]
    assert sum(v.startswith("en-US") for v, _ in pairs) == 4
    assert all(v != reply and v[:5] == reply[:5] for v, reply in pairs)


def test_heal_audio_only_touches_days_with_missing_files(tmp_path, monkeypatch):
    day = make_day()
    g.save_day(tmp_path, day, g.empty_state())
    healed = []
    monkeypatch.setattr(g, "add_audio", lambda d, out: healed.append(d.date))
    when = date.fromisoformat(day.date)
    g.heal_audio(tmp_path, tmp_path, when)
    assert healed == [day.date]
    folder = tmp_path / "audio" / day.date
    folder.mkdir(parents=True)
    for clip in g.tts.plan_clips(day):
        (folder / f"{clip.name}.mp3").touch()
        clip.assign(f"audio/{day.date}/{clip.name}.mp3")
    g.heal_audio(tmp_path, tmp_path, when)  # 파일은 있어도 JSON에 연결돼 있지 않다
    assert healed == [day.date] * 2
    g.save_day(tmp_path, day, g.empty_state())
    g.heal_audio(tmp_path, tmp_path, when)
    g.heal_audio(tmp_path, tmp_path / "gone", when + timedelta(days=30))
    assert healed == [day.date] * 2


def test_force_keeps_better_existing_day(tmp_path, monkeypatch):
    """한도가 소진된 채 --force를 돌려도 정상 문항이 예비 문제로 덮이지 않는다."""
    good = make_day()
    worse = good.model_copy(deep=True)
    for q in worse.part5:
        q.reserve_id = "r"
    monkeypatch.setattr(g, "DRY_RUN_DIR", tmp_path)
    monkeypatch.setattr(g, "GeminiClient", lambda *_: None)
    monkeypatch.setattr(g, "build_day", lambda *_: (worse, {}))
    monkeypatch.setattr(g, "print_report", lambda *_: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", "test")
    g.save_day(tmp_path, good, g.empty_state())
    day = date.fromisoformat(good.date).isoformat()
    assert g.main(["--date", day, "--dry-run", "--force"]) == 1
    assert g.load_day(tmp_path / "history" / f"{day}.json") == good
