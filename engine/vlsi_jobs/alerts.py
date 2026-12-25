"""Emails people the new jobs that fit their profile. Run after `refresh`."""

from __future__ import annotations

import smtplib
from dataclasses import dataclass
from datetime import datetime

from .accounts import Accounts, as_utc, now
from .mail import Mailer, Settings
from .match import Match
from .places import find_cities
from .search import Search, find_matches, safe_link
from .store import Store
from .taxonomy import load_companies

MOST_JOBS = 10  # in one email
GIVE_UP_AFTER = 3  # failures in a row: the mail server is down, so leave the rest for the next run

BANDS = {"strong": "Strong match", "good": "Good match"}


@dataclass
class AlertReport:
    sent: int = 0
    nothing_new: int = 0
    failed: int = 0


def new_jobs(rows: list, search: Search, since: datetime, tracked: set, at: datetime) -> list:
    """Strong and good matches first seen after `since`."""
    entries, _ = find_matches(rows, search, at.date())
    return [
        (match, adverts)
        for match, adverts in entries
        if match.band in BANDS
        # A repeat of a job that was already open is not news.
        and all(as_utc(a.first_seen) > since for a in adverts)
        and not any((a.company_id, a.external_id) in tracked for a in adverts)
    ]


def write_email(entries: list[tuple[Match, list]], settings: Settings, stop_token: str) -> tuple[str, str]:
    names = {c.id: c.name for c in load_companies()[0]}
    count = len(entries)
    lines = [f"{'A new job fits' if count == 1 else f'{count} new jobs fit'} your profile.", ""]
    for match, adverts in entries[:MOST_JOBS]:
        job = adverts[0]
        cities = dict.fromkeys(c for a in adverts for c in find_cities(a.location))
        lines += [
            " ".join(job.title.split()),
            f"{names.get(job.company_id, job.company_id)}, {', '.join(cities) or job.location}",
            f"{BANDS[match.band]}, {match.score} out of 100. {match.experience}.",
            safe_link(job.url) or "",
            "",
        ]
    if count > MOST_JOBS:
        lines += [f"{count - MOST_JOBS} more are on the site.", ""]
    lines += [
        f"See all your jobs: {settings.site_url}/#/jobs",
        f"Stop these emails: {settings.site_url}/#/stop-alerts/{stop_token}",
    ]
    subject = "1 new VLSI job for you" if count == 1 else f"{count} new VLSI jobs for you"
    return subject, "\n".join(lines) + "\n"


def send_alerts(
    store: Store, accounts: Accounts, mailer: Mailer, settings: Settings, at: datetime | None = None
) -> AlertReport:
    at = at or now()
    report, failures = AlertReport(), 0
    accounts.tidy()
    people = accounts.due_alerts(at)
    rows = store.search(country="IN", limit=None, repeats=True) if people else []
    for person in people:
        since = as_utc(person.alerted_at)
        tracked = {(t.company_id, t.external_id) for t in accounts.tracked(person.id)}
        # model_construct: a domain or skill since dropped from the knowledge base just matches nothing.
        entries = new_jobs(rows, Search.model_construct(**person.profile), since, tracked, at)
        # Moved first, so two runs at once cannot email anyone twice.
        if not accounts.move_alert_mark(person, since, at):
            continue
        if not entries:
            report.nothing_new += 1
            continue
        subject, text = write_email(entries, settings, person.stop_token)
        stop = f"{settings.site_url}/api/stop-alerts/{person.stop_token}"
        headers = {"List-Unsubscribe": f"<{stop}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
        try:
            mailer.send(person.email, subject, text, headers)
        except (OSError, smtplib.SMTPException):
            accounts.move_alert_mark(person, at, since)  # try again next time
            report.failed += 1
            failures += 1
            if failures == GIVE_UP_AFTER:
                break
        else:
            report.sent += 1
            failures = 0
    return report
