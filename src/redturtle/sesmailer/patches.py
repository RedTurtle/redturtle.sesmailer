"""Monkey patches, registered in ``configure.zcml``."""

from redturtle.sesmailer import config
from redturtle.sesmailer import logger
from redturtle.sesmailer.mailer import SESMailer


_announced = False


def _announce(region):
    """Log once per process that SES is in use. Never log credentials."""
    global _announced
    if not _announced:
        _announced = True
        logger.info("Amazon SES API enabled for MailHost, region %s", region)


def makeMailer(self):
    """Replacement for ``MailBase._makeMailer``.

    Without ``SES_REGION`` the original SMTP mailer is returned, untouched.
    """
    region = config.get_region()
    if not region:
        return self._old__makeMailer()
    _announce(region)
    return SESMailer(
        region=region,
        configuration_set=config.get_configuration_set(),
        endpoint_url=config.get_endpoint_url(),
    )
