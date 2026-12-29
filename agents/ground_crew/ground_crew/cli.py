"""CLI for ground crew data management."""

import asyncio
import json
import os
from contextlib import nullcontext
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from .agent_runner import CandidateRetrievalAgent, WebcamExtractorAgent, MeteostationExtractorAgent
from .agent_runner.geography import check_resource
from .agent_runner.identity import LaunchJudge
from .agent_runner.judges import MeteostationJudge, WebcamJudge
from .db import get_engine
from .discovery import Discovery, require_results
from .extraction_io import (
    fetch_candidates_for_feature_extraction,
    record_meteostation_extraction,
    record_webcam_extraction,
)
from .io import load_extraction_run
from .site_resources_query import fetch_all_site_resources, fetch_site_resources
from .sites import format_site_details, get_sites, load_spots
from .validation import BrowserValidator, ValidationResult, ValidationStatus
from .validation.io import (
    create_validation_run,
    finalize_validation_run,
    fetch_candidates_for_validation,
    get_candidate_by_id,
    record_candidate_validation,
)

app = typer.Typer(help="Ground Crew - Manage extraction run data")
console = Console()


@app.command("resource-snapshot")
def resource_snapshot(
    output: Path, site: Optional[List[int]] = typer.Option(None, "--site", help="Repeat to limit sites."),
    resources: Optional[Path] = typer.Option(None, "--resources", exists=True, dir_okay=False),
):
    """Export the catalog, spots and current links for a separate maintenance worker."""
    from .maintenance import snapshot

    from .release import resources as read_resources

    if resources and resources.resolve() == output.resolve():
        raise typer.BadParameter("Keep the backend export separate from the snapshot")
    sites = snapshot(get_engine(), site, published=read_resources(resources) if resources else None)
    output.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(sites, ensure_ascii=False, indent=2, allow_nan=False)
    with NamedTemporaryFile("w", dir=output.parent, delete=False) as stream:
        stream.write(data + "\n")
    Path(stream.name).replace(output)
    typer.echo(f"Exported {len(sites)} sites to {output}")


@app.command("maintain")
def maintain_resources(
    snapshot: Path = typer.Argument(..., exists=True, dir_okay=False),
    state: Path = typer.Option(..., "--state", file_okay=False),
    events: Optional[Path] = typer.Option(None, "--events", help="Append machine-readable JSON lines."),
    isolated: bool = typer.Option(False, "--isolated", help="Run each browser action in disposable Docker."),
    discover: int = typer.Option(0, "--discover", min=0, help="Maximum supervised searches this pass."),
):
    """Audit due links, queue gaps and optionally search for replacements locally."""
    from .maintenance import maintain

    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    if discover and any(os.environ.get(k) for k in ("DB_PASSWORD", "DATABASE_URL", "PGPASSWORD")):
        raise typer.BadParameter("Run discovery in a separate worker without database credentials")

    async def run():
        sites = json.loads(snapshot.read_text())
        if events:
            if events.resolve() == snapshot.resolve():
                raise typer.BadParameter("Choose a separate events file")
            events.parent.mkdir(parents=True, exist_ok=True)
        with events.open("a") if events else nullcontext() as stream:
            async for record in maintain(sites, state, discover, isolated=isolated):
                line = json.dumps(record, ensure_ascii=False)
                typer.echo(line)
                if stream:
                    print(line, file=stream, flush=True)

    asyncio.run(run())


@app.command("review-resources")
def review_resources(state: Path = typer.Option(..., "--state", exists=True, file_okay=False)):
    """Print an unsigned review list of live candidates from open jobs."""
    from .release import review_list

    typer.echo(json.dumps(list(review_list(state)), ensure_ascii=False, indent=2))


@app.command("stage-resources")
def stage_resources(
    base: Path, approvals: Path, output: Path,
    state: Path = typer.Option(..., "--state", exists=True, file_okay=False),
):
    """Build a new backend export with only the explicitly reviewed changes."""
    from .release import stage

    try:
        count = asyncio.run(stage(state, base, approvals, output))
    except (ValueError, KeyError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"Staged {count} changes in {output}")


@app.command("check-launch")
def check_launch(
    url: str, name: str, country: str,
    alias: Optional[List[str]] = typer.Option(None, "--alias", help="Verified alternate launch name. Repeatable."),
):
    """Check one page for the requested launch. Print match, other or unknown."""
    verdict = asyncio.run(LaunchJudge().run(url, name=name, country=country, aliases=alias or []))
    typer.echo(verdict)


@app.command("check-resource")
def inspect_resource(site_id: int, feature: str, url: str):
    """Check one link for liveness and site association. Print experimental evidence as JSON."""
    if feature not in ("webcam", "meteostation"):
        raise typer.BadParameter("Choose webcam or meteostation")
    engine = get_engine()
    selected = get_sites(engine, site_id=site_id)
    if selected.empty:
        raise typer.BadParameter(f"Unknown site {site_id}")
    target = selected.iloc[0][["name", "country", "aliases"]].to_dict()
    spots = load_spots(engine, {site_id})[site_id]
    result = asyncio.run(check_resource(url, feature, target, spots))
    typer.echo(json.dumps(result, ensure_ascii=False))


@app.command("judge")
def judge(feature: str, url: str):
    """Check only the supplied page for a live webcam or meteostation."""
    judges = {"meteostation": MeteostationJudge, "webcam": WebcamJudge}
    if feature not in judges:
        raise typer.BadParameter("Choose webcam or meteostation")
    verdict = asyncio.run(judges[feature]().run(url))
    typer.echo("yes" if verdict else "no")


CANDIDATE_EVIDENCE_FIELDS = [
    ("takeoff_landing_areas", "Evidence: takeoff/landing areas"),
    ("rules", "Evidence: rules"),
    ("fees", "Evidence: fees"),
    ("access", "Evidence: access"),
    ("meteostation", "Evidence: meteostation"),
    ("webcams", "Evidence: webcams"),
]

USAGE_STATS_KEYS = [
    "total_prompt_tokens",
    "total_prompt_cost",
    "total_prompt_cached_tokens",
    "total_prompt_cached_cost",
    "total_completion_tokens",
    "total_completion_cost",
    "total_tokens",
    "total_cost",
    "entry_count",
]


def _prompt_iso_timestamp() -> str:
    """Prompt user for an ISO 8601 timestamp string."""
    default_ts = datetime.utcnow().replace(microsecond=0).isoformat()
    while True:
        value = typer.prompt("Extraction timestamp (ISO 8601)", default=default_ts)
        try:
            datetime.fromisoformat(value)
            return value
        except ValueError:
            console.print("[red]Invalid timestamp format. Use YYYY-MM-DDTHH:MM:SS[/red]")


def _prompt_non_empty(message: str) -> str:
    """Prompt until non-empty text is provided."""
    while True:
        value = typer.prompt(message).strip()
        if value:
            return value
        console.print("[red]This field cannot be empty.[/red]")


def _empty_usage_stats() -> Dict[str, Any]:
    """Return a usage stats dict with all fields set to None."""
    stats = {key: None for key in USAGE_STATS_KEYS}
    stats["by_model"] = {}
    return stats


def _collect_candidates() -> List[Dict[str, Any]]:
    """Interactively collect candidate website data."""
    console.print("\n[bold]Candidate websites[/bold]")
    candidates: List[Dict[str, Any]] = []

    while True:
        add_more = typer.confirm(
            "Add a candidate website?" if not candidates else "Add another candidate?",
            default=not candidates,
        )
        if not add_more:
            if candidates:
                return candidates
            console.print("[red]At least one candidate website is required.[/red]")
            continue

        name = _prompt_non_empty("  Name")
        url = _prompt_non_empty("  URL")
        evidence = {
            key: typer.confirm(f"    {label}?", default=False)
            for key, label in CANDIDATE_EVIDENCE_FIELDS
        }

        candidates.append(
            {
                "name": name,
                "url": url,
                "evidence": evidence,
            }
        )

    return candidates


def _prompt_optional_int(message: str) -> Optional[int]:
    """Prompt user for an integer, allowing blank for None."""
    value = typer.prompt(f"{message} (leave blank to skip)", default="").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        console.print("[red]Please provide a valid integer or leave blank.[/red]")
        return _prompt_optional_int(message)


@app.command()
def load_jsonl(
    file_path: Path = typer.Argument(..., help="Path to JSONL file with extraction runs"),
):
    """Load extraction runs from a JSONL file to the database."""
    if not file_path.exists():
        console.print(f"[red]Error: File not found: {file_path}[/red]")
        raise typer.Exit(1)
    
    engine = get_engine()
    
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    console.print(f"[cyan]Loading {len(lines)} extraction runs from {file_path}[/cyan]")
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Loading...", total=len(lines))
        
        loaded_count = 0
        for line in lines:
            data = json.loads(line)
            result = data.get("result")
            if not result or result.get("is_successful") is False or result.get("structured_output") is None:
                progress.update(task, advance=1, description="Skipped failed run")
                continue
            run_id = load_extraction_run(data, engine)
            loaded_count += 1
            progress.update(task, advance=1, description=f"Loaded run {run_id}")
    
    console.print(f"[green]✓ Successfully loaded {loaded_count} extraction runs![/green]")


@app.command()
def load_single(
    file_path: Path = typer.Argument(..., help="Path to JSON file with single extraction run"),
):
    """Load a single extraction run from a JSON file to the database."""
    if not file_path.exists():
        console.print(f"[red]Error: File not found: {file_path}[/red]")
        raise typer.Exit(1)
    
    engine = get_engine()
    
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    console.print(f"[cyan]Loading extraction run for site_id={data.get('site_id')}[/cyan]")
    
    run_id = load_extraction_run(data, engine)
    
    console.print(f"[green]✓ Successfully loaded extraction run with run_id={run_id}![/green]")


@app.command("manual-run")
def manual_run():
    """Manually enter run metadata and candidates via the CLI."""
    console.print("[bold cyan]Manual extraction run entry[/bold cyan]\n")
    engine = get_engine()

    site_id = typer.prompt("Site ID", type=int)
    extracted_at = _prompt_iso_timestamp()
    agent = typer.prompt("Agent label", default="Human").strip() or "Human"

    duration_seconds = None
    usage_stats = _empty_usage_stats()
    candidates = _collect_candidates()

    is_successful = typer.confirm("Mark run as successful?", default=True)

    data = {
        "site_id": site_id,
        "extracted_at": extracted_at,
        "duration_seconds": duration_seconds,
        "agent": agent,
        "result": {
            "structured_output": {"candidate_websites": candidates},
            "usage_stats": usage_stats,
            "duration_seconds": duration_seconds,
        },
        "is_successful": is_successful,
    }

    run_id = load_extraction_run(data, engine)
    console.print(
        f"[green]✓ Manual run stored with run_id={run_id} "
        f"({len(candidates)} candidate(s))[/green]"
    )


async def _run_candidate_retrieval_for_sites(
    output_path: Path,
    site_rows,
    engine,
    model: Optional[str] = None,
    shortlist_model: Optional[str] = None,
    engines: Optional[List[str]] = None,
    trace_dir: Optional[Path] = None,
):
    """Run the CandidateRetrievalAgent for the provided site rows."""
    retrieval_agent = CandidateRetrievalAgent(model=model, shortlist_model=shortlist_model, engines=engines)
    if trace_dir:
        trace_dir.mkdir(parents=True, exist_ok=True)
    total_sites = len(site_rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    console.print(f"[cyan]Processing {total_sites} site(s). Writing to {output_path}[/cyan]")

    success_count = 0
    with output_path.open("w", encoding="utf-8") as output_file:
        for idx, row in enumerate(site_rows, start=1):
            site_id = int(row.site_id)
            site_name = row.name
            country = row.country

            console.rule(f"[bold]Site {idx}/{total_sites}: {site_name} ({country})[/bold]")
            try:
                saved = getattr(row, "search", None)
                site_details = row.details if saved is not None else format_site_details(site_name, country, engine)
                retrieval_agent.set_task(
                    site_details, name=site_name, country=country, aliases=getattr(row, "aliases", None)
                )

                console.print(f"[italic]Running agent for site_id={site_id}...[/italic]")
                start_time = monotonic()
                try:
                    result = await retrieval_agent.run(search=saved)
                finally:
                    if trace_dir:
                        trace = {"site_id": site_id, "name": site_name, "country": country, **retrieval_agent.trace}
                        (trace_dir / f"{site_id}.json").write_text(
                            json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                duration = monotonic() - start_time

                record = {
                    "site_id": site_id,
                    "site_name": site_name,
                    "country": country,
                    "extracted_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
                    "duration_seconds": duration,
                    "result": result,
                    "agent": "BUAgent",
                }

                output_file.write(json.dumps(record, ensure_ascii=False) + "\n")
                output_file.flush()

                if result.get("is_successful"):
                    success_count += 1
                    structured_output = result.get("structured_output") or {}
                    candidates = len(structured_output.get("candidate_websites", []))
                    cost = result["usage_stats"]["total_cost"]
                    price = f"${cost:.4f}" if cost is not None else "unknown"
                    console.print(
                        f"[green]✓ Success. {candidates} candidate(s). "
                        f"Cost {price}[/green]"
                    )
                else:
                    console.print("[yellow]Agent finished but marked as unsuccessful.[/yellow]")

            except Exception as exc:  # pragma: no cover - interactive command
                console.print(f"[red]Error processing {site_name} ({site_id}): {exc}[/red]")
                error_record = {
                    "site_id": site_id,
                    "site_name": site_name,
                    "country": country,
                    "extracted_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
                    "error": str(exc),
                    "result": None,
                    "agent": "BUAgent",
                }
                output_file.write(json.dumps(error_record, ensure_ascii=False) + "\n")
                output_file.flush()

    console.print(
        f"[bold green]Completed candidate retrieval. "
        f"{success_count}/{total_sites} successful run(s).[/bold green]"
    )


@app.command("candidate-validate")
def candidate_validate(
    candidate_ids: Optional[List[int]] = typer.Option(
        None,
        "--candidate-id",
        "-c",
        help="Specific candidate IDs to validate (repeat option for multiple).",
    ),
    site_ids: Optional[List[int]] = typer.Option(
        None,
        "--site-id",
        "-s",
        help="Filter candidates by site IDs.",
    ),
    host: Optional[str] = typer.Option(
        None,
        "--host",
        help="Filter by exact domain host.",
    ),
    limit: Optional[int] = typer.Option(
        None,
        "--limit",
        "-l",
        help="Limit number of candidates to validate.",
    ),
    only_unvalidated: bool = typer.Option(
        False,
        "--only-unvalidated",
        help="Include only candidates that have never been validated.",
    ),
    retry_failed: bool = typer.Option(
        False,
        "--retry-failed",
        help="Include only candidates whose latest validation was not successful.",
    ),
    headless: bool = typer.Option(True, help="Run browser headless."),
    timeout_ms: int = typer.Option(15000, help="Navigation timeout in milliseconds."),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Optional JSONL file to write validation results.",
    ),
    validated_by: str = typer.Option(
        "BUValidator",
        "--validated-by",
        help="Label stored with validation records.",
    ),
):
    """Validate candidate URLs via a real browser and store the results."""
    engine = get_engine()
    filters = {
        "candidate_ids": candidate_ids,
        "site_ids": site_ids,
        "host": host,
        "limit": limit,
        "only_unvalidated": only_unvalidated,
        "retry_failed": retry_failed,
    }
    candidates = fetch_candidates_for_validation(
        engine,
        candidate_ids=candidate_ids,
        site_ids=site_ids,
        host=host,
        limit=limit,
        only_unvalidated=only_unvalidated,
    )

    if retry_failed:
        candidates = [
            c
            for c in candidates
            if c.get("latest_status") and c.get("latest_status") != ValidationStatus.OK.value
        ]

    if not candidates:
        console.print("[yellow]No candidates match the provided filters.[/yellow]")
        raise typer.Exit()

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output_handle = output.open("w", encoding="utf-8")
    else:
        output_handle = None

    run_id = create_validation_run(
        engine,
        triggered_by="cli",
        validator="browser",
        filters=filters,
    )

    success = 0
    failure = 0
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Validating candidates...", total=len(candidates))
            validation_results = asyncio.run(
                _validate_candidates_async(
                    candidates,
                    headless=headless,
                    timeout_ms=timeout_ms,
                    progress=progress,
                    task_id=task,
                )
            )

        for candidate, result in validation_results:
            record_candidate_validation(
                engine,
                candidate_id=int(candidate["candidate_id"]),
                result=result,
                validation_run_id=run_id,
                validator="browser",
                validated_by=validated_by,
            )

            if output_handle:
                output_handle.write(
                    json.dumps(
                        {
                            **candidate,
                            "validation": asdict(result),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

            if result.status in (ValidationStatus.OK, ValidationStatus.REDIRECTED):
                success += 1
            else:
                failure += 1

    finally:
        if output_handle:
            output_handle.close()
        finalize_validation_run(
            engine,
            run_id,
            candidate_total=len(candidates),
            success_count=success,
            failure_count=failure,
        )

    console.print(
        f"[green]Validation run complete.[/green] "
        f"{success} succeeded / {failure} failed (run_id={run_id})."
    )


@app.command("candidate-validate-manual")
def candidate_validate_manual(
    candidate_id: int = typer.Option(
        ...,
        "--candidate-id",
        "-c",
        prompt=True,
        help="Candidate ID to annotate.",
    ),
    validated_by: str = typer.Option(
        "Human",
        "--validated-by",
        help="Label for the operator performing the validation.",
    ),
):
    """Record a manual validation decision for a candidate."""
    engine = get_engine()
    candidate = get_candidate_by_id(engine, candidate_id)
    if not candidate:
        console.print(f"[red]Candidate {candidate_id} not found.[/red]")
        raise typer.Exit(1)

    console.print("[bold cyan]Candidate details[/bold cyan]")
    console.print(
        f"Site ID: {candidate['site_id']} | Run ID: {candidate['run_id']} | "
        f"Name: {candidate.get('name') or '<unnamed>'}"
    )
    console.print(f"URL: {candidate['url']}")
    if candidate.get("latest_status"):
        console.print(
            f"Latest status: {candidate['latest_status']} "
            f"(at {candidate.get('latest_validated_at')})"
        )

    status_value = typer.prompt(
        "Validation status [ok/dead/redirected/blocked/timeout/error]",
        default="ok",
    ).strip().lower()
    try:
        status = ValidationStatus(status_value)
    except ValueError:
        console.print("[red]Invalid status provided.[/red]")
        raise typer.Exit(1)

    http_status = _prompt_optional_int("HTTP status code")
    latency_ms = _prompt_optional_int("Latency in ms")
    final_url_input = typer.prompt("Final URL (leave blank to keep original)", default="").strip()
    error_notes = typer.prompt("Error/notes (optional)", default="").strip() or None

    result = ValidationResult(
        status=status,
        http_status=http_status,
        final_url=final_url_input or candidate["url"],
        latency_ms=latency_ms,
        error=error_notes,
    )

    record_candidate_validation(
        engine,
        candidate_id=candidate_id,
        result=result,
        validation_run_id=None,
        validator="manual",
        validated_by=validated_by,
    )

    console.print(
        "[green]Manual validation recorded[/green] "
        f"(candidate_id={candidate_id}, status={result.status.value})."
    )


async def _validate_candidates_async(
    candidates: List[Dict[str, Any]],
    *,
    headless: bool,
    timeout_ms: int,
    progress: Progress | None = None,
    task_id: int | None = None,
):
    """Run browser validations sequentially while reusing a single browser."""
    validator = BrowserValidator(headless=headless, timeout_ms=timeout_ms)
    results: List[tuple[Dict[str, Any], Any]] = []
    try:
        for idx, candidate in enumerate(candidates, start=1):
            result = await validator.validate_url(candidate["url"])
            results.append((candidate, result))
            if progress and task_id is not None:
                label = candidate.get("name") or candidate.get("url")
                progress.update(
                    task_id,
                    advance=1,
                    description=f"Validating {label} ({idx}/{len(candidates)})",
                )
    finally:
        await validator.close()
    return results


async def _run_feature_extraction(
    feature: str,
    candidates,
    engine,
    output_path: Optional[Path],
    model: Optional[str] = None,
):
    """Run WebcamExtractorAgent or MeteostationExtractorAgent on a list of candidates."""
    agent_cls = WebcamExtractorAgent if feature == "webcam" else MeteostationExtractorAgent
    record_fn = record_webcam_extraction if feature == "webcam" else record_meteostation_extraction
    url_field = "webcam_url" if feature == "webcam" else "meteostation_url"

    agent = agent_cls(model=model)
    total = len(candidates)
    output_handle = None
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_handle = output_path.open("w", encoding="utf-8")

    found_count = 0
    try:
        for idx, candidate in enumerate(candidates, start=1):
            cid = candidate["candidate_id"]
            label = candidate.get("name") or candidate.get("url")
            console.rule(f"[bold]{feature.title()} {idx}/{total}: {label} (candidate_id={cid})[/bold]")

            try:
                agent.set_task(candidate["url"])
                start_time = monotonic()
                result = await agent.run()
                duration = monotonic() - start_time

                if not result["is_successful"] or result["structured_output"] is None:
                    console.print(f"[yellow]Extraction failed for {cid}. Skipping.[/yellow]")
                    continue
                structured = result["structured_output"]
                usage = result.get("usage_stats") or {}
                model_name = None
                if usage.get("by_model"):
                    model_name = list(usage["by_model"].keys())[0]

                is_found = structured.get("found", False)
                extracted_url = structured.get(url_field, "") or ""

                record_fn(
                    engine,
                    candidate_id=cid,
                    found=is_found,
                    **{url_field: extracted_url or None},
                    agent="BUAgent",
                    model=model_name,
                    duration_seconds=duration,
                    usage_total_tokens=usage.get("total_tokens"),
                    usage_total_cost=usage.get("total_cost"),
                )

                if is_found:
                    found_count += 1
                    console.print(f"[green]Found: {extracted_url}[/green]")
                else:
                    console.print("[yellow]Not found.[/yellow]")

                if output_handle:
                    output_handle.write(
                        json.dumps(
                            {
                                **candidate,
                                "feature": feature,
                                "found": is_found,
                                url_field: extracted_url,
                                "duration_seconds": duration,
                                "usage_stats": usage,
                            },
                            ensure_ascii=False,
                            default=str,
                        )
                        + "\n"
                    )
                    output_handle.flush()

            except Exception as exc:
                console.print(f"[red]Error on candidate {cid}: {exc}[/red]")
    finally:
        if output_handle:
            output_handle.close()

    console.print(
        f"[bold green]{feature.title()} extraction complete. "
        f"{found_count}/{total} found.[/bold green]"
    )


MODEL_OPTION = typer.Option(
    None, "--model", help="qwen, google:MODEL, openai:MODEL or browser-use:MODEL. Defaults to GROUND_CREW_MODEL.",
)


@app.command("webcam-run")
def webcam_run(
    model: Optional[str] = MODEL_OPTION,
    candidate_ids: Optional[List[int]] = typer.Option(
        None, "--candidate-id", "-c",
        help="Specific candidate IDs (repeat for multiple).",
    ),
    site_ids: Optional[List[int]] = typer.Option(
        None, "--site-id", "-s",
        help="Filter by site IDs.",
    ),
    limit: Optional[int] = typer.Option(
        None, "--limit", "-l",
        help="Max candidates to process.",
    ),
    only_unextracted: bool = typer.Option(
        True, help="Skip candidates that already have a webcam extraction.",
    ),
    include_unflagged: bool = typer.Option(
        False, "--include-unflagged",
        help="Also inspect candidates without discovery evidence, after flagged candidates.",
    ),
    include_unvalidated: bool = typer.Option(
        False, "--include-unvalidated",
        help="Include candidates not yet validated as ok/redirected.",
    ),
    output: Optional[Path] = typer.Option(
        None, "--output", "-o",
        help="JSONL file to write results.",
    ),
):
    """Extract webcam URLs from candidate websites using the WebcamExtractorAgent."""
    engine = get_engine()
    candidates = fetch_candidates_for_feature_extraction(
        engine,
        feature="webcam",
        candidate_ids=candidate_ids,
        site_ids=site_ids,
        limit=limit,
        only_unextracted=only_unextracted,
        only_validated_ok=not include_unvalidated,
        include_unflagged=include_unflagged,
    )

    if not candidates:
        console.print("[yellow]No candidates match the provided filters.[/yellow]")
        raise typer.Exit()

    console.print(f"[cyan]Found {len(candidates)} candidate(s) for webcam extraction.[/cyan]")
    asyncio.run(_run_feature_extraction("webcam", candidates, engine, output, model=model))


@app.command("meteostation-run")
def meteostation_run(
    model: Optional[str] = MODEL_OPTION,
    candidate_ids: Optional[List[int]] = typer.Option(
        None, "--candidate-id", "-c",
        help="Specific candidate IDs (repeat for multiple).",
    ),
    site_ids: Optional[List[int]] = typer.Option(
        None, "--site-id", "-s",
        help="Filter by site IDs.",
    ),
    limit: Optional[int] = typer.Option(
        None, "--limit", "-l",
        help="Max candidates to process.",
    ),
    only_unextracted: bool = typer.Option(
        True, help="Skip candidates that already have a meteostation extraction.",
    ),
    include_unflagged: bool = typer.Option(
        False, "--include-unflagged",
        help="Also inspect candidates without discovery evidence, after flagged candidates.",
    ),
    include_unvalidated: bool = typer.Option(
        False, "--include-unvalidated",
        help="Include candidates not yet validated as ok/redirected.",
    ),
    output: Optional[Path] = typer.Option(
        None, "--output", "-o",
        help="JSONL file to write results.",
    ),
):
    """Extract meteostation URLs from candidate websites using the MeteostationExtractorAgent."""
    engine = get_engine()
    candidates = fetch_candidates_for_feature_extraction(
        engine,
        feature="meteostation",
        candidate_ids=candidate_ids,
        site_ids=site_ids,
        limit=limit,
        only_unextracted=only_unextracted,
        only_validated_ok=not include_unvalidated,
        include_unflagged=include_unflagged,
    )

    if not candidates:
        console.print("[yellow]No candidates match the provided filters.[/yellow]")
        raise typer.Exit()

    console.print(f"[cyan]Found {len(candidates)} candidate(s) for meteostation extraction.[/cyan]")
    asyncio.run(_run_feature_extraction("meteostation", candidates, engine, output, model=model))


@app.command("export-resources")
def export_resources(
    output: Path = typer.Option(
        Path("outputs/site_resources.json"),
        "--output",
        "-o",
        help="Destination file (.json array or .jsonl when --jsonl).",
    ),
    jsonl: bool = typer.Option(
        False,
        "--jsonl",
        help="Write one JSON object per line instead of a single JSON array.",
    ),
    site_id: Optional[List[int]] = typer.Option(
        None,
        "--site-id",
        "-s",
        help="Restrict export to specific site IDs (repeat for multiple).",
    ),
):
    """Export per-site resources from the latest extraction run (validated links + webcam/meteo URLs)."""
    engine = get_engine()
    if site_id:
        payload = [fetch_site_resources(engine, sid) for sid in site_id]
    else:
        payload = fetch_all_site_resources(engine)

    output.parent.mkdir(parents=True, exist_ok=True)
    if jsonl:
        with output.open("w", encoding="utf-8") as f:
            for row in payload:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    else:
        with output.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=str)

    console.print(f"[green]Wrote {len(payload)} site record(s) to {output}[/green]")


def _filter_sites(sites_df, countries, site_ids, limit):
    if countries:
        sites_df = sites_df[sites_df["country"].isin([c.upper() for c in countries])]

    if site_ids:
        site_set = set(site_ids)
        sites_df = sites_df[sites_df["site_id"].isin(site_set)]

    if limit is not None:
        sites_df = sites_df.head(limit)

    if sites_df.empty:
        console.print("[yellow]No sites match the given filters.[/yellow]")
        raise typer.Exit(1)

    return list(sites_df.itertuples(index=False))


async def _save_search(rows, engine, engines, output):
    discovery = Discovery(engines)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        for row in rows:
            case = {"name": row.name, "country": row.country, "aliases": list(row.aliases or [])}
            details = format_site_details(row.name, row.country, engine)
            data = await discovery.discover(case)
            require_results(data)
            record = {"site_id": int(row.site_id), **case, "details": details, "search": data}
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            console.print(f"Saved {len(data['hits'])} hosts for {row.name}")


@app.command("candidate-search")
def candidate_search(
    output: Path = typer.Option(..., "--output", "-o", help="New search JSONL file."),
    engines: Optional[List[str]] = typer.Option(
        None, "--engine", help="Default jina-pair, two paid queries per site."
    ),
    countries: Optional[List[str]] = typer.Option(None, "--country"),
    site_ids: Optional[List[int]] = typer.Option(None, "--site-id", "-s"),
    limit: Optional[int] = typer.Option(None, "--limit", "-l", min=1),
):
    """Save ranked search results and site details without invoking models."""
    if output.exists():
        raise typer.BadParameter("Choose a new file to preserve saved searches.")
    engine = get_engine()
    rows = _filter_sites(get_sites(engine), countries, site_ids, limit)
    asyncio.run(_save_search(rows, engine, engines, output))


def _read_search(path, countries, site_ids, limit):
    rows = []
    seen = set()
    allowed = {c.upper() for c in countries or []}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = SimpleNamespace(**json.loads(line))
        if (allowed and row.country not in allowed) or (site_ids and row.site_id not in site_ids):
            continue
        if row.site_id in seen:
            raise typer.BadParameter(f"Duplicate saved site {row.site_id}")
        if not isinstance(row.search, dict) or not isinstance(row.search.get("hits"), list):
            raise typer.BadParameter(f"Invalid saved search for site {row.site_id}")
        require_results(row.search)
        seen.add(row.site_id)
        rows.append(row)
    if not rows or set(site_ids or []) - seen:
        raise typer.BadParameter("Missing requested sites in saved search.")
    return rows[:limit]


@app.command("candidate-run")
def candidate_run(
    from_search: Optional[Path] = typer.Option(
        None,
        "--from-search",
        exists=True,
        dir_okay=False,
        help="Reuse candidate-search JSONL without new searches.",
    ),
    shortlist_model: Optional[str] = typer.Option(
        None, "--shortlist-model", help="Shortlist provider (default qwen)."
    ),
    engines: Optional[List[str]] = typer.Option(
        None,
        "--engine",
        help="Defaults to browser (integrated search with Qwen). Repeat to select google, bing, duckduckgo, seznam, jina (one paid query) or jina-pair (two paid queries).",
    ),
    countries: Optional[List[str]] = typer.Option(
        None, "--country", help="Filter by country code (repeatable)."
    ),
    trace_dir: Optional[Path] = typer.Option(
        None, "--trace-dir", help="Write search results and ranks separately per site."
    ),
    model: Optional[str] = MODEL_OPTION,
    output: Path = typer.Option(
        Path("outputs/candidate_retrieval_results.jsonl"),
        "--output",
        "-o",
        help="Path to write JSONL results.",
    ),
    site_ids: Optional[List[int]] = typer.Option(
        None,
        "--site-id",
        "-s",
        help="Filter to specific site IDs (repeat option for multiple).",
    ),
    limit: Optional[int] = typer.Option(
        None,
        "--limit",
        "-l",
        min=1,
        help="Limit the number of sites to process after applying filters.",
    ),
):
    """Run the CandidateRetrievalAgent via the CLI."""
    if from_search is None and not engines:
        engines = ["browser"]
    if engines and "browser" in engines:
        if len(engines) != 1 or shortlist_model:
            raise typer.BadParameter("Use --engine browser alone without a shortlist model.")
    if from_search is not None:
        if engines or from_search.resolve() == output.resolve():
            raise typer.BadParameter("Use a separate output and omit --engine for replay.")
        engine = None
        rows = _read_search(from_search, countries, site_ids, limit)
    else:
        engine = get_engine()
        rows = _filter_sites(get_sites(engine), countries, site_ids, limit)

    asyncio.run(
        _run_candidate_retrieval_for_sites(
            output_path=output,
            site_rows=rows,
            shortlist_model=shortlist_model,
            engines=engines or None,
            trace_dir=trace_dir,
            model=model,
            engine=engine,
        )
    )


@app.command("dashboard")
def dashboard(
    port: int = typer.Option(8501, help="Port to run the dashboard on."),
    host: str = typer.Option("localhost", help="Host to bind the dashboard to."),
):
    """Launch the Ground Crew monitoring dashboard."""
    import subprocess
    import sys

    dashboard_path = Path(__file__).parent / "dashboard" / "app.py"
    console.print(f"[cyan]Starting dashboard at http://{host}:{port}[/cyan]")
    subprocess.run(
        [
            sys.executable, "-m", "streamlit", "run",
            str(dashboard_path),
            "--server.port", str(port),
            "--server.address", host,
            "--browser.gatherUsageStats", "false",
        ],
        cwd=str(Path(__file__).parent.parent),
    )


if __name__ == "__main__":
    app()

