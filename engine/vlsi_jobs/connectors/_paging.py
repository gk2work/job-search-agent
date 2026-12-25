from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..models import Listing, Posting

# Boards up to this size are read in full; larger ones are searched by VLSI term.
FULL_READ_LIMIT = 400
MAX_PER_TERM = 60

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

    for term in terms:
        total = await read(term, MAX_PER_TERM)
        if total > MAX_PER_TERM:
            warnings.append(f'"{term}": read the top {MAX_PER_TERM} of {total}')
    return Listing(list(found.values()), complete=False, warnings=warnings)
