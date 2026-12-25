from __future__ import annotations

from datetime import date

from ..http import NotFound, PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text, mentions_india
from ._paging import read_board

PAGE = 20  # the largest page Workday serves


def india_filter(facets: list[dict]) -> dict[str, list[str]]:
    """The site's own filter for jobs in India, or {} if none are listed there.

    Sites name this filter differently, and some offer only a list of offices.
    """
    offices: dict[str, list[str]] = {}

    def walk(facet: dict, parameter: str = "") -> dict[str, list[str]] | None:
        parameter = facet.get("facetParameter") or parameter
        for value in facet.get("values") or []:
            if "values" in value:
                if country := walk(value, parameter):
                    return country
            elif value.get("descriptor") == "India":
                return {parameter: [value["id"]]}
            elif "location" in parameter.lower() and (
                mentions_india(value.get("descriptor")) or value.get("descriptor", "").startswith("IND-")
            ):
                offices.setdefault(parameter, []).append(value["id"])
        return None

    for facet in facets:
        if country := walk(facet):
            return country
    return dict(list(offices.items())[:1])


class Workday:
    def _api(self, company: Company) -> str:
        o = company.options
        return f"https://{o['host']}/wday/cxs/{o['tenant']}/{o['site']}"

    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        filters: dict[str, list[str]] = {}
        if india_only:
            body = {"appliedFacets": {}, "limit": PAGE, "offset": 0, "searchText": ""}
            filters = india_filter(
                (await client.json(self._api(company) + "/jobs", body=body)).get("facets") or []
            )
            if not filters:
                return Listing([], complete=False, warnings=["the site lists no jobs in India"])

        async def page(term: str, offset: int) -> tuple[int, list[Posting]]:
            body = {"appliedFacets": filters, "limit": PAGE, "offset": offset, "searchText": term}
            data = await client.json(self._api(company) + "/jobs", body=body)
            postings = [
                Posting(
                    company_id=company.id,
                    external_id=job["externalPath"],
                    title=job["title"].strip(),
                    url=f"https://{company.options['host']}/{company.options['site']}{job['externalPath']}",
                    location=job.get("locationsText") or "",
                )
                for job in data["jobPostings"]
                if job.get("externalPath") and job.get("title")
            ]
            return data.get("total", 0), postings

        listing = await read_board(page, terms, PAGE)
        listing.country = "IN" if india_only else None
        return listing

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        data = await client.json(self._api(company) + posting.external_id)
        info = data["jobPostingInfo"]
        if info.get("posted") is False or info.get("canApply") is False:
            raise NotFound(posting.url)
        places = [info.get("location"), *(info.get("additionalLocations") or [])]
        posting.location = "; ".join(p for p in places if p) or posting.location
        country = ((info.get("jobRequisitionLocation") or {}).get("country") or {}).get("alpha2Code")
        # A job open in several countries counts as India if any location is there.
        posting.country = country_from_location(posting.location) or country
        posting.posted_on = date.fromisoformat(info["startDate"]) if info.get("startDate") else None
        posting.description = html_to_text(info.get("jobDescription"))
        return posting
