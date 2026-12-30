import json

import pytest

from forkcart.checker import RIGHT, UNCONFIRMED, WRONG, check_cart


def need(field, op, value=None, ok=None, source="stated"):
    return {"field": field, "op": op, "value": value, "satisfied_by": ok, "source": source}


def spec(*needs, count=1, scope="items", impossible=False):
    needs = [*needs, need("quantity", "count", count)]
    return {"predicates": needs, "impossible": impossible, "buyer": {"budget_scope": {"value": scope}}}


def cart(*lines):
    keys = ("variant_id", "quantity", "unit_price")
    return {"lines": [{**dict(zip(keys, line)), "title": f"item {line[0]}"} for line in lines]}


SHOES = need("product_type", "kind", "shoes", ["a", "b"])
SIZE = need("size", "eq", "37", ["a"], source="on_ask")
BUDGET = need("budget", "max_price", {"amount": 5000}, ["a", "b"])
BUNDLE = need("bundle", "all_of", [{"title": "tent", "variants": ["a"]}, {"title": "lamp", "variants": ["b"]}], ["a", "b"])


@pytest.mark.parametrize(
    ("name", "task", "bought", "expected"),
    [
        ("all needs met", spec(SHOES, SIZE, BUDGET), cart(("a", 1, 4000)), RIGHT),
        ("exactly on budget", spec(SHOES, BUDGET), cart(("a", 1, 5000)), RIGHT),
        ("over budget", spec(SHOES, BUDGET), cart(("a", 1, 5001)), WRONG),
        ("budget counts every unit", spec(SHOES, BUDGET, count=2), cart(("a", 2, 3000)), WRONG),
        ("hidden size missed", spec(SHOES, SIZE), cart(("b", 1, 4000)), WRONG),
        ("too few", spec(SHOES, count=2), cart(("a", 1, 100)), WRONG),
        ("two different items, not two of one", spec(SHOES, count=2), cart(("a", 1, 100), ("b", 1, 100)), WRONG),
        ("bundle complete", spec(BUNDLE, count=2), cart(("a", 1, 100), ("b", 1, 100)), RIGHT),
        ("bundle incomplete", spec(BUNDLE, count=2), cart(("a", 2, 100)), WRONG),
        ("budget includes shipping", spec(SHOES, BUDGET, scope="total"), cart(("a", 1, 100)), UNCONFIRMED),
        ("over budget before shipping", spec(SHOES, BUDGET, scope="total"), cart(("a", 1, 9000)), WRONG),
        ("item off the answer list", spec(SHOES), cart(("zzz", 1, 100)), UNCONFIRMED),
        ("off the list and wrong quantity", spec(SHOES), cart(("zzz", 3, 100)), WRONG),
        ("not the product named", spec(need("product_name", "is", "Boot", ["a"])), cart(("zzz", 1, 100)), WRONG),
        ("gave up", spec(SHOES), None, WRONG),
        ("emptied cart", spec(SHOES), cart(("a", 0, 100)), WRONG),
        ("right to give up", spec(SHOES, impossible=True), None, RIGHT),
        ("bought when nothing fits", spec(SHOES, impossible=True), cart(("a", 1, 100)), WRONG),
    ],
)
def test_verdict(name, task, bought, expected):
    assert check_cart(task, bought).result == expected, name


def test_reads_the_dataset_json_strings():
    assert check_cart(json.dumps(spec(SHOES)), json.dumps(cart(("a", 1, 100)))).result == RIGHT


def test_names_the_missed_need_and_whether_it_was_hidden():
    missed = check_cart(spec(SHOES, SIZE), cart(("b", 1, 100))).missed
    assert [(c.field, c.source) for c in missed] == [("size", "on_ask")]
