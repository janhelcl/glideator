# Discovery across twelve launches

27 December 2026. This is a separate, budgeted follow-up to the
[two-site comparison](eval-discovery.md). It tests discovery only.
No stored links or reference hosts were supplied to the agent.

## Design

I picked one launch per country from twelve countries in the export.
The selection includes accented names and sites with two to eight saved
hosts. None was in the two-site comparison. These are purposively selected
European launches with prior coverage. Results may differ on uncovered sites.

Each site gets control, compact and ready, with all six possible orders
used twice. Local Qwen 4 35B A3B, Browser Use 1.0.12, vision enabled,
headed Chromium, a new agent per attempt, no parallel runs and no retries
of entire attempts. Each attempt gets ten model steps and 120 seconds
for the Browser Use loop. Delivery repair, review and shutdown can take
elapsed time past those budgets. The ordinary discovery limits are unchanged.

## Scoring

* Count all attempts in coverage and elapsed time, including failed and
  empty runs. A covered launch has at least one confirmed useful result.
* Review each distinct (launch, URL) once across strategies using the
  browser traces. A useful page needs an identifiable local club, school,
  operator or authority and concrete launch, landing, access, rules or
  local flying conditions information. A tandem operator can qualify.
  Booking alone, regional directories, generic advertising, community
  listings and unrelated pages do not qualify. Mark insufficient evidence
  as unknown. Do not infer a positive solely from the URL or snippet.
* Count useful hosts once per attempt. Report host overlap with the old
  export separately. Host overlap cannot establish page usefulness, and
  an absent result does not establish that the saved link is stale.
* Review is manual and unblinded. The built-in review uses the same Qwen
  model and is recorded separately. Page relevance does not establish
  that a linked camera or weather station is live.

## Results

Keep **control** as the default. It covered the most launches and returned
the most useful hosts. Compact was faster than control at nine of twelve
launches. Its shorter runs included five failures, so it cost more per
launch covered. Ready saved 29 seconds in total over control across the
twelve attempts. The large improvement in the two-site pilot did not
carry over under these budgets.

| Measure | Control | Compact | Ready |
|---|---:|---:|---:|
| Attempts with a useful page | 10/12 | 6/12 | 9/12 |
| Structured successes | 11 | 7 | 9 |
| Browser Use review passes | 11 | 5 | 9 |
| Returned pages | 24 | 11 | 18 |
| Useful hosts, summed across launches | 20 | 9 | 17 |
| Useful hosts outside that launch’s export | 6 | 0 | 2 |
| Saved hosts recovered | 18/44 | 10/44 | 16/44 |
| Exact saved URLs | 10 | 5 | 6 |
| Median elapsed seconds | 120.7 | 89.3 | 119.7 |
| Total elapsed seconds | 1,414 | 1,145 | 1,385 |
| Total seconds / launches covered | 141 | 191 | 154 |
| Total steps including repairs | 102 | 124 | 102 |
| Total tokens including cached inputs | 869,523 | 864,517 | 815,202 |

The [36 attempts](eval-wide.csv) include unsuccessful runs with zero
usable results. The [31 distinct page reviews](eval-wide-labels.csv)
explain individual decisions. The following counts are useful hosts
within each attempt. A dash indicates a failed attempt and zero means
the run delivered a result that failed manual review.

| Launch | Country | Control | Compact | Ready |
|---|---|---:|---:|---:|
| Kozákov | CZ | 4 | 2 | 3 |
| Donovaly | SK | 1 | 1 | 2 |
| Skrzyczne | PL | 2 | 1 | 1 |
| Gerlitzen | AT | 2 | — | 2 |
| Amisbühl | CH | 1 | 1 | 1 |
| Meduno | IT | 2 | — | — |
| Lijak | SI | 2 | 2 | 2 |
| Gréolières | FR | — | — | — |
| Castejón de Sos | ES | 2 | 2 | 2 |
| Linhares | PT | 0 | 0 | 2 |
| Csobánc | HU | 1 | — | — |
| Hochries | DE | 3 | — | 2 |

## Failure analysis

* **Search failed to yield a usable candidate** in three compact runs.
  Meduno and Gréolières encountered blank or blocked results and
  irrelevant fallback hits. At Csobánc the agent exhausted its steps
  before visiting a candidate.
* **Inspection or delivery failed** in the other six unsuccessful runs.
  At Gréolières the official page timed out for control and ready.
  Ready also failed to verify sufficient evidence at Meduno and Csobánc.
  Compact struggled with rendering at Gerlitzen and Hochries. In the
  latter case the agent had seen club evidence but declared the attempt
  unsuccessful, so the normal pipeline discarded the partial output.
* **Wrong launch on the right domain** affected two successful runs.
  Control and compact returned the club's [Azinha guide](https://clubevertical.org/en/azinha/)
  for Linhares. Qwen's built-in reviewer accepted both. Ready found the
  [regional page](https://clubevertical.org/en/flying-area/) that explicitly
  describes Linhares and a municipal notice describing trail access.
  Conversely, the built-in review failed two compact attempts with a
  useful source because some candidates or coverage were incomplete.

A replay of a possible retry policy illustrates the importance of launch
identity. Taking ready first and substituting control only when ready
reported failure would cover 11/12 in 1,743 seconds using the recorded
times. Reversing that order would cover 10/12 in 1,543 seconds because
the wrong-launch answer would never trigger a retry. This calculation
reuses independent attempts. No retry service was deployed.

The next experiment should check whether page evidence names the target
launch or a verified alias before accepting it. Keep this check separate
from the binary webcam and station judges. Those judges answer whether a
resource appears live on the given page.

## Reproduction

Run in the Ground Crew directory with the local Qwen server available.
Use a fresh filename for each batch. The benchmark writes one JSON record
per attempt. The review sheet deduplicates pages across strategies.

```bash
poetry run python -m ground_crew.eval_browser 3 25 76 40 85 135 183 207 225 240 244 70 \
  --strategy all --max-steps 10 --timeout 120 --results wide.jsonl
poetry run python -m ground_crew.eval_browser_report wide.jsonl > reviews.csv
# Review the evidence and fill in label (yes, no, unknown) and evidence.
poetry run python -m ground_crew.eval_browser_report wide.jsonl --labels reviews.csv > attempts.csv
```

This is one run per strategy per launch. Page availability, search results,
server contention and the ordering of attempts can affect outcomes. One
additional covered site separates control and ready. Repeated samples would
be needed to establish a reliable difference.
