from __future__ import annotations

import math
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cache import cache_key, delete_pattern, get_json, set_json
from .models import Fund, FundMarketProfile, FundNav
from .providers.eastmoney import EastMoneyProvider, MarketDataError, eastmoney_provider


BENCHMARKS = {
    "csi300": {"name": "沪深300", "symbol": "sh000300"},
    "chinext": {"name": "创业板指数", "symbol": "sz399006"},
    "szse": {"name": "深证指数", "symbol": "sz399001"},
    "sse": {"name": "上证指数", "symbol": "sh000001"},
}

PERIOD_DATA_LENGTH = {
    "1m": 35,
    "3m": 75,
    "6m": 145,
    "1y": 270,
    "3y": 800,
}

def sync_fund_data(
    db: Session,
    fund_code: str,
    history_days: int = 365,
    provider: EastMoneyProvider | None = None,
) -> dict:
    provider = provider or eastmoney_provider
    snapshot = provider.fetch_fund_snapshot(fund_code)
    profile_snapshot = provider.fetch_fund_profile(fund_code)
    cutoff = date.today() - timedelta(days=history_days) if history_days > 0 else date.min

    fund = db.get(Fund, fund_code)
    created = fund is None
    if fund is None:
        fund = Fund(
            fund_code=fund_code,
            fund_name=snapshot.fund_name,
            fund_type=snapshot.fund_type,
            manager_name=snapshot.manager_name,
            risk_level="待评估",
            data_source=snapshot.source,
        )
        db.add(fund)
        db.flush()
    else:
        fund.fund_name = snapshot.fund_name
        fund.fund_type = snapshot.fund_type
        fund.manager_name = snapshot.manager_name
        fund.data_source = snapshot.source
    fund.fund_company = profile_snapshot.fund_company
    fund.manager_name = profile_snapshot.manager_name or snapshot.manager_name
    fund.establish_date = profile_snapshot.establish_date
    fund.management_fee = profile_snapshot.management_fee
    fund.custodian_fee = profile_snapshot.custodian_fee

    profile = db.get(FundMarketProfile, fund_code)
    if profile is None:
        profile = FundMarketProfile(fund_code=fund_code)
        db.add(profile)
    profile.total_asset = profile_snapshot.total_asset
    profile.scale_date = profile_snapshot.scale_date
    profile.benchmark = profile_snapshot.benchmark
    profile.index_code = profile_snapshot.index_code
    profile.index_name = profile_snapshot.index_name

    existing = {
        item.nav_date: item
        for item in db.scalars(
            select(FundNav).where(
                FundNav.fund_code == fund_code,
                FundNav.nav_date >= cutoff,
            )
        )
    }
    inserted = 0
    updated = 0
    selected_navs = [item for item in snapshot.navs if item.nav_date >= cutoff]
    authoritative_dates = {item.nav_date for item in selected_navs}
    deleted = 0
    for nav_date, current in existing.items():
        if nav_date not in authoritative_dates:
            db.delete(current)
            deleted += 1
    for nav in selected_navs:
        current = existing.get(nav.nav_date)
        if current is None:
            db.add(
                FundNav(
                    fund_code=fund_code,
                    nav_date=nav.nav_date,
                    unit_nav=nav.unit_nav,
                    accumulated_nav=nav.accumulated_nav,
                    daily_return=nav.daily_return,
                )
            )
            inserted += 1
        else:
            current.unit_nav = nav.unit_nav
            current.accumulated_nav = nav.accumulated_nav
            current.daily_return = nav.daily_return
            updated += 1
    db.commit()

    delete_pattern(cache_key("fund", "info", fund_code))
    delete_pattern(cache_key("fund", "navs", fund_code, "*"))
    delete_pattern(cache_key("fund", "report", fund_code))
    delete_pattern(cache_key("fund", "metrics", fund_code))
    delete_pattern(cache_key("fund", "metrics", fund_code))
    delete_pattern(cache_key("fund", "list", "*"))
    delete_pattern(cache_key("portfolio", "*"))
    latest = selected_navs[-1] if selected_navs else None
    return {
        "fund_code": fund_code,
        "fund_name": snapshot.fund_name,
        "fund_type": snapshot.fund_type,
        "manager_name": snapshot.manager_name,
        "fund_company": profile_snapshot.fund_company,
        "fund_size": (
            round(profile_snapshot.total_asset / 100_000_000, 2)
            if profile_snapshot.total_asset is not None
            else None
        ),
        "scale_date": (
            profile_snapshot.scale_date.isoformat()
            if profile_snapshot.scale_date
            else None
        ),
        "index_code": profile_snapshot.index_code,
        "index_name": profile_snapshot.index_name,
        "created": created,
        "inserted_navs": inserted,
        "updated_navs": updated,
        "deleted_stale_navs": deleted,
        "latest_nav": latest.unit_nav if latest else None,
        "latest_nav_date": latest.nav_date.isoformat() if latest else None,
        "data_source": snapshot.source,
    }


def get_exchange_quote(
    fund_code: str,
    provider: EastMoneyProvider | None = None,
) -> dict:
    provider = provider or eastmoney_provider
    key = cache_key("market", "quote", fund_code)
    cached = get_json(key)
    if cached is not None:
        return cached
    quote = provider.fetch_exchange_quote(fund_code)
    if quote is None:
        result = {
            "fund_code": fund_code,
            "available": False,
            "notice": "该基金没有可用的场内实时行情；开放式基金以收盘后正式净值为准。",
        }
        set_json(key, result, 60)
        return result
    result = {"available": True, **quote}
    set_json(key, result, 30)
    return result


def get_benchmark_history(
    benchmark_code: str,
    period: str,
    provider: EastMoneyProvider | None = None,
) -> dict:
    provider = provider or eastmoney_provider
    benchmark = BENCHMARKS.get(benchmark_code)
    if benchmark is None:
        raise ValueError("不支持的基准指数")
    data_length = PERIOD_DATA_LENGTH.get(period)
    if data_length is None:
        raise ValueError("不支持的时间区间")

    key = cache_key("market", "benchmark", benchmark_code, period)
    cached = get_json(key)
    if cached is not None:
        return cached
    points = provider.fetch_index_history(benchmark["symbol"], data_length)
    result = {
        "benchmark_code": benchmark_code,
        "benchmark_name": benchmark["name"],
        "period": period,
        "points": points,
        "source": "sina_index_history",
    }
    set_json(key, result, 21600)
    return result


def _safe_year_shift(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def _return_from_baseline(
    navs: list[FundNav],
    latest: FundNav,
    target_date: date,
) -> float | None:
    baseline = next(
        (item for item in reversed(navs) if item.nav_date <= target_date),
        None,
    )
    if baseline is None or baseline.unit_nav <= 0:
        return None
    return latest.unit_nav / baseline.unit_nav - 1


def get_fund_metrics(
    db: Session,
    fund_code: str,
    provider: EastMoneyProvider | None = None,
) -> dict:
    key = cache_key("fund", "metrics", fund_code)
    cached = get_json(key)
    if cached is not None:
        return cached

    navs = list(
        db.scalars(
            select(FundNav)
            .where(FundNav.fund_code == fund_code)
            .order_by(FundNav.nav_date)
        )
    )
    profile = db.get(FundMarketProfile, fund_code)
    if not navs:
        result = {
            "fund_code": fund_code,
            "daily_return": None,
            "week_return": None,
            "month_return": None,
            "one_year_return": None,
            "three_year_return": None,
            "fund_size": None,
            "scale_date": None,
        }
        set_json(key, result, 300)
        return result

    latest = navs[-1]
    peak = 0.0
    max_drawdown = 0.0
    returns = []
    for nav in navs:
        peak = max(peak, nav.unit_nav)
        if peak:
            max_drawdown = min(max_drawdown, nav.unit_nav / peak - 1)
        returns.append(nav.daily_return)
    volatility = math.sqrt(sum((x - (sum(returns) / len(returns))) ** 2 for x in returns) / len(returns)) if returns else 0
    avg_daily_return = sum(returns) / len(returns) if returns else 0
    annualized_return = (1 + avg_daily_return) ** 252 - 1 if returns else 0
    annualized_volatility = volatility * math.sqrt(252) if volatility else 0
    sharpe_ratio = annualized_return / annualized_volatility if annualized_volatility else None
    calmar_ratio = annualized_return / abs(max_drawdown) if max_drawdown < 0 else None
    week_start = latest.nav_date - timedelta(days=latest.nav_date.weekday())
    month_start = latest.nav_date.replace(day=1)

    result = {
        "fund_code": fund_code,
        "daily_return": latest.daily_return,
        "week_return": _return_from_baseline(
            navs,
            latest,
            week_start - timedelta(days=1),
        ),
        "month_return": _return_from_baseline(
            navs,
            latest,
            month_start - timedelta(days=1),
        ),
        "one_year_return": _return_from_baseline(
            navs,
            latest,
            _safe_year_shift(latest.nav_date, 1),
        ),
        "three_year_return": _return_from_baseline(
            navs,
            latest,
            _safe_year_shift(latest.nav_date, 3),
        ),
        "fund_size": (
            round(profile.total_asset / 100_000_000, 2)
            if profile and profile.total_asset is not None
            else None
        ),
        "scale_date": (
            profile.scale_date.isoformat()
            if profile and profile.scale_date
            else None
        ),
        "benchmark": profile.benchmark if profile else "",
        "latest_nav_date": latest.nav_date.isoformat(),
        "max_drawdown": round(max_drawdown, 6),
        "volatility": round(volatility, 6),
        "annualized_return": round(annualized_return, 6),
        "annualized_volatility": round(annualized_volatility, 6),
        "sharpe_ratio": round(sharpe_ratio, 4) if sharpe_ratio is not None else None,
        "calmar_ratio": round(calmar_ratio, 4) if calmar_ratio is not None else None,
        "risk_metric_basis": "基于当前已入库净值序列计算，未扣除无风险利率。",
    }
    set_json(key, result, 300)
    return result
