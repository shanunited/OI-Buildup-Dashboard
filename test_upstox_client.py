from api.upstox_client import UpstoxClient


def test_client_configures_retries_for_transient_get_failures() -> None:
    client = UpstoxClient("test-token", retry_attempts=3, retry_backoff=0.5)
    retries = client.session.get_adapter("https://").max_retries

    assert retries.total == 3
    assert retries.connect == 3
    assert retries.read == 3
    assert retries.status == 3
    assert retries.allowed_methods == frozenset({"GET"})
    assert retries.status_forcelist == (429, 500, 502, 503, 504)
    assert retries.backoff_factor == 0.5
    assert retries.respect_retry_after_header is True


if __name__ == "__main__":
    test_client_configures_retries_for_transient_get_failures()
    print("Upstox client retry test: PASS")
