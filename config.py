import os
import secrets
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()

IS_PRODUCTION = (
    os.getenv("ENVIRONMENT", "").lower() == "production"
    or os.getenv("VERCEL", "").lower() == "1"
)

secret_key = os.getenv("SECRET_KEY")
if IS_PRODUCTION and not secret_key:
    raise RuntimeError("SECRET_KEY must be configured in production.")
if IS_PRODUCTION and not os.getenv("RATELIMIT_STORAGE_URI"):
    raise RuntimeError("RATELIMIT_STORAGE_URI must be configured in production (use Redis).")

class Config:
    SECRET_KEY = secret_key or secrets.token_hex(32)
    DATABASE_URL = os.getenv("DATABASE_URL")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = IS_PRODUCTION or os.getenv("COOKIE_SECURE", "false").lower() == "true"
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)

    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True
