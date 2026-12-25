from __future__ import annotations

from datetime import UTC, datetime

from ..http import PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text


class Lever:
    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        data = await client.json(f"https://api.lever.co/v0/postings/{company.options['board']}?mode=json")
        postings = []
        for job in data:
            places = job.get("categories") or {}
            location = "; ".join(places.get("allLocations") or [places.get("location") or ""])
            created = job.get("createdAt")
            # The introduction, then headed lists such as "Requirements", then a closing note.
            parts = [job.get("description")]
            for section in job.get("lists") or []:
                parts += [section.get("text"), section.get("content")]
            parts.append(job.get("additional"))
            postings.append(
                Posting(
                    company_id=company.id,
                    external_id=job["id"],
                    title=job["text"].strip(),
                    url=job["hostedUrl"],
                    location=location,
                    country=country_from_location(location) or job.get("country"),
                    posted_on=datetime.fromtimestamp(created / 1000, UTC).date() if created else None,
                    description="\n".join(t for t in map(html_to_text, parts) if t),
                )
            )
        return Listing(postings, complete=True, has_details=True)

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        return posting
