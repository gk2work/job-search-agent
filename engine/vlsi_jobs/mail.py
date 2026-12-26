"""Settings from the environment, and plain-text email. With no mail server set, email is printed."""

from __future__ import annotations

import os
import smtplib
import ssl
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import urlsplit

import truststore

LOCAL = {"127.0.0.1", "localhost"}


class BadSettings(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    site_url: str = "http://127.0.0.1:8000"
    contact: str = ""  # shown on the privacy page
    mail_from: str = "VLSI Job <jobs@localhost>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)
    hosted: bool = False  # behind a host that adds the visitor's address; see hosted.py

    @property
    def secure(self) -> bool:
        return self.site_url.startswith("https://")

    @property
    def accounts(self) -> bool:
        """People sign in with an emailed code, so a public site without a mail server has no accounts."""
        return bool(self.smtp_host) or not self.secure

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ, port: int = 8000) -> Settings:
        def get(name: str, default: str = "") -> str:
            return env.get(f"VLSI_{name}", "").strip() or default

        try:
            smtp_port = int(get("SMTP_PORT", "587"))
        except ValueError:
            raise BadSettings("VLSI_SMTP_PORT must be a number") from None
        settings = cls(
            site_url=get("SITE_URL", f"http://127.0.0.1:{port}").rstrip("/"),
            contact=get("CONTACT"),
            mail_from=get("MAIL_FROM", cls.mail_from),
            smtp_host=get("SMTP_HOST"),
            smtp_port=smtp_port,
            smtp_user=get("SMTP_USER"),
            smtp_password=get("SMTP_PASSWORD"),
        )
        url = urlsplit(settings.site_url)
        if url.hostname not in LOCAL:
            if url.scheme != "https" or not url.hostname:
                raise BadSettings("VLSI_SITE_URL must start with https:// on a public site")
            missing = [n for n in ("MAIL_FROM", "CONTACT") if not get(n)]
            if settings.smtp_host and missing:
                names = ", ".join(f"VLSI_{n}" for n in missing)
                raise BadSettings(f"A public site that sends email also needs: {names}")
        return settings


class Mailer:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send(self, to: str, subject: str, text: str, headers: Mapping[str, str] | None = None) -> None:
        message = EmailMessage()
        message["From"] = self.settings.mail_from
        message["To"] = to
        message["Subject"] = subject
        message["Date"] = formatdate()
        message["Message-ID"] = make_msgid(domain=urlsplit(self.settings.site_url).hostname)
        for name, value in (headers or {}).items():
            message[name] = value
        message.set_content(text)
        self.deliver(message)

    def deliver(self, message: EmailMessage) -> None:
        s = self.settings
        if not s.smtp_host:
            print(f"\n--- Email (no mail server is set) ---\nTo: {message['To']}", flush=True)
            print(f"Subject: {message['Subject']}\n\n{message.get_content()}---", flush=True)
            return
        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Without a name to give, smtplib looks up this computer's own, which can take half a minute.
        options = {"timeout": 20, "local_hostname": urlsplit(s.site_url).hostname}
        if s.smtp_port == 465:
            server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=context, **options)
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, **options)
        with server:
            if s.smtp_port != 465 and s.smtp_host not in LOCAL:
                server.starttls(context=context)  # refuses to go on without encryption
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(message)
