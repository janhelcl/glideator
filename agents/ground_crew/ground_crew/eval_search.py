"""Historical replay inputs."""

import random

from .discovery import host


def archive(case, sites):
    """Mix historical positives into other sites' candidates. Never expose labels."""
    rng = random.Random(case["site_id"])
    hits = [{"title": item["name"], "url": item["url"]} for item in case["resources"]]
    seen = {host(hit["url"]) for hit in hits}
    others = [item for site in sites if site["country"] == case["country"] for item in site["resources"]]
    rng.shuffle(others)
    for item in others:
        if len(hits) >= 20:
            break
        domain = host(item["url"])
        if domain and domain not in seen:
            seen.add(domain)
            hits.append({"title": item["name"], "url": item["url"]})
    rng.shuffle(hits)
    return hits
