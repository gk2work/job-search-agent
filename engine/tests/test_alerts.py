import smtplib
from datetime import timedelta

import pytest
from conftest import SETTINGS, add_job
from test_people import PROFILE, sign_in

from vlsi_jobs.accounts import now
from vlsi_jobs.alerts import send_alerts


@pytest.fixture
def asha(client, outbox):
    """Signed in, with daily alerts."""
    sign_in(client, outbox)
    assert client.put("/api/me/alerts", json={"alerts": "daily"}).status_code == 409  # no profile yet
    client.put("/api/me/profile", json=PROFILE)
    assert client.put("/api/me/alerts", json={"alerts": "daily"}).status_code == 204
    outbox.sent.clear()
    return client


@pytest.fixture
def run(store, accounts, outbox):
    def run(**later):
        done = send_alerts(store, accounts, outbox, SETTINGS, now() + timedelta(**later))
        return done.sent, done.nothing_new, done.failed

    return run


SCAN = {"text": "Insert scan with Tessent.", "years": (2, 5)}


def test_only_new_and_good_matches_are_sent_once(asha, run, store, outbox):
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)
    add_job(store, "far", "DFT Architect", years=(15, None))
    add_job(store, "other", "RTL Design Engineer, Caches", years=(2, 5))
    assert run(hours=1) == (0, 0, 0)  # not due yet
    assert run(days=1) == (1, 0, 0)
    [email] = outbox.sent
    text = email.get_content()
    assert email["To"] == "asha@example.com" and email["Subject"] == "1 new VLSI job for you"
    assert "DFT Engineer, Scan\nArm, Bengaluru\n" in text and "https://jobs.test/new" in text
    assert "Architect" not in text and "RTL" not in text
    assert "https://jobs.test/0" not in text  # already open when alerts were turned on
    assert run(days=1) == (0, 0, 0)
    assert run(days=2) == (0, 1, 0)
    assert len(outbox.sent) == 1


def test_weekly_alerts_wait_a_week(asha, run, store):
    asha.put("/api/me/alerts", json={"alerts": "weekly"})
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)
    assert run(days=2) == (0, 0, 0)
    assert run(days=7) == (1, 0, 0)


def test_repeats_and_tracked_jobs_are_not_news(asha, run, store):
    add_job(store, "again", "DFT Engineer", "Pune, India")  # same title as an open job
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)
    asha.post("/api/tracked", json={"job": 6})
    assert asha.get("/api/tracked").json()[0]["title"] == "DFT Engineer, Scan"
    assert run(days=1) == (0, 1, 0)


def test_a_long_list_is_cut_short(asha, run, store, outbox):
    names = [
        "Alpha",
        "Beta",
        "Gamma",
        "Delta",
        "Kappa",
        "Sigma",
        "Omega",
        "Theta",
        "Zeta",
        "Lambda",
        "Rho",
        "Tau",
    ]
    for name in names:
        add_job(store, name, f"DFT Engineer, {name}", text=f"{name} scan insertion with Tessent.")
    assert run(days=1) == (1, 0, 0)
    text = outbox.sent[0].get_content()
    assert outbox.sent[0]["Subject"] == "12 new VLSI jobs for you"
    assert text.count("https://jobs.test/") == 10 and "2 more are on the site" in text


def test_stopping_from_the_email_needs_no_sign_in(asha, run, store, accounts, outbox):
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)
    run(days=1)
    email = outbox.sent[0]
    link = email["List-Unsubscribe"].strip("<>").removeprefix(SETTINGS.site_url)
    assert email["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    asha.cookies.clear()
    opened = asha.get(link, follow_redirects=False)
    assert opened.headers["location"].startswith("/#/stop-alerts/")
    assert [u.alerts for u in accounts.due_alerts(now() + timedelta(days=5))] == ["daily"]
    assert asha.post(link, data={"List-Unsubscribe": "One-Click"}).status_code == 204
    assert accounts.due_alerts(now() + timedelta(days=5)) == []
    assert asha.post("/api/stop-alerts/wrong").status_code == 404


def test_a_failed_email_is_tried_again(asha, run, store, outbox, monkeypatch):
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)

    def refuse(message):
        raise smtplib.SMTPServerDisconnected

    monkeypatch.setattr(outbox, "deliver", refuse)
    assert run(days=1) == (0, 0, 1)
    monkeypatch.undo()
    assert run(days=1) == (1, 0, 0)


def test_deleting_the_profile_stops_alerts(asha, run, store):
    asha.delete("/api/me/profile")
    assert asha.get("/api/me").json()["user"]["alerts"] == "off"
    add_job(store, "new", "DFT Engineer, Scan", **SCAN)
    assert run(days=1) == (0, 0, 0)
