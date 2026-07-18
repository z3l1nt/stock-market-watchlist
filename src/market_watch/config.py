from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ScoreWeights(BaseModel):
    quant: int = 60
    research: int = 40


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MARKET_WATCH_", extra="ignore")

    timezone: str = "America/Halifax"
    min_price: float = 5.0
    min_avg_dollar_volume_20d: float = 20_000_000.0
    alpha_daily_budget: int = Field(default=25, ge=1, le=25)
    output_dir: Path = Path("reports")
    cache_dir: Path = Path("data/cache")
    weights: ScoreWeights = Field(default_factory=ScoreWeights)
    watchlist: tuple[str, ...] = (
        "INTC",
        "OUST",
        "MRVL",
        "SYM",
        "GLW",
        "VRT",
        "NVDA",
        "TSM",
        "SPCX",
        "CGNX",
        "IBM",
        "CBRS",
    )
