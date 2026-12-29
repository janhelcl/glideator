"""Deterministic localized browser search queries for Ground Crew site lookups."""

import re

# Per-country query templates, in role order: paragliding term, club phrase, takeoff/rules phrase.
# Switzerland spans three language regions, so its queries cover German, French and Italian.
LOCAL = {
    "AT": ("Gleitschirm", "Gleitschirmverein", "Gleitschirm Fluggebiet Startplatz"),
    "CH": ("Gleitschirm", "club parapente", "parapendio decollo regole"),
    "CZ": ("paragliding", "paragliding klub", "paragliding startoviště pravidla"),
    "DE": ("Gleitschirm", "Gleitschirmverein", "Gleitschirm Fluggebiet Startplatz"),
    "ES": ("parapente", "club parapente", "parapente despegue normas"),
    "FR": ("parapente", "club parapente", "parapente décollage règlement"),
    "HU": ("siklóernyő", "siklóernyős klub", "siklóernyő starthely szabályok"),
    "IT": ("parapendio", "club parapendio", "parapendio decollo regolamento"),
    "PL": ("paralotnictwo", "klub paralotniowy", "paralotnictwo start regulamin"),
    "PT": ("parapente", "clube parapente", "parapente descolagem regras"),
    "RO": ("parapantă", "club parapantă", "parapantă decolare reguli"),
    "SI": ("jadralno padalstvo", "klub jadralnih padalcev", "jadralno padalstvo vzletišče pravila"),
    "SK": ("paragliding", "paragliding klub", "paragliding štartovisko pravidlá"),
}
ENGLISH = ("paragliding", "paragliding club", "paragliding takeoff rules")

_COORDINATES = re.compile(r"[\d\s.,;:+()\-°NSEW]+", re.IGNORECASE)


def _is_coordinates(text: str) -> bool:
    return any(c.isdigit() for c in text) and bool(_COORDINATES.fullmatch(text))


def queries(name: str, country: str, aliases: list[str] | None = None) -> list[str]:
    """Return three compact, distinct, localized search queries for one site.

    Roles: plain name plus the local paragliding term, a local club query, and a
    takeoff/rules query anchored on the first distinct alternative name (takeoff
    or nearby locality) when one is available, otherwise the site name.
    """
    name = " ".join(name.split())
    if not name:
        raise ValueError("Site name is required")
    term, club, rules = LOCAL.get(country.strip().upper(), ENGLISH)
    place = name
    for alias in aliases or ():
        alias = " ".join(alias.split())
        if alias and not _is_coordinates(alias) and alias.casefold() != name.casefold():
            place = alias
            break
    return [" ".join(q.split()) for q in (f"{name} {term}", f"{name} {club}", f"{place} {rules}")]
