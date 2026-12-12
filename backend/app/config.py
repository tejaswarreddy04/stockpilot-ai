import os
from functools import lru_cache

class Settings:
    def __init__(self):
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./stockpilot.db")
        # In production DATABASE_URL may be postgres:// (Render/Heroku style)
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql://" + self.database_url[len("postgres://"):]
        self.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me-in-production-please-set-SECRET_KEY")
        self.allow_registration = os.getenv("ALLOW_REGISTRATION", "false").lower() == "true"
        self.resource_mode = os.getenv("RESOURCE_MODE", "low").lower()
        if self.resource_mode not in ("low", "balanced", "performance"):
            self.resource_mode = "low"
        self.market_provider = os.getenv("MARKET_PROVIDER", "demo").lower()
        self.market_provider_base_url = os.getenv("MARKET_PROVIDER_BASE_URL", "").rstrip("/")
        self.market_provider_api_key = os.getenv("MARKET_PROVIDER_API_KEY", "")
        self.ai_provider = os.getenv("AI_API_KEY", "") and "openai-compatible" or "none"
        self.ai_api_key = os.getenv("AI_API_KEY", "")
        self.ai_base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.ai_model = os.getenv("AI_MODEL", "gpt-4o-mini")
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587") or "587")
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.smtp_from = os.getenv("SMTP_FROM", "")
        self.smtp_to = os.getenv("SMTP_TO", "")
        self.cors_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
        self.cookie_secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"
        self.scheduler_enabled = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"
        self.is_production = os.getenv("ENVIRONMENT", "development").lower() == "production"

    @property
    def concurrency(self):
        return {"low": 2, "balanced": 5, "performance": 10}[self.resource_mode]

    @property
    def max_bars(self):
        return {"low": 260, "balanced": 400, "performance": 800}[self.resource_mode]

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
