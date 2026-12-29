"""Score paired Ground Crew live eval investigations against reference launch sites."""

from urllib.parse import urlsplit

from .discovery import host

ACCEPTED_STATUSES = {"ok", "redirected"}


def _hosts(urls):
    domains = set()
    for url in urls or ():
        domain = host(url) if isinstance(url, str) else ""
        if domain:
            domains.add(domain)
    return domains


def _accepted(status):
    return getattr(status, "value", status) in ACCEPTED_STATUSES


def investigation_metrics(reference_urls, shortlist_urls, candidates, validations):
    """Score one investigation by unique host.

    ``candidates`` are CandidateWebsite dicts and ``validations`` maps original
    candidate url -> validation status (``ok``/``redirected`` accepted). Unsuccessful
    callers pass empty candidates, so every metric degrades gracefully to counts of
    references and shortlist overlap only.
    """
    candidates = candidates or []
    validations = validations or {}

    reference_hosts = _hosts(reference_urls)
    shortlist_hosts = _hosts(shortlist_urls)
    candidate_hosts = _hosts(candidate.get("url") for candidate in candidates)
    validated_candidates = [
        candidate for candidate in candidates if _accepted(validations.get(candidate.get("url")))
    ]

    validated_hosts = _hosts(candidate.get("url") for candidate in validated_candidates)

    return {
        "reference_count": len(reference_hosts),
        "shortlist_reference_count": len(reference_hosts & shortlist_hosts),
        "known_returned": len(reference_hosts & candidate_hosts),
        "known_validated": len(reference_hosts & validated_hosts),
        "known_shortlisted_and_validated": len(reference_hosts & shortlist_hosts & validated_hosts),
        "candidates": len(candidates),
        "validated_candidates": len(validated_candidates),
        "unjudged_validated": len(validated_hosts - reference_hosts),
    }


def _normalize(url):
    """Canonical page identity, or None for anything malformed or non-HTTP(S)."""
    if not isinstance(url, str):
        return None
    hostname = host(url)
    if not hostname:
        return None
    parts = urlsplit(url)
    return hostname, parts.path.rstrip("/"), parts.query, parts.fragment


def feature_match(reference_urls, found_url):
    """True when found_url is the same page as any reference URL.

    HTTP/HTTPS, a leading www, and trailing slashes may differ; query parameters
    are retained and must match exactly so provider IDs are not guessed away.
    """
    found = _normalize(found_url)
    if found is None:
        return False
    return any(_normalize(reference) == found for reference in reference_urls or ())
