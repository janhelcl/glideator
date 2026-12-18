import logging
import time
import os
from sqlalchemy import text
from kombu import Connection
from kombu.exceptions import OperationalError
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, HTTPException
from .database import AsyncSessionLocal, SessionLocal
from .routers import (
    admin,
    admin_analytics,
    admin_bot_analytics,
    admin_mcp_analytics,
    analytics,
    auth,
    d2d,
    favorites,
    feedback,
    notifications,
    profiles,
    s2s,
    sites,
    trip_planning,
)
from fastapi.middleware.cors import CORSMiddleware
from .admin_migration import migrate_verified_admin
from .security import get_jwt_secret, is_production

from .services.sites_loader import load_sites_from_csv
from .services.site_aliases_loader import load_site_aliases_from_csv
from .services.flight_stats_loader import load_flight_stats_from_csv
from .services.spots_loader import load_spots_from_csv
from .services.sites_info_loader import load_sites_info_from_jsonl
from .services.tags_loader import load_tags_from_jsonl
from .celery_client import celery
from .mcp import mcp

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO" if is_production() else "DEBUG").upper()

# Configure logging
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        # Setup database and load initial data
        migrate_verified_admin()
        startup_logic()
        # Start MCP Streamable HTTP session manager
        await stack.enter_async_context(mcp.session_manager.run())
        yield


# Startup logic moved from deprecated on_event to lifespan
def startup_logic():
    logger.info("Starting up...")
    
    try:
        # Check environment variable to decide whether to load initial data
        force_load = os.getenv("FORCE_INITIAL_DATA_LOAD", "false").lower() == "true"
        if force_load:
            logger.info("FORCE_INITIAL_DATA_LOAD is true. Loading initial data...")
            
            # Use sync session for data loading (startup operation)
            db = SessionLocal()
            try:
                logger.info("Loading sites data...")
                load_sites_from_csv(db, 'sites.csv')

                logger.info("Loading site aliases data...")
                load_site_aliases_from_csv(db)
                
                logger.info("Loading flight stats data...")
                load_flight_stats_from_csv(db)
                
                logger.info("Loading spots data...")
                load_spots_from_csv(db)
                
                logger.info("Loading sites info data...")
                load_sites_info_from_jsonl(db)

                logger.info("Loading site tags data...")
                load_tags_from_jsonl(db)

                logger.info("Initial data loading complete.")
            except Exception as e:
                logger.error(f"Error during initial data loading: {e}")
                raise e
            finally:
                db.close()
        else:
            logger.info("FORCE_INITIAL_DATA_LOAD is not set to true. Skipping initial data loading.")

        # Wait for Broker (Redis) to be ready
        retry_count = 0
        connected_to_broker = False # Flag to track connection status
        while retry_count < 5:  # Try 5 times
            try:
                # Uses celery.conf.broker_url which should be your Redis URL from env vars
                conn = Connection(celery.conf.broker_url) 
                conn.connect()
                conn.close()
                logger.info("Successfully connected to broker.") # Add success log
                connected_to_broker = True 
                # If connection successful, break the loop
                break
            except OperationalError as e: # Catch specific error
                logger.warning(f"Waiting for Broker... Attempt {retry_count + 1}/5. Error: {e}")
                time.sleep(2)
                retry_count += 1
        
        if not connected_to_broker:
             logger.error("Failed to connect to broker after multiple retries. Tasks might not be sent.")
             # Depending on requirements, you might want to raise an exception here
             # or simply proceed knowing tasks might not be sent immediately.

        # Clean up old data
        try:
            logger.info("Attempting to send task: cleanup_old_data")
            celery.send_task('app.celery_app.cleanup_old_data')
            logger.info("Task 'cleanup_old_data' sent successfully.")
        except Exception as e:
            logger.error(f"Failed to send task 'cleanup_old_data': {e}")

        # Generate and store predictions
        try:
            logger.info("Attempting to send task: check_and_trigger_forecast_processing")
            celery.send_task('app.celery_app.check_and_trigger_forecast_processing')
            logger.info("Task 'check_and_trigger_forecast_processing' sent successfully.")
        except Exception as e:
            logger.error(f"Failed to send task 'check_and_trigger_forecast_processing': {e}")
        
        logger.info("Data loading and task submission sequence completed.") # Modified log
    except Exception as e:
        logger.error(f"Error during startup sequence: {str(e)}", exc_info=True) # Add traceback logging

if is_production():
    get_jwt_secret()  # Fail startup before serving requests with an invalid signing key.

docs_enabled = not is_production() or os.getenv("ENABLE_API_DOCS", "false").lower() == "true"

app = FastAPI(
    title="Glideator API",
    description="API for recommending paragliding sites based on weather forecasts.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if docs_enabled else None,
    redoc_url="/redoc" if docs_enabled else None,
    openapi_url="/openapi.json" if docs_enabled else None,
)

# Configure CORS (must be done before mounting and including routers)
allowed_origins = [origin.strip() for origin in os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:3000").split(",") if origin.strip()]
if is_production() and any(origin == "*" for origin in allowed_origins):
    raise RuntimeError("CORS_ALLOW_ORIGINS must not contain '*' in production")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Include routers
app.include_router(sites.router)
app.include_router(trip_planning.router, tags=["Trip Planning"])
app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(favorites.router)
app.include_router(notifications.router)
app.include_router(notifications.subscriptions_router)
app.include_router(notifications.events_router)
app.include_router(s2s.router)
app.include_router(d2d.router)
app.include_router(feedback.router)
app.include_router(analytics.router)
# Keep corrected analytics route ahead of the legacy admin router so it owns GET /admin/analytics.
app.include_router(admin_analytics.router)
app.include_router(admin.router)
app.include_router(admin_bot_analytics.router)
app.include_router(admin_mcp_analytics.router)

@app.get("/health")
async def healthcheck():
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Healthcheck failed: {e}")
        raise HTTPException(status_code=503, detail="unhealthy")


if not is_production():
    # Test endpoint for Celery
    @app.get("/test-celery/{message}")
    async def test_celery_task_endpoint(message: str):
        logger.info(f"WEB SERVICE: Received request for /test-celery/{message}")
        try:
            logger.info(f"WEB SERVICE: Attempting to send simple_test_task with message: {message}")
            task_result = celery.send_task('app.celery_app.simple_test_task', args=[message])
            logger.info(f"WEB SERVICE: simple_test_task sent. Task ID: {task_result.id}")
            return {"message": "Test task sent", "task_id": task_result.id}
        except Exception as e:
             logger.error(f"WEB SERVICE: Failed to send simple_test_task: {e}", exc_info=True)
             raise HTTPException(status_code=500, detail="Failed to send test task")


app.mount("/", mcp.streamable_http_app())