from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field, model_validator


class Evidence(BaseModel):
    claim: str
    value: str
    source: str
    url: str | None = None
    observed_at: datetime
    retrieved_at: datetime | None = None
    backend: str


class Conflict(BaseModel):
    field: str
    left: Evidence
    right: Evidence
    adopted_value: str | None = None
    likely_cause: str
    score_impact: float = Field(lt=0)
    confidence_impact: float | None = Field(default=None, lt=0)

    @model_validator(mode="after")
    def validate_unresolved_contract(self) -> "Conflict":
        if self.left.value == self.right.value:
            raise ValueError("conflict values must differ")
        if not self.likely_cause.strip():
            raise ValueError("conflict likely_cause must be non-empty")
        if not (self.adopted_value or "").strip():
            raise ValueError("conflict adopted_value must be non-empty")
        return self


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
    score: float | None = Field(default=None, ge=0, le=100)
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
    core_drivers: list[str] = Field(default_factory=list)
    deduction_reasons: list[str] = Field(default_factory=list)
    score_change: float | None = None

    @model_validator(mode="after")
    def validate_horizons(self) -> "StockResearch":
        horizon_names = [view.horizon for view in self.horizons]
        if len(horizon_names) != 3 or set(horizon_names) != {"short", "medium", "long"}:
            raise ValueError("horizons must contain exactly one short, medium, and long view")
        return self


class MarketSnapshot(BaseModel):
    generated_at: datetime
    regime: str
    risk_score: float = Field(ge=0, le=100)
    metrics: dict[str, float | str]
    evidence: list[Evidence]


class UpcomingEvent(BaseModel):
    scheduled_at: datetime
    title: str
    impact: str
    source: str = ""
    url: str | None = None
    observed_at: datetime | None = None
    retrieved_at: datetime | None = None
    backend: str = ""


class DailyReport(BaseModel):
    generated_at: datetime
    market: MarketSnapshot
    top_candidates: list[CandidateScore]
    focus: list[StockResearch]
    watchlist: list[StockResearch]
    degraded_sources: list[str] = Field(default_factory=list)
    report_date: date | None = None
    market_thesis: str = ""
    macro_impact_chain: list[str] = Field(default_factory=list)
    scan_stats: dict[str, float | str] = Field(default_factory=dict)
    economic_events: list[UpcomingEvent] = Field(default_factory=list)
    earnings_events: list[UpcomingEvent] = Field(default_factory=list)
    company_events: list[UpcomingEvent] = Field(default_factory=list)
    methodology: list[str] = Field(default_factory=list)
    report_status: Literal["normal", "degraded", "closed"] = "normal"
    market_closed: bool = False
    closure_reason: str | None = None
    major_risks: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def infer_legacy_report_status(cls, data: object) -> object:
        """Map legacy closure/degradation flags onto the explicit publication status."""
        if not isinstance(data, dict) or "report_status" in data:
            return data
        normalized = dict(data)
        if normalized.get("market_closed"):
            normalized["report_status"] = "closed"
        elif normalized.get("degraded_sources"):
            normalized["report_status"] = "degraded"
        return normalized
