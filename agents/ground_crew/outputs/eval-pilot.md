# Ground Crew discovery evaluation

Reference domains come from historical site resources. Other picks need review.
Only sites with a completed shortlist for every model enter the comparison.

## Pilot on 26 December 2026

Each query ran in a fresh Chromium session. The three models saw identical titles,
URLs and snippets for each site. This measures shortlisting before page visits.
The timing excludes search. The SDK supplied a price estimate for Luna only.

Seznam surfaced a historical host on eight of twelve sites. Every model put one
of those hosts first on all eight. The other four need further search or review.
For Doubrava the [club launch page](https://pgplzen.cz/startoviste/doubrava/)
was result 16. For Čerťák the first club result was sixth and all three models
selected another page on the same host at rank 15 first.

DuckDuckGo timed out waiting for result links on the initial six sites. Those
attempts are excluded from the table. The sample includes nine Czech sites,
one Slovak site and two Austrian sites. This limits conclusions about search
quality outside Czechia.

## Seznam

12/12 inputs available. 12 sites scored across models.

- Mean reference recall (top 5) 45.8%
- Mean reference recall (top 10) 54.2%
- Mean reference recall (all returned) 62.5%

| Site | Results | First reference rank |
|---|---:|---:|
| Raná | 20 | 2 |
| Jeviněves | 6 | missing |
| Čerťák | 20 | 6 |
| Orešany | 20 | 3 |
| Schöckl | 20 | missing |
| Bezau | 20 | missing |
| Černá hora | 20 | 2 |
| Svatobor | 20 | 1 |
| Skalka | 19 | missing |
| Doubrava | 20 | 16 |
| Srbce | 20 | 1 |
| Rašovka | 6 | 2 |

| Model | First pick hit | Any hit | Mean recall | Recall of available references | Other picks | Mean seconds |
|---|---:|---:|---:|---:|---:|---:|
| openai:gpt-6-luna | 8/12 | 8/12 | 62.5% | 100.0% | 15 | 1.6 |
| openai:gpt-6.2-sol | 8/12 | 8/12 | 62.5% | 100.0% | 12 | 2.1 |
| qwen | 8/12 | 8/12 | 62.5% | 100.0% | 7 | 6.2 |

| Model | Total tokens | Estimated model cost (USD) |
|---|---:|---:|
| openai:gpt-6-luna | 25,756 | 0.003822 |
| openai:gpt-6.2-sol | 25,030 | unknown |
| qwen | 32,108 | unknown |

### Raná (CZ)

Reference hosts rana-paragliding.cz, goparagliding.cz

- openai:gpt-6-luna — rana-paragliding.cz, rana-paragliding.cz, firmy.cz?, rana-paragliding.cz, paragliding-mapa.cz?
- openai:gpt-6.2-sol — rana-paragliding.cz, rana-paragliding.cz, rana-paragliding.cz, zakladni-skola-letani.cz?, altopara.cz?
- qwen — rana-paragliding.cz, rana-paragliding.cz, idatabaze.cz?, rana-paragliding.cz, rana-paragliding.cz

### Jeviněves (CZ)

Reference hosts jevinka.wz.cz

- openai:gpt-6-luna — none
- openai:gpt-6.2-sol — none
- qwen — none

### Čerťák (CZ)

Reference hosts pgkrupka.cz

- openai:gpt-6-luna — pgkrupka.cz, paragliding-mapa.cz?, paragliding-mapa.cz?, pgkrupka.cz
- openai:gpt-6.2-sol — pgkrupka.cz
- qwen — pgkrupka.cz, pgkrupka.cz, orlovesportu.cz?, pgkrupka.cz

### Orešany (SK)

Reference hosts pgoresany.estranky.cz

- openai:gpt-6-luna — pgoresany.estranky.cz
- openai:gpt-6.2-sol — pgoresany.estranky.cz
- qwen — pgoresany.estranky.cz

### Schöckl (AT)

Reference hosts holding-graz.at, flugschule-steiermark.at, paragleitclub-steiermark.at

- openai:gpt-6-luna — none
- openai:gpt-6.2-sol — none
- qwen — none

### Bezau (AT)

Reference hosts dgf-fn.de

- openai:gpt-6-luna — gsv-staufen.at?, gleitschirmschule.at?
- openai:gpt-6.2-sol — gsv-staufen.at?, gleitschirmschule.at?
- qwen — gleitschirmschule.at?, gsv-staufen.at?, gleitschirmschule.at?

### Černá hora (CZ)

Reference hosts pgcernahora.cz

- openai:gpt-6-luna — pgcernahora.cz, janskelazne.cz?, mapy.com?, krkonose.eu?
- openai:gpt-6.2-sol — pgcernahora.cz, janskelazne.cz?, krkonose.eu?, elspeedo.cz?
- qwen — pgcernahora.cz, alaskandogs.cz?

### Svatobor (CZ)

Reference hosts pgsumava.cz

- openai:gpt-6-luna — pgsumava.cz, pgsumava.cz, mapy.com?
- openai:gpt-6.2-sol — pgsumava.cz, pgsumava.cz
- qwen — pgsumava.cz, pgsumava.cz

### Skalka (CZ)

Reference hosts blk-pg.cz, pghnizdo.cz

- openai:gpt-6-luna — tandempiloti.cz?, beskydy.cz?, mapy.com?
- openai:gpt-6.2-sol — tandempiloti.cz?, paragliding-beskydy.cz?, beskydy.cz?
- qwen — tandempiloti.cz?

### Doubrava (CZ)

Reference hosts pgplzen.cz

- openai:gpt-6-luna — pgplzen.cz
- openai:gpt-6.2-sol — pgplzen.cz, paragliding-mapa.cz?
- qwen — pgplzen.cz

### Srbce (CZ)

Reference hosts paragliding-srbce.cz

- openai:gpt-6-luna — paragliding-srbce.cz, mapy.com?
- openai:gpt-6.2-sol — paragliding-srbce.cz
- qwen — paragliding-srbce.cz

### Rašovka (CZ)

Reference hosts pgbaraka.cz

- openai:gpt-6-luna — pgbaraka.cz, mapy.com?
- openai:gpt-6.2-sol — pgbaraka.cz, old.pgbaraka.cz?
- qwen — pgbaraka.cz

A question mark marks an unjudged host.
