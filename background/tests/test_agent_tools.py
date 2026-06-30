from __future__ import annotations

from background.app.tools import agent_tools


def test_sector_tool_uses_eastmoney_hot_theme(monkeypatch):
    monkeypatch.setattr(
        agent_tools,
        "_fetch_hot_theme_list",
        lambda period: [
            {"INDEXCODE": "BK000651", "INDEXNAME": "光模块", "Y": 681.19},
            {"INDEXCODE": "BK000641", "INDEXNAME": "CPO", "Y": 502.71},
        ],
    )
    monkeypatch.setattr(agent_tools, "_fetch_theme_catalog", lambda: [])
    monkeypatch.setattr(
        agent_tools,
        "_fetch_theme_detail",
        lambda code: {
            "INDEXCODE": code,
            "INDEXNAME": "CPO",
            "Y": 502.71,
            "RANKY": 3,
            "W": -3.97,
        },
    )
    monkeypatch.setattr(
        agent_tools,
        "_fetch_theme_related_funds",
        lambda code, period: [
            {
                "raw_rank": 1,
                "fund_code": "501046",
                "fund_name": "财通多策略福鑫定开混合",
                "fund_company": "财通",
                "strategy_key": "财通多策略福鑫定开混合",
                "one_year_return_pct": 540.51,
            },
            {
                "raw_rank": 2,
                "fund_code": "014915",
                "fund_name": "财通匠心优选一年持有混合A",
                "fund_company": "财通",
                "strategy_key": "财通匠心优选一年持有混合",
                "one_year_return_pct": 489.43,
            },
            {
                "raw_rank": 3,
                "fund_code": "014916",
                "fund_name": "财通匠心优选一年持有混合C",
                "fund_company": "财通",
                "strategy_key": "财通匠心优选一年持有混合",
                "one_year_return_pct": 484.9,
            },
            {
                "raw_rank": 4,
                "fund_code": "011369",
                "fund_name": "华商均衡成长混合A",
                "fund_company": "华商",
                "strategy_key": "华商均衡成长混合",
                "one_year_return_pct": 425.25,
            },
        ],
    )

    result = agent_tools.sector_tool("CPO")

    assert result["status"] == "success"
    assert result["data"]["mode"] == "hot_theme_detail"
    assert result["data"]["matched"]["code"] == "BK000641"
    assert result["data"]["selected_period"]["return_pct"] == 502.71
    assert result["data"]["source"] == "eastmoney_fund_hot_theme"
    assert result["data"]["related_fund_display_policy"]["default_list"] == "related_funds"
    assert len(result["data"]["raw_related_funds"]) == 4
    assert len(result["data"]["dedup_related_funds"]) == 3
    assert [item["fund_code"] for item in result["data"]["related_funds"]] == [
        "501046",
        "014915",
        "011369",
    ]


def test_stock_quote_tool_can_query_fund_top_holdings(monkeypatch):
    monkeypatch.setattr(
        agent_tools,
        "_fetch_fund_stock_secids",
        lambda fund_code: ["1.600519", "116.00700"],
    )
    monkeypatch.setattr(
        agent_tools,
        "_fetch_quote",
        lambda secid, quote_type: {
            "secid": secid,
            "code": secid.split(".")[-1],
            "name": "测试股票",
            "price": 10.0,
            "change_pct": 1.2,
        },
    )

    result = agent_tools.stock_quote_tool([], fund_code="005827")

    assert result["status"] == "success"
    assert result["data"]["fund_code"] == "005827"
    assert result["data"]["quote_count"] == 2
    assert result["data"]["source"] == "eastmoney_fund_stock_codes+eastmoney_quote"


def test_news_search_tool_uses_eastmoney_keyword_search(monkeypatch):
    monkeypatch.setattr(
        agent_tools,
        "_jsonp_api",
        lambda url, params, referer: {
            "code": 0,
            "hitsTotal": 1,
            "searchId": "pytest-search",
            "result": {
                "cmsArticleWebOld": [
                    {
                        "date": "2026-06-26 10:40:01",
                        "title": "创新药新闻",
                        "content": "创新药产业动态",
                        "mediaName": "东方财富",
                        "url": "https://example.com/news",
                        "code": "news-1",
                    }
                ]
            },
        },
    )

    result = agent_tools.news_search_tool("创新药", limit=3)

    assert result["status"] == "success"
    assert result["data"]["news_count"] == 1
    assert result["data"]["items"][0]["title"] == "创新药新闻"
    assert result["data"]["source"] == "eastmoney_news_search"
