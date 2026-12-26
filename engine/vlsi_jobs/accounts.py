"""People's data: accounts, sign-in codes, sessions and tracked jobs.

In its own tables, and on one computer in its own file, so the jobs can be copied or rebuilt freely.
Codes and session tokens are stored only as hashes. Deleting an account deletes every row about it.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import sqlalchemy as sa

from .db import connect

CODE_LIFE = timedelta(minutes=10)
CODE_TRIES = 5
CODES_PER_HOUR, CODES_PER_DAY = 5, 10  # per address, so nobody can be flooded with codes
SESSION_LIFE = timedelta(days=30)
MAX_TRACKED = 500

STATUSES = ("saved", "applied", "interviewing", "offer", "ended")
# A little under a day or a week, so a run that starts slightly early still counts.
ALERT_GAPS = {"daily": timedelta(hours=20), "weekly": timedelta(days=6, hours=12)}

EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+")

metadata = sa.MetaData()


def _when(name: str, **options: Any) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), **options)


def _owner() -> sa.Column:
    return sa.Column("user_id", sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("email", sa.String(254), nullable=False, unique=True),
    _when("created_at", nullable=False),
    sa.Column("profile", sa.JSON(none_as_null=True)),
    sa.Column("alerts", sa.String(8), nullable=False),  # off, daily or weekly
    _when("alerted_at"),  # alerts have covered jobs found up to here
    sa.Column("stop_token", sa.String(64), nullable=False, unique=True),  # in the link that stops alerts
)

codes = sa.Table(
    "sign_in_codes",
    metadata,
    sa.Column("id", sa.String(64), primary_key=True),
    sa.Column("email", sa.String(254), nullable=False, index=True),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("tries", sa.Integer, nullable=False),
    _when("created_at", nullable=False),
)

sessions = sa.Table(
    "sessions",
    metadata,
    sa.Column("id", sa.String(64), primary_key=True),
    _owner(),
    _when("expires_at", nullable=False),
)

tracked = sa.Table(
    "tracked_jobs",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    _owner(),
    # Which advert it is in the job pool; empty for a job the person added.
    sa.Column("company_id", sa.String(64)),
    sa.Column("external_id", sa.String(512)),
    # Copied, so the entry still makes sense after the advert has gone.
    sa.Column("title", sa.String(512), nullable=False),
    sa.Column("company", sa.String(200), nullable=False),
    sa.Column("url", sa.Text),
    sa.Column("status", sa.String(16), nullable=False),
    sa.Column("note", sa.Text, nullable=False),
    _when("added_at", nullable=False),
    _when("applied_at"),
    sa.UniqueConstraint("user_id", "company_id", "external_id"),
)


class TooManyCodes(Exception):
    pass


class TooManyJobs(Exception):
    pass


def now() -> datetime:
    return datetime.now(UTC)


def as_utc(when: datetime | None) -> datetime | None:
    """SQLite hands back times without their zone. They are always stored in UTC."""
    return when.replace(tzinfo=UTC) if when and when.tzinfo is None else when


def clean_email(text: str) -> str | None:
    email = text.strip().lower()
    return email if len(email) <= 254 and EMAIL.fullmatch(email) else None


def _hash(*parts: str) -> str:
    return hashlib.sha256(":".join(parts).encode()).hexdigest()


class Accounts:
    def __init__(self, url: str = "sqlite:///people.db"):
        self.engine = connect(url)
        if self.engine.dialect.name == "sqlite":
            path = self.engine.url.database
            if path and path != ":memory:":
                # Only this computer's user may read it.
                Path(path).touch(mode=0o600)
                Path(path).chmod(0o600)

            @sa.event.listens_for(self.engine, "connect")
            def _pragmas(connection: Any, _: Any) -> None:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("PRAGMA secure_delete = ON")  # overwrite deleted data

        metadata.create_all(self.engine)

    # Signing in

    def start_sign_in(self, email: str) -> tuple[str, str]:
        """(ticket for this browser, code for the email). The code is useless without the ticket."""
        self.tidy()
        recent = sa.select(codes.c.created_at).where(codes.c.email == email)
        with self.engine.begin() as db:
            times = [as_utc(t) for t in db.scalars(recent)]
            last_hour = sum(t > now() - timedelta(hours=1) for t in times)
            if last_hour >= CODES_PER_HOUR or len(times) >= CODES_PER_DAY:
                raise TooManyCodes
            ticket, code = secrets.token_urlsafe(32), f"{secrets.randbelow(10**8):08}"
            db.execute(
                sa.insert(codes).values(
                    id=_hash(ticket), email=email, code=_hash(ticket, code), tries=0, created_at=now()
                )
            )
        return ticket, code

    def finish_sign_in(self, ticket: str, code: str) -> str | None:
        """A session token, or None if the code is wrong, used or too old."""
        this = codes.c.id == _hash(ticket)
        with self.engine.begin() as db:
            # Counted before looking, so guesses sent at the same moment cannot slip past the limit.
            counted = db.execute(
                sa.update(codes)
                .where(this, codes.c.tries < CODE_TRIES, codes.c.created_at > now() - CODE_LIFE)
                .values(tries=codes.c.tries + 1)
            ).rowcount
            row = db.execute(sa.select(codes).where(this)).one_or_none()
            if not counted or not row or not hmac.compare_digest(row.code, _hash(ticket, code)):
                return None
            db.execute(sa.update(codes).where(this).values(tries=CODE_TRIES))  # works once
        user_id = self._find_or_add(row.email)
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as db:
            db.execute(
                sa.insert(sessions).values(id=_hash(token), user_id=user_id, expires_at=now() + SESSION_LIFE)
            )
        return token

    def _find_or_add(self, email: str) -> int:
        find = sa.select(users.c.id).where(users.c.email == email)
        with self.engine.connect() as db:
            if found := db.scalar(find):
                return found
        try:
            with self.engine.begin() as db:
                return db.execute(
                    sa.insert(users).values(
                        email=email, created_at=now(), alerts="off", stop_token=secrets.token_urlsafe(24)
                    )
                ).inserted_primary_key[0]
        except sa.exc.IntegrityError:  # signed in twice at the same moment
            with self.engine.connect() as db:
                return db.scalar(find)

    def user(self, token: str | None) -> sa.Row | None:
        if not token:
            return None
        query = (
            sa.select(users)
            .join(sessions)
            .where(sessions.c.id == _hash(token), sessions.c.expires_at > now())
        )
        with self.engine.connect() as db:
            return db.execute(query).one_or_none()

    def sign_out(self, token: str) -> None:
        self._run(sa.delete(sessions).where(sessions.c.id == _hash(token)))

    # The account

    def save_profile(self, user_id: int, profile: dict | None) -> None:
        values: dict[str, Any] = {"profile": profile}
        if profile is None:
            values["alerts"] = "off"
        self._run(sa.update(users).where(users.c.id == user_id).values(**values))

    def set_alerts(self, user_id: int, alerts: str) -> bool:
        """False if there is no profile to match jobs against."""
        # Starting alerts covers jobs found from now on, not the whole pool.
        start = sa.case((users.c.alerts == "off", now()), else_=users.c.alerted_at)
        change = sa.update(users).where(users.c.id == user_id)
        if alerts != "off":
            change = change.where(users.c.profile.is_not(None))
        return bool(self._run(change.values(alerts=alerts, alerted_at=start)))

    def stop_alerts(self, stop_token: str) -> bool:
        return bool(self._run(sa.update(users).where(users.c.stop_token == stop_token).values(alerts="off")))

    def delete(self, user_id: int) -> None:
        with self.engine.begin() as db:
            email = db.scalar(sa.select(users.c.email).where(users.c.id == user_id))
            db.execute(sa.delete(codes).where(codes.c.email == email))
            db.execute(sa.delete(users).where(users.c.id == user_id))  # sessions and jobs go with it

    def tidy(self) -> None:
        self._run(sa.delete(codes).where(codes.c.created_at < now() - timedelta(days=1)))
        self._run(sa.delete(sessions).where(sessions.c.expires_at < now()))

    # Tracked jobs

    def tracked(self, user_id: int) -> list[sa.Row]:
        query = sa.select(tracked).where(tracked.c.user_id == user_id).order_by(tracked.c.id.desc())
        with self.engine.connect() as db:
            return list(db.execute(query))

    def track(
        self,
        user_id: int,
        *,
        title: str,
        company: str,
        url: str | None,
        advert: tuple[str, str] | None = None,
    ) -> sa.Row:
        """Saves a job. Saving the same advert again gives back the first entry."""
        company_id, external_id = advert or (None, None)
        same = sa.select(tracked).where(
            tracked.c.user_id == user_id,
            tracked.c.company_id == company_id,
            tracked.c.external_id == external_id,
        )
        with self.engine.connect() as db:
            if advert and (found := db.execute(same).one_or_none()):
                return found
            count = sa.select(sa.func.count()).select_from(tracked).where(tracked.c.user_id == user_id)
            if db.scalar(count) >= MAX_TRACKED:
                raise TooManyJobs
        try:
            with self.engine.begin() as db:
                added = db.execute(
                    sa.insert(tracked).values(
                        user_id=user_id,
                        company_id=company_id,
                        external_id=external_id,
                        title=title,
                        company=company,
                        url=url,
                        status="saved",
                        note="",
                        added_at=now(),
                    )
                ).inserted_primary_key[0]
                return db.execute(sa.select(tracked).where(tracked.c.id == added)).one()
        except sa.exc.IntegrityError:  # a double click
            with self.engine.connect() as db:
                return db.execute(same).one()

    def change_tracked(
        self, user_id: int, entry: int, *, status: str | None = None, note: str | None = None
    ) -> sa.Row | None:
        mine = (tracked.c.id == entry) & (tracked.c.user_id == user_id)
        values: dict[str, Any] = {}
        if note is not None:
            values["note"] = note
        if status is not None:
            values["status"] = status
            if status == "saved":
                values["applied_at"] = None
            elif status != "ended":  # a job can end without an application
                values["applied_at"] = sa.func.coalesce(tracked.c.applied_at, now())
        with self.engine.begin() as db:
            if values:
                db.execute(sa.update(tracked).where(mine).values(**values))
            return db.execute(sa.select(tracked).where(mine)).one_or_none()

    def untrack(self, user_id: int, entry: int) -> bool:
        return bool(self._run(sa.delete(tracked).where(tracked.c.id == entry, tracked.c.user_id == user_id)))

    # Alerts

    def due_alerts(self, at: datetime) -> list[sa.Row]:
        due = sa.or_(
            *((users.c.alerts == name) & (users.c.alerted_at <= at - gap) for name, gap in ALERT_GAPS.items())
        )
        with self.engine.connect() as db:
            return list(db.execute(sa.select(users).where(due, users.c.profile.is_not(None))))

    def move_alert_mark(self, user: sa.Row, old: datetime, new: datetime) -> bool:
        """False if alerts were stopped, or another run got here first."""
        return bool(
            self._run(
                sa.update(users)
                .where(users.c.id == user.id, users.c.alerts != "off", users.c.alerted_at == old)
                .values(alerted_at=new)
            )
        )

    def _run(self, statement: Any) -> int:
        with self.engine.begin() as db:
            return db.execute(statement).rowcount
