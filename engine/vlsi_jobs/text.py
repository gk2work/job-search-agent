from __future__ import annotations

import html
import re

_BLOCK = re.compile(r"<\s*(?:br|/p|/li|/div|/h[1-6]|/tr|/ul|/ol)\b[^>]*>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")

_INDIA = re.compile(
    r"\b(india|bangalore|bengaluru|hyderabad|noida|chennai|pune|mumbai|gurgaon|gurugram|"
    r"ahmedabad|kolkata|kochi|coimbatore|bhubaneswar|new delhi|karnataka|telangana|tamil nadu)\b",
    re.IGNORECASE,
)


def mentions_india(text: str | None) -> bool:
    return bool(_INDIA.search(text or ""))


_MARKUP = re.compile(r"</?(?:p|li|ul|div|span|br|b|strong)\b[^>]*>", re.IGNORECASE)


def tidy(text: str) -> str:
    """Text without the tags that remain when a site escapes its HTML twice."""
    return html_to_text(text) if _MARKUP.search(text) else text


def html_to_text(value: str | None) -> str:
    """Plain text with one line per paragraph or bullet."""
    text = _TAG.sub(" ", _BLOCK.sub("\n", value or ""))
    lines = (re.sub(r"\s+", " ", line).strip() for line in html.unescape(text).splitlines())
    return "\n".join(line for line in lines if line)


def country_from_location(location: str) -> str | None:
    """Only India is inferred; feeds that state a country are used as they are."""
    return "IN" if mentions_india(location) else None
