from __future__ import annotations

from datetime import date

from ..http import NotFound, PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text
from ._paging import read_board

PAGE = 20  # the largest page Workday serves


class Workday:
    def _api(self, company: Company) -> str:
        o = company.options
        return f"https://{o['host']}/wday/cxs/{o['tenant']}/{o['site']}"

    async def list_postings(self, client: PoliteClient, company: Company, terms: list[str]) -> Listing:
        async def page(term: str, offset: int) -> tuple[int, list[Posting]]:
            body = {"appliedFacets": {}, "limit": PAGE, "offset": offset, "searchText": term}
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

        return await read_board(page, terms, PAGE)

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
