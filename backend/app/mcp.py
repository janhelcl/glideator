import os
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Dict, List, Optional, get_args
from urllib.parse import urlencode

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field, TypeAdapter

from app import crud, models, schemas
from app.database import AsyncSessionLocal
from app.mcp_analytics import track_mcp_tool
from app.services import site_search, trip_planner_service


READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    openWorldHint=False,
)
FORECAST_CHART_V1_URI = "ui://parra-glideator/forecast-chart-v1.html"
FORECAST_CHART_URI = "ui://parra-glideator/forecast-chart-v2.html"
SEASONALITY_CHART_URI = "ui://parra-glideator/seasonality-chart-v1.html"
FORECAST_MAP_URI = "ui://parra-glideator/forecast-map-v1.html"
TRIP_COMPARISON_URI = "ui://parra-glideator/trip-comparison-v1.html"
MAP_RESOURCE_META = {
    "ui": {
        "prefersBorder": True,
        "csp": {"resourceDomains": ["https://tile.openstreetmap.org"]},
    },
}
CHART_RESOURCE_META = {"ui": {"prefersBorder": True, "csp": {}}}
MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


class ChartDay(BaseModel):
    date: date
    probabilities: dict[schemas.XcMetric, float]


class SiteForecastChart(BaseModel):
    site_id: int
    site_name: str
    metric: schemas.XcMetric
    selected_date: Optional[date]
    days: list[ChartDay]


class SeasonalityMonth(BaseModel):
    month: Annotated[int, Field(ge=1, le=12)]
    average_days: dict[schemas.XcMetric, float]


class SiteSeasonalityChart(BaseModel):
    site_id: int
    site_name: str
    metric: schemas.XcMetric
    months: list[SeasonalityMonth]


class ForecastMapSummary(BaseModel):
    date: Optional[date]
    metric: schemas.XcMetric
    available_dates: list[date]
    site_count: int
    sites_with_forecast: int
    focus_site_id: Optional[int]
    map_url: str


class PublicSiteResources(BaseModel):
    """Public MCP shape for curated site resources without extraction-run metadata."""

    site_id: int
    local_resources: List[schemas.SiteResourceLink] = Field(default_factory=list)
    webcam_url: Optional[str] = None
    webcam_urls: List[str] = Field(default_factory=list)
    meteostation_url: Optional[str] = None
    meteostation_urls: List[str] = Field(default_factory=list)


def _normalize_site_name(value: str) -> str:
    """Normalize case and accents so e.g. 'Rana' matches 'Raná'."""
    normalized = unicodedata.normalize("NFKD", value.strip().casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _serialize_site_info(value: object) -> schemas.SiteInfo:
    """Convert the ORM site-info record to the public Pydantic response shape."""
    return schemas.SiteInfo.model_validate(value)


mcp = FastMCP(
    "Parra-Glideator",
    instructions=(
        "Read-only paragliding planning data from Parra-Glideator. Use these tools to compare "
        "forecast-derived flight and XC potential, site descriptions, historical seasonality, "
        "launch/landing data, and curated local resources. The results are decision support, not "
        "a determination that conditions are safe or legal to fly. Users must verify current "
        "weather, local rules, airspace, site access, and suitability for their skills and "
        "equipment before flying."
    ),
    # Remote MCP clients should not depend on an in-memory session surviving
    # proxies, reconnects, or deploys. JSON responses also avoid an SSE stream
    # for ordinary read-only tool calls.
    # Match Uvicorn's public bind address. FastMCP's loopback default restricts
    # Host headers to local addresses, including when mounted behind our proxy.
    host="0.0.0.0",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "localhost:*", "127.0.0.1:*", "[::1]:*", "glideator-web.onrender.com",
            "www.parra-glideator.com", "parra-glideator.com",
            *[host.strip() for host in os.getenv("MCP_ALLOWED_HOSTS", "").split(",") if host.strip()],
        ],
        allowed_origins=[
            "https://www.parra-glideator.com", "https://parra-glideator.com",
            "https://glideator-web.onrender.com", "http://localhost:*", "http://127.0.0.1:*",
            *[origin.strip() for origin in os.getenv("MCP_ALLOWED_ORIGINS", "").split(",") if origin.strip()],
        ],
    ),
    stateless_http=True,
    json_response=True,
)


@mcp.resource(
    FORECAST_CHART_V1_URI,
    name="forecast-chart-v1",
    title="Parra-Glideator forecast chart",
    mime_type="text/html;profile=mcp-app",
    meta=CHART_RESOURCE_META,
)
def forecast_chart_v1_resource() -> str:
    return Path(__file__).with_name("mcp_ui").joinpath("forecast_chart.html").read_text(encoding="utf-8")


@mcp.resource(
    FORECAST_CHART_URI,
    name="forecast-chart",
    title="Parra-Glideator forecast charts",
    mime_type="text/html;profile=mcp-app",
    meta=CHART_RESOURCE_META,
)
def forecast_chart_resource() -> str:
    return Path(__file__).with_name("mcp_ui").joinpath("forecast_chart_v2.html").read_text(encoding="utf-8")


@mcp.resource(
    SEASONALITY_CHART_URI,
    name="seasonality-chart",
    title="Parra-Glideator seasonality chart",
    mime_type="text/html;profile=mcp-app",
    meta=CHART_RESOURCE_META,
)
def seasonality_chart_resource() -> str:
    return Path(__file__).with_name("mcp_ui").joinpath("seasonality_chart_v1.html").read_text(encoding="utf-8")


@mcp.resource(
    FORECAST_MAP_URI,
    name="forecast-map",
    title="Parra-Glideator forecast map",
    mime_type="text/html;profile=mcp-app",
    meta=MAP_RESOURCE_META,
)
def forecast_map_resource() -> str:
    return Path(__file__).with_name("mcp_ui").joinpath("forecast_map_v1.html").read_text(encoding="utf-8")


@mcp.tool(title="Find paragliding sites", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("find_sites")
async def find_sites(query: str, limit: int = 10) -> List[schemas.SiteListItem]:
    """Use this when the user names or searches for a paragliding site and you need its site ID.

    Performs a case-insensitive, accent-insensitive name match against Parra-Glideator's site
    directory. Prefer this over list_sites when the user already supplied a site or place name.

    Args:
        query: Full or partial site name, for example "Bassano", "Rana", or "Annecy".
        limit: Maximum matches to return. Must be between 1 and 50.
    """
    async with AsyncSessionLocal() as db:
        return await site_search.search_sites(db, query=query, limit=limit)


@mcp.tool(title="List paragliding sites", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("list_sites")
async def list_sites() -> List[schemas.SiteListItem]:
    """Use this when the user wants to browse all paragliding sites covered by Parra-Glideator.

    Returns the complete site directory with stable site IDs and names. If the user already named
    a specific site, prefer find_sites to avoid returning the full directory.
    """
    async with AsyncSessionLocal() as db:
        sites_raw = await crud.get_site_list(db)

    adapter = TypeAdapter(List[schemas.SiteListItem])
    sites_data = [{"site_id": row.site_id, "name": row.name} for row in sites_raw]
    return adapter.validate_python(sites_data)


@mcp.tool(title="Get site overview", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("get_site_info")
async def get_site_info(site_id: int) -> schemas.SiteInfo:
    """Use this when the user asks for a general overview or description of a known site.

    Returns Parra-Glideator's stored site guide, including descriptive information such as local
    characteristics, access, facilities, and rules where available. This is editorial/reference
    information, not a live safety assessment; verify current local rules and conditions before use.

    Args:
        site_id: Parra-Glideator site ID. Use find_sites when the ID is unknown.
    """
    async with AsyncSessionLocal() as db:
        site_info = await crud.get_site_info(db, site_id)

    if not site_info:
        raise ValueError(f"No stored site overview found for site {site_id}")
    return _serialize_site_info(site_info)


@mcp.tool(title="Get site resources", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("get_site_resources")
async def get_site_resources(site_id: int) -> PublicSiteResources:
    """Use this when the user wants practical local links for a known paragliding site.

    Returns curated club/site pages, webcams, and meteostation links already stored by
    Parra-Glideator as structured data. This tool does not browse those external sites or change
    external state.

    Args:
        site_id: Parra-Glideator site ID. Use find_sites when the ID is unknown.
    """
    async with AsyncSessionLocal() as db:
        resources = await crud.get_site_resources(db, site_id)

    public_data = resources.model_dump(exclude={"source_run_id", "run_extracted_at"})
    return PublicSiteResources.model_validate(public_data)


def _average_flight_days(stats: models.FlightStats) -> dict[schemas.XcMetric, float]:
    return {
        metric: getattr(stats, trip_planner_service.get_flight_stats_attr_for_metric(metric))
        for metric in get_args(schemas.XcMetric)
    }


@mcp.tool(title="Get site seasonal statistics", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("get_site_seasonal_stats")
async def get_site_seasonal_stats(site_id: int) -> Dict[str, Dict[str, float]]:
    """Use this when the user asks when a paragliding site historically performs best.

    Returns average days per month reaching XC activity thresholds from 0 through 100 points.
    These are historical flight-activity statistics, not a safety assessment or future forecast.

    Args:
        site_id: Parra-Glideator site ID. Use find_sites when the ID is unknown.
    """
    async with AsyncSessionLocal() as db:
        site_seasonal_stats = await crud.get_flight_stats_by_site_id(db, site_id)

    return {
        MONTH_NAMES[stats.month - 1]: {
            f"days_over_{metric[2:]}XC_points_or_more": value
            for metric, value in _average_flight_days(stats).items()
        }
        for stats in site_seasonal_stats
    }


@mcp.tool(
    title="Show site seasonality chart",
    annotations=READ_ONLY_ANNOTATIONS,
    meta={"ui": {"resourceUri": SEASONALITY_CHART_URI}},
)
@track_mcp_tool("show_site_seasonality_chart")
async def show_site_seasonality_chart(
    site_id: Annotated[int, Field(description="Parra-Glideator site ID. Use find_sites when unknown.")],
    metric: Annotated[schemas.XcMetric, Field(description="Initial XC threshold. XC0 means any flight.")] = "XC0",
) -> Annotated[CallToolResult, SiteSeasonalityChart]:
    """Use this when the user asks for a chart of a paragliding site's historical flying season.

    Shows the historical average number of flight days per month at the selected XC threshold.
    The widget can switch among all 11 thresholds. Use get_site_seasonal_stats for a data-only
    lookup. Historical averages do not forecast conditions for a particular date.
    """
    async with AsyncSessionLocal() as db:
        site = await crud.get_site(db, site_id)
        if not site:
            raise ValueError(f"No paragliding site found for site ID {site_id}")
        monthly_stats = await crud.get_flight_stats_by_site_id(db, site_id)

    months = [
        SeasonalityMonth(month=stats.month, average_days=_average_flight_days(stats))
        for stats in monthly_stats
    ]
    chart = SiteSeasonalityChart(site_id=site_id, site_name=site.name, metric=metric, months=months)
    if months:
        label = "any flight" if metric == "XC0" else f"{metric[2:]}+ XC points"
        summary = [f"{site.name} · Historical average days per month with {label}"]
        summary.extend(
            f"{MONTH_NAMES[entry.month - 1]}  {entry.average_days[metric]:.1f} days" for entry in months
        )
    else:
        summary = [f"No historical flight statistics are available for {site.name}."]
    return CallToolResult(
        content=[TextContent(type="text", text="\n".join(summary))],
        structuredContent=chart.model_dump(mode="json"),
    )


@mcp.tool(title="Get site flight-potential forecast", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("get_site_predictions")
async def get_site_predictions(
    site_id: int,
    query_date: Optional[str] = None,
) -> Dict[str, Dict[str, float]]:
    """Use this when the user asks about forecast-derived paragliding potential at one site.

    Returns modelled probabilities for XC activity thresholds from 0 through 100 points. Forecasts
    are typically available for the next seven days. A high probability means the forecast looks
    similar to weather associated with that level of past flight activity; it does not mean the
    site is safe, legal, or suitable for a particular pilot.

    Args:
        site_id: Parra-Glideator site ID. Use find_sites when the ID is unknown.
        query_date: Optional date in YYYY-MM-DD format. Omit to return all available forecast dates.
    """
    async with AsyncSessionLocal() as db:
        date_filter = None
        if query_date:
            try:
                date_filter = datetime.strptime(query_date, "%Y-%m-%d").date()
            except ValueError as exc:
                raise ValueError("query_date must be in YYYY-MM-DD format") from exc

        predictions = await crud.get_predictions(db, site_id, query_date=date_filter)

    if not predictions:
        return {}

    result = {}
    ordered_predictions = sorted(
        predictions,
        key=lambda pred: (
            pred.date,
            int(pred.metric[2:])
            if pred.metric.startswith("XC") and pred.metric[2:].isdigit()
            else 10_000,
            pred.metric,
        ),
    )
    for pred in ordered_predictions:
        date_str = pred.date.strftime("%Y-%m-%d")
        if date_str not in result:
            result[date_str] = {}

        if pred.metric.startswith("XC"):
            points = pred.metric[2:]
            descriptive_key = f"probability_of_flight_over_{points}XC_points_or_more"
        else:
            descriptive_key = pred.metric

        result[date_str][descriptive_key] = pred.value

    return result


@mcp.tool(
    title="Show site forecast chart",
    annotations=READ_ONLY_ANNOTATIONS,
    meta={"ui": {"resourceUri": FORECAST_CHART_URI}},
)
@track_mcp_tool("show_site_forecast_chart")
async def show_site_forecast_chart(
    site_id: Annotated[int, Field(description="Parra-Glideator site ID. Use find_sites when unknown.")],
    metric: Annotated[schemas.XcMetric, Field(description="Initial XC threshold. XC0 means any flight.")] = "XC0",
    query_date: Annotated[Optional[date], Field(description="Initially selected date, in YYYY-MM-DD format.")] = None,
) -> Annotated[CallToolResult, SiteForecastChart]:
    """Use this when the user asks to show, plot, or visualize a paragliding site's forecast.

    Shows a bar chart of all XC thresholds for a selected day and a line chart of the selected
    threshold across the forecast dates, with interactive date and threshold controls.
    Use get_site_predictions for a data-only lookup. A probability estimates flight activity and
    does not determine whether flying is safe or legal.
    """
    async with AsyncSessionLocal() as db:
        site = await crud.get_site(db, site_id)
        if not site:
            raise ValueError(f"No paragliding site found for site ID {site_id}")
        predictions = await crud.get_predictions(db, site_id)

    metrics = get_args(schemas.XcMetric)
    by_date = defaultdict(dict)
    for prediction in predictions:
        if prediction.metric in metrics and 0 <= prediction.value <= 1:
            by_date[prediction.date][prediction.metric] = prediction.value

    days = [ChartDay(date=day, probabilities=values) for day, values in sorted(by_date.items())]
    selected_date = query_date or (days[0].date if days else None)
    chart = SiteForecastChart(
        site_id=site_id, site_name=site.name, metric=metric, selected_date=selected_date, days=days
    )
    if days:
        label = "any flight" if metric == "XC0" else f"{metric[2:]}+ XC points"
        summary = [f"{site.name} · Forecast-derived chance of {label}"]
        if selected_date not in by_date:
            summary.append(f"No forecast is available for {selected_date.isoformat()}.")
        for day in days:
            value = day.probabilities.get(metric)
            probability = "No data" if value is None else f"{int(value * 100 + 0.5)}%"
            summary.append(f"{day.date.isoformat()}  {probability}")
    else:
        summary = [f"No flight activity forecast is currently available for {site.name}."]
    summary.append("Check current weather and local conditions before flying.")
    return CallToolResult(
        content=[TextContent(type="text", text="\n".join(summary))],
        structuredContent=chart.model_dump(mode="json"),
    )


@mcp.tool(
    title="Show paragliding forecast map",
    annotations=READ_ONLY_ANNOTATIONS,
    meta={"ui": {"resourceUri": FORECAST_MAP_URI}},
)
@track_mcp_tool("show_forecast_map")
async def show_forecast_map(
    query_date: Annotated[Optional[date], Field(description="Initial forecast date in YYYY-MM-DD format.")] = None,
    metric: Annotated[schemas.XcMetric, Field(description="Initial XC threshold. XC0 means any flight.")] = "XC0",
    focus_site_id: Annotated[Optional[int], Field(description="Optional site ID to center the map on.")] = None,
) -> Annotated[CallToolResult, ForecastMapSummary]:
    """Use this when the user wants to see paragliding flight potential on a map.

    Shows color-coded probabilities for the same sites as the public Glideator map.
    Users can switch forecast dates and XC thresholds or tap a site for its details.
    If a user named a site to center on, resolve it with find_sites first.
    Use plan_trip for ranked results or a distance-limited itinerary.
    """
    async with AsyncSessionLocal() as db:
        sites = await crud.get_sites_with_predictions(db, limit=1000)

    dates = sorted({prediction.date for site in sites for prediction in site.predictions})
    selected_date = query_date or (dates[0] if dates else None)
    focus = next((site for site in sites if site.site_id == focus_site_id), None)
    if focus_site_id is not None and focus is None:
        raise ValueError(f"No paragliding site found for site ID {focus_site_id}")

    params = {"metric": metric}
    if selected_date:
        params["date"] = selected_date.isoformat()
    if focus:
        params.update(lat=f"{focus.latitude:.4f}", lng=f"{focus.longitude:.4f}", zoom="8")
    map_url = f"https://www.parra-glideator.com/?{urlencode(params)}"
    sites_with_forecast = sum(
        any(prediction.date == selected_date for prediction in site.predictions) for site in sites
    )
    summary = ForecastMapSummary(
        date=selected_date,
        metric=metric,
        available_dates=dates,
        site_count=len(sites),
        sites_with_forecast=sites_with_forecast,
        focus_site_id=focus_site_id,
        map_url=map_url,
    )
    if selected_date in dates:
        message = f"Parra-Glideator {metric} forecast map for {selected_date}: {sites_with_forecast} sites with forecasts."
    else:
        period = f" for {selected_date}" if selected_date else ""
        message = f"No map forecasts are available{period}."

    # The widget gets the entire public date/threshold grid. Keep model-visible output compact.
    fields = {
        "site_id": True,
        "name": True,
        "latitude": True,
        "longitude": True,
        "predictions": {"__all__": {"date", "values"}},
    }
    return CallToolResult(
        content=[TextContent(type="text", text=f"{message}\nOpen the map on Glideator: {map_url}")],
        structuredContent=summary.model_dump(mode="json"),
        _meta={"sites": [site.model_dump(mode="json", include=fields) for site in sites]},
    )


@mcp.tool(title="Get site takeoffs and landings", annotations=READ_ONLY_ANNOTATIONS)
@track_mcp_tool("get_site_takeoffs_and_landings")
async def get_site_takeoffs_and_landings(site_id: int) -> List[schemas.Spot]:
    """Use this when the user asks where launches or landings are at a known paragliding site.

    Returns stored coordinates, elevation, spot type, and suitable wind-direction metadata where
    available. Treat this as orientation data only; users must verify current site rules, access,
    obstacles, and local conditions before use.

    Args:
        site_id: Parra-Glideator site ID. Use find_sites when the ID is unknown.
    """
    async with AsyncSessionLocal() as db:
        spots_models = await crud.get_spots_by_site_id(db, site_id)

    adapter = TypeAdapter(List[schemas.Spot])
    return adapter.validate_python(spots_models)


@mcp.resource(
    TRIP_COMPARISON_URI,
    name="trip-comparison",
    title="Parra-Glideator trip comparison",
    mime_type="text/html;profile=mcp-app",
    meta=MAP_RESOURCE_META,
)
def trip_comparison_resource() -> str:
    return Path(__file__).with_name("mcp_ui").joinpath("trip_comparison_v1.html").read_text(encoding="utf-8")


@mcp.tool(
    title="Plan a paragliding trip",
    annotations=READ_ONLY_ANNOTATIONS,
    meta={"ui": {"resourceUri": TRIP_COMPARISON_URI}},
)
@track_mcp_tool("plan_trip")
async def plan_trip(
    start_date: str,
    end_date: str,
    metric: schemas.XcMetric = "XC0",
    user_latitude: Optional[float] = None,
    user_longitude: Optional[float] = None,
    max_distance_km: Optional[float] = None,
    min_altitude_m: Optional[int] = None,
    max_altitude_m: Optional[int] = None,
    required_tags: Optional[List[str]] = None,
    offset: int = 0,
    limit: int = 10,
) -> schemas.TripPlanResponse:
    """Use this when the user wants to compare or rank paragliding sites for specific dates.

    The interactive comparison shows the first five returned sites on a map and lets the user
    choose up to five from this page to compare daily estimates, sources, coverage and distance.
    Combines forecast-derived flight/XC potential for near-term dates with historical fallback data
    and ranks matching sites by mean probability over available days. Flag partial coverage
    when comparing sites. Unavailable days have null probability and sites without data are omitted.
    This is the primary tool for questions such as "Where should I look
    at flying this weekend?" or "Which sites have the strongest 50-point XC signal next week?"

    Do not present the ranking as a safety or go/no-go recommendation. The user must still verify
    current weather, airspace, local rules, access, and suitability for their skills and equipment.

    Args:
        start_date: Trip start date in YYYY-MM-DD format.
        end_date: Trip end date in YYYY-MM-DD format.
        metric: XC activity threshold to optimize, from XC0 through XC100 in 10-point steps.
        user_latitude: Optional origin latitude used for distance filtering/ranking.
        user_longitude: Optional origin longitude used for distance filtering/ranking.
        max_distance_km: Maximum straight-line distance in km. Requires both origin coordinates.
        min_altitude_m: Optional minimum site altitude in metres.
        max_altitude_m: Optional maximum site altitude in metres.
        required_tags: Optional site tags such as "car", "lift", "shuttle", "Alps", or "flats".
        offset: Number of ranked results to skip for pagination.
        limit: Maximum number of ranked sites to return.
    """
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("start_date and end_date must be in YYYY-MM-DD format") from exc

    if start > end:
        raise ValueError("start_date must be on or before end_date")
    schemas.validate_trip_distance(user_latitude, user_longitude, max_distance_km)
    if min_altitude_m is not None and max_altitude_m is not None and min_altitude_m > max_altitude_m:
        raise ValueError("min_altitude_m must be on or below max_altitude_m")
    if offset < 0:
        raise ValueError("offset must be 0 or greater")
    if limit < 1 or limit > 100:
        raise ValueError("limit must be between 1 and 100")

    async with AsyncSessionLocal() as db:
        return await trip_planner_service.plan_trip_service(
            db=db,
            start_date=start,
            end_date=end,
            metric=metric,
            user_latitude=user_latitude,
            user_longitude=user_longitude,
            max_distance_km=max_distance_km,
            min_altitude_m=min_altitude_m,
            max_altitude_m=max_altitude_m,
            required_tags=required_tags,
            offset=offset,
            limit=limit,
        )
