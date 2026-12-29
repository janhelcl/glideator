# Location evidence from coordinates

28 December 2026. **Keep the check advisory.** Among 56 saved captures,
five supplied usable resource coordinates. The check flagged one missed
station for review. Separate directory and traffic rules flagged seven
incorrect webcam matches. The liveness judges stayed unchanged.

## Procedure

Qwen vision received the requested feature, rendered text and a screenshot.
It saw no expected launch coordinates, trusted aliases or prior verdict.
It classified the resource and quoted the decimal coordinate pair attached
to it. Python required a single pair in rendered text with at least three
decimal places, matching the quote apart from spaces and case. This excludes
image-only evidence, ambiguous pairs and incomplete coordinates. The pass
location on a road camera page and the launch coordinates on a club page
with an embedded station were both left out.

For each verified pair, Python computed the shortest great-circle distance
to a recorded takeoff or landing for that site. Elevation differences use
resource altitude minus spot altitude where both were explicit. Reported
distances are approximate because the published coordinates may be rounded.
The nearest spot need not be the best elevation match.

| Resource | Nearest spot | Distance | Elevation difference | Effect |
| --- | --- | ---: | ---: | --- |
| Javorový camera | Javorový | 20 m | unavailable | Supports match |
| Montmin station | Col de La Forclaz | 36 m | −14 m | Review name conflict |
| Millau station | Puncho d'Agast | 71 m | +23 m | Supports match |
| Amisbühl station | Beatenberg | 112 m | −6 m | Supports match |
| Gréolières station | Gréolières | 843 m | +318 m | Retain visual verdict with context |

Under 500 m, a conflict goes to review. From 500 m through 3 km the
existing judgment stands with the distance and available elevation difference.
Beyond 3 km the evidence requires review, allowing for cameras pointed at
a launch from afar. No verified pair exercised this last branch outside
unit tests. Missing coordinates preserve the existing verdict unless a
separate webcam warning applies. No distance alone authorizes a match.
Elevation is descriptive. A station associated with a site may measure
conditions at a substantially different altitude.

## Comparison

The [results](geography.csv) cover 38 original live [direct-search
captures](eval-direct.md), two additional full-resolution positives without
a baseline location verdict, and 16 original [pipeline captures](eval-e2e.md).
The two rows with blank verdicts are excluded from the comparison.

| Previously matched links | Baseline | Still matched | Moved to review |
| --- | ---: | ---: | ---: |
| Manually confirmed | 35 | 35 | 0 |
| Incorrect | 8 | 1 | 7 |
| Uncertain | 3 | 2 | 1 |

Five webcam directories listed cameras by distance, including the closest
listed Meduno result at 10.1 km. These distances refer to the directory's
own center. The English directory pattern sent four incorrect links and
one uncertain link to review. The visual traffic classification sent three
other incorrect links to review. The black Verbier player remained a false
positive. All 16 earlier pipeline decisions were unchanged.

A fresh single-page check of the Montmin FFVL station also returned live,
with the name verdict other and the coordinate conflict flagged for review.
This adds no new manually confirmed coverage. The rules were developed on
known examples. The replay took about 655 seconds of additional model time.
Test unseen providers and independently located instruments before using
these results to change saved links.
