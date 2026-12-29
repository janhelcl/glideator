# Direct browser search for missing cameras and stations

28 December 2026. **Use direct search as a supervised fallback for stations.**
It added 14 station and three webcam pairs after manual review. Cumulative
coverage rose from 14 to 31 of 60 launch and resource pairs, from 10 to 22
of 30 launches with any coverage, and from four to nine with both types.
Twelve additions filled a feature with no URL in the historical export.
These counts combine separate visits and include three station matches and
one camera that the original automated checks missed.

## Design

The [earlier run](eval-recovery.md) left 46 gaps across 26 launches.
A single headed Browser Use 1.0.12 agent with local Qwen vision searched
DuckDuckGo with Seznam as fallback for each gap. Inputs were name, country,
aliases and localized terms. No saved URL or host was provided. Browser
navigation was restricted to the search engines. Result selection used
search pages alone. The evaluator did not independently verify that every
URL appeared in a result. The browser allowlist does not isolate Python.

Each search had 12 steps and 240 seconds. We checked up to three returned
URLs sequentially, including lower ranks after a positive. Each binary
vision judge received one page. Live results went to the location judge
on the same capture. One interrupted search restarted from the last
checkpoint. Wall times sum completed stages and exclude interrupted work.
This is incremental yield on selected gaps. The original source discovery
also served other goals such as finding fees, rules and access information.

| Feature | Gaps | Searches with URLs | URLs | Live | Capture or judge errors | Confirmed URLs among live | New pairs before replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Station | 22 | 19 | 55 | 22 | 5 | 21 | 14 |
| Webcam | 24 | 24 | 70 | 16 | 2 | 3 | 2 |

The [results](direct-results.csv) include two failed searches and one
successful empty search. Search took 2,759 seconds. Initial checks including
location took 2,675 seconds. The two replays added 491 and 1,444 seconds.
None of the 25 confirmed URLs exactly matched an exported URL for the same
site and feature. Some pages share one instrument, such as three pages for
Csobánc station 606. Count each site and feature once.

## What required review

[Manual labels](direct-review.csv) cover all initial live verdicts and
both additional full-resolution positives. Review used text and screenshots
and was unblinded. A yes requires a fresh resource associated with the named
site or trusted alias. A named local station can be in the valley, as at
Bassano. This benchmark does not establish that its wind represents takeoff
conditions. Camera directories need an identifiable relevant frame.
Road-only views, unresolved players and uncertain ages do not add coverage.
The other negatives were not exhaustively labeled, so recall is unknown.

| Location check on initial live results | Confirmed matches | Wrong matches | Uncertain matches |
| --- | ---: | ---: | ---: |
| Original station | 18 | 0 | 0 |
| Original webcam | 3 | 8 | 3 |
| Stricter station | 18 | 0 | 0 |
| Stricter webcam | 3 | 5 | 2 |

Both checks retained 11 distinct station pairs and two camera pairs among
confirmed matches. Both missed Bassano's screenshot-only station heading,
the hyphenated Hármashatár-hegy alias and Montmin décollage. The latter's
reported coordinates (45.8139, 6.2467) are about 36 m from the Col de La
Forclaz takeoff (45.814184, 6.246918) in the local spots table.

The stricter prompt was designed after the first eight searches. On
the remaining 28 live captures it accepted 15 confirmed, three wrong and
two uncertain links. Only a single replay was run. Nearby directories
and road images still produced errors. Keep webcam matches under review.

A spot check found a missed timestamp on the Forclaz launch webcam.
Replaying all 52 negative camera captures with a 1200×1800 preview instead
of 640×960 changed two verdicts. The Forclaz image showed the launch at
19:44:59 during a 19:45 visit. The Pegalajar page listed a camera 60 km
away. The extra positives received manual review only. The replay includes
the case that motivated it and cannot separate resolution from model
variability. Consider a separate daytime evaluation before changing defaults.
