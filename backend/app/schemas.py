from pydantic import BaseModel, Json, Field, EmailStr, field_validator, model_validator, ConfigDict
from typing import List, Optional, Literal, Dict, Any
from datetime import date, datetime
import math
import os

from .push_endpoints import validate_push_endpoint
from .security import normalize_email

XcMetric = Literal['XC0', 'XC10', 'XC20', 'XC30', 'XC40', 'XC50', 'XC60', 'XC70', 'XC80', 'XC90', 'XC100']

class PredictionBase(BaseModel):
    date: date
    metric: str
    value: float
    computed_at: datetime
    gfs_forecast_at: datetime

class PredictionCreate(PredictionBase):
    site_id: int

class Prediction(PredictionBase):
    site_id: int
    model_config = ConfigDict(from_attributes=True)

class PredictionValues(BaseModel):
    date: date
    values: List[float]
    computed_at: datetime
    gfs_forecast_at: datetime

class SiteBase(BaseModel):
    name: str
    latitude: float
    longitude: float
    altitude: int
    lat_gfs: float
    lon_gfs: float
    site_id: int

class SiteResponse(BaseModel):
    name: str
    latitude: float
    longitude: float
    altitude: int
    site_id: int
    predictions: List[PredictionValues]
    tags: List[str] = []
    model_config = ConfigDict(from_attributes=True)

class Site(SiteResponse):
    pass

class SiteListItem(BaseModel):
    site_id: int
    name: str
    model_config = ConfigDict(from_attributes=True)

class ForecastBase(BaseModel):
    date: date
    computed_at: datetime
    gfs_forecast_at: datetime
    lat_gfs: float
    lon_gfs: float
    forecast_9: Json
    forecast_12: Json
    forecast_15: Json

class ForecastCreate(ForecastBase):
    pass

class Forecast(ForecastBase):
    model_config = ConfigDict(from_attributes=True)

class FlightStatsBase(BaseModel):
    site_id: int
    month: int
    avg_days_over_0: float
    avg_days_over_10: float
    avg_days_over_20: float
    avg_days_over_30: float
    avg_days_over_40: float
    avg_days_over_50: float
    avg_days_over_60: float
    avg_days_over_70: float
    avg_days_over_80: float
    avg_days_over_90: float
    avg_days_over_100: float

class FlightStatsCreate(FlightStatsBase):
    pass

class FlightStats(FlightStatsBase):
    model_config = ConfigDict(from_attributes=True)

class SpotBase(BaseModel):
    spot_id: int
    name: str
    latitude: float
    longitude: float
    altitude: int
    type: str
    wind_direction: Optional[str] = None
    site_id: int

class SpotCreate(SpotBase):
    pass

class Spot(SpotBase):
    model_config = ConfigDict(from_attributes=True)

class SourceInfo(BaseModel):
    source_name: str
    source_link: str

class SiteInfoBase(BaseModel):
    site_id: int
    site_name: str
    country: str
    html: str

class SiteInfoCreate(SiteInfoBase):
    pass

class SiteInfo(SiteInfoBase):
    model_config = ConfigDict(from_attributes=True)


class SiteResourceLink(BaseModel):
    """Validated local resource (candidate website) from the latest extraction run."""

    candidate_id: int
    name: Optional[str] = None
    url: str
    host: Optional[str] = None
    takeoff_landing_areas: Optional[bool] = None
    rules: Optional[bool] = None
    fees: Optional[bool] = None
    access: Optional[bool] = None
    meteostation: Optional[bool] = None
    webcams: Optional[bool] = None


class SiteResourcesResponse(BaseModel):
    """Per-site resources from glideator_ground_crew (keep SQL in sync with ground_crew/site_resources_query.py)."""

    site_id: int
    source_run_id: Optional[int] = None
    run_extracted_at: Optional[datetime] = None
    local_resources: List[SiteResourceLink] = Field(default_factory=list)
    webcam_url: Optional[str] = None
    webcam_urls: List[str] = Field(default_factory=list)
    meteostation_url: Optional[str] = None
    meteostation_urls: List[str] = Field(default_factory=list)


class SiteTagBase(BaseModel):
    site_id: int
    tag: str

class SiteTagCreate(SiteTagBase):
    pass

class SiteTag(SiteTagBase):
    model_config = ConfigDict(from_attributes=True)

def validate_trip_distance(latitude: Optional[float], longitude: Optional[float], radius: Optional[float]) -> None:
    if (latitude is None) != (longitude is None):
        raise ValueError("user_latitude and user_longitude must be supplied together")
    if latitude is not None and not -90 <= latitude <= 90:
        raise ValueError("user_latitude must be between -90 and 90")
    if longitude is not None and not -180 <= longitude <= 180:
        raise ValueError("user_longitude must be between -180 and 180")
    if radius is not None:
        if not math.isfinite(radius) or radius <= 0:
            raise ValueError("max_distance_km must be a positive finite number")
        if latitude is None:
            raise ValueError("max_distance_km requires user_latitude and user_longitude")


class TripPlanRequest(BaseModel):
    start_date: date
    end_date: date
    metric: XcMetric = Field(default='XC0', description="Metric to use for trip planning")
    user_latitude: Optional[float] = Field(default=None, description="User's latitude for distance filtering")
    user_longitude: Optional[float] = Field(default=None, description="User's longitude for distance filtering")
    max_distance_km: Optional[float] = Field(default=None, description="Maximum distance from user location in kilometers")
    min_altitude_m: Optional[int] = Field(default=None, description="Minimum altitude in meters")
    max_altitude_m: Optional[int] = Field(default=None, description="Maximum altitude in meters")
    required_tags: Optional[List[str]] = Field(default=None, description="List of tags that each site must include (logical AND)")
    offset: Optional[int] = Field(default=0, description="Number of sites to skip for pagination")
    limit: Optional[int] = Field(default=10, description="Maximum number of sites to return")

    @model_validator(mode="after")
    def check_distance(self):
        validate_trip_distance(self.user_latitude, self.user_longitude, self.max_distance_km)
        return self


class DailyProbability(BaseModel):
    date: date
    probability: Optional[float]
    source: Literal['forecast', 'historical', 'unavailable']

class SiteSuggestion(BaseModel):
    site_name: str
    average_flyability: float = Field(description="Mean probability over available days only")
    site_id: int
    latitude: float
    longitude: float
    altitude: int
    daily_probabilities: List[DailyProbability]
    distance_km: Optional[float] = Field(default=None, description="Distance from user location in kilometers")

class TripPlanResponse(BaseModel):
    metric: XcMetric
    sites: List[SiteSuggestion]
    total_count: int
    has_more: bool

# --- Auth Schemas ---

class UserCreate(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_value(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        min_len = int(os.getenv("PASSWORD_MIN_LENGTH", "8"))
        if len(v) < min_len:
            raise ValueError(f"Password must be at least {min_len} characters long")
        # Require at least 3 of 4 categories: lower, upper, digit, special
        lower = any(c.islower() for c in v)
        upper = any(c.isupper() for c in v)
        digit = any(c.isdigit() for c in v)
        special = any(c in "!@#$%^&*()-_=+[]{};:'\",.<>/?|`~" for c in v)
        if sum([lower, upper, digit, special]) < 3:
            raise ValueError("Password must include at least three of: lower, upper, digit, special")
        return v

class UserLogin(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email_value(cls, v: str) -> str:
        return normalize_email(v)

class UserOut(BaseModel):
    user_id: int
    email: str
    is_active: bool
    role: str
    model_config = ConfigDict(from_attributes=True)

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

# --- Profiles & Favorites ---

class UserProfileOut(BaseModel):
    user_id: int
    display_name: Optional[str] = None
    home_lat: Optional[float] = None
    home_lon: Optional[float] = None
    preferred_metric: str

class UserProfileUpdate(BaseModel):
    display_name: Optional[str] = None
    home_lat: Optional[float] = None
    home_lon: Optional[float] = None
    preferred_metric: Optional[str] = None

class FavoriteRequest(BaseModel):
    site_id: int


NotificationComparison = Literal['gt', 'gte', 'lt', 'lte', 'eq']


NotificationEventType = Literal['initial', 'deteriorated', 'improved']


class NotificationBase(BaseModel):
    site_id: int
    metric: str
    comparison: NotificationComparison
    threshold: float
    lead_time_hours: int = Field(default=0, ge=0, le=168, description="Hours before forecasted event to notify")
    improvement_threshold: float = Field(default=15.0, ge=0, le=100, description="Percentage point increase to trigger improvement notification")
    deterioration_threshold: float = Field(default=15.0, ge=0, le=100, description="Percentage point decrease to trigger deterioration notification")

    @field_validator("metric")
    @classmethod
    def metric_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Metric must not be empty")
        return v


class NotificationCreate(NotificationBase):
    pass


class NotificationUpdate(BaseModel):
    metric: Optional[str] = None
    comparison: Optional[NotificationComparison] = None
    threshold: Optional[float] = None
    lead_time_hours: Optional[int] = Field(default=None, ge=0, le=168)
    improvement_threshold: Optional[float] = Field(default=None, ge=0, le=100)
    deterioration_threshold: Optional[float] = Field(default=None, ge=0, le=100)
    active: Optional[bool] = None

    @field_validator("metric")
    @classmethod
    def metric_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("Metric must not be empty")
        return v


class NotificationOut(NotificationBase):
    notification_id: int
    active: bool
    last_triggered_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PushSubscriptionBase(BaseModel):
    endpoint: str
    p256dh: str
    auth: str
    client_info: Optional[dict] = None

    @field_validator("endpoint", "p256dh", "auth")
    @classmethod
    def ensure_non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Value must not be empty")
        return v


class PushSubscriptionCreate(PushSubscriptionBase):
    @field_validator("endpoint")
    @classmethod
    def trusted_endpoint(cls, value: str) -> str:
        return validate_push_endpoint(value)


class PushSubscriptionOut(PushSubscriptionBase):
    subscription_id: int
    is_active: bool
    last_used_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NotificationEventOut(BaseModel):
    event_id: int
    notification_id: int
    subscription_id: Optional[int]
    triggered_at: datetime
    payload: dict
    delivery_status: str
    model_config = ConfigDict(from_attributes=True)


class NotifiedForecastOut(BaseModel):
    id: int
    notification_id: int
    forecast_date: date
    last_value: float
    last_event_type: NotificationEventType
    notified_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --- S2S Recommendation Schemas ---

class S2SRecommendationRequest(BaseModel):
    source_site_ids: List[int] = Field(..., description="List of source site IDs to find similar sites for")
    top_k: int = Field(default=10, ge=1, le=50, description="Number of top recommendations to return")

class S2SRecommendationItem(BaseModel):
    site_id: int
    similarity_score: float

class S2SRecommendationResponse(BaseModel):
    recommendations: List[S2SRecommendationItem]
    total_found: int


# --- D2D Similar Days Schemas ---

class SimilarDateBase(BaseModel):
    site_id: int
    forecast_date: date
    past_date: date
    similarity: float
    forecast_9: Json
    forecast_12: Json
    forecast_15: Json
    computed_at: datetime
    gfs_forecast_at: datetime


class SimilarDateCreate(SimilarDateBase):
    pass


class SimilarDate(SimilarDateBase):
    model_config = ConfigDict(from_attributes=True)


class SimilarDayItem(BaseModel):
    past_date: date
    similarity: float


class SimilarDaysResponse(BaseModel):
    site_id: int
    forecast_date: date
    similar_days: List[SimilarDayItem]


class PastDateForecastResponse(BaseModel):
    site_id: int
    forecast_date: date
    past_date: date
    similarity: float
    forecast_9: Dict[str, Any]
    forecast_12: Dict[str, Any]
    forecast_15: Dict[str, Any]
    model_config = ConfigDict(from_attributes=True)


class FeedbackCreate(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)

    @field_validator("message")
    @classmethod
    def strip_message(cls, v: str) -> str:
        t = v.strip()
        if not t:
            raise ValueError("message cannot be empty")
        return t


class FeedbackCreated(BaseModel):
    ok: Literal[True] = True
