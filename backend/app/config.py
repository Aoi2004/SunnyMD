from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _csv(name: str, default: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in os.getenv(name, default).split(",") if item.strip())


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    max_file_size_mb: int = int(os.getenv("MAX_FILE_SIZE_MB", "100"))
    temp_dir: Path | None = Path(os.environ["TEMP_DIR"]).expanduser() if os.getenv("TEMP_DIR") else None
    allowed_origins: tuple[str, ...] = _csv(
        "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    allowed_azure_suffixes: tuple[str, ...] = _csv(
        "ALLOWED_AZURE_ENDPOINT_SUFFIXES",
        ".cognitiveservices.azure.com,.services.ai.azure.com,.api.cognitive.microsoft.com",
    )
    enable_plugins: bool = _bool("ENABLE_PLUGINS")
    enable_llm: bool = _bool("ENABLE_LLM")
    enable_azure: bool = _bool("ENABLE_AZURE")
    openai_api_key_configured: bool = bool(os.getenv("OPENAI_API_KEY"))
    docintel_endpoint: str | None = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT") or None
    cu_endpoint: str | None = os.getenv("AZURE_CONTENT_UNDERSTANDING_ENDPOINT") or None
    hackmd_api_token: str | None = os.getenv("HACKMD_API_TOKEN") or None

    @property
    def llm_configured(self) -> bool:
        return self.enable_llm and self.openai_api_key_configured

    @property
    def azure_configured(self) -> bool:
        return self.enable_azure and bool(self.docintel_endpoint or self.cu_endpoint)

    @property
    def hackmd_configured(self) -> bool:
        return bool(self.hackmd_api_token)

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


settings = Settings()
