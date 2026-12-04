from flaky_example import unreliable_operation


def test_unreliable_operation_returns_success():
    assert unreliable_operation() is True
