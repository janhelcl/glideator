# Jina query validation · 26 December 2026

## Design

We used [the original pilot](eval-jina.md) for query selection. For each of its 26
launches we kept the original query (launch name plus the local paragliding term)
and tried three additions. The first targeted local clubs, the second used local
takeoff and rules terminology and the third used the name plus “paragliding” in
English. Each request used the same country hint. Identical queries ran once.
No query contained a historical URL or operator name from the labels.

We selected the addition with the highest mean recall per launch after Ground Crew
merged the results. Recall counts the share of distinct known hosts recovered
for a launch. Top-five recall breaks ties. A second query can only add to the
full set of hosts, so we also check how often it recovers a previously missed
launch, how the first five ranks change and how the second query performs alone.

Before scoring any new launch we fixed the validation sample. We removed every
launch from prior pilots, then sampled in country rounds with seed 20261226.
We rejected repeated launch names and reference hosts, both against the pilots
and within the holdout. Host matching ignores www and retains other subdomains.
The sample represents 60 distinct launches across ten countries. It does not
estimate country-specific success rates or the production traffic mix.

We compare the same launches using the same baseline responses. The intervals
below use 5,000 paired bootstrap resamples within countries, with each launch
weighted equally. They describe variation across these launches given the country
counts. They do not capture changes in search rankings between runs. Historical
references are incomplete and may favor familiar operators. The evaluation stops
before model selection and page visits.

## Selection on 26 pilot launches

| Queries | Requests | Launches matched | Known hosts out of 93 | Mean recall | Top-five recall |
|---|---:|---:|---:|---:|---:|
| Local term | 26 | 22 | 52 | 55.7% | 47.2% |
| Club | 26 | 21 | 48 | 49.6% | 41.3% |
| Takeoff and rules | 26 | 19 | 38 | 38.2% | 31.0% |
| English | 26 | 20 | 39 | 46.4% | 43.0% |
| Local + club | 52 | 23 | 60 | 64.1% | 42.7% |
| Local + takeoff and rules | 52 | 22 | 57 | 60.5% | 38.5% |
| Local + English | 48 | 23 | 56 | 62.8% | 50.1% |

We froze local + club before scoring the holdout. English had the best top-five
recall on the pilot but the primary metric favored club. The holdout tests only
the selected pair and its two components.

## Results on 60 unseen launches

| Queries | Requests | Launches matched | Known hosts out of 155 | Mean recall | Top-five recall |
|---|---:|---:|---:|---:|---:|
| Local term | 60 | 48 | 80 | 57.8% | 52.1% |
| Club | 60 | 51 | 87 | 59.0% | 55.5% |
| Local + club | 120 | 54 | 97 | 68.9% | 56.5% |

The pair raised mean recall by 11.1 percentage points (95% interval +5.9 to
+16.9). It found additional known hosts at 13 launches, including six with no
baseline match. Top-five recall rose by 4.4 points (+0.2 to +9.4), improving
at seven launches and falling at two. Club alone gained 1.3 points of full
recall over the baseline (−7.5 to +9.9). That is too uncertain to justify
replacing the single query.

| Country | Launches | Matched with local term | Matched with pair |
|---|---:|---:|---:|
| AT | 10 | 8 | 9 |
| CH | 9 | 8 | 9 |
| CZ | 3 | 3 | 3 |
| DE | 2 | 1 | 2 |
| ES | 10 | 5 | 8 |
| FR | 10 | 10 | 10 |
| HU | 3 | 3 | 3 |
| IT | 9 | 7 | 7 |
| PL | 1 | 1 | 1 |
| SK | 3 | 2 | 2 |

See [counts by launch](jina-validation.csv). The only unused launches in Slovenia
and Portugal shared pilot hosts. In a separate check, both strategies matched
both launches and recovered five of eight hosts. Romania had no unused labels.

The pair costs 20,000 Jina tokens per launch and gives the shortlist model an
average of 11.15 distinct hosts, up from 7.60. Use it when coverage warrants the
additional cost. We reused 26 pilot responses and spent 1,980,000 new tokens
on 74 tuning and 124 validation requests including the two extra launches.
We replayed all 62 validation cases through production discovery and verified
that every query and merged ranking matched the evaluation.
