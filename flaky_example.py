import random


def unreliable_operation():
    """Simulate an operation that sometimes succeeds."""
    return random.choice([True, False])
