# ============================================================================
# Main FastAPI Application
# ============================================================================
import logging
import os
from dotenv import load_dotenv
import sentry_sdk

load_dotenv()

sentry_dsn = os.getenv("SENTRY_DSN")
if sentry_dsn:
    sentry_sdk.init(
        dsn=sentry_dsn,
        traces_sample_rate=0.2,
        send_default_pii=False,
    )

from sqlalchemy import text
from app.database import init_db, engine
from fastapi.responses import JSONResponse
from app.routes.speaker_interactions import follow_router, chat_router
from app.routes import session_interactions
from app.routes import activity_feed
from app.routes import partner_hub
from app.routes import event_info
import app.models_event_info  # Ensures tables are auto-created
from app.routes import session_hub
from app.routes import session_admin
from app.routes import feedback_forms
from app.routes import connections
from app.routes import blocks
from app.routes import meetings
from app.routes import favourites
from app.routes import social_reactions
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.cache_middleware import ResponseCacheMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from app.rate_limit import limiter
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager

from app.database import init_db
from app.config import settings
from app.routes.auth import get_current_user

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================================================
# CORS CONFIGURATION LOGIC
# ============================================================================
# Combine the hardcoded origins from your existing code with the dynamic env variable

env_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
hardcoded_origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "https://frontend-livid-two-96gqet7oy4.vercel.app",
    "https://event-ai-psi.vercel.app",
]

# Merge lists and remove duplicates
allowed_origins = list(set(env_origins + hardcoded_origins))

# ============================================================================
# LIFESPAN EVENT (Merged startup/shutdown logic)
# ============================================================================
# Note: FastAPI warns against using both @app.on_event and lifespan. 
# The prints from the updated code have been safely merged into the lifespan here.

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup Events
    logger.info("ðŸš€ Starting EventAI Backend...")
    print(f"ðŸš€ EventAI API starting...")
    print(f"ðŸ“ Environment: {os.getenv('ENVIRONMENT', 'development')}")
    print(f"ðŸ” Allowed Origins: {allowed_origins}")
    
    init_db()
    logger.info("âœ… Database ready")
    
    yield
    
    # Shutdown Events
    logger.info("ðŸ‘‹ Shutting down EventAI Backend...")
    print("ðŸ›‘ EventAI API shutting down...")

# ============================================================================
# FASTAPI APP
# ============================================================================

app = FastAPI(
    title="EventAI API",
    description="Intelligent Enterprise Event Management Platform",
    version="1.0.0",
    lifespan=lifespan
    
)
app.state.limiter = limiter
@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request, exc):
    return JSONResponse(
        status_code=429,
        content={"detail": "Too many attempts. Please wait a minute and try again."},
    )

# ================================================
# CORS MIDDLEWARE CONFIGURATION
# ================================================
env_origins_raw = os.getenv("ALLOWED_ORIGINS", "")
env_origins_list = [o.strip() for o in env_origins_raw.split(",") if o.strip()]

allowed_origins = list(dict.fromkeys([
    *env_origins_list,
    "https://frontend-livid-two-96gqet7oy4.vercel.app",
    "https://event-ai-psi.vercel.app",
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
]))

app.add_middleware(ResponseCacheMiddleware, ttl_seconds=60)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Request-ID",
        "X-Client-Version",
        "Accept",
        "Origin",
    ],
    expose_headers=["Content-Length", "Content-Range", "X-Request-ID"],
    max_age=86400,
)

# ================================================
# GZIP COMPRESSION MIDDLEWARE
# ================================================
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ============================================================================
# IMPORT ROUTERS (AFTER MIDDLEWARE)
# ============================================================================

# Import all 19 route files (includes analytics and AI routes)
from app.routes import (
    auth, sessions, speakers, resources, badges,notifications, chat,
    challenges, leaderboard, learning_paths, ratings,
    social, announcements, engagement, partners, users, admin, analytics, ai_routes, session_admin, messages, events, activity_feed, session_hub
)
# ============================================================================
# INCLUDE ROUTERS
# ============================================================================

app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
app.include_router(events.router, prefix="/api/v1/events", tags=["Events"])
app.include_router(follow_router, prefix="/api/v1/speakers", tags=["Speaker Follow"])
app.include_router(chat.router, prefix="/api/v1/chat", tags=["chat"])
app.include_router(activity_feed.router, prefix="/api/v1/activity", tags=["Activity Feed"])
app.include_router(event_info.router, prefix="/api/v1/event-info", tags=["Event Info / Infodesk"])
app.include_router(partner_hub.router, prefix="/api/v1/partner-hub", tags=["Partner Hub"])
app.include_router(sessions.router, prefix="/api/v1/sessions", tags=["Sessions"])
app.include_router(session_interactions.router, prefix="/api/v1/sessions", tags=["Session Interactions"])
app.include_router(speakers.router, prefix="/api/v1/speakers", tags=["Speakers"])
app.include_router(resources.router, prefix="/api/v1/resources", tags=["Resources"])
app.include_router(ratings.router, prefix="/api/v1/ratings", tags=["Ratings"])
app.include_router(announcements.router, prefix="/api/v1/announcements", tags=["Announcements"])
app.include_router(social.router, prefix="/api/v1/social", tags=["Social"])
app.include_router(badges.router, prefix="/api/v1/badges", tags=["Badges"])
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["Notifications"])
app.include_router(challenges.router, prefix="/api/v1/challenges", tags=["Challenges"])
app.include_router(leaderboard.router, prefix="/api/v1/leaderboard", tags=["Leaderboard"])
app.include_router(learning_paths.router, prefix="/api/v1/learning_paths", tags=["Learning Paths"])
app.include_router(engagement.router, prefix="/api/v1/engagement", tags=["Engagement"])
app.include_router(partners.router, prefix="/api/v1/partners", tags=["Partners"])
app.include_router(session_admin.router, prefix="/api/v1/session-admin", tags=["Session Admin"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin"])
app.include_router(feedback_forms.router, prefix="/api/v1/feedback-forms", tags=["Feedback Forms"])
app.include_router(connections.router, prefix="/api/v1/connections", tags=["Connections"])
app.include_router(blocks.router, prefix="/api/v1/blocks", tags=["Blocks"])
app.include_router(meetings.router, prefix="/api/v1/meetings", tags=["Meetings"])
app.include_router(favourites.router, prefix="/api/v1/favourites", tags=["Favourites"])
app.include_router(social_reactions.router, prefix="/api/v1/social", tags=["Social Reactions"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(ai_routes.router, prefix="/api/v1/ai", tags=["AI Features"])
app.include_router(messages.router, prefix="/api/v1/messages", tags=["Messages"])
app.include_router(session_hub.router, prefix="/api/v1/session-hub", tags=["Session Hub"])

# ============================================================================
# HEALTH CHECK ENDPOINTS
# ============================================================================

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "âœ… EventAI API is running",
        "version": "1.0.0",
        "status": "active"
    }

@app.get("/ping")
async def ping():
    """Lightweight keep-alive endpoint for uptime monitors (does not wake Neon DB)."""
    return {"status": "ok"}


@app.get("/health")
async def health_check():
    """Health check endpoint with live database ping"""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {
            "status": "healthy",
            "database": "connected",
            "app": os.getenv("APP_NAME", "EventAI"),
            "version": os.getenv("APP_VERSION", "1.0.0"),
        }
    except Exception as e:
        logger.error(f"Health check DB ping failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": "disconnected",
            },
        )

# ============================================================================
# LOGGING & INFO
# ============================================================================

logger.info("âœ… EventAI Backend initialized")
logger.info(f"ðŸ” CORS enabled for: {len(allowed_origins)} origins")
logger.info(f"ðŸ›£ï¸  Routes loaded: 19 route files + health endpoints")

# ============================================================================
# STARTUP EXECUTION
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", 8000)),
    )
