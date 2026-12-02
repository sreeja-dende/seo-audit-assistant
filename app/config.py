"""Settings, read from environment variables (a .env file locally).

Keeping these out of the code means the page limit, timeouts or LLM
provider can change without editing any Python.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent


class Settings:
    # Crawling
    MAX_PAGES: int = int(os.getenv("MAX_PAGES", "50"))              # pages fetched and analysed
    MAX_LINK_CHECKS: int = int(os.getenv("MAX_LINK_CHECKS", "300"))  # extra internal links status-checked
    CONCURRENCY: int = int(os.getenv("CONCURRENCY", "5"))            # parallel requests (stay polite)
    REQUEST_TIMEOUT: float = float(os.getenv("REQUEST_TIMEOUT", "10"))
    USER_AGENT: str = os.getenv("USER_AGENT", "SEOAuditAssistant/1.0 (student project)")
    # Refuse URLs that resolve to private/loopback addresses (stops the API being
    # used to probe internal networks). Tests turn the DNS lookup off.
    BLOCK_PRIVATE_HOSTS: bool = os.getenv("BLOCK_PRIVATE_HOSTS", "true").lower() == "true"

    # Storage
    DB_PATH: str = os.getenv("DB_PATH", str(ROOT / "data" / "audits.db"))

    # LLM (only used to write the action list)
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "none").lower()   # "gemini" or "none"
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    LLM_TIMEOUT: float = float(os.getenv("LLM_TIMEOUT", "30"))


settings = Settings()
