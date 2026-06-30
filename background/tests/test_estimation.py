from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from background.app.database import SessionLocal
from background.app.estimation import a_share_market_status, estimate_error_backtest, estimate_fund_today
from background.app.models import Fund, FundEstimateSnapshot, FundNav
from background.app.providers.eastmoney import (
    EastMoneyProvider,
    FundStockHoldingItem,
    SecurityQuote,
)


CN_TZ = ZoneInfo("Asia/Shanghai")


class ClosedMarketProvider:
    def fetch_fund_stock_holdings(self, *_args, **_kwargs):
        raise AssertionError("休市时不应抓取持仓或实时行情")

    def fetch_security_quote(self, *_args, **_kwargs):
        raise AssertionError("休市时不应抓取持仓或实时行情")


class FakeRealtimeProvider:
    def fetch_fund_stock_holdings(self, fund_code: str, *, limit: int = 10):
        return [
            FundStockHoldingItem(
                fund_code=fund_code,
                stock_code="300750",
                stock_name="宁德时代",
                secid="0.300750",
                weight_pct=50,
                report_date=date(2026, 3, 31),
            ),
            FundStockHoldingItem(
                fund_code=fund_code,
                stock_code="600519",
                stock_name="贵州茅台",
                secid="1.600519",
                weight_pct=30,
                report_date=date(2026, 3, 31),
            ),
        ][:limit]

    def fetch_security_quote(self, secid: str):
        quotes = {
            "0.300750": SecurityQuote(
                secid="0.300750",
                code="300750",
                name="宁德时代",
                price=100.0,
                previous_close=98.0,
                change_rate=0.02,
                change_pct=2.0,
                quote_time="2026-06-26T10:00:00+08:00",
                quote_date=date(2026, 6, 26),
            ),
            "1.600519": SecurityQuote(
                secid="1.600519",
                code="600519",
                name="贵州茅台",
                price=1500.0,
                previous_close=1515.0,
                change_rate=-0.01,
                change_pct=-1.0,
                quote_time="2026-06-26T10:00:00+08:00",
                quote_date=date(2026, 6, 26),
            ),
        }
        return quotes[secid]


def upsert_fund_with_navs(fund_code: str, navs: list[FundNav]) -> None:
    with SessionLocal() as db:
        db.merge(
            Fund(
                fund_code=fund_code,
                fund_name=f"估算测试基金{fund_code}",
                fund_type="混合型",
                fund_company="测试基金公司",
                manager_name="测试经理",
                data_source="test",
            )
        )
        for nav in navs:
            db.add(nav)
        db.commit()


def test_a_share_market_status_weekend_closed():
    status = a_share_market_status(datetime(2026, 6, 27, 10, 0, tzinfo=CN_TZ))

    assert status["is_open"] is False
    assert status["status"] == "weekend_closed"
    assert status["trade_date"] == "2026-06-27"


def test_estimate_fund_today_market_closed_does_not_use_realtime_provider():
    fund_code = "ESTCLO"
    upsert_fund_with_navs(
        fund_code,
        [FundNav(fund_code=fund_code, nav_date=date(2026, 6, 24), unit_nav=1.0, accumulated_nav=1.0, daily_return=0)],
    )

    with SessionLocal() as db:
        result = estimate_fund_today(
            db,
            fund_code,
            provider=ClosedMarketProvider(),
            now=datetime(2026, 6, 27, 10, 0, tzinfo=CN_TZ),
        )

    assert result["available"] is False
    assert result["estimate_status"] == "weekend_closed"
    assert result["estimated_return"] is None
    assert "不使用上一交易日行情" in result["risk_notice"]


def test_estimate_fund_today_uses_actual_nav_when_today_nav_available():
    fund_code = "ESTACT"
    upsert_fund_with_navs(
        fund_code,
        [
            FundNav(fund_code=fund_code, nav_date=date(2026, 6, 25), unit_nav=1.0, accumulated_nav=1.0, daily_return=0),
            FundNav(fund_code=fund_code, nav_date=date(2026, 6, 26), unit_nav=1.03, accumulated_nav=1.03, daily_return=0.03),
        ],
    )

    with SessionLocal() as db:
        result = estimate_fund_today(
            db,
            fund_code,
            shares=1000,
            provider=ClosedMarketProvider(),
            now=datetime(2026, 6, 26, 16, 0, tzinfo=CN_TZ),
        )

    assert result["available"] is True
    assert result["is_estimate"] is False
    assert result["method"] == "official_nav"
    assert result["estimated_return"] == 0.03
    assert result["estimated_profit"] == 30
    assert result["daily_return_date"] == "2026-06-26"


def test_estimate_fund_today_weekend_uses_latest_official_nav_not_prediction():
    fund_code = "ESTWKD"
    upsert_fund_with_navs(
        fund_code,
        [
            FundNav(fund_code=fund_code, nav_date=date(2026, 6, 25), unit_nav=1.0, accumulated_nav=1.0, daily_return=0),
            FundNav(fund_code=fund_code, nav_date=date(2026, 6, 26), unit_nav=1.02, accumulated_nav=1.02, daily_return=0.02),
        ],
    )

    with SessionLocal() as db:
        result = estimate_fund_today(
            db,
            fund_code,
            shares=1000,
            provider=ClosedMarketProvider(),
            now=datetime(2026, 6, 27, 10, 0, tzinfo=CN_TZ),
        )

    assert result["available"] is True
    assert result["is_estimate"] is False
    assert result["estimate_status"] == "actual_nav_available"
    assert result["trade_date"] == "2026-06-26"
    assert result["estimated_return"] == 0.02
    assert result["estimated_profit"] == 20
    assert result["daily_return_date"] == "2026-06-26"


def test_estimate_fund_today_open_uses_weighted_realtime_holdings():
    fund_code = "ESTOPN"
    upsert_fund_with_navs(
        fund_code,
        [FundNav(fund_code=fund_code, nav_date=date(2026, 6, 25), unit_nav=2.0, accumulated_nav=2.0, daily_return=0)],
    )

    with SessionLocal() as db:
        result = estimate_fund_today(
            db,
            fund_code,
            shares=100,
            provider=FakeRealtimeProvider(),
            now=datetime(2026, 6, 26, 10, 0, tzinfo=CN_TZ),
        )

    assert result["available"] is True
    assert result["is_estimate"] is True
    assert result["estimate_status"] == "estimated"
    assert result["estimated_return"] == 0.007
    assert result["estimated_return_pct"] == 0.7
    assert result["estimated_profit"] == 1.4
    assert result["coverage_ratio"] == 0.8
    assert result["daily_return_date"] == "2026-06-26"
    assert [item["stock_code"] for item in result["components"]] == ["300750", "600519"]


def test_parse_fund_stock_holdings_from_eastmoney_archives_content():
    response_text = (
        'var apidata={content:"'
        '<div>持仓明细 2026-03-31</div>'
        '<table><tr><td>1</td><td><a>300750</a></td><td>宁德时代</td><td>10.25%</td></tr>'
        '<tr><td>2</td><td><a>600519</a></td><td>贵州茅台</td><td>8.50%</td></tr></table>'
        '",arryear:[2026]};'
    )

    items = EastMoneyProvider.parse_fund_stock_holdings("005827", response_text)

    assert len(items) == 2
    assert items[0].stock_code == "300750"
    assert items[0].stock_name == "宁德时代"
    assert items[0].secid == "0.300750"
    assert items[0].weight_pct == 10.25
    assert items[0].report_date == date(2026, 3, 31)


def test_estimate_error_backtest_uses_saved_snapshots_only():
    fund_code = "ESTBKT"
    upsert_fund_with_navs(
        fund_code,
        [FundNav(fund_code=fund_code, nav_date=date(2026, 6, 26), unit_nav=1.01, accumulated_nav=1.01, daily_return=0.01)],
    )
    with SessionLocal() as db:
        db.add(
            FundEstimateSnapshot(
                fund_code=fund_code,
                fund_name="估算回测基金",
                estimate_date=date(2026, 6, 26),
                estimated_return=0.012,
                estimated_return_pct=1.2,
                coverage_ratio=0.55,
                confidence=0.75,
            )
        )
        db.commit()
        result = estimate_error_backtest(db, fund_code=fund_code)

    assert result["evaluated_count"] == 1
    assert result["mean_absolute_error"] == 0.002
    assert result["direction_accuracy"] == 1
    assert result["items"][0]["actual_return"] == 0.01
