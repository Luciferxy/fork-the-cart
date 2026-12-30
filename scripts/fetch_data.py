"""Download the parts of CartTrace-100k this project uses, about 400 MB, into data/carttrace.

    uv run python scripts/fetch_data.py            # add --dry-run to list them without downloading
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVISION = "86cab5e539e161e0915d78d8abdd9023f09b411e"


def main() -> None:
    trips = [t for name in ("trial1", "practice1") for t in json.loads((ROOT / "trials" / f"{name}.json").read_text())["trips"]]
    wanted = ["data/*/validation-*", "data/messages/*/validation-*", "data/stores/*"]
    wanted += [f"worlds/*/{world}*" for world in sorted({t["world_id"] for t in trips})]
    command = ["uvx", "--from", "huggingface_hub", "hf", "download", "generalmachines/CartTrace-100k", "--repo-type", "dataset", "--revision", REVISION]
    for pattern in wanted:
        command += ["--include", pattern]
    sys.exit(subprocess.run([*command, "--local-dir", str(ROOT / "data/carttrace"), *sys.argv[1:]]).returncode)


if __name__ == "__main__":
    main()
