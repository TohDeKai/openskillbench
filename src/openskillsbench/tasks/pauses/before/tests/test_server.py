import io
import json
import unittest
from typing import Any

from billing import config, keys
from billing.errors import Forbidden
from billing.limits import Limiter
from billing.online import SmtpMailer
from billing.server import Server
from tests.world import World

TOKEN = "service-token"


class ServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.world = World()
        self.account = self.world.open()
        self.server = Server(lambda: self.world.ctx, TOKEN)

    def _ask(self, method: str, path: str, secret: str, body: Any = None, **headers: str) -> Any:
        data = b"" if body is None else json.dumps(body).encode()
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "HTTP_AUTHORIZATION": f"Bearer {secret}",
            "CONTENT_LENGTH": str(len(data)),
            "wsgi.input": io.BytesIO(data),
            **{f"HTTP_FIELDNOTE_{name.upper()}": value for name, value in headers.items()},
        }
        return self.server.answer(self.world.ctx, environ)

    def test_the_app_asks_for_a_customer(self) -> None:
        path = f"/accounts/{self.account.id}"
        mine = self._ask("GET", path, TOKEN, user="mere", account=str(self.account.id))
        self.assertEqual(mine.body["name"], "Kiwi Trails")
        other = self._ask("GET", path, TOKEN, user="mere", account="999")
        self.assertEqual(other.status, 403)
        self.assertEqual(self._ask("GET", path, TOKEN).status, 400)
        self.assertEqual(self._ask("GET", path, "guess").status, 403)

    def test_staff_can_open_an_account(self) -> None:
        body = {"name": "Fjord", "email": "a@fjord.example", "currency": "EUR"}
        body |= {"zone": "Europe/Oslo", "region": "DE"}
        opened = self._ask("POST", "/accounts", TOKEN, body, user="Ines", account="staff")
        self.assertEqual(opened.status, 200)
        wrong = self._ask("POST", "/accounts", TOKEN, ["x"], user="Ines", account="staff")
        self.assertEqual(wrong.status, 400)

    def test_a_key_works_until_it_is_revoked(self) -> None:
        self.world.subscribe(self.account, "business")
        key, secret = keys.create(self.world.ctx, self.account.id, "Import", "test")
        path = f"/accounts/{self.account.id}/keys"
        listed = self._ask("GET", path, secret).body
        self.assertEqual([found["ending"] for found in listed], [secret[-4:]])
        keys.revoke(self.world.ctx, self.account.id, key.id, "test")
        self.assertEqual(self._ask("GET", path, secret).status, 403)

    def test_a_small_plan_has_no_keys(self) -> None:
        self.world.subscribe(self.account, "solo")
        with self.assertRaises(Forbidden):
            keys.create(self.world.ctx, self.account.id, "Import", "test")

    def test_a_steady_pace(self) -> None:
        moments = iter([0, 0, 0, 1, 1])
        limiter = Limiter(per_second=1, burst=2, time=lambda: next(moments))
        self.assertEqual([limiter.allows("a") for _ in range(5)], [True, True, False, True, False])


class ConfigTest(unittest.TestCase):
    def test_nothing_leaves_unless_it_is_live(self) -> None:
        basics = {"BILLING_DATABASE": ":memory:", "BILLING_SERVICE_TOKEN": TOKEN}
        self.assertFalse(config.read(basics).is_live)
        with self.assertRaises(config.ConfigError):
            config.read({**basics, "BILLING_LIVE": "yes"})
        with self.assertRaises(config.ConfigError):
            config.read({})

    def test_what_an_email_looks_like(self) -> None:
        message = SmtpMailer("mail", 587, "me", "secret").message("a@b.example", "Hi", "It works.")
        self.assertEqual(message["To"], "a@b.example")
        self.assertIn("It works.", message.get_content())
