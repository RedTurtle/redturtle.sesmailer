from botocore.stub import ANY
from botocore.stub import Stubber
from plone import api
from plone.app.testing import setRoles
from plone.app.testing import TEST_USER_ID
from Products.MailHost.interfaces import IMailHost
from Products.MailHost.MailHost import MailHost
from redturtle.sesmailer.client import get_client
from redturtle.sesmailer.mailer import SESMailer
from zope.sendmail.mailer import SMTPMailer

import email
import email.policy
import logging
import pytest
import transaction


REGION = "eu-south-1"
SITE_SENDER = "site@example.com"


def real_mailhost():
    """A real (SMTP-configured) MailHost, not the test layer's mock."""
    mailhost = MailHost("MailHost")
    mailhost.smtp_host = "localhost"
    return mailhost


class TestMakeMailer:
    def test_without_ses_region_smtp_mailer_is_unchanged(self, integration):
        mailer = real_mailhost()._makeMailer()
        assert isinstance(mailer, SMTPMailer)

    def test_empty_ses_region_is_ignored(self, integration, monkeypatch):
        monkeypatch.setenv("SES_REGION", "   ")
        assert isinstance(real_mailhost()._makeMailer(), SMTPMailer)

    def test_with_ses_region_returns_ses_mailer(self, integration, monkeypatch):
        monkeypatch.setenv("SES_REGION", REGION)
        mailer = real_mailhost()._makeMailer()
        assert isinstance(mailer, SESMailer)
        assert mailer.region == REGION
        assert mailer.configuration_set is None
        assert mailer.endpoint_url is None

    def test_optional_settings(self, integration, monkeypatch):
        monkeypatch.setenv("SES_REGION", REGION)
        monkeypatch.setenv("SES_CONFIGURATION_SET", "my-set")
        monkeypatch.setenv("SES_ENDPOINT_URL", "http://localhost:4566")
        mailer = real_mailhost()._makeMailer()
        assert mailer.configuration_set == "my-set"
        assert mailer.endpoint_url == "http://localhost:4566"

    def test_region_is_read_at_runtime(self, integration, monkeypatch):
        mailhost = real_mailhost()
        assert isinstance(mailhost._makeMailer(), SMTPMailer)
        monkeypatch.setenv("SES_REGION", REGION)
        assert isinstance(mailhost._makeMailer(), SESMailer)
        monkeypatch.delenv("SES_REGION")
        assert isinstance(mailhost._makeMailer(), SMTPMailer)

    def test_activation_is_logged_once_without_credentials(
        self, integration, monkeypatch, caplog
    ):
        from redturtle.sesmailer import patches

        monkeypatch.setattr(patches, "_announced", False)
        monkeypatch.setenv("SES_REGION", REGION)
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "super-secret-value")
        mailhost = real_mailhost()
        with caplog.at_level(logging.INFO, logger="redturtle.sesmailer"):
            mailhost._makeMailer()
            mailhost._makeMailer()
        messages = [r.getMessage() for r in caplog.records]
        assert len([m for m in messages if REGION in m]) == 1
        assert "super-secret-value" not in caplog.text


@pytest.fixture
def site(functional, monkeypatch):
    """A portal whose MailHost is the real one, configured to use SES."""
    portal = functional["portal"]
    setRoles(portal, TEST_USER_ID, ["Manager"])
    portal.manage_delObjects(["MailHost"])
    mailhost = real_mailhost()
    portal._setObject("MailHost", mailhost)
    portal.getSiteManager().registerUtility(mailhost, IMailHost)
    api.portal.set_registry_record("plone.email_from_address", SITE_SENDER)
    api.portal.set_registry_record("plone.email_from_name", "The Site")
    transaction.commit()
    monkeypatch.setenv("SES_REGION", REGION)
    return portal


@pytest.fixture
def stubber():
    with Stubber(get_client(REGION)) as stub:
        yield stub
        stub.assert_no_pending_responses()


class TestDelivery:
    def test_send_email_at_commit(self, site, stubber):
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            {
                "FromEmailAddress": ANY,
                "Destination": {"ToAddresses": ["to@example.com"]},
                "Content": {"Raw": {"Data": ANY}},
            },
        )
        api.portal.send_email(
            recipient="to@example.com", subject="Hello", body="Perché sì."
        )
        # Nothing is sent before the transaction commits...
        assert len(stubber._queue) == 1
        # ...and exactly one call is made at commit.
        transaction.commit()
        assert len(stubber._queue) == 0

    def test_sender_and_raw_content(self, site, stubber):
        calls = []

        def capture(params, **kwargs):
            calls.append(params)

        client = get_client(REGION)
        client.meta.events.register("provide-client-params.sesv2.SendEmail", capture)
        stubber.add_response("send_email", {"MessageId": "id-1"})
        api.portal.send_email(
            recipient="to@example.com", subject="Hello", body="Perché sì."
        )
        transaction.commit()

        (params,) = calls
        # MailHost passes "The Site <site@example.com>": only the bare
        # address is used as envelope sender, the name stays in the header.
        assert params["FromEmailAddress"] == SITE_SENDER
        raw = params["Content"]["Raw"]["Data"]
        assert isinstance(raw, bytes)
        message = email.message_from_bytes(raw, policy=email.policy.default)
        assert message["Subject"] == "Hello"
        assert message["To"] == "to@example.com"
        assert message["From"] == f"The Site <{SITE_SENDER}>"
        assert message.get_content().strip() == "Perché sì."

    def test_immediate_sends_without_commit(self, site, stubber):
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            {
                "FromEmailAddress": ANY,
                "Destination": {"ToAddresses": ["to@example.com"]},
                "Content": {"Raw": {"Data": ANY}},
            },
        )
        site.MailHost.send(
            "Subject: Now\n\nBody",
            mto="to@example.com",
            mfrom=SITE_SENDER,
            immediate=True,
        )
        assert len(stubber._queue) == 0

    def test_abort_sends_nothing(self, site, stubber):
        api.portal.send_email(recipient="to@example.com", subject="Hello", body="Body")
        transaction.abort()
        # no pending response was added: an unexpected call would have raised
