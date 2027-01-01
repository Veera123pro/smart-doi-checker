"""Shared test setup: clean cache, no real sleeping, and a mock for the web."""
import os
import sys

import pytest
import responses

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.cache import lookup_cache  # noqa: E402


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    lookup_cache.clear()
    from backend import http_client
    http_client.reset_circuit_breaker()
    monkeypatch.setattr("backend.http_client._sleep", lambda s: None)   # retries must not slow the tests
    monkeypatch.delenv("DOI_CHECKER_CONTACT_EMAIL", raising=False)
    yield
    lookup_cache.clear()


@pytest.fixture
def mock_http():
    """Any web address that is not registered raises ConnectionError (-> network failure)."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps


def pytest_collection_modifyitems(config, items):
    if os.environ.get("RUN_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="live API test: set RUN_LIVE=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)
