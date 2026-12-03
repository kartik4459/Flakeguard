from calculator import calculate_total


def test_calculate_total_hundreds():
    assert calculate_total(100, 200, 300) == 600


def test_calculate_total_tens():
    assert calculate_total(10, 20, 30) == 60


def test_calculate_total_zero():
    assert calculate_total(0, 0, 0) == 0
