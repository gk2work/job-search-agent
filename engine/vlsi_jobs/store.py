"""Job storage. SQLite for local use; pass a Postgres URL to move without code changes."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from .classify import Classification
from .match import job_skills
from .models import Posting
from .taxonomy import load_companies
from .text import tidy

metadata = sa.MetaData()

jobs = sa.Table(
    "jobs",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("company_id", sa.String(64), nullable=False),
    sa.Column("external_id", sa.String(512), nullable=False),
    sa.Column("title", sa.String(512), nullable=False),
    sa.Column("url", sa.Text, nullable=False),
    sa.Column("location", sa.Text, nullable=False),
    sa.Column("country", sa.String(2), index=True),
    sa.Column("posted_on", sa.Date),
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("experience_min", sa.Integer),
    sa.Column("experience_max", sa.Integer),
    sa.Column("status", sa.String(16), nullable=False),  # classified, unclear or not_vlsi
    sa.Column("domain", sa.String(32), index=True),
    sa.Column("secondary_domains", sa.JSON, nullable=False),
    sa.Column("reasons", sa.JSON, nullable=False),
    sa.Column("skills", sa.JSON),  # named in the advert; see data/skills.yaml
    # Same company, title and text: one job advertised more than once.
    sa.Column("fingerprint", sa.String(64), nullable=False, index=True),
    sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
    sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
    sa.Column("closed_at", sa.DateTime(timezone=True)),
    sa.UniqueConstraint("company_id", "external_id"),
)


def fingerprint(posting: Posting) -> str:
    text = re.sub(r"\W+", " ", f"{posting.company_id} {posting.title} {posting.description}".lower())
    return hashlib.sha256(text.encode()).hexdigest()


class Store:
    def __init__(self, url: str = "sqlite:///jobs.db"):
        self.engine = sa.create_engine(url)
        metadata.create_all(self.engine)
        # Databases made before skills were stored; `reclassify` fills the new column.
        if "skills" not in {c["name"] for c in sa.inspect(self.engine).get_columns("jobs")}:
            with self.engine.begin() as db:
                db.execute(sa.text("ALTER TABLE jobs ADD COLUMN skills JSON"))

    def open_titles(self, company_id: str, country: str | None = None) -> dict[str, str]:
        """external_id -> title for jobs not yet closed."""
        query = sa.select(jobs.c.external_id, jobs.c.title).where(
            jobs.c.company_id == company_id, jobs.c.closed_at.is_(None)
        )
        if country:
            query = query.where(jobs.c.country == country)
        with self.engine.connect() as db:
            return {row.external_id: row.title for row in db.execute(query)}

    def save(
        self, posting: Posting, result: Classification, experience: tuple[int | None, int | None]
    ) -> None:
        now = datetime.now(UTC)
        values: dict[str, Any] = {
            "title": posting.title,
            "url": posting.url,
            "location": posting.location,
            "country": posting.country,
            "posted_on": posting.posted_on,
            "description": posting.description,
            "experience_min": experience[0],
            "experience_max": experience[1],
            "status": result.status,
            "domain": result.domain,
            "secondary_domains": result.secondary,
            "reasons": result.reasons,
            "skills": list(job_skills(posting.description)),
            "fingerprint": fingerprint(posting),
            "last_seen": now,
            "closed_at": None,
        }
        key = (jobs.c.company_id == posting.company_id) & (jobs.c.external_id == posting.external_id)
        with self.engine.begin() as db:
            if not db.execute(sa.update(jobs).where(key).values(**values)).rowcount:
                db.execute(
                    sa.insert(jobs).values(
                        company_id=posting.company_id,
                        external_id=posting.external_id,
                        first_seen=now,
                        **values,
                    )
                )

    def touch(self, company_id: str, external_ids: list[str]) -> None:
        self._update(company_id, external_ids, last_seen=datetime.now(UTC))

    def close(self, company_id: str, external_ids: list[str]) -> None:
        self._update(company_id, external_ids, closed_at=datetime.now(UTC))

    def _update(self, company_id: str, external_ids: list[str], **values: Any) -> None:
        with self.engine.begin() as db:
            for start in range(0, len(external_ids), 500):
                chunk = external_ids[start : start + 500]
                db.execute(
                    sa.update(jobs)
                    .where(jobs.c.company_id == company_id, jobs.c.external_id.in_(chunk))
                    .values(**values)
                )

    def reclassify(self, classify_job: Any, parse_experience: Any) -> int:
        """Apply an edited knowledge base to stored jobs without fetching them again."""
        with self.engine.connect() as db:
            rows = db.execute(sa.select(jobs.c.id, jobs.c.company_id, jobs.c.title, jobs.c.description)).all()
        mixed = {c.id for c in load_companies()[0] if c.mixed}
        # Worked out before writing, so the database is locked only for a moment.
        changes = []
        for row in rows:
            text = tidy(row.description)
            result = classify_job(row.title, text, mixed_employer=row.company_id in mixed)
            low, high = parse_experience(row.title, text)
            changes.append(
                {
                    "job": row.id,
                    "status": result.status,
                    "domain": result.domain,
                    "secondary_domains": result.secondary,
                    "reasons": result.reasons,
                    "description": text,
                    "fingerprint": fingerprint(Posting(row.company_id, "", row.title, "", description=text)),
                    "skills": list(job_skills(text)),
                    "experience_min": low,
                    "experience_max": high,
                }
            )
        if changes:
            columns = {name: sa.bindparam(name) for name in changes[0] if name != "job"}
            with self.engine.begin() as db:
                db.execute(sa.update(jobs).where(jobs.c.id == sa.bindparam("job")).values(**columns), changes)
        return len(rows)

    def search(
        self,
        *,
        domains: list[str] | None = None,
        country: str | None = None,
        years: float | None = None,
        limit: int | None = 20,
        repeats: bool = False,
    ) -> list[sa.Row]:
        """Open jobs, newest first. Repeat adverts are removed unless asked for."""
        query = sa.select(jobs).where(jobs.c.closed_at.is_(None), jobs.c.status == "classified")
        if not repeats:
            newest = (
                sa.select(sa.func.max(jobs.c.id))
                .where(jobs.c.closed_at.is_(None))
                .group_by(jobs.c.fingerprint)
            )
            query = query.where(jobs.c.id.in_(newest))
        if domains:
            query = query.where(jobs.c.domain.in_(domains))
        if country:
            query = query.where(jobs.c.country == country.upper())
        if years is not None:
            query = query.where(sa.or_(jobs.c.experience_min.is_(None), jobs.c.experience_min <= years))
        query = query.order_by(jobs.c.posted_on.desc().nulls_last(), jobs.c.id.desc()).limit(limit)
        with self.engine.connect() as db:
            return list(db.execute(query))

    def job(self, job_id: int) -> sa.Row | None:
        with self.engine.connect() as db:
            return db.execute(sa.select(jobs).where(jobs.c.id == job_id)).one_or_none()

    def still_open(self, adverts: list[tuple[str, str]]) -> dict[tuple[str, str], int]:
        """Job ids of those (company_id, external_id) pairs that are still advertised."""
        key = sa.tuple_(jobs.c.company_id, jobs.c.external_id)
        query = sa.select(jobs.c.id, jobs.c.company_id, jobs.c.external_id).where(
            key.in_(adverts), jobs.c.closed_at.is_(None)
        )
        with self.engine.connect() as db:
            return {(r.company_id, r.external_id): r.id for r in db.execute(query)} if adverts else {}

    def coverage(self, country: str) -> tuple[int, list[str], datetime | None]:
        """(different jobs open, companies with one, when a job was last seen on its site)."""
        here = (jobs.c.closed_at.is_(None), jobs.c.status == "classified", jobs.c.country == country)
        with self.engine.connect() as db:
            count, updated = db.execute(
                sa.select(sa.func.count(jobs.c.fingerprint.distinct()), sa.func.max(jobs.c.last_seen)).where(
                    *here
                )
            ).one()
            return count, list(db.scalars(sa.select(jobs.c.company_id).where(*here).distinct())), updated

    def counts(self) -> list[sa.Row]:
        india = sa.func.sum(sa.case((jobs.c.country == "IN", 1), else_=0)).label("india")
        query = (
            sa.select(jobs.c.status, jobs.c.domain, sa.func.count().label("total"), india)
            .where(jobs.c.closed_at.is_(None))
            .group_by(jobs.c.status, jobs.c.domain)
            .order_by(sa.desc("total"))
        )
        with self.engine.connect() as db:
            return list(db.execute(query))
