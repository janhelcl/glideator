# Launch identity pilot

28 December 2026. Can a single page support the claim that it describes
the requested launch? This check is independent of [discovery](eval-wide.md),
local operator eligibility and the two live resource judges.

## Method

I used all 31 distinct URLs from the earlier discovery review. I fixed
[the expected decisions](identity-cases.csv) before model scoring. The
identity task accepts a national association page if it gives specific
information about the launch. This changes the Skrzyczne association
guide from a negative in the operator review to a positive here.

I recaptured the URLs serially in headed Chromium. Each successful capture
includes rendered text and a screenshot. There are eleven additional
checks using the same evidence with a different target in the same
country. These include asking for Azinha on the Azinha page and asking
for Černá hora on a Kozákov weather page that also advertises tandem
flights at Černá hora. These pairs reuse pages and must be reported
separately from the original sample.

The baseline checks for the normalized target phrase in the text, ignoring
case, combining accents and punctuation between words. The visual check
additionally requires Qwen to identify concrete site information. It
receives only target names, country, text and a 640×960 or smaller preview.
No URL, reference label, host list, other pages or browsing tools are
passed to Qwen. No aliases were supplied in this batch.

Only `match` accepts a candidate. `unknown` withholds acceptance and
should go to review. `other` indicates a different site. Neither
establishes that a link is stale. Capture and model errors require retry
and are reported separately. An expected positive means the page was useful
in the discovery trace. A fresh capture can lose evidence behind a consent
dialog or an unloaded section.

## Reproduction

Run from the Ground Crew directory with Chromium, the local Qwen vision
endpoint and a display. Use new output paths for each run.

```bash
poetry run python -m ground_crew.eval_identity outputs/eval/site-check \
  outputs/identity-cases.csv first.csv --capture
poetry run python -m ground_crew.eval_identity outputs/eval/site-check \
  outputs/identity-cases.csv replay.csv
```

The first command collects one page per URL. The second scores the same
saved screenshots and text again. Original captures are local artifacts.
The `aliases` column accepts verified alternate names separated by `|`.

## Results on discovery pages

[Individual decisions](eval-identity.csv) include a `mentioned` column
for the name-only baseline. The first 31 rows are the discovery pages.
One municipal page for Meduno timed out during capture. The remaining
30 pages contained 26 expected positives and four negatives.

| Rule | Accepted useful pages | Accepted negatives | Missed positives | Correct acceptance decisions |
|---|---:|---:|---:|---:|
| Name in text | 26/26 | 2/4 | 0 | 28/30 |
| Name and visual judgment | 24/26 | 0/4 | 2 | 28/30 |

Median model decision time was 8.5 seconds, excluding capture. The
visual check withheld acceptance for the Donovaly tandem promotion
and the list of Hungarian mountains mentioning Csobánc. It missed
two Castejón de Sos pages. The shuttle tariff was classified as
`other` and the school's event account as `unknown`. Treating either
as a final rejection would lose real access information.

Both rules excluded the Azinha guide when the target was Linhares.
Qwen returned `other` for that request and `match` for Azinha on the
identical page. It also accepted both pages that actually described
Linhares. This case by itself does not establish a benefit from vision.

## Paired targets

On the same eleven captures under alternate target names, Qwen accepted
Azinha and returned `other` for all ten wrong targets. The phrase baseline
scored 8/11. It accepted Černá hora in a tandem offer, Feltre in a list of
teaching locations and Kobala as a named alternative to Lijak. None
supplied the requested launch details. Seven wrong targets had no name
mention at all. The paired set is a diagnostic challenge with deliberately
chosen negatives and does not estimate a production error rate.

## Follow-up checks

The [Meduno retry](eval-identity-retry.csv) loaded and returned a match.
The timeout remains recorded in the first batch.

I read takeoff names from `source.spots` for the two site IDs and ran
a [seven-page replay](eval-identity-aliases.csv) with the [additional
names](identity-aliases.csv). Rials and Pedras Blancas belong to site 225
in the database. The shuttle page names both. The school account names
Rials. Qwen accepted all four Castejón de Sos pages, including the two
previous misses. With the recorded name Sierra de Estrela for site 240,
both Linhares pages still passed and Azinha remained excluded. This was
a targeted follow-up after observing errors. The model was also invoked
again, so the change cannot be attributed solely to the added names.

Keep this check in review mode. A site's linked takeoffs can cover a
wider area than a single launch. A regional name can make a poor alias.
Use only verified names for the intended scope. A direct image with no
rendered text cannot qualify by itself. The check is intended for the
discovered page that connects a resource to a site. It does not verify
the location of a particular camera or sensor on a multi-site page.
