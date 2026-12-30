"""Compare the checker with CartTrace's published labels on the downloaded sample.

    uv run python scripts/agreement.py
"""

import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from forkcart.checker import RIGHT, UNCONFIRMED, check_cart  # noqa: E402

COLUMNS = ["episode_id", "boundary", "kind", "success", "hidden_spec", "final_cart"]


def main() -> None:
    files = sorted((ROOT / "data/carttrace/data/messages").glob("*/*.parquet"))
    if not files:
        sys.exit("No data found under data/carttrace. See README.md for the download command.")
    seen: Counter[str] = Counter()
    for path in files:
        for row in pq.read_table(path, columns=COLUMNS).to_pylist():
            if row["boundary"] != "cart" or row["kind"] != "baseline":
                continue
            result = check_cart(row["hidden_spec"], row["final_cart"]).result
            agrees = (result == RIGHT) == row["success"]
            seen.update(trips=1, agree=agrees, sure=result != UNCONFIRMED, sure_agree=agrees and result != UNCONFIRMED)
    print(f"cart-only trips        {seen['trips']}")
    print(f"agree with the label   {seen['agree'] / seen['trips']:.1%}")
    print(f"checker is sure        {seen['sure']} ({seen['sure'] / seen['trips']:.1%})")
    print(f"agree when sure        {seen['sure_agree'] / seen['sure']:.1%}")


if __name__ == "__main__":
    main()
