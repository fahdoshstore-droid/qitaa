"""Deterministic dialect-aware search (no LLM). Shared by the HTTP API and the bot."""
from __future__ import annotations

import re
from typing import List, Optional

from .catalog import BRAND_ALIASES, DIALECT_MAP, PARTS


# Position/quantity words: they refine a match but must never create one by themselves.
MODIFIERS = {"أمامي", "امامي", "أمامية", "خلفي", "خلفية", "يمين", "يسار", "طقم", "جانبي",
             "front", "rear", "left", "right", "set"}


def classify(query: str) -> List[str]:
    """Expand slang into technical terms; keeps the raw words too."""
    terms = [t for t in re.split(r"\s+", query.strip()) if len(t) > 1]
    expanded = list(terms)
    for slang, formal in DIALECT_MAP.items():
        if slang in query:
            expanded.extend(formal)
    return expanded


def resolve_brand(text: str) -> Optional[str]:
    """Return the catalog (Arabic) brand mentioned in text, Arabic or Latin."""
    low = text.lower()
    for latin, arabic in BRAND_ALIASES.items():
        if latin in low or arabic in text:
            return arabic
    return None


def _haystack(p: dict) -> str:
    return f'{p["oem_number"]} {p["name_ar"]} {p["name_en"]} {p["brand"]} {p["model"]}'.lower()


def search(query: str = "", brand: str = "", condition: str = "", origin: str = "",
           car: str = "") -> dict:
    """Filter + rank. `car` is free text (e.g. 'Toyota Land Cruiser') used only to rank,
    so an unknown car never hides an otherwise good part match."""
    terms = classify(query)
    car_terms = [t.lower() for t in classify(car)] if car else []
    car_brand = resolve_brand(car) if car else None

    results = []
    for p in PARTS:
        if brand and p["brand"] != brand:
            continue
        if condition and p["condition"] != condition:
            continue
        if origin and p["origin"] != origin:
            continue
        hay = _haystack(p)
        hits = sum(1 for t in terms if t.lower() in hay)
        core_hits = sum(1 for t in terms if t not in MODIFIERS and t.lower() in hay)
        if terms and core_hits == 0:
            continue
        score = hits
        if car_brand and p["brand"] == car_brand:
            score += 2
        score += sum(1 for t in car_terms if t in hay)
        if p["available"]:
            score += 0.5
        results.append((score, p))

    results.sort(key=lambda x: -x[0])
    return {
        "results": [p for _, p in results],
        "nl_interpretation": " | ".join(terms) if terms else "all",
    }
