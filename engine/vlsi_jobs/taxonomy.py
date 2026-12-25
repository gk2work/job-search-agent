"""Loads and checks the VLSI knowledge base."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

import yaml

from .models import Company


@dataclass(frozen=True)
class Term:
    label: str
    pattern: re.Pattern[str]
    first_word: str = ""  # lower case; empty for regular expressions

    def found_in(self, text: str, lowered: str) -> bool:
        """`lowered` is text.lower(). Looking for the first word is far quicker than the pattern."""
        return self.first_word in lowered and self.pattern.search(text) is not None


@dataclass(frozen=True)
class Domain:
    id: str
    name: str
    group: str
    titles: tuple[Term, ...]
    signature: tuple[Term, ...]
    evidence: tuple[Term, ...]
    beats: frozenset[str]
    neighbours: tuple[str, ...]
    search: tuple[str, ...]


@dataclass(frozen=True)
class Taxonomy:
    domains: dict[str, Domain]
    chip_titles: tuple[Term, ...]
    chip_proof: tuple[Term, ...]
    never: tuple[Term, ...]
    out_of_scope: tuple[Term, ...]
    equivalent_tools: dict[str, tuple[str, ...]]

    @property
    def search_terms(self) -> list[str]:
        return [term for domain in self.domains.values() for term in domain.search]


def compile_term(term: str) -> Term:
    if term.startswith("re:"):
        return Term(term[3:], re.compile(term[3:], re.IGNORECASE))
    body = re.escape(term).replace(r"\ ", r"[\s\-/]+")
    return Term(term, re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE), term.split()[0].lower())


def _terms(values: list) -> tuple[Term, ...]:
    return tuple(compile_term(str(v)) for v in values)


def _read(name: str) -> dict:
    return yaml.safe_load(files("vlsi_jobs").joinpath("data", name).read_text(encoding="utf-8"))


@lru_cache
def load_taxonomy() -> Taxonomy:
    raw = _read("taxonomy.yaml")
    domains = {
        key: Domain(
            id=key,
            name=d["name"],
            group=d["group"],
            titles=_terms(d["titles"]),
            signature=_terms(d["signature"]),
            evidence=_terms(d["evidence"]),
            beats=frozenset(d.get("beats", [])),
            neighbours=tuple(d["neighbours"]),
            search=tuple(d["search"]),
        )
        for key, d in raw["domains"].items()
    }
    for domain in domains.values():
        unknown = (set(domain.neighbours) | domain.beats) - domains.keys()
        if unknown:
            raise ValueError(f"{domain.id} refers to unknown domains: {sorted(unknown)}")
    return Taxonomy(
        domains=domains,
        chip_titles=_terms(raw["chip_titles"]),
        chip_proof=_terms(raw["chip_proof"]),
        never=_terms(raw["out_of_scope"]["always"]),
        out_of_scope=_terms(raw["out_of_scope"]["titles"]),
        equivalent_tools={k: tuple(v) for k, v in raw["equivalent_tools"].items()},
    )


@dataclass(frozen=True)
class SkillEntry:
    name: str
    group: str
    terms: tuple[Term, ...]


@lru_cache
def load_skills() -> tuple[SkillEntry, ...]:
    skills = []
    for group, entries in _read("skills.yaml").items():
        for entry in entries:
            entry = {"name": entry} if isinstance(entry, str) else entry
            if entry.get("exact_case"):
                # "C" would otherwise match the "c" in ordinary text.
                terms = tuple(Term(t[3:], re.compile(t[3:])) for t in entry["also"])
            else:
                terms = _terms([entry["name"], *entry.get("also", [])])
            skills.append(SkillEntry(entry["name"], group, terms))
    return tuple(skills)


def load_companies() -> tuple[list[Company], list[dict[str, str]]]:
    raw = _read("companies.yaml")
    companies = [
        Company(
            id=c["id"],
            name=c["name"],
            platform=c["platform"],
            options={k: v for k, v in c.items() if k not in {"id", "name", "platform", "mixed"}},
            mixed=c.get("mixed", False),
        )
        for c in raw["companies"]
    ]
    return companies, raw["unavailable"]
