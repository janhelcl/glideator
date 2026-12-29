# Integrated discovery and visual link checks

27 December 2026. Browser Use 1.0.12 drove headed Chromium with local
Qwen 4 (35B A3B). Launches ran serially. Each got a name and country,
one attempt, and no search results or reference URLs. The judges saw
only captured evidence, with separate calls for each feature. No database
changes or scheduled checks were made.

## Search

The [earlier pilot](eval-browser-judges.md) covered Austria and Czechia.
This run added Germany and Spain. Qwen started on DuckDuckGo, using the
result title links directly. Host overlap compares against the old export.
An absent host can be stale and an unlisted local page can be valid.

Brauneck recovered the [lift operator](https://www.brauneck-bergbahn.de/de/gleitschirmfliegen.html),
[flight school](https://www.adventure-sports.de/gleitschirmfliegen-am-brauneck/)
and [club](https://www.lenggrieser-gleitschirmflieger.de/gelaendeordnung/).
The school described individual takeoffs. Qwen extracted the details from
headings and paragraphs after a body text read returned mostly navigation.
The club gave the actual flying rules. A PDF download and conversion step
timed out after 120 seconds. Browser Use restarted the Python worker and
Qwen recovered. For the repeat I instructed Qwen to skip PDFs, avoid shell
commands and use browser helpers. This is a prompt, not process isolation.

At Peña Negra the first query found FlyPiedrahita's tandem page. Refining
the query with the locality and Spanish takeoff term led to the operator's
[launch guide](https://flypiedrahita.com/flypiedrahita/flyingTakeOffs)
with orientation, road access and descriptions of both launch areas.
It also returned Vecparapente and Planeta Gredos. The latter is a
community portal outside the requested operator categories. Browser Use
marked its review as failed despite successful structured completion.
The local tourism authority was omitted. The review comes from the same
model, so I checked the recorded page text as well.

| Launch | Steps | Wall time | Input + output tokens | Known hosts | Other hosts | Browser Use review |
|---|---:|---:|---:|---:|---:|---|
| Brauneck | 16 | 303 s | 164,706 | 3/3 | 0 | pass |
| Peña Negra | 14 | 196 s | 157,576 | 2/3 | 1 | fail |
| Brauneck, repeat | 24 | 416 s | 323,518 | 3/3 | 1 | pass |

The repeat avoided the PDF timeout but was slower. A tandem booking page
stalled during navigation and screenshot capture. DuckDuckGo also changed
the club result from its homepage to a PDF. The agent eventually opened
the club homepage and found the rules. After the run I added guidance to
prioritize that host before tandem operators. This last wording is untested.

The repeat marked both resource flags false on the same club that had both
flags true on the first attempt. The rules page has a general Wetter link.
The separate [weather page](https://www.lenggrieser-gleitschirmflieger.de/wetter/)
had a timestamped Garland camera and current measurements. This is a concrete
reason to try validated candidates even when the discovery flags are false.

## Visual evidence

I labeled the captured images and rendered text before scoring, separately
for stations and webcams. Eight saved webcam links plus the newly found
Brauneck weather page yielded eight usable captures. Baigura timed out
and remains eligible for retry. A paused preview without a time was labeled
unverified. A dated night view qualified even if the scene was dark.
These labels describe the captured evidence only. They do not establish
whether a resource actually covers the intended launch.

The station judge got 8/8 correct, including three positives. Median
decision time was 6.0 seconds excluding capture. The initial camera judge
got 7/8 correct with one missed positive, a small night image in Cavallaria.
Median decision time was 6.4 seconds. Both judges correctly accepted the
Brauneck page. In a separate replay, each station at Windguru, Cukrák
and Algodonales was accepted at capture time and rejected with only the
reference clock advanced by 24 hours. Windguru was a known development
case. The updated prompt distinguishes chart readings from forecast menus.

The first Le Collet camera test missed the current image because its timestamp
occupied very few pixels in the preview. Trimming uniform margins and
clarifying that night images qualify recovered it on replay. A second
camera, Planfait, was accepted even with the clock advanced a day.

## Recovery from missing discovery flags

I ran each extractor independently on the same Brauneck rules page,
without giving it the weather URL. Both followed the local Wetter navigation.
I then captured the returned URLs again and scored the relevant feature.
The CLI now exposes this fallback with `--include-unflagged` and keeps the
validation and prior extraction filters. These measurements used the Python
agents, without writing extraction records.

| Feature | Returned page | Steps | Extraction wall time | New capture | Judge | Decision |
|---|---|---:|---:|---:|---:|---|
| Webcam | [Garland](https://www.foto-webcam.org/webcam/brauneck-garland/) | 5 | 64 s | 6.6 s | 6.7 s | yes |
| Station | [Club weather](https://www.lenggrieser-gleitschirmflieger.de/wetter/) | 9 | 63 s | 8.2 s | 8.5 s | yes |

## Camera timestamp experiments

I increased the page preview from 480×720 to 640×960 for cameras and
asked Qwen to transcribe full frame timestamps. An explicit date more than
two hours old now vetoes a positive decision. The age calculation assumes
the capture's UTC offset unless an offset is shown. Without a full timestamp,
the model still needs evidence such as a relative age or active playback.

This version passed the Le Collet, Planfait and Brauneck clock pairs.
Cavallaria was missed at capture time and returned a model error in the
24-hour replay. Two other negatives also produced output errors when
the timestamp field was required. I made that field optional. Five prior
camera controls, including the stale Cukrák JPEG, scored 5/5 before
that last change.

For a small camera embedded in a page, the judge can now receive a detail
from the same screenshot at native resolution. Two Cavallaria visits about
a minute apart showed why this matters. One capture had only a station
dashboard. Another had a 370×208 night view with a date in the lower
corner. On the second capture, the judge accepted the current frame and
rejected the same image one day later. The page and capture timing varied,
so this cannot isolate the effect of the crop.

## Final replay and limitations

With the optional timestamp field, the camera judge scored 8/8 on the
original usable captures (four positive, four negative). Median inference
time was 6.9 seconds. These older snapshots lack the image coordinates
needed for a close-up. The improved score on this set cannot be attributed
to cropping. We used these examples during development, so the score
does not estimate performance on unseen sites.

On three additional negative captures with the final camera settings,
the judge rejected two and incorrectly accepted Planfait. Only a narrow
timestamped strip of the image had loaded above an otherwise empty
panel. A different capture of the same URL showed a real scene. A recent
timestamp alone can therefore hide a broken or incomplete image.

The [individual decisions](eval-vision.csv) include intermediate runs.
Use the batch name to distinguish prompt changes and repeated captures.
Compare `decisions` with `pages-final` for the camera replay, `focus-final`
for the Cavallaria time shift and `detail-final` for the three negatives.
An empty actual value represents an inference error. The 24-hour tests
change the reference clock only. They test absolute dates and cannot
establish whether an image actually refreshed.

Keep staleness checks in review mode. Retry capture failures and verify
suspect links on a second visit before acting on them. The next benchmark
should reserve unseen sites and include partial loads, frozen frames with
updating site clocks, and live night views. Measure how often a second
capture resolves a disagreement before enabling automatic rediscovery.

## Unseen domains and repeat captures

I selected four saved webcam links and four saved weather links from
domains absent from the previous two evaluation CSVs. I labeled each
capture before scoring, using the same two-hour rule. The judge prompts
and Qwen configuration stayed fixed. Javorový failed to load. Median
capture time for the seven usable pages was 6.1 seconds.

| Judge | Correct | Positives | Negatives | Median inference |
|---|---:|---:|---:|---:|
| Webcam | 7/7 | 2 | 5 | 5.6 s |
| Station | 6/6 | 0 | 6 | 4.2 s |

The webcam positives were a dated panorama at Kühboden and the Polish
SPBW page with current and five-minute-old frames alongside an offline
stream. I left the panorama's station label blank because the source
of its weather readings was unclear. Campo Tures claimed an update two
seconds ago while displaying a November measurement date in December.
Qwen rejected it, the offline OpenWindMap and Weather Underground
stations, and the forecast map. This set provides no station recall
estimate. Of two additional station URLs, Černá hora failed to load and
Qwen accepted AWEKAS with readings four minutes old.

I also repeated three camera visits. These are separate from the scores
above. The second pass allowed up to five extra seconds for visible
camera images to finish loading. A local Chromium test verifies that
a delayed image actually appears in the screenshot. The live visits
cannot isolate this change from normal network variation.

* Both new Planfait visits showed a complete, dated night image and
  received yes. The earlier partial capture remains a known false positive.
* Park Snow went from empty players to paused thumbnails. Neither visit
  showed a frame time or playback, and both received no.
* Javorový failed twice and remains unscored.

No repeat changed a verdict. The [capture and decision log](eval-holdout.csv)
includes failures and leaves unscored fields blank. Planfait is row 8 of
the first batch and is excluded from the unseen-domain table. Failed
capture durations were unavailable in this run. The harness now preserves
those timings and saves progress after each URL.
