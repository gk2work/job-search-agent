"""Indian cities with chip jobs, and the ways job adverts and CVs write them."""

from __future__ import annotations

import re

CITIES = {
    "Bengaluru": r"bengaluru|bangalore",
    "Hyderabad": r"hyderabad|secunderabad",
    "Noida / Delhi NCR": r"noida|gurgaon|gurugram|new delhi|delhi|ghaziabad|faridabad",
    "Chennai": r"chennai",
    "Pune": r"pune",
    "Ahmedabad": r"ahmedabad|gandhinagar|sanand",
    "Mumbai": r"mumbai|navi mumbai|thane",
    "Kolkata": r"kolkata",
    "Kochi": r"kochi|cochin",
    "Thiruvananthapuram": r"thiruvananthapuram|trivandrum",
    "Coimbatore": r"coimbatore",
    "Bhubaneswar": r"bhubaneswar|bhubaneshwar",
    "Visakhapatnam": r"visakhapatnam|vizag",
}
_PATTERNS = {name: re.compile(rf"\b(?:{p})\b", re.IGNORECASE) for name, p in CITIES.items()}


def find_cities(text: str) -> list[str]:
    """Cities in the order they are first mentioned."""
    at = {name: m.start() for name, p in _PATTERNS.items() if (m := p.search(text or ""))}
    return sorted(at, key=at.__getitem__)
