# 美股市场每日分析自动化系统实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个每个工作日生成手机友好中文 HTML 美股研究报告的本地 Python 系统，覆盖宏观、全市场扫描、五只重点标的、固定自选股、三周期分析、多源核验和 Codex 手机通知。

**Architecture:** Python 包按领域边界拆分为配置与模型、证券池与缓存、数据适配器、量化评分、研究核验、候选选择、HTML 报告和运行编排。全市场初筛依赖免费批量数据与本地缓存，Alpha Vantage MCP 仅用于预算内深度查询；Agent Reach 和 OpenCLI 负责外部事实交叉验证，冲突进入结构化审计记录并在报告中披露。

**Tech Stack:** Python 3.11+、Pydantic 2、pandas、NumPy、yfinance、httpx、Jinja2、Plotly、Typer、pytest、pytest-httpx、Ruff；Alpha Vantage MCP、Agent Reach、OpenCLI；Codex Automations。

## Global Constraints

- 计划运行时间为周一至周五 09:00，时区固定为 `America/Halifax`。
- 扫描 NYSE、Nasdaq、NYSE American 的普通股和 ADR；排除 OTC、基金、ETF、权证、优先股、空白支票公司及其他非目标证券。
- 最新有效价格不低于 5 美元，20 个交易日平均成交额不低于 2,000 万美元。
- 固定自选股为 `INTC, OUST, MRVL, SYM, GLW, VRT, NVDA, TSM, SPCX, CGNX, IBM, CBRS`。
- 综合评分严格为 60% 量化与 40% 基本面及事件校验。
- Alpha Vantage 免费账户按每秒最多一次、每天最多 25 次请求设计，并以运行时真实返回为准。
- 关键事实必须由一手来源、Agent Reach、OpenCLI 或其他独立来源交叉验证；未解决矛盾必须在报告中披露并影响置信度。
- 输出只用于研究，不得包含交易指令；HTML 必须显示“不构成投资建议”。
- API Key、OAuth 凭据和 Cookie 不得写入项目、HTML、测试夹具、日志或 Git。

---

## 文件结构

```text
pyproject.toml                         项目元数据、运行依赖和测试工具配置
.gitignore                             忽略缓存、报告、秘密和视觉草图
src/market_watch/__init__.py           包版本
src/market_watch/config.py             配置、评分权重和自选股
src/market_watch/models.py             跨组件 Pydantic 数据契约
src/market_watch/calendar.py           Halifax 时区与交易日策略
src/market_watch/cache.py              原始/标准化数据缓存和运行审计
src/market_watch/universe.py           上市证券清单及过滤规则
src/market_watch/providers/base.py     数据提供商协议与错误类型
src/market_watch/providers/free.py     Nasdaq Trader 与 yfinance 批量数据
src/market_watch/providers/macro.py    FRED 宏观数据
src/market_watch/providers/alpha.py    Alpha Vantage MCP 调用预算适配器
src/market_watch/verification.py       Agent Reach/OpenCLI 交叉验证和冲突解析
src/market_watch/quant.py              量化因子及 60 分评分
src/market_watch/research.py           基本面/事件 40 分评分及三周期分析
src/market_watch/selection.py          候选排序、否决和行业集中度规则
src/market_watch/report.py             Jinja2/Plotly 单文件 HTML 渲染
src/market_watch/pipeline.py           端到端编排与降级
src/market_watch/cli.py                `market-watch run` 命令
templates/daily_report.html.j2         仪表盘优先 HTML 模板
tests/                                 与上述模块一一对应的测试
scripts/run_daily.ps1                  Windows/Codex 自动化稳定入口
docs/operations.md                     安装、运行、授权、故障和恢复说明
```

### Task 1: 项目骨架、配置和跨组件数据契约

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `src/market_watch/__init__.py`
- Create: `src/market_watch/config.py`
- Create: `src/market_watch/models.py`
- Test: `tests/test_config_models.py`

**Interfaces:**
- Produces: `Settings`, `ScoreWeights`, `MarketSnapshot`, `Evidence`, `Conflict`, `CandidateScore`, `HorizonView`, `StockResearch`, `DailyReport`。

- [ ] **Step 1: 写入失败测试，锁定权重、自选股和秘密隔离**

```python
# tests/test_config_models.py
from market_watch.config import Settings
from market_watch.models import CandidateScore


def test_default_weights_and_watchlist() -> None:
    settings = Settings()
    assert settings.weights.quant == 60
    assert settings.weights.research == 40
    assert settings.watchlist == (
        "INTC", "OUST", "MRVL", "SYM", "GLW", "VRT",
        "NVDA", "TSM", "SPCX", "CGNX", "IBM", "CBRS",
    )
    assert settings.alpha_daily_budget == 25


def test_candidate_total_is_derived_and_bounded() -> None:
    score = CandidateScore(symbol="IBM", quant=51.0, research=31.0, confidence=0.8)
    assert score.total == 82.0
```

- [ ] **Step 2: 创建依赖清单并运行测试，确认因包不存在而失败**

```toml
# pyproject.toml
[build-system]
requires = ["hatchling>=1.25"]
build-backend = "hatchling.build"

[project]
name = "market-watch"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "httpx>=0.27,<1",
  "exchange-calendars>=4.6,<5",
  "jinja2>=3.1,<4",
  "numpy>=2,<3",
  "pandas>=2.2,<3",
  "plotly>=5.24,<7",
  "pydantic>=2.9,<3",
  "pydantic-settings>=2.5,<3",
  "typer>=0.12,<1",
  "yfinance>=0.2.65,<1",
]

[project.optional-dependencies]
dev = ["pytest>=8,<9", "pytest-httpx>=0.30,<1", "ruff>=0.7,<1"]

[project.scripts]
market-watch = "market_watch.cli:app"

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py311"
```

Run: `python -m pip install -e ".[dev]"`，然后 `python -m pytest tests/test_config_models.py -q`  
Expected: FAIL，提示 `ModuleNotFoundError: market_watch`。

- [ ] **Step 3: 实现最小配置与模型**

```python
# src/market_watch/config.py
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
    weights: ScoreWeights = ScoreWeights()
    watchlist: tuple[str, ...] = (
        "INTC", "OUST", "MRVL", "SYM", "GLW", "VRT",
        "NVDA", "TSM", "SPCX", "CGNX", "IBM", "CBRS",
    )
```

```python
# src/market_watch/models.py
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


class StockResearch(BaseModel):
    symbol: str
    score: CandidateScore
    horizons: list[HorizonView]
    evidence: list[Evidence]
    conflicts: list[Conflict] = []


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
    degraded_sources: list[str] = []
```

```python
# src/market_watch/__init__.py
__version__ = "0.1.0"
```

```gitignore
# .gitignore
.env
.venv/
__pycache__/
.pytest_cache/
.ruff_cache/
.superpowers/
data/cache/
reports/
*.log
```

- [ ] **Step 4: 运行测试和静态检查**

Run: `python -m pytest tests/test_config_models.py -q`  
Expected: `2 passed`。  
Run: `python -m ruff check src tests`  
Expected: `All checks passed!`

- [ ] **Step 5: 提交**

```bash
git add pyproject.toml .gitignore src/market_watch tests/test_config_models.py
git commit -m "build: scaffold market watch domain models"
```

### Task 2: 交易日、证券池和本地缓存

**Files:**
- Create: `src/market_watch/calendar.py`
- Create: `src/market_watch/cache.py`
- Create: `src/market_watch/universe.py`
- Test: `tests/test_calendar_universe_cache.py`

**Interfaces:**
- Consumes: `Settings`。
- Produces: `is_scheduled_run(now) -> bool`, `filter_universe(listings, bars, settings) -> DataFrame`, `JsonCache`。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_calendar_universe_cache.py
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from market_watch.calendar import is_scheduled_run
from market_watch.config import Settings
from market_watch.universe import filter_universe


def test_schedule_uses_halifax_weekdays() -> None:
    monday = datetime(2026, 7, 20, 9, 0, tzinfo=ZoneInfo("America/Halifax"))
    sunday = datetime(2026, 7, 19, 9, 0, tzinfo=ZoneInfo("America/Halifax"))
    assert is_scheduled_run(monday)
    assert not is_scheduled_run(sunday)


def test_schedule_skips_us_market_holiday() -> None:
    observed_independence_day = datetime(2026, 7, 3, 9, 0, tzinfo=ZoneInfo("America/Halifax"))
    assert not is_scheduled_run(observed_independence_day)


def test_universe_filters_type_price_and_liquidity() -> None:
    listings = pd.DataFrame([
        {"symbol": "GOOD", "exchange": "NASDAQ", "security_type": "Common Stock"},
        {"symbol": "ETF1", "exchange": "NASDAQ", "security_type": "ETF"},
        {"symbol": "LOW", "exchange": "NYSE", "security_type": "Common Stock"},
    ])
    bars = pd.DataFrame([
        {"symbol": "GOOD", "close": 20.0, "avg_dollar_volume_20d": 30_000_000},
        {"symbol": "ETF1", "close": 20.0, "avg_dollar_volume_20d": 30_000_000},
        {"symbol": "LOW", "close": 4.0, "avg_dollar_volume_20d": 30_000_000},
    ])
    result = filter_universe(listings, bars, Settings())
    assert result["symbol"].tolist() == ["GOOD"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_calendar_universe_cache.py -q`  
Expected: FAIL，提示缺少 `market_watch.calendar`。

- [ ] **Step 3: 实现日历、缓存和证券池过滤**

```python
# src/market_watch/calendar.py
from datetime import datetime
import pandas as pd
import exchange_calendars as xcals


def is_scheduled_run(now: datetime) -> bool:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if now.weekday() >= 5 or now.hour != 9:
        return False
    calendar = xcals.get_calendar("XNYS")
    return calendar.is_session(pd.Timestamp(now.date()))
```

```python
# src/market_watch/cache.py
import json
from pathlib import Path
from typing import Any


class JsonCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, value: dict[str, Any]) -> Path:
        target = self.root / f"{key}.json"
        target.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding="utf-8")
        return target

    def get(self, key: str) -> dict[str, Any] | None:
        target = self.root / f"{key}.json"
        return json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
```

```python
# src/market_watch/universe.py
import pandas as pd
from market_watch.config import Settings


ALLOWED_TYPES = {"Common Stock", "ADR"}
ALLOWED_EXCHANGES = {"NASDAQ", "NYSE", "NYSE AMERICAN"}


def filter_universe(
    listings: pd.DataFrame, bars: pd.DataFrame, settings: Settings
) -> pd.DataFrame:
    merged = listings.merge(bars, on="symbol", how="inner")
    keep = (
        merged["exchange"].str.upper().isin(ALLOWED_EXCHANGES)
        & merged["security_type"].isin(ALLOWED_TYPES)
        & merged["close"].ge(settings.min_price)
        & merged["avg_dollar_volume_20d"].ge(settings.min_avg_dollar_volume_20d)
    )
    return merged.loc[keep].sort_values("symbol").reset_index(drop=True)
```

- [ ] **Step 4: 运行测试**

Run: `python -m pytest tests/test_calendar_universe_cache.py -q`  
Expected: `2 passed`。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/calendar.py src/market_watch/cache.py src/market_watch/universe.py tests/test_calendar_universe_cache.py
git commit -m "feat: add scheduled universe filtering and cache"
```

### Task 3: 免费批量行情与宏观数据适配器

**Files:**
- Create: `src/market_watch/providers/__init__.py`
- Create: `src/market_watch/providers/base.py`
- Create: `src/market_watch/providers/free.py`
- Create: `src/market_watch/providers/macro.py`
- Test: `tests/providers/test_free_macro.py`

**Interfaces:**
- Produces: `ProviderError`, `NasdaqTraderProvider.fetch_listings()`, `YahooBatchProvider.fetch_daily(symbols)`, `FredProvider.fetch_series(series_id)`。

- [ ] **Step 1: 写 HTTP 解析失败测试**

```python
# tests/providers/test_free_macro.py
import pandas as pd
from market_watch.providers.free import parse_nasdaq_trader
from market_watch.providers.macro import parse_fred_observations


def test_parse_nasdaq_trader_normalizes_common_stock() -> None:
    text = "Symbol|Security Name|Test Issue|ETF|Market Category\nIBM|IBM Common Stock|N|N|Q\nFile Creation Time: x"
    result = parse_nasdaq_trader(text, "NASDAQ")
    assert result.to_dict("records") == [
        {"symbol": "IBM", "exchange": "NASDAQ", "security_type": "Common Stock"}
    ]


def test_parse_fred_drops_missing_values() -> None:
    payload = {"observations": [{"date": "2026-07-01", "value": "4.2"}, {"date": "2026-07-02", "value": "."}]}
    result = parse_fred_observations(payload)
    assert isinstance(result, pd.Series)
    assert result.iloc[-1] == 4.2
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/providers/test_free_macro.py -q`  
Expected: FAIL，提示缺少 provider 模块。

- [ ] **Step 3: 实现提供商协议与解析函数**

```python
# src/market_watch/providers/base.py
class ProviderError(RuntimeError):
    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
```

```python
# src/market_watch/providers/free.py
from io import StringIO
import httpx
import pandas as pd
import yfinance as yf
from market_watch.providers.base import ProviderError


def parse_nasdaq_trader(text: str, exchange: str) -> pd.DataFrame:
    rows = [line for line in text.splitlines() if "|" in line and not line.startswith("File Creation Time")]
    raw = pd.read_csv(StringIO("\n".join(rows)), sep="|")
    symbol_col = "Symbol" if "Symbol" in raw else "ACT Symbol"
    etf = raw.get("ETF", pd.Series("N", index=raw.index)).eq("Y")
    security_type = pd.Series("Common Stock", index=raw.index).mask(etf, "ETF")
    return pd.DataFrame({
        "symbol": raw[symbol_col].str.strip(),
        "exchange": exchange,
        "security_type": security_type,
    })


class NasdaqTraderProvider:
    URLS = {
        "NASDAQ": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
        "NYSE": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
    }

    def fetch_listings(self) -> pd.DataFrame:
        frames = []
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            for exchange, url in self.URLS.items():
                response = client.get(url)
                if response.status_code != 200:
                    raise ProviderError("nasdaq_trader", f"HTTP {response.status_code}")
                frames.append(parse_nasdaq_trader(response.text, exchange))
        return pd.concat(frames, ignore_index=True)


class YahooBatchProvider:
    def fetch_daily(self, symbols: list[str], period: str = "1y") -> pd.DataFrame:
        if not symbols:
            return pd.DataFrame()
        frame = yf.download(symbols, period=period, group_by="ticker", threads=True, progress=False)
        if frame.empty:
            raise ProviderError("yahoo", "empty daily response")
        return frame
```

```python
# src/market_watch/providers/macro.py
import pandas as pd
import httpx
from market_watch.providers.base import ProviderError


def parse_fred_observations(payload: dict) -> pd.Series:
    rows = [(row["date"], row["value"]) for row in payload["observations"] if row["value"] != "."]
    return pd.Series({pd.Timestamp(date): float(value) for date, value in rows}).sort_index()


class FredProvider:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key

    def fetch_series(self, series_id: str) -> pd.Series:
        params = {"series_id": series_id, "file_type": "json"}
        if self.api_key:
            params["api_key"] = self.api_key
        response = httpx.get("https://api.stlouisfed.org/fred/series/observations", params=params, timeout=30)
        if response.status_code != 200:
            raise ProviderError("fred", f"HTTP {response.status_code}")
        return parse_fred_observations(response.json())
```

```python
# src/market_watch/providers/__init__.py
from .base import ProviderError

__all__ = ["ProviderError"]
```

- [ ] **Step 4: 运行 provider 测试**

Run: `python -m pytest tests/providers/test_free_macro.py -q`  
Expected: `2 passed`。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/providers tests/providers/test_free_macro.py
git commit -m "feat: add free market and macro providers"
```

### Task 4: Alpha Vantage MCP 调用预算与 Agent Reach/OpenCLI 真实性核验

**Files:**
- Create: `src/market_watch/providers/alpha.py`
- Create: `src/market_watch/verification.py`
- Test: `tests/test_alpha_verification.py`

**Interfaces:**
- Produces: `AlphaBudget.call(tool, payload)`, `Verifier.compare(field, evidence)`, `Verifier.opencli_quote(symbol)`, `Verifier.agent_reach_doctor()`。

- [ ] **Step 1: 写失败测试，锁定限流与矛盾披露**

```python
# tests/test_alpha_verification.py
from datetime import datetime, timezone
import pytest
from market_watch.models import Evidence
from market_watch.providers.alpha import AlphaBudget, AlphaBudgetExceeded
from market_watch.verification import Verifier


def evidence(value: str, backend: str) -> Evidence:
    return Evidence(claim="IBM close", value=value, source=backend, observed_at=datetime.now(timezone.utc), backend=backend)


def test_alpha_budget_stops_at_daily_limit() -> None:
    budget = AlphaBudget(limit=2, min_interval_seconds=0)
    assert budget.reserve() == 1
    assert budget.reserve() == 2
    with pytest.raises(AlphaBudgetExceeded):
        budget.reserve()


def test_conflicting_values_reduce_score() -> None:
    conflicts = Verifier().compare("close", [evidence("212.67", "alpha"), evidence("213.10", "opencli")])
    assert len(conflicts) == 1
    assert conflicts[0].score_impact < 0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_alpha_verification.py -q`  
Expected: FAIL，提示缺少 `market_watch.providers.alpha`。

- [ ] **Step 3: 实现预算与验证器**

```python
# src/market_watch/providers/alpha.py
import time
from collections.abc import Callable
from typing import Any


class AlphaBudgetExceeded(RuntimeError):
    pass


class AlphaBudget:
    def __init__(self, limit: int = 25, min_interval_seconds: float = 1.0) -> None:
        self.limit = limit
        self.min_interval_seconds = min_interval_seconds
        self.used = 0
        self.last_call = 0.0

    def reserve(self) -> int:
        if self.used >= self.limit:
            raise AlphaBudgetExceeded(f"Alpha Vantage daily budget exhausted: {self.limit}")
        wait = self.min_interval_seconds - (time.monotonic() - self.last_call)
        if wait > 0:
            time.sleep(wait)
        self.used += 1
        self.last_call = time.monotonic()
        return self.used

    def call(self, tool: Callable[..., Any], payload: dict[str, Any]) -> Any:
        self.reserve()
        result = tool(**payload)
        if isinstance(result, dict) and result.get("error", {}).get("type") == "rate_limit":
            raise AlphaBudgetExceeded(result["error"]["message"])
        return result
```

```python
# src/market_watch/verification.py
import json
import subprocess
from pathlib import Path
from market_watch.models import Conflict, Evidence


class Verifier:
    def __init__(self, user_profile: Path | None = None) -> None:
        self.user_profile = user_profile or Path.home()

    def compare(self, field: str, evidence: list[Evidence]) -> list[Conflict]:
        if len(evidence) < 2 or len({item.value for item in evidence}) == 1:
            return []
        return [Conflict(
            field=field,
            left=evidence[0],
            right=evidence[1],
            likely_cause="时点、复权、币种、时区或来源刷新延迟尚未消除",
            score_impact=-3.0,
        )]

    def agent_reach_doctor(self) -> dict:
        launcher = self.user_profile / ".agent-reach" / "agent-reach.ps1"
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-File", str(launcher), "doctor", "--json"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return json.loads(completed.stdout)

    def opencli_quote(self, symbol: str) -> str:
        command = self.user_profile / ".agent-reach" / "npm" / "opencli.cmd"
        completed = subprocess.run(
            [str(command), "yahoo-finance", "quote", symbol, "-f", "json"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        return completed.stdout
```

- [ ] **Step 4: 运行单元测试和一次显式环境体检**

Run: `python -m pytest tests/test_alpha_verification.py -q`  
Expected: `2 passed`。  
Run: `& "$env:USERPROFILE\.agent-reach\agent-reach.ps1" doctor --json`  
Expected: 输出 JSON；报告运行时只启用 `active_backend` 非空的渠道。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/providers/alpha.py src/market_watch/verification.py tests/test_alpha_verification.py
git commit -m "feat: add Alpha budget and source verification"
```

### Task 5: 量化 60 分、研究 40 分和三周期分析

**Files:**
- Create: `src/market_watch/quant.py`
- Create: `src/market_watch/research.py`
- Test: `tests/test_scoring_research.py`

**Interfaces:**
- Consumes: 标准化行情/基本面 `DataFrame`、`Evidence`、`Conflict`。
- Produces: `score_quant(frame) -> DataFrame`, `ResearchScorer.score(...) -> CandidateScore`, `build_horizons(...) -> list[HorizonView]`。

- [ ] **Step 1: 写失败测试锁定 60/40 上限和三周期结构**

```python
# tests/test_scoring_research.py
import pandas as pd
from market_watch.quant import score_quant
from market_watch.research import ResearchScorer, build_horizons


def test_quant_score_is_bounded_to_sixty() -> None:
    frame = pd.DataFrame([{ "symbol": "IBM", "momentum": 2.0, "volume": 1.0, "revisions": 0.5, "value": 0.0, "risk": -0.5 }])
    scored = score_quant(frame)
    assert 0 <= scored.loc[0, "quant_score"] <= 60


def test_research_score_and_three_horizons() -> None:
    score = ResearchScorer().score(internal=0.8, external=0.6, quality=0.9, conflict_penalty=-3)
    horizons = build_horizons("IBM", ["动量改善"], ["估值偏高"], ["事件风险"])
    assert 0 <= score <= 40
    assert [item.horizon for item in horizons] == ["short", "medium", "long"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_scoring_research.py -q`  
Expected: FAIL，提示缺少评分模块。

- [ ] **Step 3: 实现评分公式与三周期输出**

```python
# src/market_watch/quant.py
import numpy as np
import pandas as pd


WEIGHTS = {"momentum": 18, "volume": 14, "revisions": 12, "value": 8, "risk": 8}


def percentile(series: pd.Series) -> pd.Series:
    return series.rank(pct=True, method="average").fillna(0.5)


def score_quant(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    score = pd.Series(0.0, index=result.index)
    for field, weight in WEIGHTS.items():
        factor = -result[field] if field == "risk" else result[field]
        score += percentile(factor) * weight
    result["quant_score"] = np.clip(score, 0, 60).round(2)
    return result
```

```python
# src/market_watch/research.py
from market_watch.models import HorizonView


class ResearchScorer:
    def score(self, internal: float, external: float, quality: float, conflict_penalty: float = 0) -> float:
        raw = internal * 20 + external * 14 + quality * 6 + conflict_penalty
        return round(min(40.0, max(0.0, raw)), 2)


def build_horizons(symbol: str, positives: list[str], counterevidence: list[str], risks: list[str]) -> list[HorizonView]:
    invalidation = [f"{symbol} 的关键驱动未按预期兑现或数据源出现重大未解决矛盾"]
    return [
        HorizonView(horizon="short", positives=positives, counterevidence=counterevidence, risks=risks, invalidation=invalidation),
        HorizonView(horizon="medium", positives=positives, counterevidence=counterevidence, risks=risks, invalidation=invalidation),
        HorizonView(horizon="long", positives=positives, counterevidence=counterevidence, risks=risks, invalidation=invalidation),
    ]
```

- [ ] **Step 4: 运行测试**

Run: `python -m pytest tests/test_scoring_research.py -q`  
Expected: `2 passed`。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/quant.py src/market_watch/research.py tests/test_scoring_research.py
git commit -m "feat: score quant research and investment horizons"
```

### Task 6: 候选选择、否决和不足五只处理

**Files:**
- Create: `src/market_watch/selection.py`
- Test: `tests/test_selection.py`

**Interfaces:**
- Consumes: `list[CandidateScore]`。
- Produces: `select_focus(scores, limit=5) -> list[CandidateScore]`。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_selection.py
from market_watch.models import CandidateScore
from market_watch.selection import select_focus


def test_vetoed_candidates_are_never_selected() -> None:
    scores = [
        CandidateScore(symbol="BAD", quant=60, research=40, confidence=1, vetoed=True, veto_reason="未解决重大冲突"),
        CandidateScore(symbol="GOOD", quant=50, research=30, confidence=.8),
    ]
    assert [item.symbol for item in select_focus(scores)] == ["GOOD"]


def test_selection_does_not_pad_to_five() -> None:
    scores = [CandidateScore(symbol="ONLY", quant=40, research=20, confidence=.7)]
    assert len(select_focus(scores, limit=5)) == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_selection.py -q`  
Expected: FAIL，提示缺少选择模块。

- [ ] **Step 3: 实现最小选择器**

```python
# src/market_watch/selection.py
from market_watch.models import CandidateScore


def select_focus(scores: list[CandidateScore], limit: int = 5) -> list[CandidateScore]:
    eligible = [item for item in scores if not item.vetoed]
    return sorted(eligible, key=lambda item: (item.total, item.confidence), reverse=True)[:limit]
```

- [ ] **Step 4: 运行测试**

Run: `python -m pytest tests/test_selection.py -q`  
Expected: `2 passed`。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/selection.py tests/test_selection.py
git commit -m "feat: select focus stocks with veto rules"
```

### Task 7: 仪表盘优先单文件 HTML 报告

**Files:**
- Create: `src/market_watch/report.py`
- Create: `templates/daily_report.html.j2`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `DailyReport`。
- Produces: `render_report(report, template_dir, output) -> Path`。

- [ ] **Step 1: 写失败测试，检查布局、矛盾与免责声明**

```python
# tests/test_report.py
from datetime import datetime, timezone
from pathlib import Path
from market_watch.models import DailyReport, MarketSnapshot
from market_watch.report import render_report


def test_html_contains_dashboard_conflicts_and_disclaimer(tmp_path: Path) -> None:
    report = DailyReport(
        generated_at=datetime.now(timezone.utc),
        market=MarketSnapshot(generated_at=datetime.now(timezone.utc), regime="谨慎偏多", risk_score=68, metrics={"VIX": 17.4}, evidence=[]),
        top_candidates=[], focus=[], watchlist=[], degraded_sources=["Alpha Vantage rate limited"],
    )
    target = render_report(report, Path("templates"), tmp_path / "daily.html")
    html = target.read_text(encoding="utf-8")
    assert "美股晨报" in html
    assert "Alpha Vantage rate limited" in html
    assert "不构成投资建议" in html
    assert '<meta name="viewport"' in html
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_report.py -q`  
Expected: FAIL，提示缺少报告模块。

- [ ] **Step 3: 实现渲染器与移动端模板**

```python
# src/market_watch/report.py
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from market_watch.models import DailyReport


def render_report(report: DailyReport, template_dir: Path, output: Path) -> Path:
    env = Environment(loader=FileSystemLoader(template_dir), autoescape=select_autoescape(["html"]))
    html = env.get_template("daily_report.html.j2").render(report=report)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
```

```html
<!-- templates/daily_report.html.j2 -->
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>美股晨报</title><style>
body{margin:0;background:#eef2f7;color:#182536;font:15px/1.55 system-ui,"Microsoft YaHei",sans-serif}.page{max-width:760px;margin:auto;padding:18px}.hero{background:#152944;color:#fff;border-radius:18px;padding:18px}.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.card{background:#fff;border-radius:14px;padding:14px;margin:12px 0;box-shadow:0 6px 20px #1a2a4212}.warn{border-left:4px solid #e5a52d;background:#fff5e5}.score{font-size:24px;font-weight:800}@media(max-width:520px){.grid{grid-template-columns:1fr 1fr}.page{padding:10px}}
</style></head><body><main class="page"><header><small>US MARKET WATCH</small><h1>美股晨报</h1><time>{{ report.generated_at }}</time></header>
<section class="hero"><small>市场状态</small><h2>{{ report.market.regime }}</h2><div class="score">风险分 {{ report.market.risk_score }}/100</div></section>
<section class="grid">{% for name,value in report.market.metrics.items() %}<div class="card"><small>{{ name }}</small><div class="score">{{ value }}</div></div>{% endfor %}</section>
{% if report.degraded_sources %}<section class="card warn"><h2>数据降级与矛盾</h2><ul>{% for item in report.degraded_sources %}<li>{{ item }}</li>{% endfor %}</ul></section>{% endif %}
<section><h2>今日重点标的</h2>{% for stock in report.focus %}<article class="card"><h3>{{ stock.symbol }} <span class="score">{{ stock.score.total }}</span></h3><p>量化 {{ stock.score.quant }}/60 · 基本面与事件 {{ stock.score.research }}/40</p>{% for conflict in stock.conflicts %}<div class="warn">数据矛盾：{{ conflict.field }}；{{ conflict.left.value }} vs {{ conflict.right.value }}；评分影响 {{ conflict.score_impact }}</div>{% endfor %}</article>{% endfor %}</section>
<section><h2>自选股监控</h2>{% for stock in report.watchlist %}<article class="card"><h3>{{ stock.symbol }}</h3><p>综合分 {{ stock.score.total }}，置信度 {{ stock.score.confidence }}</p></article>{% endfor %}</section>
<footer class="card warn">本报告仅供数据研究与信息参考，不构成投资、交易、税务或法律建议。</footer></main></body></html>
```

- [ ] **Step 4: 运行测试并在浏览器检查 390px 宽度**

Run: `python -m pytest tests/test_report.py -q`  
Expected: `1 passed`。  
Run: `python -c "from pathlib import Path; print(Path('templates/daily_report.html.j2').exists())"`  
Expected: `True`。浏览器设备模拟宽度 390px 时，无正文横向滚动且文字无需缩放。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/report.py templates/daily_report.html.j2 tests/test_report.py
git commit -m "feat: render mobile dashboard HTML report"
```

### Task 8: 端到端管线、CLI、降级和运行脚本

**Files:**
- Create: `src/market_watch/pipeline.py`
- Create: `src/market_watch/cli.py`
- Create: `scripts/run_daily.ps1`
- Test: `tests/test_pipeline_cli.py`

**Interfaces:**
- Consumes: Tasks 1–7 的所有公开接口。
- Produces: `run_daily(settings, providers, verifier) -> Path` 和 `market-watch run --as-of YYYY-MM-DD`。

- [ ] **Step 1: 写失败测试，验证 provider 失败仍生成降级报告**

```python
# tests/test_pipeline_cli.py
from pathlib import Path
from market_watch.config import Settings
from market_watch.pipeline import run_daily


class FailingProviders:
    def build_report_data(self):
        raise RuntimeError("primary source unavailable")


def test_pipeline_writes_degraded_html(tmp_path: Path) -> None:
    settings = Settings(output_dir=tmp_path)
    target = run_daily(settings, FailingProviders(), verifier=None)
    assert target.exists()
    assert "primary source unavailable" in target.read_text(encoding="utf-8")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_pipeline_cli.py -q`  
Expected: FAIL，提示缺少 pipeline。

- [ ] **Step 3: 实现降级编排、CLI 与 PowerShell 入口**

```python
# src/market_watch/pipeline.py
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from market_watch.config import Settings
from market_watch.models import DailyReport, MarketSnapshot
from market_watch.report import render_report


def run_daily(settings: Settings, providers, verifier) -> Path:
    now = datetime.now(ZoneInfo(settings.timezone))
    degraded: list[str] = []
    try:
        report = providers.build_report_data()
    except Exception as exc:
        degraded.append(str(exc))
        report = DailyReport(
            generated_at=now,
            market=MarketSnapshot(generated_at=now, regime="数据降级", risk_score=50, metrics={}, evidence=[]),
            top_candidates=[], focus=[], watchlist=[], degraded_sources=degraded,
        )
    output = settings.output_dir / now.strftime("%Y-%m-%d") / "report.html"
    return render_report(report, Path("templates"), output)
```

```python
# src/market_watch/cli.py
import typer
from market_watch.config import Settings
from market_watch.pipeline import run_daily

app = typer.Typer(no_args_is_help=True)


class RuntimeProviders:
    def __init__(self, prepared_report: Path = Path("data/cache/daily_report.json")) -> None:
        self.prepared_report = prepared_report

    def build_report_data(self) -> DailyReport:
        if not self.prepared_report.exists():
            raise FileNotFoundError(
                "data/cache/daily_report.json is missing; the Codex automation must prepare it"
            )
        return DailyReport.model_validate_json(
            self.prepared_report.read_text(encoding="utf-8")
        )


@app.command()
def run() -> None:
    target = run_daily(Settings(), RuntimeProviders(), verifier=None)
    typer.echo(str(target.resolve()))
```

在 `cli.py` 顶部同时加入：

```python
from pathlib import Path
from market_watch.models import DailyReport
```

```powershell
# scripts/run_daily.ps1
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
& '.\.venv\Scripts\python.exe' -m market_watch.cli run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

- [ ] **Step 4: 增加准备报告契约测试并运行全部测试**

在 `tests/test_pipeline_cli.py` 追加：

```python
import json
from datetime import datetime, timezone
from market_watch.cli import RuntimeProviders


def test_runtime_provider_loads_validated_prepared_report(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    payload = {
        "generated_at": now.isoformat(),
        "market": {
            "generated_at": now.isoformat(),
            "regime": "中性",
            "risk_score": 50,
            "metrics": {"VIX": 18.0},
            "evidence": [],
        },
        "top_candidates": [],
        "focus": [],
        "watchlist": [],
        "degraded_sources": [],
    }
    source = tmp_path / "daily_report.json"
    source.write_text(json.dumps(payload), encoding="utf-8")
    report = RuntimeProviders(source).build_report_data()
    assert report.market.regime == "中性"
```

Run: `python -m pytest -q`  
Expected: 全部 PASS。  
Run: `python -m ruff check src tests`  
Expected: `All checks passed!`。  
Run: `powershell -NoProfile -File scripts/run_daily.ps1`  
Expected: 当 `data/cache/daily_report.json` 存在时输出绝对 HTML 路径；缺失时仍生成含明确缺失原因的降级 HTML。

- [ ] **Step 5: 提交**

```bash
git add src/market_watch/pipeline.py src/market_watch/cli.py scripts/run_daily.ps1 tests/test_pipeline_cli.py
git commit -m "feat: run daily analysis pipeline with degradation"
```

### Task 9: 操作文档、验收演练和 Codex 工作日自动化

**Files:**
- Create: `docs/operations.md`
- Create: `README.md`
- Test: `tests/test_acceptance.py`

**Interfaces:**
- Produces: 可重复安装/运行说明、验收测试和一个 Codex 本地 cron automation。

- [ ] **Step 1: 写验收测试，锁定必需章节、自选股和秘密扫描**

```python
# tests/test_acceptance.py
from pathlib import Path


def test_operations_covers_required_runbook() -> None:
    text = Path("docs/operations.md").read_text(encoding="utf-8")
    for phrase in ["America/Halifax", "Agent Reach", "OpenCLI", "Alpha Vantage", "数据矛盾", "不构成投资建议"]:
        assert phrase in text


def test_tracked_files_do_not_contain_api_key_marker() -> None:
    forbidden = ["apikey=", "YOUR_API_KEY"]
    for path in Path("src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert all(item not in text for item in forbidden)
```

- [ ] **Step 2: 写操作手册并运行验收测试**

`docs/operations.md` 必须给出以下确切命令和行为：

```markdown
# 运维手册

## 安装
`python -m venv .venv`
`.\.venv\Scripts\python.exe -m pip install -e ".[dev]"`

## 手工运行
`powershell -NoProfile -File scripts/run_daily.ps1`

## 数据验证
运行前执行 `& "$env:USERPROFILE\.agent-reach\agent-reach.ps1" doctor --json`；只使用 active_backend 非空的渠道。重点标的使用 OpenCLI Yahoo Finance/Barchart 或一手来源复核。未解决差异写入“数据矛盾”，说明来源、时间戳、口径与评分影响。

## Alpha Vantage
通过 Codex MCP OAuth 授权，不在项目中保存 API Key。免费额度按 1 请求/秒和 25 请求/日预算执行，运行时返回限制优先。

## 输出
报告位于 `reports/YYYY-MM-DD/report.html`，时区为 `America/Halifax`，并包含“不构成投资建议”。
```

Run: `python -m pytest tests/test_acceptance.py -q`  
Expected: `2 passed`。

- [ ] **Step 3: 执行五种验收场景**

Run and record results in `docs/operations.md`:

1. 正常网络运行：生成完整 HTML。
2. 禁用 Alpha Vantage：生成备用源报告并显示降级横幅。
3. 构造两个来源不同收盘价：显示“数据矛盾”及负评分影响。
4. 只提供三只合格候选：报告只显示三只，不补足五只。
5. 周末或 XNYS 休市日：定时自动化跳过，不生成或覆盖报表；显式手工运行可保留 `closed` 简版报告。

Expected: 五个场景均有明确输出路径或可追溯错误，不产生空白 HTML。

- [ ] **Step 4: 创建 Codex 自动化**

使用 Codex automation 工具创建本地 cron automation，字段如下：

```text
name: 美股工作日晨报
kind: cron
status: active
executionEnvironment: local
destination: local
project: 当前 Stock-market Watchlist 项目
schedule: 周一至周五 09:00，America/Halifax
notificationPolicy: all_runs
prompt: 先将调用时间转换为 America/Halifax 并检查 XNYS 日历；周末或 XNYS 休市日直接跳过，不生成 data/cache/daily_report.json，也不生成或覆盖 HTML。交易日才在当前项目生成 data/cache/daily_report.json，并执行 scripts/run_daily.ps1。先运行 Agent Reach doctor 并按 active_backend 选择验证渠道；用免费批量数据运行证券池过滤和 60 分量化评分，取前 20 名；Alpha Vantage MCP 调用至少间隔一秒且每日不超过 25 次，并用 OpenCLI `yahoo-finance quote SYMBOL -f json` 与一手来源复核重点事实，形成 40 分基本面与事件评分、三周期分析、最多五只非否决重点标的和全部固定自选股。daily_report.json 必须通过 market_watch.models.DailyReport 及发布域校验，旧日期不得改写。若来源矛盾，必须并列真实差异来源、URL、数据与抓取时间、后端、可能原因、采用口径、负评分影响和准确的置信度影响。随后验证 HTML 存在、包含生成时间和免责声明；完成后通知用户报告路径，失败时通知具体错误和可恢复步骤。
```

创建后使用 automation view 检查时区、工作日、项目 ID、通知策略和 prompt；不得创建重复自动化。

- [ ] **Step 5: 最终验证与提交**

Run: `python -m pytest -q`  
Expected: 全部 PASS。  
Run: `python -m ruff check src tests`  
Expected: `All checks passed!`。  
Run: `git status --short`  
Expected: 只显示明确保留的非项目视觉草图；源代码、测试、模板和文档无未提交修改。

```bash
git add README.md docs/operations.md tests/test_acceptance.py
git commit -m "docs: add operations and acceptance runbook"
```

## 完成定义

- 所有测试和 Ruff 检查通过。
- 手工运行生成可在手机浏览器阅读的单文件 HTML。
- 报告严格展示 60/40 评分、三周期分析、自选股、数据来源、时间戳、降级和矛盾。
- Alpha Vantage 调用不超过运行时预算，且无秘密进入 Git、HTML 或日志。
- Agent Reach 与 OpenCLI 验证路径有审计记录，未解决矛盾可见并影响置信度。
- Codex 自动化按 Halifax 时区工作日 09:00 激活，仅在 XNYS 交易日生成报表，周末或休市日跳过，并能通过手机通知完成、跳过或失败。
