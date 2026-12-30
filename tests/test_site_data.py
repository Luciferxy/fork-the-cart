"""The website's data must say what the runs say."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
DATA, RUNS = ROOT / "site/src/data.json", ROOT / "results/trial1-qwen3.8"
pytestmark = pytest.mark.skipif(not DATA.exists() or not RUNS.exists(), reason="no exported site data")


def every(group):
    return [r for t in json.loads(DATA.read_text())["trips"] if t["group"] == group for r in t["runs"]]


def test_every_run_is_there_with_its_own_verdict_and_cart():
    raw = {p.stem: json.loads(p.read_text()) for p in RUNS.glob("*.json")}
    seen = {f"{t['id']}-{r['arm']}-{r['n']}": r for t in json.loads(DATA.read_text())["trips"] for r in t["runs"]}
    stopped = {f"{x['episode']}-{x['arm']}-{x['n']}" for x in json.loads((ROOT / "trials/trial1-never-asked.json").read_text())}
    assert len(raw) == 159
    assert len(stopped) == 1
    assert seen.keys() == raw.keys() | stopped
    assert not any(seen[name]["right"] for name in stopped)
    for name, run in raw.items():
        assert seen[name]["right"] == (run["verdict"] == "right")
        assert [x["title"] for x in seen[name]["cart"]] == [x["title"] for x in (run["final_cart"] or {}).get("lines") or []]


def test_the_page_headlines():
    rescued = {arm: sum(r["right"] for r in every("failed") if r["arm"] == arm) for arm in ("none", "ask", "must", "missing")}
    assert rescued == {"none": 0, "ask": 5, "must": 9, "missing": 11}
    assert all(r["right"] for r in every("good"))
    out = [r["right"] for r in every("failed") if r["needOut"]]
    hidden = [r["right"] for r in every("failed") if not r["needOut"]]
    assert (sum(out), len(out), sum(hidden), len(hidden)) == (25, 25, 0, 55)


def test_no_contact_details_or_keys_reach_the_page():
    text = DATA.read_text()
    assert "@" not in text.replace("@ ", "")
    assert not any(word in text for word in ("nvapi-", "sk-or-", "Bearer "))
