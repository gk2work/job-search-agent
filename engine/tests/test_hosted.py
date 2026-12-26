"""What differs when the site runs on a host such as Vercel, with Postgres."""

from dataclasses import replace

import pytest
import sqlalchemy as sa
from conftest import SETTINGS, add_job
from fastapi.testclient import TestClient
from test_people import sign_in

from vlsi_jobs.api import create_app
from vlsi_jobs.cli import main
from vlsi_jobs.db import connect, storable
from vlsi_jobs.hosted import hosted_app
from vlsi_jobs.limits import Limiter
from vlsi_jobs.mail import BadSettings


@pytest.fixture
def asha(client, outbox):
    sign_in(client, outbox)
    return client


SEARCH = {"domains": ["dft"], "years": 3}


def test_a_hosted_database_is_always_encrypted():
    assert connect("postgres://u:p@db.test/x").url.query["sslmode"] == "require"
    assert connect("postgresql://u:p@db.test/x?sslmode=verify-full").url.query["sslmode"] == "verify-full"
    assert "sslmode" not in connect("postgresql://u:p@localhost/x").url.query


def test_errors_do_not_repeat_peoples_data(accounts):
    with pytest.raises(sa.exc.SQLAlchemyError) as caught, accounts.engine.begin() as db:
        db.execute(sa.text("SELECT * FROM missing WHERE email = :email"), {"email": "asha@example.com"})
    assert "asha@" not in str(caught.value)


def test_characters_postgres_refuses_are_dropped(asha):
    assert storable("a\x00b\ud83d") == "ab"
    entry = asha.post("/api/tracked", json={"title": "DFT\x00 Engineer", "company": "Acme"}).json()
    assert entry["title"] == "DFT Engineer"
    assert asha.patch(f"/api/tracked/{entry['id']}", json={"note": "call\x00 back"}).status_code == 204
    assert asha.get("/api/tracked").json()[0]["note"] == "call back"
    assert asha.post("/api/stop-alerts/%00x").status_code == 404


def test_ids_too_large_for_the_database_are_refused(asha):
    big = 2**31
    assert asha.post("/api/tracked", json={"job": big}).status_code == 422
    assert asha.delete(f"/api/tracked/{big}").status_code == 422
    assert asha.post(f"/api/jobs/{big}/help", json=SEARCH).status_code == 422


def test_lists_are_reused_only_when_hosted(store):
    assert len(store.adverts("IN")) == 4
    add_job(store, "new", "DFT Lead")
    assert len(store.adverts("IN")) == 5
    store.keep_seconds = 60
    store.adverts("IN")
    add_job(store, "newer", "DFT Manager")
    assert len(store.adverts("IN")) == 5
    store.keep_seconds = 0
    assert len(store.adverts("IN")) == 6


def test_visitors_are_told_apart_behind_the_host(store, accounts, outbox, monkeypatch):
    seen = []
    monkeypatch.setattr(Limiter, "allow", lambda self, action, who, most, seconds: seen.append(who) or True)
    for hosted in (True, False):
        with TestClient(create_app(store, accounts, outbox, replace(SETTINGS, hosted=hosted))) as client:
            client.post("/api/jobs", json=SEARCH, headers={"x-real-ip": "203.0.113.9"})
    # Anyone could send this header to a server with no host in front of it.
    assert seen == ["203.0.113.9", "testclient"]


def test_requests_of_unknown_size_are_accepted_only_from_the_host(store, accounts, outbox):
    for hosted, status in ((True, 200), (False, 413)):
        with TestClient(create_app(store, accounts, outbox, replace(SETTINGS, hosted=hosted))) as client:
            body = iter([b'{"domains": ["dft"], "years": 3}'])
            got = client.post("/api/jobs", content=body, headers={"content-type": "application/json"})
            assert got.status_code == status


def test_the_hosted_site_will_not_start_half_set_up(monkeypatch, db_url):
    ready = {
        "VLSI_DATABASE_URL": db_url("site"),
        "VLSI_SITE_URL": "https://jobs.test",
        "VLSI_SMTP_HOST": "smtp.test",
        "VLSI_MAIL_FROM": "a@jobs.test",
        "VLSI_CONTACT": "b@jobs.test",
    }
    for name, value in ready.items():
        monkeypatch.setenv(name, value)
    with TestClient(hosted_app(), base_url="https://jobs.test") as client:
        assert client.get("/api/me").json() == {"user": None, "contact": "b@jobs.test", "accounts": True}
    for name in ready.keys() - {"VLSI_SMTP_HOST"}:
        with monkeypatch.context() as without:
            without.delenv(name)
            with pytest.raises(BadSettings):
                hosted_app()


@pytest.fixture
def no_mail(monkeypatch, db_url):
    for name in ("VLSI_SITE_URL", "VLSI_SMTP_HOST", "VLSI_MAIL_FROM", "VLSI_CONTACT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VLSI_DATABASE_URL", db_url("site"))
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "jobs.test")


def test_without_a_mail_server_the_site_works_but_has_no_accounts(no_mail, capsys):
    with TestClient(hosted_app(), base_url="https://jobs.test") as client:
        assert client.get("/api/me").json() == {"user": None, "contact": "", "accounts": False}
        assert client.post("/api/jobs", json=SEARCH).status_code == 200
        assert client.post("/api/sign-in", json={"email": "asha@example.com"}).status_code == 404
    assert "code" not in capsys.readouterr().out


def test_without_a_mail_server_no_alerts_are_sent_or_printed(no_mail, monkeypatch, capsys):
    monkeypatch.setenv("VLSI_SITE_URL", "https://jobs.test")
    assert main(["alerts"]) == 0
    assert capsys.readouterr().out == "no mail server is set, so no emails were sent\n"


def test_alerts_are_never_printed_in_a_public_log(monkeypatch, db_url, capsys):
    monkeypatch.setenv("VLSI_DATABASE_URL", db_url("site"))
    monkeypatch.delenv("VLSI_SITE_URL", raising=False)
    with pytest.raises(SystemExit):
        main(["alerts"])
    assert "VLSI_SITE_URL" in capsys.readouterr().err
