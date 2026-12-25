"""Sites that list their jobs in a public sitemap and describe each one in schema.org format."""

from __future__ import annotations

import html
import json
import re
from datetime import date
from typing import Any
from urllib.parse import unquote

from ..http import FetchError, NotFound, PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text

_LOC = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*(.*?)\s*(?:\]\]>)?\s*</loc>", re.DOTALL)
_JSON_LD = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)


def _job_data(page: str) -> dict[str, Any] | None:
    for block in _JSON_LD.findall(page):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def _places(data: dict[str, Any]) -> tuple[str, str | None]:
    places = data.get("jobLocation") or []
    names, countries = [], []
    for place in places if isinstance(places, list) else [places]:
        address = place.get("address") or {}
        if isinstance(address, str):
            names.append(address)
            continue
        country = address.get("addressCountry") or ""
        country = country.get("name", "") if isinstance(country, dict) else country
        parts = [address.get("addressLocality"), address.get("addressRegion"), country]
        names.append(", ".join(dict.fromkeys(p for p in parts if p)))
        countries.append(country)
    location = "; ".join(dict.fromkeys(n for n in names if n))
    stated = next((c.upper() for c in countries if len(c) == 2), None)
    return location, "IN" if "IN" in countries else country_from_location(location) or stated


def _locations(sitemap: str) -> list[str]:
    return [html.unescape(raw) for raw in _LOC.findall(sitemap)]


async def _addresses(client: PoliteClient, sitemap: str) -> list[str]:
    """Every page in a sitemap, following an index to the sitemaps it lists."""
    text = await client.text(sitemap)
    found = _locations(text)
    if "<sitemapindex" not in text:
        return found
    return [url for part in found for url in _locations(await client.text(part))]


class Sitemap:
    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        job_url = re.compile(company.options["job_url"])
        postings: dict[str, Posting] = {}
        jobs_found = 0
        # Some sites leave the city out of the address, so the job page has to be read to find it.
        city_in_url = company.options.get("city_in_url", True)
        for url in await _addresses(client, company.options["sitemap"]):
            match = job_url.search(url)
            if not match:
                continue
            jobs_found += 1
            # The address names the job and its city, such as ".../job/noida/asic-design-engineer/...".
            words = re.sub(r"[-_/+]+", " ", unquote(match["slug"])).strip()
            if india_only and city_in_url and not country_from_location(words):
                continue
            postings[match[0]] = Posting(company.id, match[0], words, url)
        if not jobs_found:
            # An empty result means the site changed, not that every job has closed.
            raise FetchError(f"no jobs recognised in {company.options['sitemap']}")
        return Listing(
            list(postings.values()),
            complete=True,
            country="IN" if india_only else None,
            titles_are_guesses=True,
        )

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        data = _job_data(await client.text(posting.url))
        if data is None:
            raise NotFound(posting.url)
        posting.title = html.unescape(data["title"]).strip()
        posting.location, posting.country = _places(data)
        posted = str(data.get("datePosted") or "")[:10]
        posting.posted_on = date.fromisoformat(posted) if re.fullmatch(r"\d{4}-\d\d-\d\d", posted) else None
        posting.description = html_to_text(data.get("description"))
        return posting
