"""Choose the trial's 20 trips by rule, before any live run, and write them to trials/<name>.json.

10 trips failed because of a preference the shopper gives only when asked. 10 ended right: 5 with such a preference, 5
without. The kind of product does not count as a preference: the request already gives it away.
One trip per task and one task per store where possible. The seed is fixed, so the choice can be repeated.

    uv run python scripts/pick_trial.py trial1
"""

import json
import random
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from forkcart.checker import RIGHT, WRONG, check_cart  # noqa: E402

COLUMNS = [
    "episode_id", "boundary", "kind", "surface", "intent", "category", "task_id", "store_id", "world_id", "opening",
    "hidden_spec", "final_cart",
]  # fmt: skip
SKIP = {
    "ep-112bf9013597": "the only accepted 'flute' is a cleaning rod",
    "ep-fe1418288dc9": "the only accepted 'chair' is a baby rocker",
}
"""Tasks left out by hand, before any live run, because the accepted answer is not what was asked for. Named by one of
their trips; every trip of the task is left out."""


def main(name: str) -> None:
    failed, hidden, plain = [], [], []
    paths = sorted((ROOT / "data/carttrace/data/messages").glob("*/validation-*.parquet"))
    ids = [row for path in paths for row in pq.read_table(path, columns=["episode_id", "task_id"]).to_pylist()]
    skipped_tasks = {row["task_id"] for row in ids if row["episode_id"] in SKIP}
    assert len(skipped_tasks) == len(SKIP)
    for path in paths:
        for row in pq.read_table(path, columns=COLUMNS).to_pylist():
            if row["boundary"] != "cart" or row["kind"] != "baseline" or not row["surface"].startswith("ucp_"):
                continue
            spec = json.loads(row["hidden_spec"])
            if spec["buyer"]["budget_scope"]["value"] == "total" or row["task_id"] in skipped_tasks:
                continue
            verdict = check_cart(spec, row["final_cart"])
            needs = [
                p["say"] for p in spec["predicates"]
                if p["source"] == "on_ask" and p.get("satisfied_by") and p["op"] != "kind"
            ]  # fmt: skip
            trip = {k: row[k] for k in ("episode_id", "task_id", "store_id", "world_id", "surface", "intent", "opening")}
            trip["hidden_needs"] = needs
            if verdict.result == WRONG and verdict.missed and all(
                c.source == "on_ask" and c.op != "kind" for c in verdict.missed
            ):
                failed.append({"group": "failed", **trip})
            elif verdict.result == RIGHT:
                (hidden if needs else plain).append({"group": "good", **trip})

    rng, chosen, stores = random.Random(20261230), [], set()
    for pool, size in ((failed, 10), (hidden, 5), (plain, 5)):
        pool.sort(key=lambda t: t["episode_id"])
        rng.shuffle(pool)
        picked, tasks = [], set()
        for fresh_store in (True, False):
            for trip in pool:
                if len(picked) == size or trip["task_id"] in tasks or (fresh_store and trip["store_id"] in stores):
                    continue
                picked.append(trip)
                tasks.add(trip["task_id"])
                stores.add(trip["store_id"])
        print(f"{size} of {len({t['task_id'] for t in pool})} tasks")
        chosen += picked
    out = ROOT / "trials" / f"{name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"skipped_by_hand": SKIP, "trips": chosen}, indent=1, ensure_ascii=False))
    for t in chosen:
        print(t["group"], t["episode_id"], t["world_id"], t["intent"], "|", t["opening"][:110], "|", t["hidden_needs"])


if __name__ == "__main__":
    main(sys.argv[1])
