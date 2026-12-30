"""Run a trial: every chosen trip, three ways, several times. Safe to stop and start again; finished runs are kept.

    uv run --project vendor/cartTrace-100k python scripts/trial.py trial1 --repeats 2
"""

import argparse
import json
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARMS = ("none", "ask", "must", "missing")
REFUSED = "the model server refused"  # as in forkcart/rewind.py, which needs the kit to import


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--at-once", type=int, default=8)
    parser.add_argument("--provider", default="nvidia")
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    parser.add_argument("--save-in", help="folder under results/; defaults to the trial's name")
    parser.add_argument("--first", type=int, help="run only this many of the runs still to do")
    args = parser.parse_args()
    trips = json.loads((ROOT / "trials" / f"{args.name}.json").read_text())["trips"]
    out = ROOT / "results" / (args.save_in or args.name)
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(t["episode_id"], arm, n) for t in trips for arm in args.arms for n in range(1, args.repeats + 1)]
    jobs = [job for job in jobs if not (out / "{}-{}-{}.json".format(*job)).exists()]
    random.Random(0).shuffle(jobs)  # so a slow spell at the provider does not fall on one arm
    jobs = jobs[: args.first]
    started, failed, refused = time.monotonic(), [], threading.Event()

    def run(job: tuple[str, str, int]) -> None:
        if refused.is_set():
            return
        episode, arm, n = job
        path = out / f"{episode}-{arm}-{n}.json"
        command = [
            sys.executable, str(ROOT / "scripts/rewind_one.py"), episode, "--arms", arm, "--save-as", str(path),
            "--at-once", str(args.at_once), "--provider", args.provider,
        ]  # fmt: skip
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            failed.append(job)
            why = (done.stderr.strip().splitlines() or ["?"])[-1]
            print(f"FAILED {job}: {why[:300]}", flush=True)
            if REFUSED in why:
                refused.set()  # the provider said stop: start nothing more, and leave the rest for another time

    with ThreadPoolExecutor(args.at_once) as pool:
        list(pool.map(run, jobs))
    minutes = (time.monotonic() - started) / 60
    finished = sum((out / "{}-{}-{}.json".format(*job)).exists() for job in jobs)
    print(f"{finished} finished, {len(failed)} failed, {len(jobs) - finished - len(failed)} not started, {minutes:.0f} minutes")
    if refused.is_set():
        sys.exit("Stopped: the provider is refusing calls. Run the same command later to do the rest.")


if __name__ == "__main__":
    main()
