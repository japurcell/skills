from src.retry_delay import retry_delay


def test_retry_delay_examples():
    assert retry_delay(0, 0.5, 4.0) == 0.5
    assert retry_delay(1, 0.5, 4.0) == 1.0
    assert retry_delay(2, 0.5, 4.0) == 2.0
    assert retry_delay(3, 0.5, 4.0) == 4.0
    assert retry_delay(9, 0.5, 4.0) == 4.0
