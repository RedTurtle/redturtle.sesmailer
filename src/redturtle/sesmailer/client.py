"""Shared boto3 SESv2 clients.

``MailHost`` builds a new mailer for every message, so the (expensive)
boto3 client must not be created by the mailer itself. Clients are cached at
module level, one per ``(region, endpoint_url)``. boto3 clients are
thread-safe once created; only their creation needs to be serialized.
"""

from botocore.config import Config
from redturtle.sesmailer import config

import boto3
import threading


_clients = {}
_lock = threading.Lock()


def _create_client(region, endpoint_url):
    client_config = Config(
        retries={"mode": "standard", "max_attempts": config.get_max_attempts()},
        connect_timeout=config.get_connect_timeout(),
        read_timeout=config.get_read_timeout(),
    )
    return boto3.client(
        "sesv2",
        region_name=region,
        endpoint_url=endpoint_url,
        config=client_config,
    )


def get_client(region, endpoint_url=None):
    """Return the cached SESv2 client for ``(region, endpoint_url)``."""
    key = (region, endpoint_url)
    client = _clients.get(key)
    if client is None:
        with _lock:
            client = _clients.get(key)
            if client is None:
                client = _clients[key] = _create_client(region, endpoint_url)
    return client


def reset_clients():
    """Drop all cached clients (for tests)."""
    with _lock:
        _clients.clear()
