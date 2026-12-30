"""Summarise a trial: what each version rescued among failed trips, and broke among good ones.

    uv run python scripts/summary.py trial1 [folder under results/, if not the trial's name]
"""

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from forkcart.checker import RIGHT, UNCONFIRMED  # noqa: E402

ARMS = {"none": "no change", "ask": "told to ask", "must": "has to ask", "missing": "asks missing"}
CART = {"create_cart", "update_cart"}


def never_asked(trial: str) -> list[dict]:
    """Runs given up on because the agent would not ask. They count as not rescued, not as missing."""
    path = ROOT / "trials" / f"{trial}-never-asked.json"
    return json.loads(path.read_text()) if path.exists() else []


def after_fork(run: dict) -> list[dict]:
    """The turns from the first live answer on."""
    live = next((i for i, t in enumerate(run["turns"]) if t.get("model") == run["model"]), len(run["turns"]))
    return run["turns"][live:]


def asked_first(run: dict) -> bool:
    """Whether the agent put a real question to the shopper between the fork and the first cart call."""
    for turn in after_fork(run):
        if turn.get("tool") in CART:
            return False
        text = turn.get("text") or ""
        if turn["actor"] == "agent" and turn["kind"] == "message" and "?" in text and "<function" not in text:
            return True
    return False


def interval(rates: list[float], draws: int = 5000) -> tuple[float, float]:
    """A 95% interval for the mean, resampling whole trips."""
    rng = random.Random(0)
    means = sorted(sum(rng.choices(rates, k=len(rates))) / len(rates) for _ in range(draws))
    return means[int(draws * 0.025)], means[int(draws * 0.975)]


def sign_test(better: int, worse: int) -> float:
    """How often chance alone splits this many trips at least this unevenly, in either direction, if the version made no
    difference. Counts trips, not runs: two runs of one trip are not independent."""
    n, most = better + worse, max(better, worse)
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(most, n + 1)) / 2**n) if n else 1.0


def main(name: str, folder: str) -> None:
    trips = {t["episode_id"]: t for t in json.loads((ROOT / "trials" / f"{name}.json").read_text())["trips"]}
    runs = [json.loads(p.read_text()) for p in sorted((ROOT / "results" / folder).glob("*.json"))]
    present = {r["model"] for r in runs} == {"qwen/qwen3.8-27b"}  # the list belongs to this model's runs
    runs += [r | {"verdict": "wrong", "turns": []} for r in never_asked(name) if present]
    right = defaultdict(lambda: defaultdict(list))
    for run in runs:
        right[trips[run["episode"]]["group"], run["arm"]][run["episode"]].append(run["verdict"] == RIGHT)
    print(f"{len(runs)} runs of {len({r['episode'] for r in runs})} trips\n")
    for group, label in (("failed", "originally failed: ended right"), ("good", "originally good: still right")):
        print(label)
        for arm, words in ARMS.items():
            rates = {e: sum(v) / len(v) for e, v in right[group, arm].items()}
            if not rates:
                continue
            low, high = interval(list(rates.values()))
            mine = [r for r in runs if r["arm"] == arm and trips[r["episode"]]["group"] == group]
            asked = sum(asked_first(r) for r in mine)
            unsure = sum(r["verdict"] == UNCONFIRMED for r in mine)
            total = sum(sum(v) for v in right[group, arm].values())
            print(
                f"  {words:12} {total:2} of {len(mine):2} right  {total / len(mine):4.0%}  "
                f"(95% interval {low:.0%} to {high:.0%})  asked first in {asked:2}  unconfirmed {unsure}"
            )
        base = {e: sum(v) / len(v) for e, v in right[group, "none"].items()}
        for arm in ("ask", "must", "missing"):
            pairs = [sum(v) / len(v) - base[e] for e, v in right[group, arm].items() if e in base]
            if pairs:
                low, high = interval(pairs)
                print(f"  {ARMS[arm]} minus no change: {sum(pairs) / len(pairs):+.0%} ({low:+.0%} to {high:+.0%})", end="")
                up, down = sum(p > 0 for p in pairs), sum(p < 0 for p in pairs)
                print(f"; better on {up} trips, worse on {down}, sign test p = {sign_test(up, down):.3f}")
        must, missing = right[group, "must"], right[group, "missing"]
        if missing:
            pairs = [sum(v) / len(v) - sum(must[e]) / len(must[e]) for e, v in missing.items() if e in must]
            low, high = interval(pairs)
            print(f"  {ARMS['missing']} minus {ARMS['must']}: {sum(pairs) / len(pairs):+.0%} ({low:+.0%} to {high:+.0%})")
        print()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[-1])
