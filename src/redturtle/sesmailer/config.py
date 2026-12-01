"""Runtime configuration, read from environment variables.

Values are read every time they are requested (never at import time), so
that tests, and operators using process managers, can change them freely.
"""

from redturtle.sesmailer import logger

import os


DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_CONNECT_TIMEOUT = 5
DEFAULT_READ_TIMEOUT = 15


def _get(name):
    """Return the stripped value of an env variable, or an empty string."""
    return os.environ.get(name, "").strip()


def _get_number(name, default, cast=int):
    value = _get(name)
    if not value:
        return default
    try:
        number = cast(value)
    except ValueError:
        logger.warning("Invalid value for %s, using default %s", name, default)
        return default
    if number <= 0:
        logger.warning("Invalid value for %s, using default %s", name, default)
        return default
    return number


def get_region():
    """Return the SES region, or an empty string when SES is not enabled."""
    return _get("SES_REGION")


def get_configuration_set():
    """Return the SES configuration set name, or None."""
    return _get("SES_CONFIGURATION_SET") or None


def get_endpoint_url():
    """Return the alternative SES endpoint (LocalStack, tests), or None."""
    return _get("SES_ENDPOINT_URL") or None


def get_max_attempts():
    return _get_number("SES_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS)


def get_connect_timeout():
    return _get_number("SES_CONNECT_TIMEOUT", DEFAULT_CONNECT_TIMEOUT, float)


def get_read_timeout():
    return _get_number("SES_READ_TIMEOUT", DEFAULT_READ_TIMEOUT, float)
