# Ground Crew pilot, 27 December 2026

This historical pilot predates the [current vision and integrated search defaults](eval-vision.md).

## Discovery inside the browser

Browser Use 1.0.12, local Qwen 4 (35B A3B), headed Chromium on a nested
desktop. One launch at a time, one attempt, no external search results or
shortlist. DuckDuckGo served both localized queries. Seznam fallback was
not exercised. Other clients shared the model server, so elapsed times
include variable queueing. The two launches are a feasibility check.

| Launch | Prompt | Steps | Agent seconds | Wall seconds | Input + output tokens | Historical hosts found |
|---|---|---:|---:|---:|---:|---:|
| Marsbach AT | Initial | 11 | 153 | — | 131,548 | 1/2 |
| Marsbach AT | Earlier stopping instruction | 8 | 136 | 152 | 68,642 | 1/2 |
| Raná CZ | Earlier stopping instruction | 10 | 189 | 204 | 86,195 | 1/2 |

Both Marsbach runs returned the [club launch page](https://www.gsc-marsbach.at/fluggebiet-e/).
The second skipped the search for nearby schools and contacts, but kept checking
membership and webcam pages. The missing reference was the club's old host.
The previous frozen shortlist run took 115 seconds for investigation alone
and returned the club homepage and a DHV listing. Those inputs were different,
so these measurements cannot establish which search method is faster.

Raná returned the [club](https://www.rana-paragliding.cz/rana-en/) and an
[unlisted school](https://www.altopara.cz/zakladni-trenink-na-rane-u-loun/).
The school runs training here. Its course price is weak evidence for the
reported site fee flag. The other historical school was absent. The combined
step can discover relevant hosts, but it does not reliably stop after a good
match. Keep this path opt-in pending more launches and field-level review.
I then clarified that course prices and generic training descriptions do not
establish site fees or launch details. That wording awaits a live retest.

## Single-page judgments

The pilot sampled saved resources, previous extraction outputs and the Marsbach
launch page. I labeled the screenshot and rendered text before scoring
each batch. These are judgments of the captured evidence, not an independent
check of station hardware or a camera stream. A current measurement or outdoor
image within two hours qualifies. A broken player, consent gate, link or static
banner alone does not. A negative is grounds for review. The captured page may
look different in another browser.

The 17 URLs yielded 16 usable captures, including one HTTP 404 handled directly.
Stol failed to load and is unscored. Median capture time was 8.4 seconds.
Qwen received the original capture time, frame text and a 480×720 preview.
The first three full-resolution station calls took 25.8, 24.0 and 25.8 seconds.
Preview calls on the same pages took 26.5, 6.7 and 5.7 seconds. The first
overlapped server cleanup of a cancelled full-resolution request. All six
decisions agreed.

| Judge input | True positives | True negatives | False positives | False negatives | Median decision time |
|---|---:|---:|---:|---:|---:|
| Station with preview | 7 | 8 | 0 | 1 | 5.9 s |
| Station text only | 7 | 8 | 0 | 1 | 1.7 s |
| Webcam with preview | 3 | 13 | 0 | 0 | 4.5 s |

[Per-link labels, judgments and timings](eval-browser-judges.csv) include
capture times separately. Both station runs missed Windguru 1144. Its chart
showed 4.5 knots and a 17:37 reading at 17:48 alongside forecast navigation.
The webcam judge rejected the Cukrák JPEG dated March 14 despite HTTP 200,
the Plzeň player error and the broken Straník image. Both judges correctly
accepted the Schnifis page, which had fresh station readings and a timestamped
night image. The old weather subpage on that host returned 404.

For a faster next trial, use text first for station pages and reserve images
for uncertain negatives or image-only dashboards. Keep vision for webcams.
Three positive camera cases and a single obviously stale JPEG are too few
to authorize automatic removal or rediscovery. Test more dated and frozen
images, forecast-only pages, delayed embeds and measurements rendered only
on canvas. Independently review disagreements on fresh captures. The audit
keeps failures separate so a transient outage can be retried.
