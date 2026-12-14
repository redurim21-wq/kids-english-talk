"""날짜·배정·state 계산."""

from datetime import date, datetime, timedelta, timezone

import pytest

from generator import generate_daily as g
from generator.schemas import FOCUSES, GRAMMAR_CATEGORIES, PATTERNS


def test_day_index_starts_at_zero_and_counts_days():
    assert g.day_index(g.START_DATE) == 0
    assert g.day_index(g.START_DATE + timedelta(days=7)) == 7
    assert g.day_index(date(2027, 1, 1), start=date(2026, 12, 31)) == 1


def test_day_index_counts_leap_day():
    assert g.day_index(date(2028, 3, 1), start=date(2028, 2, 28)) == 2


def test_parts_alternate_across_month_ends():
    """31일 → 1일처럼 홀수 날짜가 이어져도 Part 6과 7은 번갈아 나와야 한다."""
    parts = [g.reading_part(g.day_index(g.START_DATE + timedelta(days=i))) for i in range(800)]
    assert parts[0] == "part6"
    assert all(a != b for a, b in zip(parts, parts[1:]))


def test_parity_works_before_start_date():
    assert g.reading_part(-1) == "part7"
    assert g.reading_part(-2) == "part6"


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        (datetime(2026, 12, 13, 14, 59, tzinfo=timezone.utc), date(2026, 12, 13)),
        (datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc), date(2026, 12, 14)),
        (datetime(2026, 12, 13, 20, 17, tzinfo=timezone.utc), date(2026, 12, 14)),  # 예약 실행 시각
    ],
)
def test_today_uses_seoul_time(monkeypatch, utc, expected):
    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return utc.astimezone(tz)

    monkeypatch.setattr(g, "datetime", FakeDatetime)
    assert g.today_kst() == expected


@pytest.mark.parametrize("index", range(10))
def test_grammar_never_overlaps_between_part5_and_part6(index):
    part5, part6 = g.grammar_split(index)
    assert (len(part5), len(part6)) == (3, 2)
    assert set(part5) | set(part6) == set(GRAMMAR_CATEGORIES)


@pytest.mark.parametrize("index", [0, 1])
def test_conversation_theme_counts(index):
    themes = [s.theme for s in g.conversation_slots(index, [1, 2, 3])]
    assert themes.count("family") == 2
    assert sorted([themes.count("travel"), themes.count("work")]) == [1, 2]


@pytest.mark.parametrize("index", range(6))
def test_conversation_focus_is_balanced(index):
    focuses = [s.focus for s in g.conversation_slots(index, [1, 2, 3])]
    assert sorted(focuses.count(f) for f in FOCUSES) == [1, 2, 2]


def test_required_patterns_prefers_low_count_then_oldest():
    state = g.empty_state()
    assert g.required_patterns(state) == [1, 2, 3]
    state["pattern_counts"] = {str(p): 2 for p in PATTERNS} | {"9": 1, "4": 1, "7": 1, "5": 1}
    state["pattern_last_used"] = {"9": "2026-12-14", "4": "2026-12-16", "7": "2026-12-15", "5": "2026-12-17"}
    assert g.required_patterns(state) == [9, 7, 4]


def test_recent_only_returns_previous_14_days():
    state = g.empty_state()
    state["recent_words"] = {
        "2026-12-01": ["old"], "2026-12-06": ["edge"], "2026-12-19": ["fresh"], "2026-12-20": ["same-day"],
    }
    assert g.recent(state, date(2026, 12, 20)).words == ["edge", "fresh"]
