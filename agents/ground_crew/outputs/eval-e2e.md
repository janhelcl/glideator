# Ground Crew end-to-end benchmark

28 December 2026. Can a launch name and country lead to a usable live
weather station or webcam without giving the agents saved links?

**Keep Ground Crew supervised.** The pipeline found 10 confirmed
resources at 8 launches on the first pass. A later check of the negative
and errored links brought the cumulative yield to 14 resources at 10 of
30 launches. Four launches had both types. The main losses were incomplete
extractions and links that did not show a current resource on inspection.
Two live results could not be tied to the requested launch.

## Design

The [30 launches](e2e-sites.json) cover 12 countries. The first 12 reuse
the control discovery records from [the previous comparison](eval-wide.md)
on 27 December. The remaining 18 have fresh discovery runs. All subsequent
stages were run anew. The sites were selected from a historical export of
sites with local sources, with a mix of existing and missing resource
links. They are not a random sample of all launches. Only comparisons
after extraction use the historical resource URLs.

Each run used local Qwen 4 35B A3B, Browser Use 1.0.12, vision and headed
Chromium, one agent at a time. Discovery and each extractor had one
attempt with ten steps and 120 seconds for the agent loop. Delivery,
review and shutdown can extend wall time. This is a read-only experiment.

1. Search inside Browser Use with the default discovery prompt.
2. Run the existing browser validator on each distinct HTTP(S) candidate.
   Accept `ok` and `redirected`. Check the original URL in a fresh capture
   with the separate launch judge, using the name, country and selected
   site aliases from the mart. The manifest excludes generic direction
   and broad regional aliases. Only a `match` proceeds.
3. For each feature independently, prioritize candidates flagged at discovery,
   preserving discovery order within groups. Try up to two matching sources,
   including unflagged ones. Stop at the first positive live judgment.
4. Recapture each returned resource independently. The single-page judge
   only sees evidence from that page. It checks freshness, not geography.
   Preserve screenshot, rendered text and timestamps locally for review.

A failed stage is recorded and never silently retried by resuming the batch.
Review of individual links can reject an accepted resource after the stop
decision. No further source gets tried because of that later review.

## First pass

**Eight of 30 launches had at least one confirmed resource.** Kozákov
and Wallberg had both. Three of the twelve launches with reused discovery
and five of the eighteen fresh runs produced confirmed coverage. The
[site results](e2e-summary.csv) distinguish judge acceptance from manual
confirmation. The [attempts](e2e-attempts.csv) contain one row per
candidate and feature. Empty extraction fields indicate no attempt.

| Stage | Result |
|---|---:|
| Searches with candidates | 27/30 |
| Candidate pages returned | 50 |
| Pages passing URL validation | 45/50 |
| Pages matching the launch | 40/45 |
| Launches reaching extraction | 21/30 |
| Extraction attempts yielding a URL | 31/63 |
| Resource checks returning yes | 12/31 |
| Accepted links confirmed for the requested launch | 10/12 |

| First pass | Webcam | Station |
|---|---:|---:|
| Extraction attempts | 32 | 31 |
| URLs returned | 16 | 15 |
| Judge accepted | 5 | 7 |
| Capture failed | 1 | 2 |
| Confirmed | 4 | 6 |
| Exact URL absent from that site's saved feature list | 3 | 3 |
| Confirmed where the site had no saved URL for this feature | 3 | 0 |

Six confirmed URLs differed from the saved list. That does not establish
six new physical devices. Kozákov, Gerlitzen and Wallberg gained webcam
coverage relative to the export. Gerlitzen was the only first-pass success
among twelve launches missing both features in the export. This measures
discovery without seeds, not recall of every working link in the inventory.
No prevalence or recall estimate is possible without independently
checking all candidate resources, including undiscovered ones.

The [manual reviews](e2e-review.csv) refer to the first capture for
each returned link. Keys use site ID, zero-based candidate index and
feature. The reviewer saw the machine decisions. A positive requires
both current evidence and a clear connection to the requested launch.
A negative means the capture did not establish both. A non-rendering
widget or a player behind consent may work in a different session.
The site's operator and sensor location were not surveyed independently.

## Losses and cost

* Three searches failed. Three page validations timed out and two
  encountered browser errors. Four identity decisions returned other
  and one failed. A failed stage is never evidence of a dead resource.
* Of 63 extractions, 30 ended without successful structured completion,
  and only two completed with an explicit negative. Of the 30 failures,
  24 used at least ten steps. A failed extraction must stay retryable.
  The agents returned 31 resource links including repeated or alternative
  URLs. Of the ten confirmed links, three came from pages without the
  corresponding discovery flag.
* Live data can belong to a different launch. The Dolní Morava source
  led to a live dashboard without measurements identified as Dolní Morava
  or Slamník. A Col de La Forclaz operator returned a current Marlens
  webcam. Both passed the live judge. The source identity check alone
  cannot establish the location of the resource it links to.
* The pipeline took 10,492 seconds of recorded stage time including reused
  searches. The median was 370 seconds per launch across all 30, including
  early failures. Discovery accounted for 3,404 seconds, validation 247,
  identity 947, extraction 5,385 and final checks 510. Rounding causes small
  differences. Elapsed time excludes the interrupted portion of one Meduno
  extraction, which was restarted from the last checkpoint. The individual
  stage totals do not include manual review or second visits.
* The browser-only instruction is advisory. Browser Use traces show
  model-generated calls to `http_get`, including sitemap checks, despite
  the instruction. Run these experiments in isolation. The single-page
  identity and freshness judges have no browsing tools.

## Second visits

The [attempts](e2e-attempts.csv) separate the first verdict from
`retry_live` and `retry_s`. I reran the single-page checks for all 16
negatives and three capture failures several hours later, without
rerunning discovery or extraction. This took 290 seconds of additional
recorded work. Twelve stayed negative, the same three capture errors
persisted and four became positive. I checked the four new positives
against the captured pages.

| Launch | Resource | Evidence from the later capture |
|---|---|---|
| Meduno | Station | The municipal guide now included the Monte Valinis widget and wind readings one minute old. |
| Hochries | Webcam | The offline notice and three-day-old image had been replaced by a frame two minutes old. |
| Hochries | Station | The weather page had resumed wind observations and the charts showed recent readings. |
| Rammelsberg | Webcam | The upper frame showed 13:51 at 13:53 on the capture date. The other camera remained stale. |

The cumulative result is six webcams and eight stations. Kozákov,
Wallberg, Hochries and Rammelsberg had both. Of the 14 confirmed URLs,
ten were absent from the corresponding saved list. Six filled a missing
feature on the site, including five webcams and one station. Gerlitzen
and Meduno had neither type saved before the experiment. These are
comparisons with the export only. The first-pass positives were not
checked again, so this is not a simultaneous availability measurement.

The retry batch also resumed from a checkpoint after an interruption.
A second visit can recover from a slow embed or an actual outage. It
cannot distinguish the two reliably. Preserve the last known good link
while a failed check awaits confirmation.

## Recommended next experiment

Prioritize verifying the actual camera or station location before stopping
at the first live result. Then replay the 30 incomplete extractions with
a larger budget and inspect a sample of the remaining failures. Keep the
original failures in the denominator to measure the extra coverage per
minute. Treat a failed extraction separately from an explicit no-result
answer. Review the browser execution boundary before unattended runs.

## Reproduction

From the Ground Crew directory use fresh paths and a headed display with
the local Qwen endpoint. This command runs fresh searches for all 30.
For the original split, pass the previous comparison JSONL and the fresh
18-site JSONL as separate discovery arguments to `eval_pipeline`.
The harness selects one control record per site and refuses missing,
duplicate or differently budgeted runs.

```bash
export GROUND_CREW_QWEN_VISION=true ANONYMIZED_TELEMETRY=false
poetry run python -m ground_crew.eval_browser \
  3 25 76 40 85 135 183 207 225 240 244 70 2 11 24 34 38 53 69 71 77 82 92 133 140 182 185 197 224 242 \
  --max-steps 10 --timeout 120 --results discovery.jsonl
poetry run python -m ground_crew.eval_pipeline outputs/e2e-sites.json \
  outputs/eval/new-batch discovery.jsonl
poetry run python -m ground_crew.eval_pipeline_report outputs/e2e-sites.json \
  outputs/eval/new-batch outputs/site_resources.json sites.csv attempts.csv
```

Reusing the batch directory resumes completed stages. To revisit failed
and negative resource checks once, rerun the pipeline with `--retry-links`.
This retains first-pass results. Inspect the new `*-judge.jpg` and
`*-judge.page` files for a fresh manual review. Supply a CSV in the
format of `e2e-review.csv` using `--reviews` to the report command with
new output filenames. Labels are tied to the particular captures. Do
not reuse old labels on new runs. The raw browser logs and captures stay
local. The CSVs include the reviewed decisions and URLs.
