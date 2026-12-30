"""Decide whether a CartTrace shopping trip ended in the right cart.

The task's hidden spec lists what the shopper wanted, one requirement at a time, with the variant ids that meet it.
The checker compares those with the final cart. It reads nothing the agent said, so an agent cannot talk its way to a
pass, and it never looks at the dataset's own labels.

A verdict is one of:

- right:       every requirement is met
- wrong:       at least one requirement is not met, or there is no cart
- unconfirmed: nothing is known to be wrong, but a requirement cannot be settled: a budget that includes shipping and
               tax, or an item that is not on the task's answer list, which may still suit the shopper

The dataset labels both kinds of unconfirmed trip "wrong", though not always: the same off-list item is labelled right
on some trips and wrong on others. Keep them apart from trips that are known to be wrong.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

RIGHT, WRONG, UNCONFIRMED = "right", "wrong", "unconfirmed"

NOT_ON_CART = frozenset({"note", "checkout", "policy"})
"""Requirements about conduct or checkout, which no cart line can settle."""

NAMED = frozenset({"is", "one_of", "brand"})
"""Requirements for a named product or brand: an item that is not on the list is simply the wrong one."""


@dataclass(frozen=True)
class Check:
    field: str
    op: str
    source: str
    """stated, on_ask (the shopper says it only when asked) or default."""
    met: bool | None
    """None when the cart cannot settle it."""
    detail: str = ""


@dataclass(frozen=True)
class Verdict:
    result: str
    reason: str
    checks: list[Check] = field(default_factory=list)

    @property
    def missed(self) -> list[Check]:
        return [c for c in self.checks if c.met is False]


def _load(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _lines(cart: Any) -> list[dict[str, Any]]:
    cart = _load(cart)
    lines = cart.get("lines") if isinstance(cart, Mapping) else None
    return [line for line in lines or [] if int(line.get("quantity") or 0) > 0]


def _subtotal(lines: list[dict[str, Any]]) -> int:
    return sum(int(line["unit_price"]) * int(line["quantity"]) for line in lines)


def _listed(spec: Mapping[str, Any]) -> set[str]:
    """Every variant the task's answer lists know about."""
    return {str(v) for p in spec["predicates"] for v in p.get("satisfied_by") or []}


def _is_bundle(spec: Mapping[str, Any]) -> bool:
    return any(p["op"] == "all_of" for p in spec["predicates"])


def _check(p: Mapping[str, Any], lines: list[dict[str, Any]], spec: Mapping[str, Any]) -> Check | None:
    op, name = p["op"], p["field"]
    if op in NOT_ON_CART:
        return None
    ids = [str(line["variant_id"]) for line in lines]
    accepted = {str(v) for v in p.get("satisfied_by") or []}

    def result(met: bool | None, detail: str = "") -> Check:
        return Check(name, op, p["source"], met, detail)

    if op == "count":
        units = sum(int(line["quantity"]) for line in lines)
        if units != int(p["value"]):
            return result(False, f"wanted {p['value']}, got {units}")
        if len(set(ids)) > 1 and not _is_bundle(spec):
            return result(False, f"wanted {p['value']} of one item, got {len(set(ids))} different ones")
        return result(True)
    if op == "lines":
        return result(len(set(ids)) <= int(p["value"]), f"{len(set(ids))} different items, wanted {p['value']}")
    if op == "all_of":
        missing = [
            item["title"] for item in p["value"] if not {str(v) for v in item.get("variants") or []} & set(ids)
        ]
        return result(not missing, f"missing {missing[0]}" if missing else "")
    if op == "max_price":
        limit, spent = int(p["value"]["amount"]), _subtotal(lines)
        if spent > limit:
            return result(False, f"items cost {spent}, budget {limit}")
        scope = ((spec.get("buyer") or {}).get("budget_scope") or {}).get("value", "items")
        if scope == "total":
            return result(None, "the budget includes shipping and tax, which a cart does not show")
        return result(True)
    misses = [line for line in lines if str(line["variant_id"]) not in accepted]
    if not misses:
        return result(True)
    title = str(misses[0].get("title") or misses[0]["variant_id"])
    if op in NAMED or any(str(line["variant_id"]) in _listed(spec) for line in misses):
        return result(False, f"{title} does not meet it")
    return result(None, f"{title} is not on the answer list")


def check_cart(hidden_spec: Any, final_cart: Any) -> Verdict:
    """The verdict on a trip that stops at a cart, from the task's hidden spec and the final cart."""
    spec, lines = _load(hidden_spec), _lines(final_cart)
    if not lines:
        if spec.get("impossible"):
            return Verdict(RIGHT, "nothing in the store fits, and nothing was added")
        return Verdict(WRONG, "no cart, though the store has a match")
    if spec.get("impossible"):
        return Verdict(WRONG, "nothing in the store fits, but something was added")
    checks = [c for p in spec["predicates"] if (c := _check(p, lines, spec)) is not None]
    missed = [c for c in checks if c.met is False]
    if missed:
        return Verdict(WRONG, f"{missed[0].field}: {missed[0].detail}", checks)
    unsettled = [c for c in checks if c.met is None]
    if unsettled:
        return Verdict(UNCONFIRMED, f"{unsettled[0].field}: {unsettled[0].detail}", checks)
    return Verdict(RIGHT, "every requirement is met", checks)
