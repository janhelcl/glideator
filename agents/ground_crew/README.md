# Ground Crew CLI

Utilities for ingesting and managing candidate retrieval and validation runs.

## Supervised resource maintenance

Use this path to stage changes for review. The snapshot command reads
Glideator data. The worker writes only its own local state, evidence and
optional event log. Neither command changes published resources.

### 1. Export a trusted snapshot

Run with the database configuration on the trusted host. Omit the site
options to include the full catalog, including launches with no runs.

```bash
poetry run ground-crew resource-snapshot outputs/maintenance/sites.json --site 25 --site 46
```

When the backend serves its packaged JSON, pass
`--resources ../../backend/app/data/site_resources.json` to `resource-snapshot`
or supply the active custom export. This reads the launch catalog and spots
from PostgreSQL and the links from the supplied file. Without this option,
links come from the extraction tables. A fresh database export alone omits
any changes staged only in JSON.

Refresh the snapshot before each pass. It contains site metadata, takeoff
and landing coordinates and the current resource URLs. The input is separate
from the older site resources export, which can omit unsearched sites.

### 2. Run a pass

Run on a dedicated Linux machine as a non-root user with local Docker,
persistent state storage and the local vision model `qwen4-35b-a3b-local`
on `127.0.0.1:11435/v1`. Use the default Qwen settings for the host judges.
Build from a clean, trusted Poetry environment on Ubuntu 24.04 x86-64 with
Python 3.12. The build copies installed packages and Playwright Chromium
into a local image. Rebuild after code or dependency changes.

```bash
poetry install
poetry run playwright install chromium
worker/build
poetry run ground-crew maintain outputs/maintenance/sites.json --isolated \
  --state outputs/maintenance/state --events outputs/maintenance/events.jsonl
```

With `--isolated`, each search and each capture gets a fresh read-only
container with its own Xvfb display, temporary storage and loopback network.
Only a directory of relay sockets is mounted. Search receives a name, country,
aliases, feature and query. Its relays allow DuckDuckGo and Seznam search
hosts and local Qwen chat completions. Capture receives one URL and has
only the web relay. The host resolves destinations and connects to public
IPv4 addresses on TCP ports 80 and 443. This also applies to redirects and
embedded resources. IPv6-only sites and pages requiring other ports can fail.
The host owns the history, evidence, queue and tool-free vision judges.

Browser Use can run model-generated Python. Chromium runs without its own
sandbox inside Docker. Keep this machine separate from sensitive networks
and secrets. The relay restricts destinations, but cannot inspect HTTPS
traffic or prevent all abuse of public services. Treat worker output and
logs as untrusted. A failed isolated action never retries in the host
browser. Omitting `--isolated` retains the local development browser path.

Run the real browser loopback denial test after building the image with
`GROUND_CREW_DOCKER_TEST=1 poetry run python -m unittest discover -s tests -p test_isolated.py`.
See [the isolated pilot](outputs/eval-isolated.md) for results and known limitations.

The default checks due links and queues work. To run at most one supervised
search in the pass, add `--discover 1`. Reuse the same state directory.
A file lock prevents concurrent workers in that directory. A partial
snapshot only runs jobs for its own sites. The limit applies to searches,
so start with a small snapshot to limit browser checks too.

* A live URL covers a feature only when the location check matches that
  launch. The binary judges still receive a single page and no target.
  Location and coordinate checks reuse its evidence for each launch.
  If every live URL clearly belongs elsewhere and no check is pending,
  `discover_mismatch` queues a search immediately. This includes directories
  explicitly identified with another place, which remain flagged for
  manual review. Ambiguity or conflicting
  coordinates give `review_location`. A technical error retries after two
  hours. One matching live URL suffices for coverage.
* On upgrade, previously live links without saved evidence are recaptured
  once. A change to the launch name, country, aliases or spots triggers
  a fresh location verdict using the current capture. The standalone
  `audit_links` script continues to check liveness only.
* An empty URL list queues discovery immediately. A negative or a technical
  failure is due again after two hours. All links must have two consecutive
  due negatives before stale discovery. A technical failure interrupts that
  sequence. A recovered link cancels pending discovery for the feature.
* Searches run sequentially, earliest due first. Ties favor stale resources
  and then stations. The search gets no saved URLs. The worker checks up
  to three new results. Without a location match it can also verify one
  page already saved for the other feature at the same site.
* Failed searches retry after two hours, completed searches without a live
  result after a day, and searches with live candidates after seven days.
  These are pilot defaults. Changes to the saved URL set reset the search
  delay. The worker exits after one pass and installs no scheduler.

### 3. Review evidence

The JSONL event file separates audit, queue and search records from browser
logs. Each search ID identifies a directory under `state/searches/`.
Read `report.json` and inspect the numbered screenshots and rendered page
records. A review result means at least one candidate passed liveness.
Check the resource label, timestamp and location before relying on it.
A location of `other`, `unknown` or `review` needs particular scrutiny.
A timeout or judge error is inconclusive. Keep these local artifacts private.

Audit records retain binary results under `checks`. The `locations` map
gives per-link verdicts and the observation ID. For a disputed assignment,
open `capture.jpg` and `capture.page` under the event's `evidence` path
relative to the state directory. A mismatch does not mark a URL stale
or change another launch's assignment.

SQLite stores observations, the latest live screenshot and page per URL
and feature, location results, pending jobs and completed reports.
After a crash, completed checks retain their due times. An interrupted search
may run again and leave an incomplete evidence directory. No automated
publication, deletion or cleanup is enabled.

### 4. Review and stage a backend release

Run on the trusted host with the complete active backend export. The review
command lists live candidates from the latest search for each open job
with local evidence captured in the last 24 hours. That window is a pilot
default. It does not extend the two-hour freshness test at capture time.

```bash
state=outputs/maintenance/state
poetry run ground-crew review-resources --state "$state" > outputs/maintenance/draft.json
```

Inspect `$state/searches/<search>/report.json`, `<rank>.jpg` and
`<rank>.page` for each candidate. Verify the destination, timestamps,
location and usefulness, especially when overriding a location verdict.
Copy only selected entries into a new JSON array in
`outputs/maintenance/approved.json`. Choose at most one per site and
feature. Fill in `reviewer` and `note`, and set `approved` to true.
Leave `replace` null to append a link, or set it to the exact URL from
`previous` to replace in place. Keep all other fields unchanged.
Preserve the approvals alongside the release. They are operator records,
not authentication. Limit write access to trusted reviewers.

```bash
poetry run ground-crew stage-resources ../../backend/app/data/site_resources.json \
  outputs/maintenance/approved.json outputs/maintenance/release.json --state "$state"
```

Staging checks the active job, candidate, evidence, URL destinations and
previous feature links. It creates a new file without overwriting an
existing release. It does not deploy, modify PostgreSQL or close jobs.
Check the diff before using the file as the next packaged export or via
`SITE_RESOURCES_JSON_PATH`. Retain the previous file for rollback. Use the
deployed file in the next snapshot so the audit sees the reviewed URLs.

### 5. Schedule supervised passes on Linux

The user timer refreshes a snapshot from the packaged resource export
and runs isolated maintenance once an hour. It has no approval or release
step. Set the database configuration in the project's private `.env` for
the snapshot subprocess. The maintenance subprocess gets a clean
environment with dotenv disabled. Docker and the local Qwen server must
already be available. Run `worker/build` before the first installation.

Use `--all` to refresh the entire catalog on each pass, including new
launches and sites without published links. To restrict the scope, replace
`--all` with space-separated site IDs. Reinstall to change scope,
the resource file or the per-pass search limit. The service uses the
current checkout and Poetry environment, so reinstall after moving them.

```bash
worker/install-timer --all
systemctl --user start --no-block ground-crew.service
systemctl --user list-timers ground-crew.timer
journalctl --user -u ground-crew.service -n 30
```

The default is two searches per pass. Set `GROUND_CREW_SEARCH_LIMIT=0`
during installation for audit only. Set `GROUND_CREW_RESOURCES` to an
absolute path during installation if the active backend serves a different
export. The search limit does not cap due
link checks. Full catalog audits can take several hours. While a pass is
active, systemd skips overlapping starts. The next hourly activation after
completion reuses saved observations and continues the discovery queue. There is no browser fallback when Docker is unavailable.

State lives in `$XDG_STATE_HOME/ground-crew` or
`~/.local/state/ground-crew`. Pass this path as `--state` to the review
and staging commands. Each run writes a private file under `events/`.
The snapshot, checks and searches run under a single schedule lock.
Failed snapshots and unavailable models stop the pass before any checks.
The next timer invocation tries again. Check the journal for failure or
completion, since an interrupted run may leave partial events. Review
disk usage periodically. Evidence and events are retained until removed.

The timer runs while the user manager is active. It catches up once after
a missed hour on login. It does not enable lingering or start the model.
Stop future runs with `systemctl --user disable --now ground-crew.timer`.
An active pass can finish independently.

## Browser Use 1.0 and model selection

Run `poetry install` in `agents/ground_crew`. Use a local installation of Chrome or Chromium.
Run `poetry run playwright install chromium` for the separate validation commands.

Live `candidate-run` now defaults to integrated browser search with local Qwen.
The investigator and both extractors use `--model`, then `GROUND_CREW_MODEL`
in the environment or local `.env`, then `qwen`. The two link judges use
local multimodal Qwen independently of cloud model settings.
In Python, pass the same selection to the constructor, e.g. `WebcamExtractorAgent(model="qwen")`.

| Selection | Configuration |
| --- | --- |
| `qwen` | Local multimodal Qwen 4 over OpenAI-compatible chat completions |
| `google:MODEL` | `GOOGLE_API_KEY` or `GEMINI_API_KEY` |
| `openai:MODEL` | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL` |
| `browser-use:MODEL` | `BROWSER_USE_API_KEY`, e.g. `browser-use:bu-4.0-mini` |

```bash
export GROUND_CREW_MODEL=qwen
poetry run ground-crew candidate-run --site-id 1 --output outputs/qwen-candidates.jsonl
poetry run ground-crew webcam-run --limit 1
poetry run ground-crew meteostation-run --limit 1 --model google:gemini-3.8-flash
```

The local service must already be running. `GROUND_CREW_QWEN_BASE_URL` defaults to
`http://127.0.0.1:11435/v1` and `GROUND_CREW_QWEN_MODEL` to `qwen4-35b-a3b-local`.
Set `GROUND_CREW_QWEN_API_KEY` only if the server requires authentication.
Both single-page judges require vision. Leave `GROUND_CREW_QWEN_VISION=true`
(the default). Only the discovery and extraction agents can run with it disabled.

Browser Use runs model-generated Python. Use an isolated environment with limited credentials
when visiting untrusted sites. A fresh headless browser profile does not isolate Python.
Set `ANONYMIZED_TELEMETRY=false` to disable Browser Use telemetry.

The existing tables and JSONL keys are unchanged. Usage totals include retries. Unavailable
prices and cost breakdowns are null. Failed feature extractions stay eligible for retry,
while successful negative results still record `found=false`. The JSONL loader skips failed runs.

Run offline tests with `poetry run python -m unittest discover -s tests`.

## Qwen discovery inside Browser Use

See the [visual checks and discovery results](outputs/eval-vision.md) and
[initial pilot](outputs/eval-browser-judges.md) for measurements and failure cases.
Run the following from `agents/ground_crew` with the local Qwen service and a display.
The browser mode combines search and investigation in one headed Chromium session.
Qwen starts with a localized DuckDuckGo query and can switch to Seznam. This skips
Jina and the separate shortlist. The existing candidate schema and replay path stay
available. Qwen extraction and candidate commands run headed and process rows serially.

```bash
export GROUND_CREW_MODEL=qwen ANONYMIZED_TELEMETRY=false
# Benchmark without the mart, one attempt per launch
poetry run python -m ground_crew.eval_browser 68 223 --results discovery.jsonl
# Optional experimental prompts, one attempt per site
poetry run python -m ground_crew.eval_browser 68 223 --strategy compact --results compact.jsonl
poetry run python -m ground_crew.eval_browser 68 223 --strategy ready --results ready.jsonl
# One launch from the mart
poetry run ground-crew candidate-run --site-id 60 -o outputs/eval/marsbach.jsonl
```

The benchmark supplies only the name and country. It reports elapsed time including
shutdown, step count, usage, host overlap and exact URL matches. A new page
on a known host is listed under `different_pages`. See the [discovery speed
comparison](outputs/eval-discovery.md) for the differences between the default
`control` and the experimental prompts. The optional
JSONL file separates the Browser Use review from the agent's completion flag.
The review uses the same model and can be wrong. Old hosts can be
stale and unseen hosts can be useful. Inspect the returned pages before interpreting
differences as mistakes. Browser Use runs generated Python with access to the local
environment. Run discovery in an isolated account without unrelated credentials.

See the [12-country discovery benchmark](outputs/eval-wide.md) for all 36 attempts,
manual page reviews and commands to repeat the comparison with equal budgets.

### End-to-end benchmark

The [30-site pipeline report](outputs/eval-e2e.md) covers discovery, URL
validation, launch identity, extraction, single-page freshness judgments
and manual location checks. It includes commands for a checkpointed run
without database writes. The ordinary discovery and extraction defaults
are unchanged.

### Launch identity pilot

```bash
poetry run ground-crew check-launch https://clubevertical.org/en/azinha/ Linhares PT
poetry run ground-crew check-launch https://clubevertical.org/en/azinha/ Azinha PT
```

This optional read-only check visits one page with no exploration. Supply a
launch name and country code. Repeat `--alias "alternate name"` only for
verified names of that launch. The output is one of three values.

* `match` requires a whole name or alias in the rendered text and a positive
  local Qwen judgment using that text and a screenshot.
* `other` indicates evidence for another flying site.
* `unknown` indicates insufficient evidence, including missing pages.

Capture and model errors exit unsuccessfully. A mention in a menu or a club
domain is insufficient. Names are case and accent insensitive. The pilot
does not verify coordinates, qualify the operator, or assess freshness.
Use the separate binary judges for live resources. No discovery, extraction
or audit decisions are changed by the pilot.

See the [identity evaluation](outputs/eval-identity.md) for replay instructions
and limitations.

### Single-page judges

```bash
poetry run ground-crew judge webcam https://www.rana-paragliding.cz/kamery/
poetry run ground-crew judge meteostation https://www.rana-paragliding.cz/sonda/
poetry run python -m ground_crew.audit_links outputs/site_resources.json --sites 1 3
```

Each judge prints `yes` or `no`. A browser or inference error exits unsuccessfully.
One Playwright navigation permits HTTP redirects and embedded content.
Visible camera images still loading after the initial three seconds share up
to five additional seconds before capture.
A tool-free Qwen call receives the capture time, visible text including frames and a
preview of the 1200×1800 screenshot. Station previews use 480×720 pixels
and camera previews use 640×960. For small camera images, the webcam judge
can also see one crop of that same screenshot. For pages without text we
trim uniform margins and preserve up to 800×720 pixels. If Qwen reads an
absolute frame timestamp, Python checks it against the capture clock.
Timestamps without an offset use the browser's Berlin offset. The judge cannot
click, search or navigate. The pilot requires evidence of a
measurement or image within two hours. An unverifiable resource gets `no`. Consent
overlays, content below the viewport, slow embeds and missing timestamps can cause
false negatives. No site identity or distance is checked.

The audit checks each distinct URL once and shares the capture across both judges.
It emits JSON for each site and feature. A single positive gives `covered`. With
no positive, a failed check gives `retry`, all negatives give `review_stale`, and
no URLs gives `discover_missing`. This pilot neither launches discovery automatically
nor writes to the database.

For a persistent local audit, run the same command again with the same history file.

```bash
mkdir -p outputs/eval
poetry run python -m ground_crew.audit_links outputs/site_resources.json --sites 1 3 \
  --history outputs/eval/links.sqlite
```

History mode appends observations by URL and feature, sharing liveness across
sites. Each invocation checks only due resources and emits current decisions for
all selected sites. `next_check_epoch` is the earliest due time in Unix seconds.
The pilot retries a first negative or a technical failure after two hours.
Two consecutive due negatives flag a link for review. A technical failure breaks
that sequence. Covered and review links are checked again after 24 hours.
Use one process per history file. The command exits after one pass. No timer,
automatic removal or rediscovery is installed. A live result still needs
separate geographic review.

### Repeat the extraction and location benchmarks

Run from the Ground Crew directory with the local Qwen endpoint and a headed
browser available. See [the recovery report](outputs/eval-recovery.md).
The first command uses the tracked attempt list, writes checkpoints under
`outputs/eval/recovery` and revisits negatives once. The second needs the original
local pipeline captures in `outputs/eval/e2e30/pages` to reproduce baseline scores.
Use a clean run directory for a fresh trial. Reusing the directory resumes it.

```bash
poetry run python -m ground_crew.eval_recovery
poetry run python -m ground_crew.eval_resource_locations
poetry run python -m ground_crew.eval_recovery_report
```

### Compare daytime and nighttime webcam checks

The [paired benchmark](outputs/eval-daylight.md) reuses the same 24 links.
The night window runs from 20:00 until 05:00 and the day window from
10:00 until 15:00, Berlin time. Run each pass once during its window with
a headed display, local Qwen and read-only access to the site metadata.
The full-resolution replay uses the saved screenshots without new visits.

```bash
poetry run python -m ground_crew.eval_daylight night
poetry run python -m ground_crew.eval_daylight day
poetry run python -m ground_crew.eval_daylight_full
poetry run python -m ground_crew.eval_daylight_report
```

These commands reuse checkpoints in `outputs/eval/daylight`. Preserve the
old directory separately before another trial. The report requires manual
labels in `outputs/daylight-review.csv` matching the new capture times.

### Check one live resource against a site

The experimental command reads site metadata from the configured database.
It captures the URL once, runs the existing binary judge and, for a live
result, adds [location evidence](outputs/eval-geography.md) from the same
capture. It prints JSON and makes no database writes.

```bash
poetry run ground-crew check-resource 185 meteostation 'http://www.balisemeteo.com/balise.php?idBalise=75'
```

A location of `review` flags a conflict, distance concern, nearby-camera
directory or traffic view. The ordinary `judge` command still prints only
yes or no. The audit and discovery defaults are unchanged.

To reproduce the benchmark with the original local captures, run
`poetry run python -m ground_crew.eval_geography` followed by
`poetry run python -m ground_crew.eval_geography_report`. The latter reads
current takeoff and landing coordinates, which can change over time.

### Search for missing resources directly

The [direct search experiment](outputs/eval-direct.md) uses saved coverage
decisions to select gaps. A headed Browser Use agent searches for each missing
resource type in the browser. Separate vision checks inspect up to three
destinations. Keep the runner isolated from secrets and production systems.
Browser domain restrictions alone do not sandbox generated Python.

```bash
poetry run python -m ground_crew.eval_direct
poetry run python -m ground_crew.eval_direct_replay
poetry run python -m ground_crew.eval_direct_full
poetry run python -m ground_crew.eval_direct_report
```

The first command resumes from `outputs/eval/direct`. The two replays use
the original captures for the stricter location prompt and larger webcam
preview respectively. The report joins the historical export and manual
labels from `outputs/direct-review.csv`. Review new captures independently
before scoring another run. A URL may serve different content over time.

### Benchmark the judges

```bash
poetry run python -m ground_crew.eval_judges outputs/eval/check1 --capture \
  https://www.rana-paragliding.cz/kamery/ https://www.rana-paragliding.cz/sonda/
# Inspect the numbered screenshots and text snapshots, then label before scoring.
poetry run python -m ground_crew.eval_judges outputs/eval/check1
# Save individual decisions from one judge
poetry run python -m ground_crew.eval_judges outputs/eval/check1 --feature meteostation \
  --results outputs/eval/check1/station.json
```

Use a new folder for each capture. In `labels.json` set each feature independently
to true, false or null (uncertain). Keep labels tied to those captures. Replay
uses their original clocks. Score both features on the same pages to test confusion
between weather and webcams. Capture failures and unknown labels are unscored.
Inference errors count against accuracy and positive recall. Mean decision time
excludes capture time, recorded separately in the labels file.

For a freshness test, add `--clock-test 0 2` to a single-feature scoring
command, substituting keys of labeled positives with absolute timestamps.
Each page is scored at capture and again with the reference clock advanced by
24 hours. Only a yes followed by a no passes. Exclude relative ages, time-only
overlays and playing video because the frozen evidence can remain ambiguous.

Run the browser navigation test with
`GROUND_CREW_BROWSER_TEST=1 poetry run python -m unittest discover -s tests`.

## Search once and compare models

Paired Jina search remains the default for `candidate-search` and the separate
search benchmark. Choose `candidate-run --engine jina-pair` for the previous
two-stage live workflow. Use `--shortlist-model` with an explicit separate
engine or saved search.
It sends the launch name with the local paragliding term and then the local club
term, with a country hint on both. Each request used 10,000 Jina tokens in the
[holdout evaluation](outputs/eval-jina-validation.md). The key comes from
`JINA_API_KEY` or `~/.config/xc-backfill/jina_api_key`, shared with XContest.
Search credits are separate from model usage.

For full candidate runs, save a new JSONL file with the launch details, original
responses and ranked hosts. The search step uses the mart and no LLM. Without
filters it searches every launch. A limited batch cycles through countries first.

```bash
poetry run ground-crew candidate-search --limit 13 -o outputs/eval/search.jsonl
poetry run ground-crew candidate-run --from-search outputs/eval/search.jsonl \
  --shortlist-model qwen --model qwen -o outputs/eval/qwen.jsonl
poetry run ground-crew candidate-run --from-search outputs/eval/search.jsonl \
  --shortlist-model openai:gpt-6-luna --model openai:gpt-6-luna -o outputs/eval/luna.jsonl
```

Replay reads the saved file without querying the mart or search engines. Each
model can shortlist different sites. Browser Use visits the selected sites live,
so page content can change. Set separate output and trace paths per run.
Use `--country`, `--site-id` or `--limit` to select a subset. Without
`--from-search`, `candidate-run` still performs live discovery and investigation.

Use `--engine jina` for one query or repeat `--engine` to choose among Google,
Bing, DuckDuckGo and Seznam by lowercase name. Browser engines run three queries
including takeoff rules. Explicit engines replace the default. Install Playwright
Chromium for browser search. The [browser pilot](outputs/eval-international.md)
and [Jina pilot](outputs/eval-jina.md) cover the same launches.

Results are grouped by host and ranked by distinct queries, engines and best
position. The shortlist model selects up to five hosts. It defaults to Qwen.
The investigator receives up to four links per selected host. Candidate records
and the database schema stay unchanged. Use `--trace-dir` to save the selection
and search evidence separately.

The [query validation](outputs/eval-jina-validation.md) compares query variants
on the pilot, then checks the frozen choice on separate launches. Replay cached
results with the commands below. Add `--live` to fetch missing searches. With
an empty cache tuning uses 100 requests and validation uses 124, including the
separate Portugal and Slovenia checks.

```bash
poetry run python -m ground_crew.eval_jina tune
poetry run python -m ground_crew.eval_jina validate
```

## Comparing search and candidate selection

The [international pilot](outputs/eval-international.md) covers two sites from each
of AT, CH, CZ, DE, ES, FR, HU, IT, PL, PT, RO, SI and SK. The
[earlier pilot](outputs/eval-pilot.md) used different sites and a single query.

```bash
# Save searches without configuring a model. Add models in separate runs.
poetry run python -m ground_crew.eval --out outputs/eval/live --search-only
poetry run python -m ground_crew.eval --out outputs/eval/live --replay --models qwen
poetry run python -m ground_crew.eval --out outputs/eval/live --replay --models openai:gpt-6-luna

# Compare individual engines on the first query.
poetry run python -m ground_crew.eval --out outputs/eval/engines \
  --sites 82 133 185 251 --sources google bing duckduckgo seznam \
  --models qwen openai:gpt-6-luna
```

The default source is `jina-pair`. Use `--sources combined` for the four browser
engines. Existing folders retain their original site and source settings.
`--replay` requires all searches to be saved and never retries discovery. It
runs only the requested models and keeps earlier scores in the comparison.
Use one writer at a time. The evaluation uses the same search and ranking pipeline
as production, with fixed site names and no live database dependency. Select
`--sites` or `--all-sites` for all 230 reference sites. The default models are
Qwen, GPT-6 Luna and GPT-6.2 Sol. Cloud requests can incur charges.

Models receive identical candidate data without reference labels. The eval ends
at shortlisting. It does not investigate websites or write to the database.
The combined report compares first-query recall with the full pool, tracks
engine availability and shows model performance by country. The first-query
comparison includes only sites with usable first-query results. Combined rank
means position in the merged host list, not the original search result rank.

- `report.md` shows first reference rank, mean reference recall at 5, 10 and
  full returned depth for live searches, then model recall and elapsed time.
  Means weight each site equally. Available recall excludes sites with no
  reference domain returned. Model comparisons require a completed shortlist from every model.
- Per-site JSON contains the ranked results, selections, failure types, token
  counts and prices when available. Failed searches stay separate from empty
  lists. An empty list gives all models zero overall recall without an API call.
- Rerun with the same settings and folder to retry errors and reuse successes.
  Use a new folder for an independent run. Do not mix simultaneous writers.
  Add `--report-only` to rebuild the report from saved files without calling any API.
- References use `outputs/site_resources.json` joined by site ID to names in
  `outputs/candidate_retrieval_results_full.jsonl`. Romania was missing from
  these exports. Its two operator references are [Come Fly for Bunloc](https://comefly.ro/zbor-parapanta-brasov/)
  and [Club Aeron for Clopotiva](https://clubaeron.ro/ro/despre-noi). Exact host matching ignores
  www and keeps shared hosting subdomains separate. Historical hosts can be
  stale or incomplete. Review unfamiliar picks before judging precision.
- Archive mode shuffles historical titles and URLs alongside same-country
  alternatives with the site ID as seed. Reference inclusion is guaranteed.
  Its positions say nothing about real search ranking.

## Live browser evaluation

The live evaluation samples one launch per country from a completed paired
shortlist evaluation and reuses Luna’s ranked picks for both investigators.
Webcam and weather station extraction use separate samples of historical
positive cases, with distinct source hosts. The manifest freezes samples,
inputs, models and time limits before any browser runs. The evaluator saves
each result and can resume in the same folder.

```bash
poetry run python -m ground_crew.eval_flow outputs/eval/live-flow \
  --prepare outputs/eval/shared-holdout
poetry run python -m ground_crew.eval_flow outputs/eval/live-flow
poetry run python -m ground_crew.flow_validation outputs/eval/live-flow
poetry run python -m ground_crew.flow_report outputs/eval/live-flow
```

The report includes failed runs in the denominator. It measures recovery of
known hosts after browser validation. Feature matching measures recovery of a
known URL when both the source and a historical reference are reachable.
Additional live URLs need review. Use a fresh folder for an independent run.
For a headed replay, copy only the manifest into a fresh output folder, set
`"headless": false` in the copy, and run the evaluation and validation with an
available graphical display. Set `"unlimited": true` to remove the eval's
wall-clock and step cutoffs. URL validation checks the main document response
without a navigation deadline. Browser
helpers and model providers still enforce timeouts on individual operations.

## Database model

All tables live in PostgreSQL schema **`glideator_ground_crew`**. Canonical DDL: [`sql/db_schema_glideator_ground_crew.sql`](sql/db_schema_glideator_ground_crew.sql).

**Join key to the rest of Glideator:** `extraction_runs.site_id` matches `sites.site_id` / `glideator_mart.dim_sites.site_id` (integer). Nothing else in this schema references the core app tables.

```mermaid
erDiagram
  extraction_runs ||--o{ extraction_candidates : contains
  extraction_candidates ||--o{ candidate_validations : history
  candidate_validation_runs ||--o{ candidate_validations : batches
  extraction_candidates ||--o{ webcam_extractions : optional
  extraction_candidates ||--o{ meteostation_extractions : optional
```

| Table | Role |
|--------|------|
| **`extraction_runs`** | One row per agent/human extraction for a site. Stores LLM usage/cost, `candidate_count`, `extracted_at`. |
| **`extraction_candidates`** | URLs discovered in that run (`name`, `url`, `host`) plus evidence booleans from the retrieval agent (`takeoff_landing_areas`, `rules`, `fees`, `access`, `meteostation`, `webcams`). |
| **`candidate_validation_runs`** | Metadata for a batch validation (CLI/schedule), optional `filters` JSON. |
| **`candidate_validations`** | **Append-only** checks of a candidate URL (Playwright or manual): `status` (`ok`, `redirected`, `blocked`, `timeout`, `error`, …), `http_status`, `final_url`, `latency_ms`. Latest row per `candidate_id` is used for filtering. |
| **`webcam_extractions`** | Output of `WebcamExtractorAgent`: `found`, `webcam_url`, optional usage fields. Multiple rows per candidate allowed (re-runs). |
| **`meteostation_extractions`** | Same pattern for `MeteostationExtractorAgent` and `meteostation_url`. |

**Legacy note:** older databases may still have `extraction_runs.timestamp` instead of `extracted_at`; rename to align with loaders (see comment at top of the SQL file).

## Commands

- `ground-crew load-jsonl <path>` loads a JSONL file of completed runs into the mart.
- `ground-crew load-single <path>` loads a single JSON payload.
- `ground-crew manual-run` lets you enter a run interactively.
- `ground-crew candidate-run` executes the BrowserUse `CandidateRetrievalAgent` end‑to‑end and writes a JSONL file (defaults to `outputs/candidate_retrieval_results.jsonl`).
- `ground-crew candidate-validate` replays candidates through a real browser, stores append-only validation rows, and (optionally) emits a JSONL artifact.
- `ground-crew candidate-validate-manual` records a manual decision for an existing candidate_id (handy after reviewing a link yourself).
- `ground-crew webcam-run` runs the `WebcamExtractorAgent` on candidates flagged with webcam evidence, extracts actual webcam URLs, and persists results.
- `ground-crew meteostation-run` runs the `MeteostationExtractorAgent` on candidates flagged with meteostation evidence, extracts actual meteostation URLs, and persists results.
- `ground-crew export-resources` exports per-site data for the app: latest extraction run per site, validated candidate URLs, and webcam/meteostation links (deduped, newest first).

### Export resources (for Glideator app / backups)

Picks the **most recent extraction run that still has at least one** candidate whose latest validation is `ok` or `redirected`. (If you add a newer manual/test run whose candidates all fail validation, the export still uses the previous good run instead of exporting an empty site.) If every run is “bad”, falls back to the latest run. Local links are candidates from the chosen run with `ok`/`redirected`. Webcam/meteostation URLs come from successful extractions for those candidates, ordered by `extracted_at` (newest first).

```
poetry run ground-crew export-resources -o outputs/site_resources.json
poetry run ground-crew export-resources --jsonl -o outputs/site_resources.jsonl
poetry run ground-crew export-resources -s 1 -s 2 -o outputs/sample.json
```

Copy the export to **`backend/app/data/site_resources.json`** so the API loads it with the rest of the packaged data (see `backend/README.md`). Optional: `SITE_RESOURCES_JSON_PATH` for a custom path.

### Candidate Runner Options

```
poetry run ground-crew candidate-run \
  --site-id 1 --site-id 2 \
  --limit 1 \
  --output outputs/candidate_retrieval_results.jsonl
```

- `--site-id` can be repeated to target specific sites.
- `--limit` caps the number of rows processed after all filters are applied.
- `--output` selects the JSONL destination; results stay compatible with `load_extraction_run`.

## Smoke Test

1. Ensure `.env` has the required `DB_*` credentials, run `playwright install chromium`, and apply the updated schema in `sql/db_schema_glideator_ground_crew.sql` (new `candidate_validation_runs` + `candidate_validations` tables).
2. Generate data: `poetry run ground-crew candidate-run --site-id 1 --limit 1 --output outputs/test_run.jsonl`.
3. Load a couple of rows: `poetry run ground-crew load-jsonl outputs/test_run.jsonl`.
4. Validate them automatically:

```
poetry run ground-crew candidate-validate \
  --site-id 1 \
  --limit 2 \
  --output outputs/validation_results.jsonl
```

5. Inspect `outputs/validation_results.jsonl` and confirm new rows exist in `glideator_ground_crew.candidate_validations`.
6. Try a manual entry: `poetry run ground-crew candidate-validate-manual --candidate-id <id>` and verify the appended row in the same table.

### Webcam & Meteostation Extraction Options

```
poetry run ground-crew webcam-run \
  --site-id 1 --site-id 2 \
  --limit 5 \
  --output outputs/webcam_results.jsonl
```

```
poetry run ground-crew meteostation-run \
  --site-id 1 \
  --limit 5 \
  --output outputs/meteostation_results.jsonl
```

- `--candidate-id/-c` and `--site-id/-s` narrow the batch.
- `--limit` caps the number of candidates processed.
- `--only-unextracted/--no-only-unextracted` (default: on) skips candidates that already have an extraction record.
- `--include-unvalidated` also processes candidates that haven't been browser-validated as ok/redirected yet.
- `--output` writes JSONL rows with the extraction results.

Both commands normally require a positive discovery flag and passing validation.
For a site missing resources, `--include-unflagged` checks flagged candidates
first and then others that pass the same filters. An earlier negative extraction
still counts as extracted. Use `--no-only-unextracted` for a deliberate recheck.
Both commands record extraction results in the database even with `--output`.

## Validation Filters & Options

```
poetry run ground-crew candidate-validate \
  --only-unvalidated \
  --retry-failed \
  --host example.com \
  --validated-by NightlyCheck \
  --timeout-ms 20000 \
  --no-headless
```

- `--candidate-id/-c` or `--site-id/-s` narrow the batch.
- `--only-unvalidated` picks candidates with zero historical validations.
- `--retry-failed` selects links whose latest validation was not `ok`.
- `--output` writes JSONL rows containing the candidate record plus the validation payload (matching what gets persisted).
- `--validated-by` labels who/what performed the check so you can differentiate manual vs. automated runs later.
- Browser settings (timeout/headless) mirror the Playwright-backed validator in `ground_crew/validation/browser_check.py`.


