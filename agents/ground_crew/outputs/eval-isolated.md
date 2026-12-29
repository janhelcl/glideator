# Isolated maintenance pilot, 29 December 2026

A supervised run against a read-only snapshot of eight launches in Austria,
Czechia, France, Italy, Poland and Switzerland. Sites were selected to mix
missing resources and existing links. This is a workflow check on a small
sample. It cannot measure recall or population accuracy. The reference URLs
may themselves be stale or incorrectly assigned.

The host ran one maintenance pass with `--isolated --discover 10` and the
default local Qwen vision model. Search used Browser Use in headed Chromium.
Each candidate capture ran in a separate container. The two liveness judges
only saw evidence from that page. Discovery used additional location and
coordinate checks. Saved links only received the liveness checks.

## First pass, 13:23–13:52 CET

Eight saved URL and feature pairs shared seven captures. Four passed, four
returned a first negative, and none failed technically. All negatives were
at Monte Cucco. A second immediate invocation selected zero searches and
reused the checks. No published data was changed.

All ten searches completed. Thirty search results and two pages saved for
the other feature were checked. Thirteen pages passed liveness across nine
gaps. Twelve also got a location match under the rules used for the run.
Multiple pages may show the same instrument. The counts below precede the
directory rule change.

| Launch | Feature | Live / checked | Review of positive evidence |
| --- | --- | ---: | --- |
| Dolní Morava | Station | 2 / 3 | Both show current data from Slaměnka. |
| Kössen | Station | 2 / 3 | Both identify the Kössen station, including the Reit im Winkl results page. |
| Amisbühl | Station | 3 / 3 | Three dashboards with recent measurements. |
| Fanas | Station | 1 / 4 | The existing webcam displays timestamped wind readings. The three search results failed liveness. |
| Col de La Forclaz | Station | 1 / 4 | Montmin décollage reports wind 36 m from the takeoff. The name verdict conflicted with the coordinates. Kept for review. |
| Kozákov | Webcam | 1 / 3 | The hourly archive shows a frame from 13:30 at 13:41. |
| Dolní Morava | Webcam | 0 / 3 | No positive evidence from this search. |
| Kössen | Webcam | 1 / 3 | Recent timestamped views from Unterberghorn. |
| Żar | Webcam | 1 / 3 | Hold. A current overlay and a November timestamp appear on the same frame. |
| Amisbühl | Webcam | 1 / 3 | Hold. A directory lists cameras from 0.6 km away. No confirmed launch view. |

This leaves seven gaps with plausible evidence after manual inspection,
including the Montmin station. These are review leads only. The webcam
directory was classified correctly as a directory, but its German heading
bypassed an English text check. The location rule now sends all identified
webcam directories to review. Conflicting timestamps remain a failure mode.

A saved webcam URL marked live for Col de La Forclaz explicitly describes
Planfait takeoff and Perroix landing. It offers no clear evidence of coverage
for the recorded takeoff. Audit liveness alone can therefore suppress needed
discovery. Check existing assignments before enabling automatic publication.

## Due retry, 15:27–15:31 CET

The same state directory accumulated four new observations, all for Monte
Cucco. The shared HTTPS URL passed the webcam judge on retry, so no webcam
search ran. Both station links failed again. The worker marked the station
for stale review and ran exactly one search. Of three candidates, only
[the Meteorieti station](https://www.meteorieti.it/stazione/n6y3dm5c)
passed. It showed recent measurements and the right name, but no confirmed
coordinates or visible wind reading in the capture. Hold for review.
Another immediate pass selected zero jobs. No links were replaced.

## Reproduction

Follow the supervised maintenance instructions in the README. Export sites
3, 11, 38, 77, 85, 93, 156 and 185 with repeated `--site` options. Use a
fresh state directory for the first pass, then reuse it for the immediate
rerun and the due retry. Results depend on time of day, search ranking,
website availability and the model. Screenshots, logs and SQLite state
remain local under `outputs/maintenance/`.

## Saved-link location upgrade, 29 December 2026

A copy of the previous SQLite history and the same eight-site snapshot
were used for an isolated pass. Five previously live URL and feature pairs
lacked stored evidence and were captured again. The three prior negatives
kept their due times. Fanas and Monte Cucco webcams now returned a first
negative and went to retry. The Żar and Kozákov station links matched.
Żar had two fresh named measurement panels, although instrument coordinate
attribution was uncertain.

The Planfait page passed liveness. The location judge identified a
different place and the attribution judge classified it as a directory.
The original review rule suppressed a search. After adjusting the rule to
queue explicitly wrong-place directories, a replay reused the same three
location verdicts and queued exactly one search. The saved URL remained
live and flagged for review. This case informed the rule change and is
not an independent accuracy test.

All three Col de La Forclaz results passed liveness at capture time.

| Page | Automated location | Manual observation |
| --- | --- | --- |
| [RD42](https://cols-en-direct.fr/bornes/col-de-la-forclaz/) | Review | Road camera with no clear view of the launch. |
| [La Pricaz takeoff view](https://www.chaletlapricaz.com/webcam-parapente-annecy/) | Other | Strongest lead. Caption identifies a paragliding takeoff and the image shows a slope. Confirm the exact launch. |
| [La Pricaz panorama](https://www.chaletlapricaz.com/webcam-lac-annecy/) | Match | Camera at the pass looking across the lake. The view does not establish takeoff coverage. |

The distinction between the camera location and its viewing direction
still needs human judgment. Keep all candidates visible during review.
An immediate rerun selected zero searches and recorded no new observations.
