import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from billing.clock import Clock
from billing.context import Context
from billing.db import connect
from billing.online import CardGateway, SmtpMailer, Web
from billing.outside import MemoryHttp, MemoryMailer, SandboxGateway


class ConfigError(Exception):
    """Something is missing from the environment."""


@dataclass(frozen=True)
class Config:
    database: str
    is_live: bool
    service_token: str = field(repr=False)
    gateway_address: str = ""
    gateway_key: str = field(default="", repr=False)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)


def read(environment: Mapping[str, str] = os.environ) -> Config:
    """Live needs everything. Without `BILLING_LIVE=yes`, no money and no email leaves."""

    def need(name: str) -> str:
        if not environment.get(name):
            raise ConfigError(f"Set {name} first.")
        return environment[name]

    database, token = need("BILLING_DATABASE"), need("BILLING_SERVICE_TOKEN")
    if environment.get("BILLING_LIVE") != "yes":
        return Config(database, False, token)
    return Config(
        database=database,
        is_live=True,
        service_token=token,
        gateway_address=need("BILLING_GATEWAY_ADDRESS").rstrip("/"),
        gateway_key=need("BILLING_GATEWAY_KEY"),
        smtp_host=need("BILLING_SMTP_HOST"),
        smtp_port=int(environment.get("BILLING_SMTP_PORT", "587")),
        smtp_user=need("BILLING_SMTP_USER"),
        smtp_password=need("BILLING_SMTP_PASSWORD"),
    )


def open_context(config: Config) -> Context:
    db = connect(config.database)
    if not config.is_live:
        return Context(db, Clock(), SandboxGateway(), MemoryMailer(), MemoryHttp())
    return Context(
        db,
        Clock(),
        CardGateway(config.gateway_address, config.gateway_key),
        SmtpMailer(config.smtp_host, config.smtp_port, config.smtp_user, config.smtp_password),
        Web(),
    )
