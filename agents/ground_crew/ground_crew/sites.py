"""Site metadata utilities shared across Ground Crew components."""

from collections import defaultdict

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine


def get_sites(engine: Engine, *, site_id: int | None = None) -> pd.DataFrame:
    """Return mart site metadata, optionally for a single site."""
    query = """
    SELECT s.site_id, s.name, s.country, ARRAY(
        SELECT DISTINCT p.name FROM source.spots p
        WHERE p.site_id = s.site_id AND p.type = 'takeoff' AND p.name IS NOT NULL
        ORDER BY p.name
    ) || ARRAY_REMOVE(ARRAY[CASE WHEN RIGHT(s.xc_name, 3) <> '...' THEN s.xc_name END], NULL) AS aliases
    FROM glideator_mart.dim_sites s
    """
    if site_id is not None:
        return pd.read_sql(query + " WHERE s.site_id = %s", engine, params=(site_id,))
    query += """
    ORDER BY row_number() OVER (PARTITION BY s.country ORDER BY s.site_id), s.country
    """
    return pd.read_sql(query, engine)


def format_site_details(site_name: str, country: str, engine: Engine) -> str:
    """Format detailed site information including takeoffs and landings."""
    site_query = """
    SELECT site_id 
    FROM glideator_mart.dim_sites 
    WHERE name = %s AND country = %s
    LIMIT 1
    """

    try:
        site_result = pd.read_sql(site_query, engine, params=(site_name, country))
        if site_result.empty:
            return f"{site_name} ({country})"

        site_id = int(site_result.iloc[0]["site_id"])

        spots_query = """
        SELECT name, latitude, longitude, altitude, type, wind_direction
        FROM source.spots 
        WHERE site_id = %s
        ORDER BY type DESC, name, spot_id  -- takeoff first, then landing
        """

        spots_df = pd.read_sql(spots_query, engine, params=(site_id,))
        if spots_df.empty:
            return f"{site_name} ({country})"

        result: list[str] = [f"{site_name} ({country})"]

        takeoffs = spots_df[spots_df["type"] == "takeoff"]
        landings = spots_df[spots_df["type"] == "landing"]

        if not takeoffs.empty:
            result.append("Takeoffs:")
            for _, row in takeoffs.iterrows():
                coords = f"{row['latitude']:.6f}, {row['longitude']:.6f}"
                altitude = f"{row['altitude']}m" if pd.notna(row["altitude"]) else "N/A"
                wind_dir = row["wind_direction"] if pd.notna(row["wind_direction"]) else "N/A"
                result.append(f"    {row['name']}, {coords}, {altitude}, {wind_dir}")

        if not landings.empty:
            result.append("Landings:")
            for _, row in landings.iterrows():
                coords = f"{row['latitude']:.6f}, {row['longitude']:.6f}"
                altitude = f"{row['altitude']}m" if pd.notna(row["altitude"]) else "N/A"
                result.append(f"    {row['name']}, {coords}, {altitude}")

        return "\n".join(result)

    except Exception as exc:  # pragma: no cover - defensive fallback
        print(f"Warning: Could not fetch spot details for {site_name}: {exc}")
        return f"{site_name} ({country})"


def load_spots(engine, site_ids):
    query = text("""
        SELECT site_id, name, type, latitude, longitude, altitude
        FROM source.spots
        WHERE site_id = ANY(:ids) AND type IN ('takeoff', 'landing')
          AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180
        ORDER BY site_id, spot_id
    """)
    spots = defaultdict(list)
    with engine.connect() as conn:
        for spot in conn.execute(query, {"ids": sorted(site_ids)}).mappings():
            spots[spot["site_id"]].append(spot)
    return spots
