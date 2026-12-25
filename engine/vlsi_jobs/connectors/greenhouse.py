from __future__ import annotations

import html
from datetime import datetime

from ..http import PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text


class Greenhouse:
    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        board = company.options["board"]
        data = await client.json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
        postings = []
        for job in data["jobs"]:
            location = (job.get("location") or {}).get("name") or ""
            published = job.get("first_published")
            postings.append(
                Posting(
                    company_id=company.id,
                    external_id=str(job["id"]),
                    title=job["title"].strip(),
                    url=job["absolute_url"],
                    location=location,
                    country=country_from_location(location),
                    posted_on=datetime.fromisoformat(published).date() if published else None,
                    # Greenhouse escapes its HTML a second time.
                    description=html_to_text(html.unescape(job.get("content") or "")),
                )
            )
        return Listing(postings, complete=True, has_details=True)

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        return posting
