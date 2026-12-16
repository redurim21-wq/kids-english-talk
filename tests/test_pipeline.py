"""재시도·예비 문제·저장 흐름. Gemini 대신 가짜 클라이언트를 쓴다."""

import json
import re
from datetime import timedelta

import pytest

from generator import generate_daily as g
from generator.schemas import (
    ConversationBatch,
    QuestionBatch,
    ReadingSetDraft,
    SolveBatch,
)


def reserve(name):
    return json.loads((g.DATA_DIR / "reserve" / f"{name}.json").read_text(encoding="utf-8"))


class FakeClient:
    """예비 문제를 생성 결과인 척 돌려준다. wrong_solves번째까지의 풀이는 일부러 틀린다."""

    def __init__(self, wrong_solves=0, fail=None):
        self.wrong_solves, self.fail = wrong_solves, fail
        self.calls, self.prompts, self.answers = {}, [], {}

    @property
    def total_calls(self):
        return sum(self.calls.values())

    def generate(self, prompt, schema, *, kind, temperature):
        self.calls[kind] = self.calls.get(kind, 0) + 1
        self.prompts.append(prompt)
        if self.fail:
            raise self.fail
        if schema is SolveBatch:
            return self._solve(prompt)
        if schema is ReadingSetDraft:
            data = reserve("part6" if "Part 6 장문" in prompt else "part7")[0]
            for no, q in enumerate(data["questions"], 1):
                q["no"] = no
            return self._remember(ReadingSetDraft.model_validate(data))
        items = []
        if "아래 지문은 고치지 말고" in prompt:
            pool = reserve("part6" if "[Part 6 문항 규칙]" in prompt else "part7")[0]["questions"]
            wanted = re.findall(r"^- no (\d): category", prompt, re.M)
            items = [pool[int(no) - 1] | {"no": int(no)} for no in wanted]
        elif schema is QuestionBatch:
            for no, category in re.findall(r"^- no (\d): category '(.+?)'", prompt, re.M):
                q = next(d for d in reserve("part5") if d["category"] == category)
                items.append(q | {"no": int(no)})
        else:
            used = set()
            for no, theme, rest in re.findall(r"^- no (\d): theme '(\w+)'.*?pattern_id (.+)$", prompt, re.M):
                allowed = [int(p) for p in re.findall(r"(\d+) \(", rest) if int(p) not in used]
                used.add(allowed[0])
                q = next(d for d in reserve("conversation") if d["pattern_id"] == allowed[0])
                items.append(q | {"no": int(no), "theme": theme})
        return self._remember(schema.model_validate({"questions": items}))

    def _remember(self, batch):
        for q in batch.questions:
            self.answers[tuple(sorted(q.options))] = q.options[q.answer_index]
        return batch

    def _solve(self, prompt):
        wrong = self.calls["교차 풀이"] <= self.wrong_solves
        items = json.loads(prompt.split("[문항]\n")[1])
        results = []
        for item in items:
            right = item["options"].index(self.answers[tuple(sorted(item["options"]))])
            results.append({
                "no": item["no"], "reason": "r", "only_one_correct": True,
                "answer_index": (right + 1) % 4 if wrong else right,
            })
        return SolveBatch.model_validate({"results": results})


@pytest.fixture(autouse=True)
def any_focus(monkeypatch):
    """예비 문제를 생성 결과로 쓰므로 묻는 방식은 따지지 않는다(test_validate.py에서 검사)."""
    monkeypatch.setattr(g.validate, "check_focus", lambda q, focus: [])


EVEN, ODD = g.START_DATE, g.START_DATE + timedelta(days=1)


@pytest.mark.parametrize(("day", "part", "count"), [(EVEN, "part6", 4), (ODD, "part7", 3)])
def test_happy_path(day, part, count):
    client = FakeClient()
    result, reports = g.build_day(client, day, g.empty_state())
    assert (len(result.part5), len(result.conversation)) == (4, 5)
    assert (result.reading_set.part, len(result.reading_set.questions)) == (part, count)
    assert len({q.pattern_id for q in result.conversation}) == 5
    assert client.total_calls == 6
    assert all(r.reserve == r.missing == 0 for r in reports.values())


def test_answers_are_hidden_from_solver():
    client = FakeClient()
    g.build_day(client, EVEN, g.empty_state())
    for prompt in (p for p in client.prompts if "까다로운 영어 시험 검수자" in p):
        for secret in ("completed_sentence", "explanation", "answer_index\""):
            assert secret not in prompt


def test_mismatch_regenerates_with_reason():
    client = FakeClient(wrong_solves=1)
    result, reports = g.build_day(client, EVEN, g.empty_state())
    assert len(result.part5) == 4
    assert (reports["part5"].attempts, reports["part5"].regenerated) == (2, 4)
    assert any("교차 풀이 불일치" in p for p in client.prompts)


def test_only_failed_reading_questions_are_regenerated():
    client = FakeClient(wrong_solves=1)
    report = g.PartReport()
    slots = g.reading_slots(0)
    draft = g.generate_reading(client, "part6", "사내 공지", slots, g.Avoid(), report, "s")
    assert draft is not None and (report.attempts, report.regenerated) == (2, 4)
    generation = [p for p in client.prompts if "[과제]" in p]
    assert "Part 6 장문" in generation[0] and "아래 지문은 고치지 말고" in generation[1]


def test_falls_back_to_reserve_after_three_retries():
    client = FakeClient(wrong_solves=99)
    result, reports = g.build_day(client, EVEN, g.empty_state())
    assert all(r.attempts == 1 + g.MAX_RETRIES for r in reports.values())
    assert [q.category for q in result.part5][-1] == "어휘"
    assert all(q.reserve_id for q in [*result.part5, *result.conversation])
    assert result.reading_set.reserve_id == "reserve_p6_1"
    assert result.reading_set.questions[0].id == f"{EVEN}_p6_1"
    assert {1, 2, 3} <= {q.pattern_id for q in result.conversation}
    # 최악의 경우 3파트 × 4시도 × (생성 + 풀이). 실제 실행은 GeminiClient의 상한에서 먼저 멈춘다.
    assert client.total_calls == 3 * (1 + g.MAX_RETRIES) * 2


def test_quota_exhausted_stops_calling_and_uses_reserve():
    client = FakeClient(fail=g.GeminiUnavailable("429"))
    result, _ = g.build_day(client, ODD, g.empty_state())
    assert client.total_calls == 3
    assert len(result.part5) == 4 and len(result.conversation) == 5


def test_client_stops_after_call_limit_or_time_budget(monkeypatch):
    monkeypatch.setattr(g, "MIN_CALL_INTERVAL", 0)
    client = g.GeminiClient("key", "model", max_calls=1)
    client._before_call("생성")
    with pytest.raises(g.GeminiUnavailable, match="상한"):
        client._before_call("생성")
    monkeypatch.setattr(g, "TIME_BUDGET", -1)
    with pytest.raises(g.GeminiUnavailable, match="시간"):
        g.GeminiClient("key", "model")._before_call("생성")


def test_options_are_shuffled_but_answer_follows():
    q = g.QuestionDraft.model_validate(reserve("part5")[0] | {"no": 1})
    answer = q.options[q.answer_index]
    positions = set()
    for i in range(30):
        g.tidy(q, str(i))
        assert q.options[q.answer_index] == answer
        positions.add(q.answer_index)
    assert positions == {0, 1, 2, 3}


def test_save_and_force_do_not_double_count(tmp_path):
    state = g.empty_state()
    result, _ = g.build_day(FakeClient(), EVEN, state)
    g.remember_day(state, result)
    g.save_day(tmp_path, result, state)
    assert sum(state["pattern_counts"].values()) == 5

    loaded = g.load_day(tmp_path / "history" / f"{EVEN}.json")
    assert loaded == result
    g.forget_day(state, loaded)
    g.remember_day(state, result)
    g.save_day(tmp_path, result, state)
    assert sum(state["pattern_counts"].values()) == 5
    assert len(g.read_json(tmp_path / "index.json")["days"]) == 1


def test_today_json_only_written_for_today(tmp_path, monkeypatch):
    result, _ = g.build_day(FakeClient(), ODD, g.empty_state())
    monkeypatch.setattr(g, "today_kst", lambda: ODD - timedelta(days=1))
    g.save_day(tmp_path, result, g.empty_state())
    assert not (tmp_path / "today.json").exists()
    # 만드는 중에 자정이 지나도(오늘 = 대상 다음 날) 가장 최근 문제로 바뀐다.
    monkeypatch.setattr(g, "today_kst", lambda: ODD + timedelta(days=1))
    g.refresh_today(tmp_path)
    assert g.read_json(tmp_path / "today.json")["date"] == ODD.isoformat()


def test_next_target_is_today_then_tomorrow(tmp_path):
    tomorrow = EVEN + timedelta(days=1)
    assert g.next_target(tmp_path, EVEN) == EVEN
    today_set, _ = g.build_day(FakeClient(fail=g.GeminiUnavailable("x")), EVEN, g.empty_state())
    g.save_day(tmp_path, today_set, g.empty_state())
    assert g.next_target(tmp_path, EVEN) == tomorrow  # 오늘 것은 예비 문제라도 바꾸지 않는다
    spare, _ = g.build_day(FakeClient(fail=g.GeminiUnavailable("x")), tomorrow, g.empty_state())
    g.save_day(tmp_path, spare, g.empty_state())
    assert g.next_target(tmp_path, EVEN) == tomorrow
    full, _ = g.build_day(FakeClient(), tomorrow, g.empty_state())
    g.save_day(tmp_path, full, g.empty_state())
    assert g.next_target(tmp_path, EVEN) is None


def test_only_unfinished_parts_are_rebuilt():
    half, _ = g.build_day(FakeClient(), ODD, g.empty_state())
    half.conversation[0].reserve_id = "r"
    half.part5[0].translation = half.reading_set.topic = "남겨야 할 것"
    client = FakeClient()
    result, _ = g.build_day(client, ODD, g.empty_state(), half)
    assert result.part5 == half.part5 and result.reading_set == half.reading_set
    assert g.is_complete(result) and client.total_calls == 2


def api_error(code, message="busy"):
    from google.genai import errors
    return errors.APIError(code, {"error": {"code": code, "status": "S", "message": message}})


def client_with(monkeypatch, failures, fallback="spare, third"):
    """failures: 모델 이름 → 앞에서부터 낼 오류 목록"""
    from types import SimpleNamespace
    monkeypatch.setattr(g, "MIN_CALL_INTERVAL", 0)
    monkeypatch.setattr(g.time, "sleep", lambda _: None)
    client, used = g.GeminiClient("key", "main", fallback), []

    def generate_content(*, model, contents, config):
        used.append(model)
        if failures.get(model):
            raise failures[model].pop(0)
        return SimpleNamespace(parsed=SolveBatch(results=[]))

    client._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return client, used


def solve(client):
    return client.generate("p", SolveBatch, kind="교차 풀이", temperature=0)


def test_busy_models_take_turns(monkeypatch):
    client, used = client_with(monkeypatch, {
        "main": [api_error(503)], "spare": [api_error(504)], "third": [api_error(503)],
    })
    solve(client)
    solve(client)
    assert used == ["main", "spare", "third", "main", "main"]


@pytest.mark.parametrize("error", [api_error(404), api_error(429, "PerDay")])
def test_unusable_model_is_dropped(monkeypatch, error):
    client, used = client_with(monkeypatch, {"main": [error]}, "spare")
    solve(client)
    assert used == ["main", "spare"] and client.models == ["spare"]


def test_gives_up_when_every_model_stays_busy(monkeypatch):
    client, used = client_with(monkeypatch, {"main": [api_error(503)] * 9, "spare": [api_error(503)] * 9}, "spare")
    with pytest.raises(g.GeminiCallFailed):
        solve(client)
    assert len(used) == 6


def test_patterns_rotate_within_four_days():
    state = g.empty_state()
    for i in range(4):
        result, _ = g.build_day(FakeClient(), g.START_DATE + timedelta(days=i), state)
        g.remember_day(state, result)
    assert min(state["pattern_counts"].values()) >= 1


def test_extra_period_after_sentence_blank_is_removed():
    data = reserve("part6")[0]
    for no, q in enumerate(data["questions"], 1):
        q["no"] = no
    expected = data["passage_text"]
    data["passage_text"] = expected.replace("[[3]]", "[[3]].").replace("\n", "\\n")
    draft = ReadingSetDraft.model_validate(data)
    g.tidy_passage(draft)
    assert draft.passage_text == expected


def test_client_stops_at_call_limit(monkeypatch):
    monkeypatch.setattr(g, "MIN_CALL_INTERVAL", 0)
    client = g.GeminiClient("test-key", "test-model", max_calls=2)
    client._before_call("생성")
    client._before_call("교차 풀이")
    with pytest.raises(g.GeminiUnavailable):
        client._before_call("생성")
    assert client.total_calls == 2
