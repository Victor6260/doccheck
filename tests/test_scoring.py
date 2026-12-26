import pytest

from doccheck.scoring import judge


@pytest.mark.parametrize("expected, predicted, result", [
    ("323.83", "323.83", "correct"),
    ("323.83", "328.83", "wrong"),
    ("323.83", None, "missed"),
    (None, "18.33", "fabricated"),
    (None, None, "correct"),
    ("Physical therapy", "physical  Therapy", "correct"),
])
def test_judge(expected, predicted, result):
    assert judge(expected, predicted) == result