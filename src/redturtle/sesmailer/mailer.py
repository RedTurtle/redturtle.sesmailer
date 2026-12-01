"""A ``zope.sendmail`` mailer that delivers through the Amazon SES v2 API."""

from botocore.exceptions import BotoCoreError
from botocore.exceptions import ClientError
from redturtle.sesmailer import logger
from redturtle.sesmailer.client import get_client
from email.utils import parseaddr
from zope.interface import implementer
from zope.sendmail.interfaces import IMailer


# SES accepts at most 50 destinations per SendEmail call.
MAX_RECIPIENTS_PER_CALL = 50


def _chunks(items, size):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _envelope_address(address):
    """Return the bare address of ``"Name <user@example.com>"``.

    ``MailHost`` passes the site sender with its display name as envelope
    sender; the display name already travels in the message's own ``From``
    header, and an envelope sender must be a bare address.
    """
    return parseaddr(address)[1] or address


@implementer(IMailer)
class SESMailer:
    """Send raw messages with ``sesv2.send_email``.

    Errors are logged and re-raised, so ``zope.sendmail`` applies its usual
    behavior (log on direct delivery, retry on queued delivery).
    """

    def __init__(self, region, configuration_set=None, endpoint_url=None):
        self.region = region
        self.configuration_set = configuration_set
        self.endpoint_url = endpoint_url

    @property
    def client(self):
        return get_client(self.region, self.endpoint_url)

    def send(self, fromaddr, toaddrs, message):
        fromaddr = _envelope_address(fromaddr)
        if isinstance(message, str):
            message = message.encode("utf-8")
        if isinstance(toaddrs, str):
            toaddrs = [toaddrs]
        toaddrs = list(toaddrs)
        if not toaddrs:
            logger.warning("No recipients, message from %s not sent", fromaddr)
            return

        for recipients in _chunks(toaddrs, MAX_RECIPIENTS_PER_CALL):
            self._send_chunk(fromaddr, recipients, message)

    def _send_chunk(self, fromaddr, recipients, message):
        params = {
            "FromEmailAddress": fromaddr,
            "Destination": {"ToAddresses": recipients},
            "Content": {"Raw": {"Data": message}},
        }
        if self.configuration_set:
            params["ConfigurationSetName"] = self.configuration_set
        try:
            response = self.client.send_email(**params)
        except ClientError as exc:
            error = exc.response.get("Error", {})
            logger.error(
                "SES rejected message from %s to %s: %s: %s",
                fromaddr,
                recipients,
                error.get("Code", "Unknown"),
                error.get("Message", ""),
            )
            raise
        except BotoCoreError as exc:
            logger.error(
                "SES call failed for message from %s to %s: %s: %s",
                fromaddr,
                recipients,
                type(exc).__name__,
                exc,
            )
            raise
        logger.info(
            "SES message sent: MessageId=%s recipients=%s",
            response.get("MessageId"),
            recipients,
        )

    def vote(self, fromaddr, toaddrs, message):
        """Nothing to vote on: SES has no two-phase commit."""

    def abort(self):
        """Nothing to abort."""
