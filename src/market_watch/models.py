from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field


class Evidence(BaseModel):
    claim: str
    value: str
    source: str
    url: str | None = None
    observed_at: datetime
    backend: str


class Conflict(BaseModel):
    field: str
    left: Evidence
    right: Evidence
    adopted_value: str | None = None
    likely_cause: str
    score_impact: float = Field(le=0)


class CandidateScore(BaseModel):
    symbol: str
    quant: float = Field(ge=0, le=60)
    research: float = Field(ge=0, le=40)
    confidence: float = Field(ge=0, le=1)
    vetoed: bool = False
    veto_reason: str | None = None

    @computed_field
    @property
    def total(self) -> float:
        return round(self.quant + self.research, 2)


class HorizonView(BaseModel):
    horizon: Literal["short", "medium", "long"]
    positives: list[str]
    counterevidence: list[str]
    risks: list[str]
    invalidation: list[str]
    key_observations: list[str]
    confidence: float = Field(ge=0, le=1)


class StockResearch(BaseModel):
    symbol: str
    score: CandidateScore
    horizons: list[HorizonView]
    evidence: list[Evidence]
    conflicts: list[Conflict] = Field(default_factory=list)


class MarketSnapshot(BaseModel):
    generated_at: datetime
    regime: str
    risk_score: float = Field(ge=0, le=100)
    metrics: dict[str, float | str]
    evidence: list[Evidence]


class DailyReport(BaseModel):
    generated_at: datetime
    market: MarketSnapshot
    top_candidates: list[CandidateScore]
    focus: list[StockResearch]
    watchlist: list[StockResearch]
    degraded_sources: list[str] = Field(default_factory=list)
