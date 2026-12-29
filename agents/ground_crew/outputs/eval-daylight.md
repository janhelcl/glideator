# Daylight and nighttime webcam checks

**Keep the current preview size and send uncertain negatives to retry.**
Daylight produced no additional verified cameras in this paired sample.
One landing camera passed at night and was missed by day. One daylight
loading screen passed as a live webcam. These two examples drove the
difference in the full sample.

## Paired results

We revisited the same [24 saved URLs](daylight-sites.json) in headed
Chromium with local Qwen vision on 28 December 2026 at 21:37–21:48 CET
and 29 December at 10:00–10:09 CET. The agent could inspect only that page.
Of 48 visits, 43 yielded captures. Baigura and Monfestino timed out twice.
Mentschelen timed out by day. Two Fanas captures had ambiguous clock digits
and were left unscored. This left 20 sites with two scored captures each.

| Default webcam judge | Scored pairs | Current frames found | False positives | Correct negatives | Misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Night | 20 | 4/4 | 0 | 16 | 0 |
| Day | 20 | 3/4 | 1 | 15 | 1 |
| Night, previously unseen sites | 18 | 4/4 | 0 | 14 | 0 |
| Day, previously unseen sites | 18 | 3/4 | 0 | 14 | 1 |

The extra night-only capture at Mentschelen was correctly negative. A no
means the capture lacked a verifiable current frame. Some pages had
consent prompts, empty players, weather readings or undated thumbnails.
A negative alone cannot establish that the camera is offline.

Four pages had current frames in both periods. Radsberg and the Sigillo
landing at Monte Cucco were relevant to their launches. The location check
correctly flagged Epagny on the Grandvillard link and Horgen on the Balderen
link as other in both periods. It accepted the Zwölferhorn page by name
despite the loading screen. All location decisions used the fallback
judgment without a coordinate or traffic warning.

## Error review and replay

At Monte Cucco, a stale August frame sat beside a camera stamped 09:58
at a 10:06 visit. The default judge missed that current frame. The
Zwölferhorn panorama displayed a recent time with only the loading logo.
A single 1200×1800 replay of all 43 captures corrected the loading screen
but missed Monte Cucco in both periods. Rocca Canavese returned
UnexpectedModelBehavior on the night replay. On the 40 scored
captures across both periods, the default was correct on 38 of 40,
and the larger preview was correct on 37 with two misses and one error.
The replay took 1,297 seconds. The original visits including capture,
liveness and conditional location checks took 1,329 seconds.

## Sample and limitations

We selected one saved webcam per launch from the export, skipping URLs
with numeric IP hosts and excluding sites and links seen in prior benchmark
CSV files. Within each country we shuffled the eligible export rows using
seed 20261228 and took up to 24 links in country rotation. A later check
of local raw experiments identified three prior overlaps, Schmittenhöhe,
Zwölferhorn and Baigura. The previously unseen subset excludes all three.
The fixed manifest is authoritative. Prior inclusion in a candidate pool
alone did not count as a previous evaluation.

[Manual review](daylight-review.csv) used the rendered text and screenshots
including original-size frame timestamps. It was single-reviewer and
unblinded. The [per-visit results](daylight-results.csv) preserve errors
and ambiguous labels. There were just four distinct positive pages and
two confirmed relevant ones. One observation per period cannot isolate
lighting from page loading, weather and model variability. These are
historical links, so the results measure single-page checks only.
