import pytest

from market_watch.guardrails import contains_trading_directive


@pytest.mark.parametrize(
    "text",
    [
        "Buy now",
        "BUY, NOW!",
        "Buy NVDA now",
        "buy nvda now.",
        "Sell NVDA",
        "sell: nvda!",
        "Buy NVDA shares",
        "bUy NvDa ShArEs.",
        "Buy the shares now",
        "Research conclusion: Sell NVDA.",
    ],
)
def test_direct_actionable_trading_language_is_blocked(text: str) -> None:
    assert contains_trading_directive(text)


@pytest.mark.parametrize(
    "text",
    [
        "buy-side estimates improved",
        "Management allocates capital to R&D",
        "The competitive position improved",
        "Capital allocation remains disciplined",
        "产品配置覆盖企业客户与边缘场景",
        "Analysts upgraded NVDA to Buy",
        "Do not buy NVDA based on this report",
    ],
)
def test_neutral_or_negated_research_language_is_allowed(text: str) -> None:
    assert not contains_trading_directive(text)
