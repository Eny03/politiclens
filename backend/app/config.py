import os
from typing import Optional
from pydantic import BaseModel

# Automatically load .env if present in backend or root directory
for env_candidate in [
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))
]:
    if os.path.isfile(env_candidate):
        try:
            with open(env_candidate, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip("'\"")
                        if k and k not in os.environ:
                            os.environ[k] = v
        except Exception:
            pass

DEFAULT_DB_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "politiclens.db"))
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_FILE.replace(os.sep, '/')}"

class Settings(BaseModel):
    APP_NAME: str = "PoliticLens"
    APP_VERSION: str = "2.0.0"
    AI_ENGINE_VERSION: str = "2.0-precision"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    
    # Database - unified absolute path ensures no divergence between root and backend
    DATABASE_URL: str = os.getenv("DATABASE_URL", DEFAULT_DB_URL)
    
    # Local LLM / Ollama settings (100% open-source)
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_EXTRACTION_MODEL: str = os.getenv("OLLAMA_EXTRACTION_MODEL", "qwen2.5:14b")
    OLLAMA_CHAT_MODEL: str = os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:14b")
    OLLAMA_EMBED_MODEL: str = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3")

    # Cloud LLM Providers (Free-Tier & OpenAI-Compatible)
    GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY", None)
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY", None)
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    GEMINI_FALLBACK_MODEL: str = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.0-flash")

    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY", None)
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    OPENROUTER_API_KEY: Optional[str] = os.getenv("OPENROUTER_API_KEY", None)
    OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")

    LLM_REQUEST_TIMEOUT: float = float(os.getenv("LLM_REQUEST_TIMEOUT", "30.0"))
    LLM_MAX_RETRIES: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
    ENABLE_CHAT_WEB_SEARCH: bool = os.getenv("ENABLE_CHAT_WEB_SEARCH", "true").lower() == "true"
    
    # Ingestion & Scheduler (Scansione e aggiornamento continuo ogni 10 minuti)
    INGESTION_INTERVAL_MINUTES: int = int(os.getenv("INGESTION_INTERVAL_MINUTES", "10"))
    MAX_ARTICLES_PER_FEED: int = int(os.getenv("MAX_ARTICLES_PER_FEED", "5"))
    ENABLE_AUTO_SCHEDULER: bool = os.getenv("ENABLE_AUTO_SCHEDULER", "true").lower() == "true"
    
    # Admin & Device Access Control (Solo da questo PC)
    ADMIN_SECRET_KEY: str = os.getenv("ADMIN_SECRET_KEY", "politiclens-admin-2026-pc")
    
    # Benchmark Parameters (Italia / ISTAT / MEF / Eurostat 2024-2026)
    PIL_NOMINALE_MLD: float = 2120.0        # ~2.120 Mld €
    DEBITO_PUBBLICO_MLD: float = 2950.0     # ~2.950 Mld € (~139% PIL)
    ENTRATE_TRIBUTARIE_MLD: float = 585.0   # ~585 Mld €
    SPESA_SANITARIA_SSN_MLD: float = 136.5  # ~136.5 Mld € (~6.4% PIL)
    SPESA_ISTRUZIONE_MLD: float = 78.0      # ~78 Mld € (~3.7% PIL)
    SPESA_DIFESA_MLD: float = 32.0          # ~32 Mld € (~1.5% PIL)
    MANOVRA_BILANCIO_MEDIA_MLD: float = 30.0 # ~30 Mld € annuali manovra tipica
    DEFICIT_PIL_PCT: float = 3.8            # ~3.8% PIL obiettivo programmatico

settings = Settings()
