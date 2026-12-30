"""Turn a trial's runs into the one data file the website reads.

    uv run python scripts/export_site.py trial1 trial1-qwen3.8
"""

import glob
import json
import re
import sys
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from summary import after_fork, asked_first, never_asked  # noqa: E402

NEED = re.compile(r"^(?:I'd like it in|I'd like to spend no more than|I'm a size)\s+(.+?)\.?$")


def cart_lines(cart: dict | None) -> list[dict]:
    return [{"title": x["title"], "quantity": x["quantity"], "cents": x["unit_price"]} for x in (cart or {}).get("lines") or []]


def parsed(value: object) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def steps(turns: list[dict]) -> list[dict]:
    """What was said and done, in order: messages as they were, store calls as one plain line each."""
    out = []
    waiting = [t for t in turns if t["kind"] == "tool_result"]
    for turn in turns:
        if turn["kind"] == "message" and turn["actor"] in ("agent", "shopper") and turn.get("text"):
            out.append({"who": turn["actor"], "text": turn["text"].strip()})
        elif turn["kind"] == "tool_call" and turn["actor"] == "agent":
            reply = next((t for t in waiting if t["seq"] > turn["seq"] and t["tool"] == turn["tool"]), {})
            out.append({"who": "store", "text": action(turn["tool"], parsed(turn.get("arguments")), parsed(reply.get("result")), bool(reply.get("is_error")))})
    return out


def action(tool: str, arguments: dict, result: dict, failed: bool) -> str:
    if failed:
        return f"The store refused a request ({tool.replace('_', ' ')})"
    if tool == "search_catalog":
        query = (arguments.get("catalog") or arguments).get("query")
        found = len(result.get("products") or [])
        return f"Searched the store for “{query}”: {found or 'no'} product{'' if found == 1 else 's'}"
    if tool in ("get_product", "lookup_catalog"):
        product = result.get("product") or next(iter(result.get("products") or []), {})
        return f"Opened {product['title']}" if product.get("title") else "Opened a product page"
    return {
        "create_cart": "Put the order in the cart",
        "update_cart": "Changed the cart",
        "get_cart": "Read the cart back",
        "done": "Finished",
    }.get(tool, tool.replace("_", " ").capitalize())


def value_of(need: str) -> str:
    found = NEED.match(need)
    if not found:
        raise ValueError(f"no rule to read the need {need!r}")
    return found[1]


def says(text: str, value: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text, re.IGNORECASE) is not None


def main(trial: str, folder: str) -> dict:
    trips = json.loads((ROOT / "trials" / f"{trial}.json").read_text())["trips"]
    runs = [json.loads(p.read_text()) | {"name": p.stem} for p in sorted((ROOT / "results" / folder).glob("*.json"))]
    wanted, original = {t["episode_id"] for t in trips}, {}
    for path in glob.glob(str(ROOT / "data/carttrace/data/messages/**/validation-*.parquet"), recursive=True):
        for row in pq.read_table(path, columns=["episode_id", "final_cart"], filters=[("episode_id", "in", wanted)]).to_pylist():
            original[row["episode_id"]] = cart_lines(parsed(row["final_cart"]))
    out = []
    for trip in trips:
        mine = [r for r in runs if r["episode"] == trip["episode_id"]]
        values = [value_of(n) for n in trip["hidden_needs"]]
        before = mine[0]["turns"][: len(mine[0]["turns"]) - len(after_fork(mine[0]))]
        finished = []
        for run in mine:
            later = steps(after_fork(run))
            for step in later:
                if step["who"] == "shopper" and any(says(step["text"], v) for v in values):
                    step["need"] = True
            finished.append({
                "arm": run["arm"], "n": int(run["name"].rsplit("-", 1)[1]), "right": run["verdict"] == "right",
                "reason": run["reason"], "asked": asked_first(run), "needOut": any(s.get("need") for s in later),
                "cart": cart_lines(run["final_cart"]), "steps": later,
            })  # fmt: skip
        finished += [
            {"arm": x["arm"], "n": x["n"], "right": False, "reason": "never asked", "asked": False, "needOut": False, "cart": [], "steps": []}
            for x in never_asked(trial) if x["episode"] == trip["episode_id"]
        ]  # fmt: skip
        out.append({
            "id": trip["episode_id"], "group": trip["group"], "opening": trip["opening"], "needs": trip["hidden_needs"],
            "original": original[trip["episode_id"]], "before": steps(before), "runs": finished,
        })  # fmt: skip
    return {"model": runs[0]["model"], "trips": out}


if __name__ == "__main__":
    data = main(sys.argv[1], sys.argv[2])
    path = ROOT / "site/src/data.json"
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{path.relative_to(ROOT)}: {len(data['trips'])} trips, {sum(len(t['runs']) for t in data['trips'])} runs, {path.stat().st_size // 1024} KB")
