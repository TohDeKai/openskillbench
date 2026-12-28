"""The real services outside. Tests and development use the stand-ins in `outside`."""

import json
import smtplib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.message import EmailMessage

from billing.outside import Charge

SECONDS = 20


@dataclass(frozen=True)
class CardGateway:
    """The payment provider. It answers 402 when the bank says no."""

    address: str
    key: str = field(repr=False)

    def charge(self, card: str, amount: int, currency: str, reference: str) -> Charge:
        body = json.dumps({"source": card, "amount": amount, "currency": currency.lower()})
        request = urllib.request.Request(  # noqa: S310
            f"{self.address}/charges",
            body.encode(),
            {
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
                "Idempotency-Key": reference,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=SECONDS) as answer:  # noqa: S310
                return Charge(True, receipt=str(json.load(answer)["id"]))
        except urllib.error.HTTPError as error:
            if error.code != 402:
                raise
            return Charge(False, message=str(json.load(error).get("message", "Declined.")))


@dataclass(frozen=True)
class SmtpMailer:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str = "Fieldnote <billing@fieldnote.example>"

    def send(self, to: str, subject: str, body: str) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=SECONDS) as server:
            server.starttls()
            server.login(self.user, self.password)
            server.send_message(self.message(to, subject, body))

    def message(self, to: str, subject: str, body: str) -> EmailMessage:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(f"Hello,\n\n{body}\n\nFieldnote\n")
        return message


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: object) -> None:
        return None


class Web:
    """Sends webhooks. An address that points somewhere else counts as a failure."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(_NoRedirects())

    def post(self, url: str, body: str, headers: dict[str, str]) -> int:
        sent = {"Content-Type": "application/json", **headers}
        request = urllib.request.Request(url, body.encode(), sent)  # noqa: S310
        try:
            with self._opener.open(request, timeout=SECONDS) as answer:
                return int(answer.status)
        except urllib.error.HTTPError as error:
            return error.code
        except OSError:
            return 0
