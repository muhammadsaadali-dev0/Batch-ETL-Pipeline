"""
Central configuration – reads from environment variables with sane defaults.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class APIConfig:
    base_url: str = field(default_factory=lambda: os.getenv("RETAIL_API_BASE_URL", "https://api.mockaroo.com"))
    api_key: str  = field(default_factory=lambda: os.getenv("RETAIL_API_KEY", "demo_key"))
    timeout: int  = int(os.getenv("API_TIMEOUT", "30"))
    max_retries: int = int(os.getenv("API_MAX_RETRIES", "3"))
    retry_backoff: float = float(os.getenv("API_RETRY_BACKOFF", "2.0"))
    page_size: int = int(os.getenv("API_PAGE_SIZE", "500"))


@dataclass(frozen=True)
class DWConfig:
    host:     str = field(default_factory=lambda: os.getenv("DW_HOST", "localhost"))
    port:     int = field(default_factory=lambda: int(os.getenv("DW_PORT", "5433")))
    dbname:   str = field(default_factory=lambda: os.getenv("DW_NAME", "retail_dw"))
    user:     str = field(default_factory=lambda: os.getenv("DW_USER", "dw_user"))
    password: str = field(default_factory=lambda: os.getenv("DW_PASSWORD", "dw_password"))
    pool_min: int = int(os.getenv("DW_POOL_MIN", "1"))
    pool_max: int = int(os.getenv("DW_POOL_MAX", "5"))

    @property
    def dsn(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.dbname} "
            f"user={self.user} password={self.password}"
        )

    @property
    def sqlalchemy_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.dbname}"
        )


@dataclass(frozen=True)
class PipelineConfig:
    batch_size: int  = int(os.getenv("PIPELINE_BATCH_SIZE", "1000"))
    alert_email: str = field(default_factory=lambda: os.getenv("ALERT_EMAIL", "admin@example.com"))
    log_level: str   = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))


api_config      = APIConfig()
dw_config       = DWConfig()
pipeline_config = PipelineConfig()
