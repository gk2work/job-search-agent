from __future__ import annotations

from datetime import date
from urllib.parse import quote

from ..http import NotFound, PoliteClient
from ..models import Company, Listing, Posting
from ..text import country_from_location, html_to_text
from ._paging import read_board

PAGE = 25
_TEXT_FIELDS = ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr")


class Oracle:
    def _api(self, company: Company) -> str:
        return f"https://{company.options['host']}/hcmRestApi/resources/latest"

    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        host, site = company.options["host"], company.options["site"]

        async def page(term: str, offset: int) -> tuple[int, list[Posting]]:
            keyword = f",keyword={quote(chr(34) + term + chr(34))}" if term else ""
            url = (
                f"{self._api(company)}/recruitingCEJobRequisitions?onlyData=true"
                f"&expand=requisitionList.secondaryLocations"
                f"&finder=findReqs;siteNumber={site},limit={PAGE},offset={offset}{keyword}"
            )
            result = (await client.json(url))["items"][0]
            postings = []
            for job in result.get("requisitionList") or []:
                others = [s.get("Name") for s in job.get("secondaryLocations") or []]
                location = "; ".join(p for p in [job.get("PrimaryLocation"), *others] if p)
                postings.append(
                    Posting(
                        company_id=company.id,
                        external_id=str(job["Id"]),
                        title=job["Title"].strip(),
                        url=f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{job['Id']}",
                        location=location,
                        country=country_from_location(location) or job.get("PrimaryLocationCountry"),
                        posted_on=date.fromisoformat(job["PostedDate"]) if job.get("PostedDate") else None,
                    )
                )
            return result.get("TotalJobsCount") or 0, postings

        return await read_board(page, terms, PAGE)

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        url = (
            f"{self._api(company)}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
            f"&finder=ById;Id=%22{posting.external_id}%22,siteNumber={company.options['site']}"
        )
        items = (await client.json(url)).get("items") or []
        if not items:
            raise NotFound(posting.url)
        posting.description = "\n".join(t for t in (html_to_text(items[0].get(f)) for f in _TEXT_FIELDS) if t)
        return posting
