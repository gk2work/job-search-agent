import smtplib
import socket

import pytest

from vlsi_jobs.mail import Mailer, Settings


@pytest.fixture
def steps(monkeypatch):
    """What the mail server is asked to do, in order."""
    steps = []
    monkeypatch.setattr(socket, "getfqdn", lambda: pytest.fail("slow lookup of this computer's name"))
    monkeypatch.setattr(smtplib.SMTP, "connect", lambda self, *a: (220, b"ready"))
    monkeypatch.setattr(smtplib.SMTP, "starttls", lambda self, context: steps.append("encrypt"))
    monkeypatch.setattr(smtplib.SMTP, "login", lambda self, user, password: steps.append("log in"))
    monkeypatch.setattr(smtplib.SMTP, "send_message", lambda self, m: steps.append(m["To"]))
    monkeypatch.setattr(smtplib.SMTP, "__exit__", lambda self, *a: None)
    return steps


def test_the_connection_is_encrypted_before_anything_is_sent(steps):
    settings = Settings(site_url="https://jobs.test", smtp_host="smtp.test", smtp_user="u", smtp_password="p")
    Mailer(settings).send("a@example.com", "Hello", "Text\n")
    assert steps == ["encrypt", "log in", "a@example.com"]


def test_without_a_mail_server_email_is_printed(capsys):
    Mailer(Settings()).send("a@example.com", "Hello", "Your code\n")
    assert "Your code" in capsys.readouterr().out


def test_line_breaks_cannot_add_headers():
    with pytest.raises(ValueError):
        Mailer(Settings()).send("a@example.com", "Hello\nBcc: b@example.com", "Text\n")
