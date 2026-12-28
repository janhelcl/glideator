# Does a larger extraction budget add coverage?

28 December 2026. **No additional verified resources** in this sample.
The [original benchmark](eval-e2e.md) still has 14 confirmed site and
feature pairs across 10 of 30 launches. Four launches have both types.
These are cumulative observations across visits, with no guarantee that
all links were live at the same instant.

## Retry the 30 rejected extractions

Each [original attempt](e2e-attempts.csv) marked `extracted_ok=False` got
one fresh run on the same candidate URL, with no saved resource hints.
Browser Use 1.0.12 ran sequentially in headed Chromium with local Qwen
vision. We raised 10 steps and 120 seconds to 100 steps and 1,700 seconds.
Both limits changed and the websites and model responses can vary between
runs. This measures the yield of a retry policy on selected failures.

| Feature | Attempts | Accepted answers | Explicit no-finds | URLs | Live | New coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Webcam | 15 | 9 | 4 | 5 | 1 | 0 |
| Station | 15 | 9 | 2 | 7 | 0 | 0 |
| Total | 30 | 18 | 6 | 12 | 1 | 0 |

All 30 runs logged completion in 12–81 steps. Ground Crew requires a
schema-valid answer and no explicit failure from the agent. Twelve answers
did not pass that check. The original logger discarded rejected answers,
so we cannot attribute each failure. Future extraction checkpoints record
the status, success flag, schema validity and found flag for each attempt.

The [reruns](recovery.csv) used 15,018 seconds of extraction time, up from
2,927 seconds for the same rows. Median extraction time was 433 seconds.
Live checks and second visits added 354 seconds. The Rammelsberg webcam's
upper frame showed 17:10 CET at 17:34, with the same URL already confirmed
on the prior retry. Ten of eleven negatives stayed negative on a second
visit and one check errored. The second visits were a single sweep after
extraction, with varying delays. They were independent of the audit scheduler.

Common losses included a Gerlitzen webcam submitted as a station, a
forecast for Annecy, a paused Skrzyczne player and an unrendered webcam
shortcode for Amisbühl. Extraction logs show direct HTTP calls and
off-site archive visits despite prompt restrictions. Keep the runner
supervised and isolate its execution and network access before deployment.
Prioritize better candidate pages and verified location over more steps
on the same sources.

## Can a live result be tied to the requested launch?

The separate Qwen vision check sees only the frozen screenshot, rendered
text, capture time, requested feature, launch name, country and trusted
aliases. A match also requires a target name or alias in the text.
An image-only label goes to review. This checks named association and
does not measure geographic distance.

| [Replay group](resource-locations.csv) | Match | Other | Unknown |
| --- | ---: | ---: | ---: |
| Previously confirmed resources | 14 | 0 | 0 |
| Previously rejected live resources | 0 | 2 | 0 |
| Same-country swaps on original captures | 0 | 16 | 0 |
| Other places named in station or camera menus | 0 | 8 | 0 |
| Rammelsberg repeat and its swap | 1 | 1 | 0 |

The two real mismatches were a station directory for Dolní Morava and a
Marlens camera for Col de La Forclaz. The simple name requirement alone
would have filtered those two and all same-country swaps. The eight menu
names would have passed it. The model rejected all eight.

These are development examples from 17 captures of 16 distinct resources.
Eight difficult controls share just three pages. The Rammelsberg repeat
adds no independent site. Test unseen providers, image-only names and mixed
fresh and stale panels before using this check for automatic acceptance.
It currently runs in the benchmark only. The two binary judges and the
local history audit continue to answer liveness independently.
