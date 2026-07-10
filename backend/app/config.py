from __future__ import annotations
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Groq (LLM — free tier)
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    anthropic_api_key: str = ""

    # Supabase (DB + Auth + Storage + full-text search)
    supabase_url: str = ""
    supabase_service_key: str = ""
    supabase_anon_key: str = ""
    supabase_jwt_secret: str = ""

    # Google (Calendar — optional)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3000/auth/callback/google"

    # Razorpay (optional)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_starter_plan_id: str = ""
    razorpay_growth_plan_id: str = ""
    razorpay_agency_plan_id: str = ""

    # App
    secret_key: str = "change-me"
    frontend_url: str = "http://localhost:3000"
    request_timeout: int = 120
    rate_limit_per_minute: int = 600
    database_url: str = ""
    embeddings_service_url: str = ""
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    qdrant_collection_prefix: str = "node_agent"
    qdrant_vector_size: int = 384

@lru_cache
def get_settings() -> Settings:
    return Settings()


def is_configured(value: str) -> bool:
    if not value:
        return False
    lowered = value.strip().lower()
    placeholder_markers = (
        "your-",
        "your_",
        "change-me",
        "placeholder",
        "example.",
    )
    return not any(marker in lowered for marker in placeholder_markers)
