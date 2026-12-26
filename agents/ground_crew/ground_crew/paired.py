"""Paired bootstrap comparison of candidate against baseline site scores."""

import math
import random
from statistics import mean

BOOTSTRAP_RESAMPLES = 5000
CONFIDENCE = 0.95
SEED = 20261226


def _finite(value):
    return isinstance(value, (int, float)) and type(value) is not bool and -math.inf < value < math.inf


def paired_interval(baseline, candidate, countries):
    """Return (mean paired improvement, lower, upper) for candidate minus baseline.

    Each site contributes one paired difference and sites carry equal weight. The
    percentile interval resamples differences within country: every one of the
    ``BOOTSTRAP_RESAMPLES`` resamples draws the same number of differences with
    replacement from each country, preserving the per-country site counts. The
    bounds are the ``(1 - CONFIDENCE) / 2`` and ``1 - (1 - CONFIDENCE) / 2``
    percentiles of the resampled pooled means. A local :class:`random.Random`
    seeded with :data:`SEED` keeps results repeatable.
    """
    sequences = (baseline, candidate, countries)
    if any(isinstance(sequence, (str, bytes)) for sequence in sequences):
        raise ValueError("Inputs must be sequences, not strings")
    try:
        baseline, candidate, countries = map(list, sequences)
    except TypeError:
        raise ValueError("Inputs must be sequences") from None
    if not (baseline and candidate and countries):
        raise ValueError("Inputs must be nonempty")
    if not len(baseline) == len(candidate) == len(countries):
        raise ValueError("Inputs must have equal length")
    if any(not _finite(value) for value in [*baseline, *candidate]):
        raise ValueError("Scores must be finite numbers")
    if any(not isinstance(country, str) or not country.strip() for country in countries):
        raise ValueError("Country codes must be nonempty strings")
    strata = {}
    for base, cand, country in zip(baseline, candidate, countries):
        strata.setdefault(country, []).append(cand - base)
    differences = [diff for diffs in strata.values() for diff in diffs]
    rng = random.Random(SEED)
    means = []
    for _ in range(BOOTSTRAP_RESAMPLES):
        resampled = [
            diffs[rng.randrange(len(diffs))] for diffs in strata.values() for _ in range(len(diffs))
        ]
        means.append(math.fsum(resampled) / len(differences))
    ordered = sorted(means)
    tail = (1.0 - CONFIDENCE) / 2
    return (
        float(mean(differences)),
        ordered[int(tail * len(ordered))],
        ordered[int((1.0 - tail) * len(ordered))],
    )
