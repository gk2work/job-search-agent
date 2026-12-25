"""Decides which VLSI domain a job belongs to, and says why.

A title that names a domain usually settles it. Vague titles such as "Lead Design Engineer"
are decided by the tools and tasks in the description. When neither is convincing the job
is marked "unclear" rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .taxonomy import Domain, Taxonomy, Term, load_taxonomy

TITLE_POINTS = 8.0
SIGNATURE_POINTS = 2.0
EVIDENCE_POINTS = 1.0
MAX_TEXT_POINTS = 12.0

# Without a title match, a domain needs this much description evidence and this much of a lead.
MIN_TEXT_POINTS = 5.0
MIN_LEAD = 1.5
# The bar is higher when the title gives no hint of chip work: a purchasing or factory job
# at a chip company also mentions wafers and yield.
MIN_TEXT_POINTS_UNHINTED = 8.0
# A second domain is reported when it reaches this share of the winner's score.
SECONDARY_SHARE = 0.5

CLASSIFIED, UNCLEAR, NOT_VLSI = "classified", "unclear", "not_vlsi"


@dataclass
class Classification:
    status: str
    domain: str | None = None
    secondary: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)


def _hits(terms: tuple[Term, ...], text: str) -> list[str]:
    lowered = text.lower()
    return [t.label for t in terms if t.found_in(text, lowered)]


def title_domains(title: str, taxonomy: Taxonomy) -> dict[str, str]:
    """Domains named in the title, with the longest phrase that names each."""
    matches = [
        (domain.id, m.start(), m.end(), m.group(0))
        for domain in taxonomy.domains.values()
        for term in domain.titles
        for m in term.pattern.finditer(title)
    ]
    found: dict[str, str] = {}
    for domain_id, start, end, phrase in matches:
        # "ASIC Design Verification" contains "ASIC Design" but is not a design job:
        # of two overlapping phrases, the longer one is what the title means, unless
        # the shorter one is the more specific domain ("formal verification" engineer).
        weaker = taxonomy.domains[domain_id].beats | {domain_id}
        overruled = any(
            other not in weaker and s < end and start < e and e - s > end - start
            for other, s, e, _ in matches
        )
        if not overruled and len(phrase) > len(found.get(domain_id, "")):
            found[domain_id] = phrase
    beaten = {b for d in found for b in taxonomy.domains[d].beats}
    return {d: phrase for d, phrase in found.items() if d not in beaten}


def is_plausible_title(title: str, taxonomy: Taxonomy | None = None) -> bool:
    """Cheap check made before fetching a description."""
    taxonomy = taxonomy or load_taxonomy()
    if _hits(taxonomy.never, title):
        return False
    return bool(title_domains(title, taxonomy)) or not _hits(taxonomy.out_of_scope, title)


def names_chip_work(title: str, taxonomy: Taxonomy | None = None) -> bool:
    """Stricter, for employers whose jobs are mostly outside chip design."""
    taxonomy = taxonomy or load_taxonomy()
    if not is_plausible_title(title, taxonomy):
        return False
    return bool(title_domains(title, taxonomy)) or bool(_hits(taxonomy.chip_titles, title))


def _text_points(domain: Domain, text: str) -> tuple[float, list[str]]:
    signature, evidence = _hits(domain.signature, text), _hits(domain.evidence, text)
    points = SIGNATURE_POINTS * len(signature) + EVIDENCE_POINTS * len(evidence)
    return min(points, MAX_TEXT_POINTS), signature + evidence


def classify(
    title: str,
    description: str = "",
    taxonomy: Taxonomy | None = None,
    *,
    mixed_employer: bool = False,
) -> Classification:
    """`mixed_employer`: most of this company's jobs have nothing to do with chips."""
    taxonomy = taxonomy or load_taxonomy()

    if mixed_employer and not _hits(taxonomy.chip_proof, f"{title}\n{description}"):
        return Classification(NOT_VLSI, reasons=["nothing in the advert says it is chip work"])

    never = _hits(taxonomy.never, title)
    if never:
        return Classification(NOT_VLSI, reasons=[f'title says "{never[0]}"'])

    titled = title_domains(title, taxonomy)
    outside = _hits(taxonomy.out_of_scope, title)
    if outside and not titled:
        return Classification(NOT_VLSI, reasons=[f'title says "{outside[0]}"'])

    scores: dict[str, float] = {}
    found: dict[str, list[str]] = {}
    for domain in taxonomy.domains.values():
        points, found[domain.id] = _text_points(domain, description)
        scores[domain.id] = points + (TITLE_POINTS if domain.id in titled else 0.0)

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if titled:
        # The title names the job; the description only chooses between titled domains.
        winner = max(titled, key=lambda d: (scores[d], len(titled[d])))
        reasons = [f'title says "{titled[winner]}"']
    else:
        (winner, best), (_, second) = ranked[0], ranked[1]
        hinted = bool(best and _hits(taxonomy.chip_titles, title))
        if not hinted and best < MIN_TEXT_POINTS_UNHINTED:
            return Classification(NOT_VLSI, reasons=["few or no VLSI terms found"], scores=scores)
        if best < MIN_TEXT_POINTS or best - second < MIN_LEAD:
            return Classification(UNCLEAR, reasons=["description does not settle the domain"], scores=scores)
        reasons = []

    if found[winner]:
        reasons.append("description mentions " + ", ".join(found[winner][:6]))
    secondary = [
        d for d, s in ranked if d != winner and s >= MIN_TEXT_POINTS and s >= SECONDARY_SHARE * scores[winner]
    ][:2]
    return Classification(CLASSIFIED, winner, secondary, reasons, {d: s for d, s in ranked if s})
