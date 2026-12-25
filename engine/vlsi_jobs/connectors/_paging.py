from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..models import Listing, Posting

# Boards up to this size are read in full; larger ones are searched by VLSI term.
FULL_READ_LIMIT = 400
MAX_PER_TERM = 60  # 3 pages; results are ranked, so later pages are mostly noise

FetchPage = Callable[[str, int], Awaitable[tuple[int, list[Posting]]]]


async def read_board(fetch_page: FetchPage, terms: list[str], page_size: int) -> Listing:
    """Read a paged board. `fetch_page(term, offset)` returns (total, postings)."""
    found: dict[str, Posting] = {}
    warnings: list[str] = []

    async def read(term: str, limit: int, first: tuple[int, list[Posting]] | None = None) -> int:
        total, page = first or await fetch_page(term, 0)
        offset = 0
        while page:
            before = len(found)
            found.update((p.external_id, p) for p in page)
            offset += page_size
            if offset >= min(total, limit) or len(found) == before:
                break  # read enough, or this page only repeated jobs found by other terms
            _, page = await fetch_page(term, offset)
        return total

    first = await fetch_page("", 0)
    if first[0] <= FULL_READ_LIMIT:
        total = await read("", FULL_READ_LIMIT, first)
        complete = len(found) >= total
        if not complete:
            warnings.append(f"read {len(found)} of {total} jobs")
        return Listing(list(found.values()), complete=complete, warnings=warnings)

    cut_short = 0
    for term in terms:
        cut_short += await read(term, MAX_PER_TERM) > MAX_PER_TERM
    if cut_short:
        warnings.append(
            f"{cut_short} of {len(terms)} searches had more than {MAX_PER_TERM} results; read the top ones"
        )
    return Listing(list(found.values()), complete=False, warnings=warnings)
