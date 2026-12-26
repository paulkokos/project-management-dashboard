"""Settings shared by all backend tests."""

import pytest


@pytest.fixture(autouse=True)
def no_https_redirect_in_tests(settings):
    """CI runs the suite with DEBUG=False, where production turns on
    SECURE_SSL_REDIRECT. The test client speaks plain HTTP, so every
    request would get a 301. Production keeps the secure default."""
    settings.SECURE_SSL_REDIRECT = False
