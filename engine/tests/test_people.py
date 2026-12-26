import sqlite3
import stat
from datetime import timedelta

import pytest
from conftest import on_sqlite
from fastapi.testclient import TestClient

from vlsi_jobs import accounts as accounts_module
from vlsi_jobs import api
from vlsi_jobs.limits import Limiter, visitor
from vlsi_jobs.mail import BadSettings, Settings

PROFILE = {"domains": ["dft"], "years": 3.0, "cities": [], "skills": ["Tessent"]}


def sign_in(client, outbox, email="asha@example.com"):
    ticket = client.post("/api/sign-in", json={"email": email}).json()["ticket"]
    response = client.post("/api/sign-in/code", json={"ticket": ticket, "code": outbox.code()})
    assert response.status_code == 200
    return response


@pytest.fixture
def asha(client, outbox):
    sign_in(client, outbox)
    client.put("/api/me/profile", json=PROFILE)
    return client


@pytest.fixture
def ravi(app, outbox):
    with TestClient(app) as other:
        sign_in(other, outbox, "ravi@example.com")
        yield other


def later(monkeypatch, **gap):
    moment = accounts_module.now() + timedelta(**gap)
    monkeypatch.setattr(accounts_module, "now", lambda: moment)


# Signing in


def test_sign_in_with_an_emailed_code(client, outbox):
    assert client.get("/api/me").json() == {"user": None, "contact": "help@jobs.test", "accounts": True}
    response = sign_in(client, outbox, " Asha@Example.com ")
    assert outbox.sent[0]["To"] == "asha@example.com"
    assert response.json() == {"email": "asha@example.com", "profile": None, "alerts": "off"}
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/api/me").json()["user"]["email"] == "asha@example.com"


def test_public_sites_use_a_secure_cookie(store, accounts, outbox):
    settings = Settings(site_url="https://jobs.test", smtp_host="smtp.test")
    with TestClient(api.create_app(store, accounts, outbox, settings), base_url="https://jobs.test") as c:
        response = sign_in(c, outbox)
        assert response.headers["set-cookie"].startswith("__Host-session=")
        assert "secure" in response.headers["set-cookie"].lower()
        assert "strict-transport-security" in response.headers
        assert c.get("/api/me").json()["user"]


def test_a_code_works_once(client, outbox):
    ticket = client.post("/api/sign-in", json={"email": "a@example.com"}).json()["ticket"]
    body = {"ticket": ticket, "code": outbox.code()}
    assert [client.post("/api/sign-in/code", json=body).status_code for _ in range(2)] == [200, 422]


def test_a_code_is_useless_without_the_browser_that_asked(client, outbox):
    client.post("/api/sign-in", json={"email": "a@example.com"})
    stolen = outbox.code()
    other = client.post("/api/sign-in", json={"email": "b@example.com"}).json()["ticket"]
    assert client.post("/api/sign-in/code", json={"ticket": other, "code": stolen}).status_code == 422


def test_guessing_a_code_stops_after_five_tries(accounts):
    ticket, code = accounts.start_sign_in("a@example.com")
    wrong = f"{(int(code) + 1) % 10**8:08}"
    assert not any(accounts.finish_sign_in(ticket, wrong) for _ in range(5))
    assert accounts.finish_sign_in(ticket, code) is None


def test_codes_and_sessions_run_out(accounts, monkeypatch):
    ticket, code = accounts.start_sign_in("a@example.com")
    old_ticket, old_code = accounts.start_sign_in("a@example.com")
    token = accounts.finish_sign_in(ticket, code)
    assert accounts.user(token)
    later(monkeypatch, minutes=11)
    assert accounts.finish_sign_in(old_ticket, old_code) is None
    later(monkeypatch, days=31)
    assert accounts.user(token) is None


def test_one_address_cannot_be_flooded(client, outbox):
    statuses = [client.post("/api/sign-in", json={"email": "a@example.com"}).status_code for _ in range(6)]
    assert statuses == [200] * 5 + [429]
    assert len(outbox.sent) == 5


def test_one_visitor_cannot_email_many_addresses(client, outbox):
    for i in range(12):
        client.post("/api/sign-in", json={"email": f"a{i}@example.com"})
    assert len(outbox.sent) == 10


@pytest.mark.parametrize(
    "email", ["", "asha", "a@b", "a@b.com, c@d.com", "a@b.com\nBcc: c@d.com", "<a@b.com>"]
)
def test_bad_addresses_are_refused(client, outbox, email):
    assert client.post("/api/sign-in", json={"email": email}).status_code == 422
    assert outbox.sent == []


def test_a_mail_failure_is_explained(client, outbox, monkeypatch):
    monkeypatch.setattr(outbox, "deliver", lambda message: (_ for _ in ()).throw(ConnectionRefusedError()))
    response = client.post("/api/sign-in", json={"email": "a@example.com"})
    assert response.status_code == 502
    assert "could not send" in response.json()["detail"]


def test_sign_out_ends_the_session_on_the_server(asha):
    token = asha.cookies["session"]
    asha.post("/api/sign-out")
    asha.cookies.set("session", token)
    assert asha.get("/api/me").json()["user"] is None


# Privacy


def test_everything_personal_needs_a_sign_in(client):
    for method, path, body in [
        ("PUT", "/api/me/profile", PROFILE),
        ("DELETE", "/api/me/profile", None),
        ("PUT", "/api/me/alerts", {"alerts": "daily"}),
        ("GET", "/api/me/export", None),
        ("DELETE", "/api/me", None),
        ("GET", "/api/tracked", None),
        ("POST", "/api/tracked", {"job": 1}),
        ("PATCH", "/api/tracked/1", {"status": "applied"}),
        ("DELETE", "/api/tracked/1", None),
    ]:
        assert client.request(method, path, json=body).status_code == 401, path


def test_people_cannot_reach_each_others_jobs(asha, ravi):
    entry = asha.post("/api/tracked", json={"job": 1}).json()["id"]
    assert ravi.get("/api/tracked").json() == []
    assert ravi.patch(f"/api/tracked/{entry}", json={"note": "mine"}).status_code == 404
    ravi.delete(f"/api/tracked/{entry}")
    [job] = asha.get("/api/tracked").json()
    assert job["note"] == ""


def test_only_the_confirmed_choices_are_kept(asha):
    asha.put("/api/me/profile", json={**PROFILE, "name": "Asha", "phone": "12345"})
    assert asha.get("/api/me").json()["user"]["profile"] == PROFILE


def test_export_holds_everything_we_keep(asha):
    asha.post("/api/tracked", json={"job": 1})
    response = asha.get("/api/me/export")
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert (data["email"], data["profile"], data["alerts"]) == ("asha@example.com", PROFILE, "off")
    assert data["tracked_jobs"][0]["title"] == "DFT Engineer"


@on_sqlite
def test_deleting_an_account_leaves_nothing_behind(asha, ravi, tmp_path):
    asha.post("/api/tracked", json={"title": "Secret role", "company": "Acme"})
    ravi.post("/api/tracked", json={"job": 1})
    assert asha.delete("/api/me").status_code == 204
    assert asha.get("/api/me").json()["user"] is None
    raw = (tmp_path / "people.db").read_bytes()
    assert b"asha@" not in raw and b"Secret role" not in raw
    with sqlite3.connect(tmp_path / "people.db") as db:
        rows = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("users", "tracked_jobs")}
    assert rows == {"users": 1, "tracked_jobs": 1}  # Ravi's


@on_sqlite
def test_secrets_are_not_stored_readably(accounts, tmp_path):
    ticket, code = accounts.start_sign_in("a@example.com")
    token = accounts.finish_sign_in(ticket, code)
    raw = (tmp_path / "people.db").read_bytes()
    assert not any(secret.encode() in raw for secret in (ticket, code, token))
    assert stat.S_IMODE((tmp_path / "people.db").stat().st_mode) == 0o600


# Tracked jobs


def test_track_a_job_from_the_list(asha, store):
    entry = asha.post("/api/tracked", json={"job": 1}).json()
    assert (entry["title"], entry["company"], entry["status"]) == ("DFT Engineer", "Arm", "saved")
    assert asha.post("/api/tracked", json={"job": 1}).json()["id"] == entry["id"]

    asha.patch(f"/api/tracked/{entry['id']}", json={"status": "applied"})
    applied_at = asha.get("/api/tracked").json()[0]["applied_at"]
    asha.patch(f"/api/tracked/{entry['id']}", json={"status": "interviewing", "note": "Call on Monday"})
    [job] = asha.get("/api/tracked").json()
    assert applied_at and job["applied_at"] == applied_at
    assert (job["status"], job["note"], job["gone"]) == ("interviewing", "Call on Monday", False)

    listed = asha.post("/api/jobs", json=PROFILE).json()["jobs"]
    marks = {j["title"]: j["tracked"] for j in listed}
    assert marks["DFT Engineer"] == {"id": entry["id"], "status": "interviewing"}
    assert marks["DFT Engineer II"] is None

    store.close("arm", ["0"])
    assert asha.get("/api/tracked").json()[0]["gone"] is True

    asha.delete(f"/api/tracked/{entry['id']}")
    assert asha.get("/api/tracked").json() == []


def test_track_a_job_found_elsewhere(asha):
    job = {"title": "STA Engineer", "company": "Acme", "url": "https://acme.test/1"}
    assert asha.post("/api/tracked", json=job).json()["url"] == "https://acme.test/1"
    [entry] = asha.get("/api/tracked").json()
    assert entry["gone"] is False
    for bad in [{"title": "x"}, {**job, "url": "javascript:alert(1)"}, {"job": 999}, {**job, "title": " "}]:
        assert asha.post("/api/tracked", json=bad).status_code in (404, 422)
    assert asha.patch(f"/api/tracked/{entry['id']}", json={"status": "hired"}).status_code == 422


def test_the_tracker_has_a_limit(asha, monkeypatch):
    monkeypatch.setattr(accounts_module, "MAX_TRACKED", 1)
    assert asha.post("/api/tracked", json={"job": 1}).status_code == 200
    assert asha.post("/api/tracked", json={"job": 2}).status_code == 409


# Settings and limits


def test_a_public_site_must_be_set_up_safely():
    public = {
        "VLSI_SITE_URL": "https://jobs.test/",
        "VLSI_SMTP_HOST": "smtp.test",
        "VLSI_MAIL_FROM": "VLSI Job <a@jobs.test>",
        "VLSI_CONTACT": "a@jobs.test",
        "VLSI_SMTP_PASSWORD": "hunter2",
    }
    settings = Settings.from_env(public)
    assert settings.secure and settings.site_url == "https://jobs.test"
    assert "hunter2" not in repr(settings)
    for change in [
        {"VLSI_SITE_URL": "http://jobs.test"},
        {"VLSI_MAIL_FROM": ""},
        {"VLSI_CONTACT": ""},
        {"VLSI_SMTP_PORT": "x"},
    ]:
        with pytest.raises(BadSettings):
            Settings.from_env({**public, **change})
    assert Settings.from_env({}, port=9000).site_url == "http://127.0.0.1:9000"


def test_limits_reset_with_time_and_are_kept_per_visitor():
    time = [0.0]
    limiter = Limiter(lambda: time[0])
    assert [limiter.allow("cv", "a", 2, 60) for _ in range(3)] == [True, True, False]
    assert limiter.allow("cv", "b", 2, 60) and limiter.allow("jobs", "a", 2, 60)
    time[0] = 60
    assert limiter.allow("cv", "a", 2, 60)
    assert visitor("2001:db8::1") == visitor("2001:db8::2") != visitor("2001:db8:0:1::1")
    assert visitor("192.0.2.1") != visitor("192.0.2.2")
