import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from summary import sign_test  # noqa: E402


@pytest.mark.parametrize(("up", "down", "p"), [(3, 0, 0.25), (5, 0, 0.0625), (8, 0, 0.0078125), (0, 8, 0.0078125), (5, 5, 1), (0, 0, 1), (9, 1, 0.021484375)])
def test_sign_test(up, down, p):
    assert sign_test(up, down) == pytest.approx(p)
