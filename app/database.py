import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings

logger = logging.getLogger(__name__)

# ✅ Handle Postgres dialect
DATABASE_URL = settings.DATABASE_URL
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(
    DATABASE_URL,
    pool_size=10,          # Keep 10 persistent connections ready
    max_overflow=20,       # Allow up to 20 extra connections during spikes (30 total)
    pool_timeout=30,       # Wait up to 30s for a free connection before erroring
    pool_recycle=300,      # Refresh connections every 5 mins (prevents Neon idle drops)
    pool_pre_ping=True,    # Auto-check if a connection is alive before using it
    connect_args=connect_args
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# ✅ 1. Define Base exactly HERE. Do NOT import it from models.py
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    try:
        # ✅ 2. Import models INSIDE this function to permanently break the circular loop
        from app import models
        
        Base.metadata.create_all(bind=engine)
        logger.info("✅ Database tables created successfully")
    except Exception as e:
        logger.error(f"❌ Database initialization error: {e}")
        raise