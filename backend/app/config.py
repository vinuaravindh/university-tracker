"""Environment settings (pydantic-settings). See README for the full list."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Fixed UUID for the single-user prototype. Every owned row carries user_id so
# multi-user (Phase 4) is a migration, not a rewrite.
DEFAULT_APP_USER_ID = "00000000-0000-0000-0000-000000000001"


class Settings(BaseSettings):
    # env_ignore_empty: a blank value in .env (e.g. `DATABASE_URL=`) falls back
    # to the field default instead of overriding it with "".
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    # Database — SQLite by default for zero-setup local runs; point at
    # Supabase/Postgres via DATABASE_URL for the pgvector-backed setup.
    database_url: str = "sqlite:///./unitrack.db"

    # LLM (Gemini free tier first; Ollama as the zero-cost fallback adapter)
    google_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_model_lite: str = "gemini-2.5-flash-lite"
    gemini_embed_model: str = "text-embedding-004"
    ollama_url: str = ""  # e.g. http://localhost:11434
    ollama_model: str = "llama3.1"

    # Search (optional in Phase 0)
    search_provider: str = "searxng"  # or 'tavily'
    searxng_url: str = ""
    tavily_api_key: str = ""

    # Single-user prototype identity
    app_user_id: str = DEFAULT_APP_USER_ID

    # Per-run budgets (critical guardrails on the free tier)
    crawl_max_pages: int = 8
    run_max_llm_calls: int = 12
    run_max_searches: int = 5

    # Facts older than this are surfaced as stale for time-sensitive fields
    stale_after_days: int = 90

    # One bounded LLM call per run reconciles differing candidate values
    # (merges equivalents, flags genuine conflicts). Disable to save quota.
    enable_llm_reconcile: bool = True

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
