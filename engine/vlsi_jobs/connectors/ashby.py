from __future__ import annotations

from datetime import datetime

from ..http import PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text


class Ashby:
    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        data = await client.json(f"https://api.ashbyhq.com/posting-api/job-board/{company.options['board']}")
        postings = []
        for job in data["jobs"]:
            if job.get("isListed") is False:
                continue
            others = [s.get("location") for s in job.get("secondaryLocations") or []]
            location = "; ".join(p for p in [job.get("location"), *others] if p)
            published = job.get("publishedAt")
            postings.append(
                Posting(
                    company_id=company.id,
                    external_id=job["id"],
                    title=job["title"].strip(),
                    url=job["jobUrl"],
                    location=location,
                    country=country_from_location(location),
                    posted_on=datetime.fromisoformat(published).date() if published else None,
                    description=html_to_text(job.get("descriptionHtml")),
                )
            )
        return Listing(postings, complete=True, has_details=True)

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        return posting
