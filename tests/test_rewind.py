"""Needs the replay kit: uv run --project vendor/cartTrace-100k pytest tests"""

import asyncio

import pytest

pytest.importorskip("carttrace")

from carttrace.core.errors import ExternalServiceError  # noqa: E402
from carttrace.inference.service import ChatResult, ToolCall  # noqa: E402
from carttrace.repro.recorded import RecordedChat  # noqa: E402

from forkcart.rewind import ASK_MISSING, FIXES, MUST_ASK, MUST_TRIES, REFUSED, RewindChat, before_fork, fork_before_cart  # noqa: E402


def answer(text, tool=None):
    calls = [ToolCall(id="c", name=tool, arguments={})] if tool else []
    return ChatResult(role="agent", text=text, tool_calls=calls, requested_model="m", served_model="m", latency_ms=0)


TRIP = [answer("search", "search_catalog"), answer("read", "get_product"), answer("buy", "create_cart"), answer("bye", "done")]


class Live:
    def __init__(self, says=()):
        self.sent, self.tools, self.seeds, self.says = [], [], [], list(says)

    async def chat(self, role, messages, tools=None, **options):
        self.sent.append(messages)
        self.tools.append(tools)
        self.seeds.append(options.get("seed"))
        said = self.says.pop(0) if self.says else "live"
        if isinstance(said, Exception):
            raise said
        return answer(said)


def play(fix, steps, says=()):
    live = Live(says)
    chat = RewindChat(RecordedChat(TRIP), fork_before_cart(TRIP), live, fix, gap_s=0)
    history = [{"role": "system", "content": "rules"}, {"role": "user", "content": "a chair"}, {"role": "assistant", "content": "ok"}]

    async def go():
        return [(await chat.chat("agent", history, ["cart"], seed=7)).text for _ in range(steps)]

    return asyncio.run(go()), live, history


def test_forks_just_before_the_first_cart_call():
    assert fork_before_cart(TRIP) == 2


def test_a_trip_without_a_cart_cannot_be_forked():
    with pytest.raises(ValueError, match="never built a cart"):
        fork_before_cart(TRIP[:2])


def test_recorded_first_then_live():
    said, live, _ = play("ask", 4)
    assert said == ["search", "read", "live", "live"]
    assert len(live.sent) == 2


def test_the_fix_reaches_every_live_call_and_nothing_else():
    _, live, history = play("ask", 4)
    assert all(sent[0]["content"] == f"rules\n\n{FIXES['ask']}" for sent in live.sent)
    assert all(sent[1:] == history[1:] for sent in live.sent)
    assert history[0]["content"] == "rules"


def test_the_control_changes_nothing():
    _, live, history = play("none", 3)
    assert live.sent == [history]


def test_must_ask_forces_one_question_then_steps_aside():
    _, live, history = play("must", 5, ["Which color?"])
    assert live.sent[0] == [*history[:-1], {**history[-1], "content": f"ok\n\n{MUST_ASK}"}]
    assert history[-1]["content"] == "ok"
    assert live.sent[1:] == [history, history]
    assert live.tools == [None, ["cart"], ["cart"]]


def test_missing_forces_its_own_question_once():
    _, live, history = play("missing", 4, ["Any budget or color in mind?"])
    assert live.sent == [[*history[:-1], {**history[-1], "content": f"ok\n\n{ASK_MISSING}"}], history]
    assert live.tools == [None, ["cart"]]


def test_must_ask_throws_away_answers_that_are_not_questions():
    fake = '<function=create_cart>{"note": "ok?"}</function>'
    said, live, _ = play("must", 4, ["Adding it now.", fake, "Which color?"])
    assert said == ["search", "read", "Which color?", "live"]
    assert live.tools == [None, None, None, ["cart"]]
    assert live.seeds == [7, 8, 9, 7]


def test_must_ask_gives_up_rather_than_pass_off_a_statement_as_a_question():
    with pytest.raises(RuntimeError, match="asked no question"):
        play("must", 3, ["Adding it now."] * MUST_TRIES)


def test_the_first_error_survives_the_kit_starting_over():
    live = Live([ExternalServiceError("m", "HTTP 429", status=429, unavailable=True)])
    chat = RewindChat(RecordedChat(TRIP), 0, live, "none", gap_s=0)
    start = [{"role": "system", "content": "rules"}, {"role": "user", "content": "a chair"}]
    with pytest.raises(ExternalServiceError):
        asyncio.run(chat.chat("agent", start))
    with pytest.raises(RuntimeError, match=REFUSED):
        asyncio.run(chat.chat("agent", start))
    assert len(live.sent) == 1


def test_only_the_shoppers_words_before_the_fork_are_reused():
    turns = [
        {"seq": 0, "actor": "shopper", "text": "a chair"},
        {"seq": 1, "actor": "agent", "tool": "search_catalog", "seed": 7},
        {"seq": 2, "actor": "agent", "tool": None, "seed": 8, "text": "adding it"},
        {"seq": 3, "actor": "agent", "tool": "create_cart", "seed": 8},
        {"seq": 4, "actor": "shopper", "text": "later words"},
    ]
    assert [t["seq"] for t in before_fork(turns)] == [0, 1]


def test_a_silent_restart_is_refused():
    live = Live()
    chat = RewindChat(RecordedChat(TRIP), 2, live, "none", gap_s=0)
    start = [{"role": "system", "content": "rules"}, {"role": "user", "content": "a chair"}]

    async def go():
        for history in (start, start, [*start, {"role": "assistant", "content": "hm"}]):
            await chat.chat("agent", history)
        await chat.chat("agent", start)

    with pytest.raises(RuntimeError, match="started the trip over"):
        asyncio.run(go())


def test_the_fix_does_not_give_the_answer_away():
    assert not any(word in (FIXES["ask"] + MUST_ASK).lower() for word in ("color", "colour", "size", "budget", "black"))
