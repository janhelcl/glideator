# Discovery speed, 27 December 2026

The [earlier measurements](eval-vision.md) showed two avoidable costs.
The agent tried to convert a PDF and repeatedly waited on a tandem site.
I tested whether giving Qwen concrete Browser Use actions could reduce
the number of turns needed to inspect useful pages.

Each run started from the launch name and country alone. The driver was
local Qwen 4 35B A3B with Browser Use 1.0.12, vision on, headed Chromium,
one launch at a time and one attempt per launch. The search and inspection
ran in the same browser session. I used the same two sites to compare the
following prompts.

* **Compact** gave Qwen a URL with the localized query already encoded,
  an example that reads search titles and URLs together, and a suggested
  limit of three sources and five steps. The agent read page text and
  links immediately after navigation.
* **Ready** added a wait for result links and a reusable page reader.
  It waits up to eight seconds for document loading after navigation,
  then reads the main content and relevant navigation links. Qwen can
  call it for two sources sequentially in a single turn.
* **Control** used the committed prompt from `6928514` in reverse site
  order. It included instructions to skip downloads and prefer club pages.

The [run log](eval-discovery.csv) includes returned URLs and the earlier
pilot under `initial` and `repeat`. Wall time includes Browser Use review
and shutdown. Token counts include cached inputs. Search rankings, page
speed, and model queueing can vary across visits. A single run per site
and prompt is insufficient to estimate a stable speedup.

## Results

| Launch | Prompt | Wall time | Steps | Tokens | Known hosts | Exact URLs |
|---|---|---:|---:|---:|---:|---:|
| Brauneck | Control | 342 s | 26 | 359,754 | 2/3 | 2 |
| Brauneck | Compact | 117 s | 21 | 220,307 | 3/3 | 2 |
| Brauneck | Ready | 136 s | 9 | 68,742 | 2/3 | 1 |
| Peña Negra | Control | 91 s | 10 | 87,885 | 2/3 | 1 |
| Peña Negra | Compact | 70 s | 7 | 64,119 | 2/3 | 1 |
| Peña Negra | Ready | 70 s | 7 | 60,898 | 2/3 | 1 |

Across both launches the control took 433 seconds, compact took 187
and ready took 206. Ready used 16 steps in total against the control's
36 and compact's 28. No variant met the five-step target on either launch.

## Reading the results

Host overlap alone misses an important distinction. On Brauneck the
compact run visited the club rules but returned the homepage. On Peña
Negra the saved FlyPiedrahita homepage is less useful than the operator's
[launch guide](https://flypiedrahita.com/flypiedrahita/flyingTakeOffs).
Check the returned page before interpreting a changed URL as a miss.

In the compact Brauneck trace, the first club read had an empty title
and no text or links. Later the title appeared while the body remained
empty. Qwen spent five more steps on the homepage before opening the
rules. The browser navigation helper can return before the document has
a body. In the ready run a single action read both the club homepage and
the lift operator page, including a working link to the club rules.

The school then stalled even after the eight-second load wait. Qwen
retried navigation and hit a separate 20-second browser timeout. The
ready run consequently missed the school. On Peña Negra, both variants
returned FlyPiedrahita's detailed launch page. Compact included a community
blog from the old export. I found no evidence that the author was a local
operator. Ready returned the [Vecparapente page](https://www.vecparapente.com/parapente-aacutevila-piedrahita.html)
with access from Puerto de Peña Negra and a description of the landing in
town. The browser's own review passed all four experimental runs.

The control returned FlyPiedrahita, the community blog and a regional
social portal on Peña Negra. On Brauneck it recovered the club rules and
lift page. The school only rendered navigation and footer content, even
after a reload. Further browsing found a [local tandem operator’s guide](https://www.paragliding-lenggries.de/fluggebiet_brauneck.html)
covering four launch areas. This took several recovery attempts after a
navigation timeout. That host was absent from the reference set.

I kept the control as the live default. Both alternatives lost the direct
club rules link, and the control's extra search found a useful guide.
For a larger test I would use the ready reader, prefer a visited rules
page over the homepage and keep tandem operators eligible when they
publish a launch guide. Score operator eligibility and page usefulness
independently of historical overlap and the model's own review.

## Reproduction

Run from the Ground Crew directory with the local Qwen server available.
Use a fresh output filename for each invocation.

```bash
poetry run python -m ground_crew.eval_browser 68 223 --strategy compact --results compact.jsonl
poetry run python -m ground_crew.eval_browser 68 223 --strategy ready --results ready.jsonl
poetry run python -m ground_crew.eval_browser 223 68 --strategy control --results control.jsonl
```
