"""Sites that list their jobs in a public sitemap and describe each one in schema.org terms.

Most do so in a JSON block. SAP SuccessFactors sites label parts of the page itself instead.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote

from ..http import FetchError, NotFound, PoliteClient
from ..models import Company, Listing, Posting
from ..places import find_cities
from ..text import country_from_location, html_to_text, tidy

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


class _Labelled(HTMLParser):
    """Collects what is inside each itemprop="title" and itemprop="description"."""

    VOID = frozenset({"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.found: dict[str, list[str]] = {"title": [], "description": []}
        self.name: str | None = None
        self.tag, self.depth = "", 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.name:
            self.found[self.name][-1] += self.get_starttag_text() or ""
            self.depth += tag == self.tag
        elif (name := dict(attrs).get("itemprop")) in self.found and tag not in self.VOID:
            self.name, self.tag, self.depth = name, tag, 1
            self.found[name].append("")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.name:
            self.found[self.name][-1] += f"<{tag}>"

    def handle_endtag(self, tag: str) -> None:
        if not self.name:
            return
        self.depth -= tag == self.tag
        if self.depth:
            self.found[self.name][-1] += f"</{tag}>"
        else:
            self.name = None

    def handle_data(self, data: str) -> None:
        if self.name:
            self.found[self.name][-1] += data

    def handle_entityref(self, name: str) -> None:
        self.handle_data(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.handle_data(f"&#{name};")


_START_DATE = re.compile(r"Posting Start Date:\s*(\d{1,2}/\d{1,2}/\d\d)\b")


def _labelled_job(page: str, url: str) -> dict[str, Any] | None:
    """The same facts as `_job_data`, from a SuccessFactors page."""
    parser = _Labelled()
    parser.feed(page)
    title = next((t for t in map(html_to_text, parser.found["title"]) if t), None)
    description = "\n".join(t for t in map(html_to_text, parser.found["description"]) if t)
    if not title or not description:
        return None
    # The city and date are between the title and the advert, or the city is in the address.
    start = page.rfind('itemprop="title"', 0, page.find('itemprop="description"'))
    facts = " ".join(html_to_text("<" + page[start : page.find('itemprop="description"')]).split())
    opening = "\n".join(description.splitlines()[:4])
    address = re.sub(r"[-_/+]+", " ", unquote(url))
    cities = find_cities(facts) or find_cities(address) or find_cities(opening)
    started = _START_DATE.search(facts)
    return {
        "title": title,
        "description": description,
        "datePosted": str(datetime.strptime(started[1], "%m/%d/%y").date()) if started else None,
        "jobLocation": [{"address": {"addressLocality": c, "addressCountry": "IN"}} for c in cities],
    }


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
        page = await client.text(posting.url)
        data = _job_data(page) or _labelled_job(page, posting.url)
        if data is None:
            raise NotFound(posting.url)
        posting.title = html.unescape(data["title"]).strip()
        posting.location, posting.country = _places(data)
        posted = str(data.get("datePosted") or "")[:10]
        posting.posted_on = date.fromisoformat(posted) if re.fullmatch(r"\d{4}-\d\d-\d\d", posted) else None
        posting.description = tidy(html_to_text(data.get("description")))
        return posting
