"""Score binary link judgments collected from live evaluation runs."""

from statistics import mean


def score(rows):
    """Summarize per-link judgments as confusion counts and ratios.

    Each row is a dict with ``expected`` (bool), ``actual`` (bool, or None when
    execution failed), and ``seconds`` (float). Errors and missed positives
    count against accuracy and recall respectively; undefined ratios are None.
    """
    tp = tn = fp = fn = errors = total = positives = 0
    seconds = []
    for row in rows:
        expected, actual = row["expected"], row["actual"]
        if not isinstance(expected, bool):
            raise ValueError(f"Expected judgment must be boolean: {expected!r}")
        if actual is not None and not isinstance(actual, bool):
            raise ValueError(f"Actual judgment must be boolean or None: {actual!r}")
        total += 1
        positives += expected
        seconds.append(row["seconds"])
        if actual is None:
            errors += 1
        elif expected and actual:
            tp += 1
        elif expected:
            fn += 1
        elif actual:
            fp += 1
        else:
            tn += 1
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "errors": errors,
        "total": total,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / positives if positives else None,
        "accuracy": (tp + tn) / total if total else None,
        "mean_seconds": mean(seconds) if seconds else None,
    }