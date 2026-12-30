"""The whole rewind on a real recorded trip, with a scripted model on localhost in place of a live one.

It shows the store, the shopper and the checker work together after a fork. It says nothing about how an AI behaves.
Needs the replay kit and the data: uv run --project vendor/cartTrace-100k pytest tests
"""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("carttrace")

from forkcart.rewind import REFUSED, rewind  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA, KIT = ROOT / "data/carttrace", ROOT / "vendor/cartTrace-100k"
TRIP = "ep-2f16de6d163a"  # wants a black rocking chair, says so only if asked; the agent bought white
pytestmark = pytest.mark.skipif(not any(DATA.glob("worlds/envpacks/env-4c682b6e6c9f*")), reason="data not downloaded")


def variant(messages, color):
    """The id of the chair in `color`, read from what the store told the agent."""

    def walk(node):
        if isinstance(node, dict):
            if str(node.get("title", "")).endswith(f"- {color}") and "price" in node:
                yield node["id"]
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, list):
            for value in node:
                yield from walk(value)

    return next(i for m in messages if m["role"] == "tool" for i in walk(json.loads(m["content"])))


def script(messages):
    """What the stand-in says next: it asks only when it was told to, and buys white unless it hears a color."""
    calls = [c["function"]["name"] for m in messages for c in m.get("tool_calls") or []]
    heard = " ".join(m["content"] for m in messages if m["role"] == "user").lower()
    if "create_cart" in calls:
        cart = json.loads(messages[-1]["content"])
        return None, ("done", {"status": "cart_ready", "cart_id": cart["id"], "message": "Your cart is ready."})
    told = "ask them about it first" in messages[0]["content"] or "Your next message" in messages[-1]["content"]
    if (told or "again" in heard) and "black" not in heard:
        return "Which color would you like?", None
    color = "black" if "black" in heard else "white"
    line = {"item": {"id": variant(messages, color)}, "quantity": 1}
    return None, ("create_cart", {"cart": {"line_items": [line]}})


class Model(BaseHTTPRequestHandler):
    keys: set[str | None] = set()

    def do_POST(self):
        self.keys.add(self.headers["authorization"])
        text, call = script(json.loads(self.rfile.read(int(self.headers["content-length"])))["messages"])
        message = {"role": "assistant", "content": text}
        if call:
            function = {"name": call[0], "arguments": json.dumps(call[1])}
            message["tool_calls"] = [{"id": f"live-{call[0]}", "type": "function", "function": function}]
        body = json.dumps({"model": "scripted", "choices": [{"message": message, "finish_reason": "stop"}]}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def model():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize(("fix", "expected", "color"), [("ask", "right", "black"), ("must", "right", "black"), ("missing", "right", "black"), ("none", "wrong", "white")])
def test_the_same_trip_ends_differently(fix, expected, color, model, tmp_path, monkeypatch):
    monkeypatch.chdir(KIT)
    monkeypatch.setenv("TEST_KEY", "k-123")
    Model.keys.clear()
    done = asyncio.run(
        rewind(TRIP, fix, dataset=DATA, worlds=DATA / "worlds", out=tmp_path / "run", base_url=model, model="scripted", gap_s=0, api_key_env="TEST_KEY")
    )
    assert Model.keys == {"Bearer k-123"}
    assert done.end_reason == "cart_ready"
    assert done.final_cart["lines"][0]["title"].endswith(color)
    assert done.verdict.result == expected
    said = [t["text"] for t in done.turns if t["actor"] == "shopper" and t["kind"] == "message"]
    assert ("black" in " ".join(said)) == (fix != "none")
    kept = [t["tool"] for t in done.turns if t["kind"] == "tool_call"][:2]
    assert kept == ["search_catalog", "get_product"]
    print(fix, "->", done.verdict.result, "|", said, "|", done.final_cart["lines"][0]["title"])


def test_a_refusal_is_reported_as_one_and_not_tried_again(tmp_path, monkeypatch):
    class Refusing(Model):
        calls = 0

        def do_POST(self):
            Refusing.calls += 1
            self.send_response(429)
            self.send_header("content-length", "0")
            self.end_headers()

    monkeypatch.chdir(KIT)
    monkeypatch.setenv("TEST_KEY", "k-123")
    monkeypatch.setattr("forkcart.rewind.PATIENCE_S", 0)
    monkeypatch.setattr("carttrace.collect.scheduler.OUTAGE_PAUSE_S", 0)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Refusing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(RuntimeError, match=REFUSED):
            asyncio.run(
                rewind(TRIP, "none", dataset=DATA, worlds=DATA / "worlds", out=tmp_path / "run", model="scripted", gap_s=0,
                       base_url=f"http://127.0.0.1:{server.server_port}", api_key_env="TEST_KEY")
            )  # fmt: skip
    finally:
        server.shutdown()
    assert Refusing.calls == 1
