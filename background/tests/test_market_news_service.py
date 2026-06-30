from __future__ import annotations

from background.app.market_news_service import classify_news_impact


def test_classify_news_impact_positive():
    result = classify_news_impact("AI 芯片公司业绩预增，板块走强", "订单增长并创新高")

    assert result["direction"] == "positive"
    assert result["label"] == "偏利好"
    assert result["positive_terms"]


def test_classify_news_impact_negative():
    result = classify_news_impact("医药公司被调查，股价下跌", "短期业绩承压，存在风险")

    assert result["direction"] == "negative"
    assert result["label"] == "偏利空"
    assert result["negative_terms"]


def test_classify_news_impact_uncertain():
    result = classify_news_impact("市场震荡，资金关注后续政策", "可能存在分歧")

    assert result["direction"] == "uncertain"
    assert result["label"] == "不确定"
