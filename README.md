<div align="center">
    <h1 align="center">redturtle.sesmailer</h1>
</div>
<div align="center">

[![PyPI](https://img.shields.io/pypi/v/redturtle.sesmailer)](https://pypi.org/project/redturtle.sesmailer/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/redturtle.sesmailer)](https://pypi.org/project/redturtle.sesmailer/)
[![PyPI - License](https://img.shields.io/pypi/l/redturtle.sesmailer)](https://pypi.org/project/redturtle.sesmailer/)
[![CI](https://github.com/RedTurtle/redturtle.sesmailer/actions/workflows/main.yml/badge.svg)](https://github.com/RedTurtle/redturtle.sesmailer/actions/workflows/main.yml)

</div>

Send the emails of Plone's `MailHost` through the **Amazon SES v2 API**
(HTTPS, boto3) instead of SMTP.

## Why

Some AWS regions (for example **eu-south-1, Milan**) have no SES SMTP
endpoint, only the API. This add-on lets Plone use SES in those regions
without external relays.

It replaces the mailer used by `Products.MailHost` with one based on
`sesv2.send_email` (raw content). Plone's transactional behavior is
unchanged: mails are sent at transaction commit, `immediate=True` sends at
once, and the `zope.sendmail` queue processor (if configured) uses SES too.

It is enabled and configured **only through environment variables**. If
`SES_REGION` is not set, Plone keeps using SMTP exactly as before.

## Installation

Install `redturtle.sesmailer` with `pip`:

```shell
pip install redturtle.sesmailer
```

(or add it to your `mxdev` / `requirements` file). The package is loaded
through `z3c.autoinclude` (`target = plone`), so no ZCML slug is needed.

There is no persistent configuration. Installing the (empty) `default`
GenericSetup profile is optional and only makes the add-on visible in the
Add-ons control panel.

## Configuration

Variables are read at runtime, every time a mailer is created.

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `SES_REGION` | yes, to enable | — | SES region (e.g. `eu-south-1`). If missing or empty the package does nothing and Plone uses SMTP |
| `SES_CONFIGURATION_SET` | no | — | Configuration set passed on every send. Not needed if it is already the default of the identity |
| `SES_ENDPOINT_URL` | no | — | Alternative endpoint (e.g. LocalStack, tests) |
| `SES_MAX_ATTEMPTS` | no | `5` | botocore `max_attempts` (retry mode `standard`). botocore counts *retries*, so the total number of tries is this value plus one |
| `SES_CONNECT_TIMEOUT` / `SES_READ_TIMEOUT` | no | `5` / `15` | Timeouts in seconds |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_PROFILE`, … | no | boto3 chain | Standard AWS credentials. On EC2 prefer the instance IAM role |

Invalid numeric values are ignored (with a warning in the log) and the
default is used.

## AWS credentials and IAM policy

Credentials come from the standard boto3 chain (instance role, environment
variables, profile). **On EC2 prefer the instance IAM role.** Credentials are
never logged.

Minimal policy, to adapt to your identity and configuration set:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["ses:SendEmail", "ses:SendRawEmail"],
    "Resource": [
      "arn:aws:ses:<region>:<account-id>:identity/<sender-domain>",
      "arn:aws:ses:<region>:<account-id>:configuration-set/<config-set>"
    ],
    "Condition": {"StringEquals": {"ses:FromAddress": "<sender-address>"}}
  }]
}
```

With the v2 API the evaluated action is `ses:SendEmail`; `ses:SendRawEmail`
is kept for compatibility.

## Amazon SES notes

- A new SES account is in the **sandbox**: you can only send to verified
  recipients. Request **production access** to send to anyone.
- The sender must be a **verified identity** (domain or address) in the same
  region.
- Bounces and complaints are handled by SES (suppression list,
  configuration set, CloudWatch), not by Plone. If you want a configuration
  set applied to everything, set it as the default of the identity or use
  `SES_CONFIGURATION_SET`.

## Behavior in Plone

- *Site setup → Mail* still defines the site **sender name and address**. The
  SMTP host, port, user and password are ignored while SES is active.
- "Save and send test email" works.
- `MailHost.send(..., immediate=True)` and delivery at transaction commit both
  work.
- The envelope sender is the bare address of the site sender (the display
  name stays in the message's `From` header). `To`/`Cc` headers are those of
  the message; every envelope recipient (BCC included) is a SES destination.
- Each send logs, at INFO level, the SES `MessageId` and the recipients
  (logger `redturtle.sesmailer`). The first time SES is used the log says so,
  with the region.

## How it works

`Products.MailHost` builds its mailer by calling
`Products.MailHost.MailHost.MailBase._makeMailer()` for every message (and
for the queue processor thread). This package patches that method with
`collective.monkeypatcher` (original kept as `_old__makeMailer`): without
`SES_REGION` it calls the original, otherwise it returns a `SESMailer`.

The boto3 client is cached per `(region, endpoint_url)` and shared by all
mailers and threads. Verified against `Products.MailHost` 6.0 (Plone 6.0.15);
if a future version renames the method or moves it to another class, the
patch declaration in `configure.zcml` must follow.

## Known limitations

- SES accepts at most **50 recipients per call**: bigger recipient lists are
  split in chunks of 50 with one call each. If a later chunk fails, the error
  is raised and `zope.sendmail` may retry the whole message, so recipients of
  the chunks already accepted can receive it twice.
- Bounces and complaints are not handled on the Plone side.
- The configuration is **process-wide**: it applies to every Plone site of
  the instance, so it is not possible to have one site using SES and another
  one using SMTP.
- SES API v1 is not supported.

## Manual test

1. Start an instance with `SES_REGION=eu-south-1` (and credentials or an
   instance role) and a Plone site whose sender address belongs to a verified
   identity.
2. In *Site setup → Mail* click **Save and send test email**.
3. In the received message check the headers `dkim=pass`, `spf=pass`,
   `dmarc=pass`, and look for the `MessageId` line in the instance log.

## Development

Prerequisites: [uv](https://docs.astral.sh/uv/), Make, Git.

```shell
make install     # create the virtualenv with Plone 6.0 constraints
make test        # run the tests (no AWS access needed: botocore Stubber)
make check       # format and lint
make start       # start a Plone instance on localhost:8080
```

To start the instance with SES enabled:

```shell
SES_REGION=eu-south-1 make start
```

## Contribute

- [Issue tracker](https://github.com/RedTurtle/redturtle.sesmailer/issues)
- [Source code](https://github.com/RedTurtle/redturtle.sesmailer/)

Changes are recorded as [towncrier](https://towncrier.readthedocs.io/) news
fragments in the `news/` directory.

## License

The project is licensed under GPLv2.
