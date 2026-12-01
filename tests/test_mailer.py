from botocore.exceptions import ClientError
from botocore.stub import Stubber
from redturtle.sesmailer.client import get_client
from redturtle.sesmailer.mailer import SESMailer
from unittest import mock

import logging
import pytest


REGION = "eu-south-1"
SENDER = "sender@example.com"


def expected_params(recipients, data, **extra):
    params = {
        "FromEmailAddress": SENDER,
        "Destination": {"ToAddresses": recipients},
        "Content": {"Raw": {"Data": data}},
    }
    params.update(extra)
    return params


@pytest.fixture
def stubber():
    with Stubber(get_client(REGION)) as stub:
        yield stub
        stub.assert_no_pending_responses()


@pytest.fixture
def mailer():
    return SESMailer(region=REGION)


class TestSend:
    def test_bytes_message(self, stubber, mailer):
        data = b"From: sender@example.com\r\nSubject: Hi\r\n\r\nBody"
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            expected_params(["a@example.com", "b@example.com"], data),
        )
        mailer.send(SENDER, ["a@example.com", "b@example.com"], data)

    def test_str_message_is_encoded_as_utf8(self, stubber, mailer):
        text = "Subject: Caffè\r\n\r\nPerché è già così? ☕"
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            expected_params(["a@example.com"], text.encode("utf-8")),
        )
        mailer.send(SENDER, ["a@example.com"], text)

    def test_display_name_is_stripped_from_envelope_sender(self, stubber, mailer):
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            expected_params(["a@example.com"], b"x"),
        )
        mailer.send(f"The Site <{SENDER}>", ["a@example.com"], b"x")

    def test_single_string_recipient(self, stubber, mailer):
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            expected_params(["a@example.com"], b"x"),
        )
        mailer.send(SENDER, "a@example.com", b"x")

    def test_configuration_set_only_when_configured(self, stubber):
        stubber.add_response(
            "send_email",
            {"MessageId": "id-1"},
            expected_params(["a@example.com"], b"x", ConfigurationSetName="my-set"),
        )
        SESMailer(REGION, configuration_set="my-set").send(
            SENDER, ["a@example.com"], b"x"
        )

        # Without a configuration set the key must not be sent at all:
        # the stubber refuses unexpected parameters.
        stubber.add_response(
            "send_email",
            {"MessageId": "id-2"},
            expected_params(["a@example.com"], b"x"),
        )
        SESMailer(REGION).send(SENDER, ["a@example.com"], b"x")

    def test_recipients_are_split_in_chunks_of_50(self, stubber, mailer):
        recipients = [f"user{i}@example.com" for i in range(120)]
        for chunk in (recipients[:50], recipients[50:100], recipients[100:]):
            stubber.add_response(
                "send_email",
                {"MessageId": "id"},
                expected_params(chunk, b"x"),
            )
        mailer.send(SENDER, recipients, b"x")

    def test_no_recipients_no_call(self, stubber, mailer, caplog):
        with caplog.at_level(logging.WARNING, logger="redturtle.sesmailer"):
            mailer.send(SENDER, [], b"x")
        assert "No recipients" in caplog.text

    def test_message_id_is_logged(self, stubber, mailer, caplog):
        stubber.add_response(
            "send_email",
            {"MessageId": "0100-the-message-id"},
            expected_params(["a@example.com"], b"x"),
        )
        with caplog.at_level(logging.INFO, logger="redturtle.sesmailer"):
            mailer.send(SENDER, ["a@example.com"], b"x")
        assert "0100-the-message-id" in caplog.text
        assert "a@example.com" in caplog.text


class TestErrors:
    def test_client_error_is_logged_and_reraised(self, stubber, mailer, caplog):
        stubber.add_client_error(
            "send_email",
            service_error_code="MessageRejected",
            service_message="Email address is not verified.",
        )
        with (
            caplog.at_level(logging.ERROR, logger="redturtle.sesmailer"),
            pytest.raises(ClientError) as exc,
        ):
            mailer.send(SENDER, ["a@example.com"], b"x")
        assert exc.value.response["Error"]["Code"] == "MessageRejected"
        assert "MessageRejected" in caplog.text
        assert "Email address is not verified." in caplog.text

    def test_botocore_error_is_logged_and_reraised(self, mailer, caplog):
        from botocore.exceptions import EndpointConnectionError

        error = EndpointConnectionError(endpoint_url="https://email.invalid")
        with (
            mock.patch.object(get_client(REGION), "send_email", side_effect=error),
            caplog.at_level(logging.ERROR, logger="redturtle.sesmailer"),
            pytest.raises(EndpointConnectionError),
        ):
            mailer.send(SENDER, ["a@example.com"], b"x")
        assert "EndpointConnectionError" in caplog.text

    def test_partial_failure_stops_at_the_failing_chunk(self, stubber, mailer):
        recipients = [f"user{i}@example.com" for i in range(60)]
        stubber.add_response(
            "send_email",
            {"MessageId": "id"},
            expected_params(recipients[:50], b"x"),
        )
        stubber.add_client_error(
            "send_email",
            service_error_code="SendingPausedException",
            expected_params=expected_params(recipients[50:], b"x"),
        )
        with pytest.raises(ClientError):
            mailer.send(SENDER, recipients, b"x")


class TestClientCache:
    def test_client_created_once_per_region_and_endpoint(self):
        from redturtle.sesmailer import client as client_module

        with mock.patch.object(
            client_module.boto3, "client", wraps=client_module.boto3.client
        ) as boto_client:
            first = SESMailer(REGION).client
            second = SESMailer(REGION).client
            assert first is second
            assert boto_client.call_count == 1

            other_endpoint = SESMailer(REGION, endpoint_url="http://localhost:4566")
            assert other_endpoint.client is not first
            assert boto_client.call_count == 2

            other_region = SESMailer("eu-west-1").client
            assert other_region is not first
            assert boto_client.call_count == 3

    def test_client_uses_environment_settings(self, monkeypatch):
        monkeypatch.setenv("SES_MAX_ATTEMPTS", "7")
        monkeypatch.setenv("SES_CONNECT_TIMEOUT", "2")
        monkeypatch.setenv("SES_READ_TIMEOUT", "9")
        client = get_client(REGION)
        client_config = client.meta.config
        assert client_config.retries["mode"] == "standard"
        # botocore counts retries after the first attempt
        assert client_config.retries["total_max_attempts"] == 8
        assert client_config.connect_timeout == 2
        assert client_config.read_timeout == 9

    def test_invalid_settings_fall_back_to_defaults(self, monkeypatch):
        monkeypatch.setenv("SES_MAX_ATTEMPTS", "many")
        monkeypatch.setenv("SES_READ_TIMEOUT", "-1")
        client_config = get_client(REGION).meta.config
        assert client_config.retries["total_max_attempts"] == 6
        assert client_config.read_timeout == 15

    def test_reset_clients(self):
        from redturtle.sesmailer.client import reset_clients

        first = get_client(REGION)
        reset_clients()
        assert get_client(REGION) is not first
