# Jina Search pilot · 26 December 2026

One Jina query found a known domain for 22 of 26 launches across 13 countries.
All 22 had a match in the first five results. Jina added eight launches to the
[browser pilot](eval-international.md), including both Swiss and both Italian sites.
Browser results added five domain matches, including two at Straník.

| Search | Launches with a match | Launch and domain pairs | Mean recall per launch |
|---|---:|---:|---:|
| Browser, first query | 13/26 | 22/93 | 25.2% |
| Browser, all three queries | 15/26 | 26/93 | 28.5% |
| Jina, first query | 22/26 | 52/93 | 55.7% |
| Jina and all saved browser results | 23/26 | 57/93 | 63.4% |

Jina received the same first localized query as the browser and the launch country
as a region hint. The 26 live requests returned 5–10 results each and consumed
260,000 Jina tokens. We requested snippets only. Replaying the saved responses
through Ground Crew preserved every Jina match. The combined row uses an offline
merge. Seznam supplied every browser match because Google showed a challenge,
DuckDuckGo timed out and Bing mostly returned unrelated results.

Recall is the fraction of a launch’s known domains found, averaged equally across
launches. The reference lists are incomplete. Bunloc, Clopotiva and Csolnok each
have just one reference domain and neither approach found it. Other results may
still be useful. This pilot measured discovery only. It did not run a model or
check pages for current flying rules.

## Known domains found per launch

The last column gives the position of the first known domain in Jina’s original results.

| Country | Launch | Known | Browser first | Browser all | Jina | Combined | First Jina match |
|---|---|---:|---:|---:|---:|---:|---:|
| AT | Bischling | 3 | 3 | 3 | 3 | 3 | 3 |
| AT | Emberger Alm | 3 | 3 | 3 | 2 | 3 | 1 |
| CH | Fiesch | 2 | 0 | 0 | 2 | 2 | 1 |
| CH | Weissenstein | 2 | 0 | 0 | 2 | 2 | 1 |
| CZ | Jeviněves | 1 | 0 | 0 | 1 | 1 | 4 |
| CZ | Raná | 2 | 1 | 1 | 1 | 1 | 1 |
| DE | Brauneck | 3 | 2 | 2 | 3 | 3 | 1 |
| DE | Wallberg | 12 | 3 | 3 | 5 | 5 | 1 |
| ES | Castejón de Sos | 8 | 1 | 2 | 4 | 4 | 1 |
| ES | Peña Negra | 3 | 1 | 1 | 2 | 2 | 2 |
| FR | Col de La Forclaz | 4 | 0 | 1 | 2 | 2 | 1 |
| FR | Saint Hilaire | 8 | 2 | 2 | 4 | 4 | 1 |
| HU | Csolnok | 1 | 0 | 0 | 0 | 0 | — |
| HU | Óbuda | 3 | 0 | 0 | 1 | 1 | 1 |
| IT | Bassano | 4 | 0 | 0 | 2 | 2 | 3 |
| IT | Cornizzolo | 2 | 0 | 0 | 1 | 1 | 1 |
| PL | Skrzyczne | 4 | 1 | 1 | 2 | 2 | 2 |
| PL | Żar | 6 | 0 | 1 | 3 | 4 | 1 |
| PT | Larouco | 2 | 1 | 1 | 1 | 2 | 5 |
| PT | Linhares | 3 | 1 | 1 | 2 | 2 | 1 |
| RO | Bunloc | 1 | 0 | 0 | 0 | 0 | — |
| RO | Clopotiva | 1 | 0 | 0 | 0 | 0 | — |
| SI | Kobala | 3 | 1 | 2 | 3 | 3 | 1 |
| SI | Lijak | 3 | 0 | 0 | 2 | 2 | 1 |
| SK | Donovaly | 7 | 0 | 0 | 4 | 4 | 1 |
| SK | Straník | 2 | 2 | 2 | 0 | 2 | — |
