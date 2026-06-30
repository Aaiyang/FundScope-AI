from __future__ import annotations

from datetime import date

from background.app.database import SessionLocal
from background.app.market_service import get_exchange_quote, sync_fund_data
from background.app.providers.eastmoney import (
    EastMoneyProvider,
    FundNavItem,
    FundProfileSnapshot,
    FundSnapshot,
)


class FakeProvider:
    def fetch_fund_snapshot(self, fund_code: str) -> FundSnapshot:
        return FundSnapshot(
            fund_code=fund_code,
            fund_name="真实数据测试基金",
            fund_type="指数型-股票",
            manager_name="测试经理",
            navs=[
                FundNavItem(date(2026, 6, 23), 1.0, 1.1, 0),
                FundNavItem(date(2026, 6, 24), 1.02, 1.12, 0.02),
            ],
        )

    def fetch_fund_profile(self, fund_code: str) -> FundProfileSnapshot:
        return FundProfileSnapshot(
            fund_code=fund_code,
            fund_name="真实数据测试基金",
            fund_type="指数型-股票",
            fund_company="测试基金公司",
            manager_name="测试经理",
            establish_date=date(2020, 1, 1),
            management_fee=1.0,
            custodian_fee=0.2,
            total_asset=1_250_000_000,
            scale_date=date(2026, 3, 31),
            benchmark="测试指数收益率",
            index_code="399997",
            index_name="测试指数",
        )

    def fetch_exchange_quote(self, fund_code: str):
        return {
            "fund_code": fund_code,
            "fund_name": "测试场内基金",
            "price": 1.02,
            "change_rate": 0.02,
            "source": "test",
            "is_estimate": False,
        }

    def fetch_index_quote(self, index_code: str):
        return {
            "index_code": index_code,
            "index_name": "测试指数",
            "change_rate": 0.0123,
        }


def test_parse_catalog():
    items = EastMoneyProvider.parse_catalog(
        'var r = [["000001","HXCZHH","华夏成长混合","混合型-灵活","HUAXIA"]];'
    )
    assert items[0].fund_code == "000001"
    assert items[0].fund_name == "华夏成长混合"
    assert items[0].fund_type == "混合型-灵活"


def test_market_timestamp_uses_china_timezone():
    assert EastMoneyProvider.timestamp_ms_to_market_date(1782316800000) == date(2026, 6, 25)


def test_parse_sina_index_history():
    points = EastMoneyProvider.parse_sina_history(
        'var _test=([{"day":"2026-06-24","close":"4700.12"},'
        '{"day":"2026-06-25","close":"4720.50"}]);'
    )
    assert points == [
        {"date": "2026-06-24", "close": 4700.12},
        {"date": "2026-06-25", "close": 4720.5},
    ]


def test_parse_fund_announcements_json():
    items, records = EastMoneyProvider.parse_fund_announcements_json(
        "005827",
        {
            "ErrCode": 0,
            "TotalCount": 50,
            "Data": [
                {
                    "FUNDCODE": "005827",
                    "TITLE": "易方达蓝筹精选混合型证券投资基金2026年第1季度报告",
                    "NEWCATEGORY": "3",
                    "PUBLISHDATEDesc": "2026-04-22",
                    "ATTACHTYPE": "0",
                    "ID": "AN202604221821399825",
                }
            ],
        },
    )
    assert records == 50
    assert items[0].category == "定期报告"
    assert items[0].publish_date == date(2026, 4, 22)
    assert items[0].announcement_id == "AN202604221821399825"
    assert items[0].pdf_url.endswith("H2_AN202604221821399825_1.pdf")


def test_sync_fund_data_and_quote():
    with SessionLocal() as db:
        result = sync_fund_data(db, "999999", 365, provider=FakeProvider())
        assert result["fund_name"] == "真实数据测试基金"
        assert result["inserted_navs"] == 2
        assert result["latest_nav"] == 1.02
        assert result["fund_size"] == 12.5

    quote = get_exchange_quote("999999", provider=FakeProvider())
    assert quote["available"] is True
    assert quote["is_estimate"] is False
