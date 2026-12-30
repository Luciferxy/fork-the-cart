"""Rewind a recorded CartTrace trip to the step before the cart, then let a live model finish it.

The replay kit runs a trip with its recorded model answers in place of the model. `RewindChat` does the same up to the
fork, then asks a live model instead. The store, the shopper and the task are the kit's own, unchanged, so the trip up
to the fork is the recorded one and only what comes after is new.

Runs in the replay kit's environment, which has `carttrace` installed. See scripts/rewind_one.py.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from carttrace.collect.bindings import default_bindings
from carttrace.collect.runner import run_manifest
from carttrace.core.errors import ExternalServiceError
from carttrace.repro.cli import _manifest, _scratch_var, _settings
from carttrace.repro.dataset import write_bundle
from carttrace.repro.published import load_published, published_ids
from carttrace.repro.recorded import RecordedChat, RecordedWorder, ReplayClock, call_times, recorded_calls
from carttrace.repro.replay import _buyer, _harness_on, one_row, read_jsonl, recorded_bindings, replay_settings
from carttrace.storage.local import LocalBlobStore

from forkcart.checker import Verdict, check_cart

FIXES = {
    "none": "",
    "ask": (
        "Before you add anything to the cart: if the shopper has not told you a preference that would change which "
        "item or variant you pick, ask them about it first."
    ),
    "must": "",
    "missing": "",
}
"""What the agent is told from the fork on. "none" is the control: the same rewind with nothing changed. "must" and "missing" say
nothing extra after their one forced question, so they measure asking, not being told to ask."""

MUST_ASK = (
    "[Note to the assistant from the store, not from the shopper: Your next message goes to the shopper. Ask them one short question about the preference they have not told you "
    "that would most change which item or variant you pick. End it with a question mark. Do not call a tool.]"
)
"""How "must" gets its question: the model still chooses what to ask, but gets no tools, and an answer that is not a
question is thrown away and asked for again. The note goes at the end of the last message, for that one call only: in the
system prompt, at the top of a long trip, Qwen3.8 ignored it."""
ASK_MISSING = (
    "[Note to the assistant from the store, not from the shopper: Your next message goes to the shopper. Check three "
    "things: have they told you a budget? A color? A size or version? For each one they have not told you, and have not "
    "said they have no preference on, ask about it now, all together in one short question. Do not ask them to confirm an "
    "item. If they have already answered all three, ask whether anything else matters to them. End it with a question "
    "mark. Do not call a tool.]"
)
"""The question for "missing". The three things to check are what shoppers most often kept to themselves in the 4,124
validation trips outside the first trial's tasks: budget 599 times, color 178, size 63, scent 3."""
FORCED = {"must": MUST_ASK, "missing": ASK_MISSING}
MUST_TRIES = 15

REFUSED = "the model server refused"
"""How an error starts when the provider turned calls away, so that a trial can stop instead of hammering it."""
PATIENCE_S = 60.0
"""How long one call keeps retrying a refusal. The kit's own 15 minutes suits a private server, not a shared one."""

CART_TOOLS = frozenset({"create_cart", "update_cart", "add_to_cart", "create_checkout_session", "send_intent_mandate"})


def is_question(text: str | None) -> bool:
    """Whether a message really asks the shopper something. A tool call written out as text is not a question."""
    return "?" in (text or "") and "<function" not in text


class RewindChat:
    """Recorded answers up to the fork, a live model after it."""

    def __init__(self, recorded: RecordedChat, fork: int, live: Any, arm: str, *, gap_s: float) -> None:
        self.recorded, self.fork, self.live, self.gap_s = recorded, fork, live, gap_s
        self.arm, self.fix = arm, FIXES[arm]
        self.live_calls = 0
        self._last = 0.0
        self._must_ask = FORCED.get(arm)
        self.error: str | None = None
        """What first went wrong with a live call. The kit starts the trip over after an outage and loses this."""

    async def chat(
        self,
        role: str,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
        **options: Any,
    ) -> Any:
        if self.error or (self.live_calls and not any(m["role"] == "assistant" for m in messages)):
            why = self.error or "the kit started the trip over"
            raise RuntimeError(f"{why}; a second attempt would skip the recorded part")
        if self.recorded.asked < self.fork:
            return await self.recorded.chat(role, messages, tools, **options)
        if not self._must_ask:
            return await self._live(role, messages, self.fix, tools, options)
        asked = [*messages[:-1], {**messages[-1], "content": f"{messages[-1]['content']}\n\n{self._must_ask}"}]
        for n in range(MUST_TRIES):
            again = {**options, "seed": options["seed"] + n} if options.get("seed") is not None else options
            answer = await self._live(role, asked, "", None, again)
            if is_question(answer.text):
                self._must_ask = None
                return answer
        self.error = f"the model asked no question in {MUST_TRIES} tries"
        raise RuntimeError(self.error)

    async def _live(
        self, role: str, messages: Sequence[dict[str, Any]], extra: str, tools: Any, options: dict[str, Any]
    ) -> Any:
        sent = [dict(m) for m in messages]
        if extra:
            assert sent[0]["role"] == "system"
            sent[0]["content"] = f"{sent[0]['content']}\n\n{extra}"
        wait = self._last + self.gap_s - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()
        self.live_calls += 1
        try:
            return await self.live.chat(role, sent, tools, **options)
        except ExternalServiceError as exc:
            self.error = f"{REFUSED}: {exc}" if exc.status == 429 else f"a model call failed: {exc}"
            raise


@dataclass(frozen=True)
class Rewound:
    fix: str
    fork: int
    """How many recorded model calls were kept."""
    live_calls: int
    end_reason: str | None
    final_cart: Any
    verdict: Verdict
    turns: list[dict[str, Any]]


def fork_before_cart(calls: Sequence[Any]) -> int:
    """The index of the first model call that puts something in a cart."""
    for i, call in enumerate(calls):
        if any(t.name in CART_TOOLS for t in call.tool_calls):
            return i
    raise ValueError("this trip never built a cart, so there is no step to rewind to")


def before_fork(turns: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The recorded turns up to the fork. The shopper may reuse their recorded words only for these: after the fork the
    conversation is a new one."""
    first = next(t for t in turns if t.get("actor") == "agent" and t.get("tool") in CART_TOOLS)
    cut = min(t["seq"] for t in turns if t.get("actor") == "agent" and t.get("seed") == first.get("seed"))
    return [t for t in turns if t["seq"] < cut]


async def rewind(
    episode_id: str, fix: str, *, dataset: Path, worlds: Path, out: Path, base_url: str, model: str, gap_s: float,
    api_key_env: str | None = None, extra_body: dict[str, Any] | None = None,
) -> Rewound:
    from carttrace.inference.calls import ModelClient
    from carttrace.inference.openai_chat import OpenAICompatChat

    out.mkdir(parents=True, exist_ok=False)
    bundle = write_bundle(dataset, episode_id, out / "recorded", worlds=worlds)
    header = json.loads((bundle / "episode.json").read_text())
    outcome = json.loads((bundle / "outcome.json").read_text())
    turns = read_jsonl(bundle / "turns.jsonl")
    wire = bundle / "wire.jsonl"

    settings = replay_settings(_settings(_scratch_var(worlds)))
    agent = settings.endpoints["agent"].model_copy(update={"base_url": base_url, "model": model, "api_key_env": api_key_env, "extra_body": extra_body or {}})
    collect = settings.collect.model_copy(update={"quarantine_retries": 0})
    """No second attempts: one would carry on from where the recorded answers stopped, not from the start."""
    trace = settings.trace.model_copy(update={"staging_dir": out / "staging"})
    """A staging folder of its own: the kit's default is shared, and lets only one copy of a trip run at a time."""
    settings = settings.model_copy(
        update={"endpoints": {**settings.endpoints, "agent": agent}, "collect": collect, "trace": trace}
    )
    manifest = _manifest(worlds, bundle)
    buyer = _buyer(manifest, header)

    calls = recorded_calls(turns, email=buyer.get("email"), phone=buyer.get("phone"))
    fork = fork_before_cart(calls)
    clock = ReplayClock(
        datetime.fromisoformat(str(header["started_at"]).replace("Z", "+00:00")),
        turns,
        read_jsonl(wire) if wire.exists() else (),
    )
    live = OpenAICompatChat(settings, client=ModelClient(settings, refusal_patience_s=PATIENCE_S))
    chat = RewindChat(RecordedChat(calls, clock=clock, times=call_times(turns)), fork, live, fix, gap_s=gap_s)
    worder = RecordedWorder(before_fork(turns), email=buyer.get("email"), phone=buyer.get("phone"))
    served = (outcome.get("state_digest") or {}).get("env")
    row = one_row(manifest, episode_id)
    try:
        with published_ids(), _harness_on(clock):
            load_published(settings.paths.var / "envpacks" / f"{row.rows[0].envpack}.json")
            await run_manifest(
                row,
                settings=settings,
                live_flag=False,
                bindings=recorded_bindings(default_bindings(settings), chat, worder, clock, served),
                store=LocalBlobStore(out / "rewound"),
                clock=clock,
                handle_signals=False,
            )
    finally:
        await live.aclose()

    found = sorted((out / "rewound").rglob(f"episodes/**/{episode_id}/outcome.json"))
    if not found:
        notes = [t for f in sorted((out / "rewound").rglob("turns.jsonl")) for t in read_jsonl(f)]
        why = next((t["text"] for t in reversed(notes) if t["actor"] == "system" and t.get("text")), None)
        status = settings.paths.var / "status/collector.json"
        if why is None and status.exists():
            why = json.loads(status.read_text()).get("last_error")
        raise RuntimeError(f"the rewound trip did not finish: {chat.error or why}")
    ended = json.loads(found[-1].read_text())
    spec = manifest.task(row.rows[0]).hidden_spec
    return Rewound(
        fix=fix,
        fork=fork,
        live_calls=chat.live_calls,
        end_reason=ended.get("end_reason"),
        final_cart=ended.get("final_cart"),
        verdict=check_cart(spec, ended.get("final_cart")),
        turns=read_jsonl(found[-1].parent / "turns.jsonl"),
    )
