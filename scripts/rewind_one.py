"""Rewind one recorded trip to just before the cart and finish it with a live model, once per arm.

    uv run --project vendor/cartTrace-100k python scripts/rewind_one.py ep-2f16de6d163a --arms ask none
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from forkcart.rewind import FIXES, rewind  # noqa: E402

PROVIDERS = {
    "nvidia": ("https://integrate.api.nvidia.com", "qwen/qwen4-35b-a3b", "NVIDIA_API_KEY", 1.6),
    "openrouter": ("https://openrouter.ai/api", "qwen/qwen3.8-27b", "OPENROUTER_API_KEY", 0),
}
"""Address, default model, the name of the key in .env, and the seconds to leave between calls."""
SETTINGS = {
    "z-ai/glm-5.3-flash": {"reasoning_effort": "low"},
    "qwen/qwen3.8-27b": {
        "provider": {"order": ["wafer/fp8", "deepinfra/fp8", "coreweave/fp8"], "allow_fallbacks": False, "require_parameters": True}
    },
}
"""Extra request settings for a model. GLM otherwise thinks as hard as it can. OpenRouter otherwise picks any host, some of
which run a more compressed copy; these three all run the same 8-bit one and are tried in this order."""


def load_env() -> None:
    path = ROOT / ".env"
    for line in path.read_text().splitlines() if path.exists() else []:
        name, found, value = line.partition("=")
        if found and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("episode")
    parser.add_argument("--arms", nargs="+", choices=FIXES, default=["ask", "none"])
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--save-as", type=Path, help="where to save the result, for one arm and one repeat")
    parser.add_argument("--provider", choices=PROVIDERS, default="nvidia")
    parser.add_argument("--model", help="defaults to the provider's model above")
    parser.add_argument("--at-once", type=int, default=1, help="how many copies of this script share the rate limit")
    args = parser.parse_args()
    base_url, default_model, key_name, gap = PROVIDERS[args.provider]
    model = args.model or default_model
    extra, gap = SETTINGS.get(model, {}), gap * args.at_once
    load_env()
    if not os.environ.get(key_name):
        sys.exit(f"No {key_name}. Add a line {key_name}=your-key to {ROOT / '.env'}")

    data, stamp = ROOT / "data/carttrace", datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + f"p{os.getpid()}"
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    os.chdir(ROOT / "vendor/cartTrace-100k")  # the kit reads its config from the folder it runs in
    for n in range(args.repeats):
        for arm in args.arms:
            name = f"{args.episode}-{arm}-{stamp}-{n + 1}"
            done = asyncio.run(
                rewind(
                    args.episode, arm, dataset=data, worlds=data / "worlds", out=ROOT / "data/runs" / name,
                    base_url=base_url, model=model, gap_s=gap, api_key_env=key_name, extra_body=extra,
                )
            )  # fmt: skip
            record = {
                "episode": args.episode, "arm": arm, "fix": FIXES[arm], "model": model, "provider": args.provider, "settings": extra,
                "kept_calls": done.fork, "live_calls": done.live_calls, "end_reason": done.end_reason,
                "verdict": done.verdict.result, "reason": done.verdict.reason, "final_cart": done.final_cart,
                "turns": done.turns,
            }  # fmt: skip
            path = args.save_as or results / f"{name}.json"
            path.write_text(json.dumps(record, indent=1, ensure_ascii=False))
            cart = (done.final_cart or {}).get("lines") or []
            bought = ", ".join(f"{line['quantity']} x {line['title']}" for line in cart) or "nothing"
            print(f"{arm:5} {done.verdict.result:12} {bought} | {done.verdict.reason} | {done.live_calls} live calls", flush=True)


if __name__ == "__main__":
    main()
