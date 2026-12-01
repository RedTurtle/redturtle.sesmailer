from pytest_plone import fixtures_factory
from redturtle.sesmailer.client import reset_clients
from redturtle.sesmailer.testing import FUNCTIONAL_TESTING
from redturtle.sesmailer.testing import INTEGRATION_TESTING

import pytest


pytest_plugins = ["pytest_plone"]


globals().update(
    fixtures_factory((
        (FUNCTIONAL_TESTING, "functional"),
        (INTEGRATION_TESTING, "integration"),
    ))
)

SES_ENV_VARS = (
    "SES_REGION",
    "SES_CONFIGURATION_SET",
    "SES_ENDPOINT_URL",
    "SES_MAX_ATTEMPTS",
    "SES_CONNECT_TIMEOUT",
    "SES_READ_TIMEOUT",
)


@pytest.fixture(autouse=True)
def clean_ses_environment(monkeypatch):
    """Start every test without SES settings, with fake AWS credentials and
    without cached boto3 clients, so that nothing ever reaches AWS."""
    for name in SES_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    reset_clients()
    yield
    reset_clients()
