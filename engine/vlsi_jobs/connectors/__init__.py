"""One connector per career-site platform. Adding a company needs only a companies.yaml entry."""

from __future__ import annotations

from typing import Protocol

from ..http import PoliteClient
from ..models import Company, Listing, Posting
from . import ashby, greenhouse, lever, oracle, sitemap, workday


class Connector(Protocol):
    async def list_postings(
        self, client: PoliteClient, company: Company, terms: list[str], india_only: bool
    ) -> Listing:
        """`india_only` is a request to save effort. A connector that cannot filter ignores it."""
        ...

    async def add_details(self, client: PoliteClient, company: Company, posting: Posting) -> Posting:
        """Fill in the description. Raises NotFound once the job has closed."""
        ...


CONNECTORS: dict[str, Connector] = {
    "workday": workday.Workday(),
    "greenhouse": greenhouse.Greenhouse(),
    "ashby": ashby.Ashby(),
    "lever": lever.Lever(),
    "oracle": oracle.Oracle(),
    "sitemap": sitemap.Sitemap(),
}
