from datetime import date

from background.app.tools.agent_tools import _filter_news_items_by_date, _parse_news_date


def test_parse_news_date_supports_chinese_relative_dates():
    today = date(2026, 6, 28)

    assert _parse_news_date("今天 09:30", today=today) == today
    assert _parse_news_date("昨天 09:30", today=today) == date(2026, 6, 27)
    assert _parse_news_date("2026-06-26 10:40:01", today=today) == date(2026, 6, 26)


def test_strict_today_news_filter_excludes_old_and_unknown_dates():
    items = [
        {"title": "old", "show_time": "2026-06-27 10:00:00"},
        {"title": "today", "show_time": "2026-06-28 09:00:00"},
        {"title": "unknown", "show_time": ""},
    ]

    filtered, meta = _filter_news_items_by_date(
        items,
        time_range="today",
        strict_time=True,
        today=date(2026, 6, 28),
    )

    assert [item["title"] for item in filtered] == ["today"]
    assert meta["enabled"] is True
    assert meta["strict_time"] is True
    assert meta["filtered_count"] == 1
    assert meta["excluded_count"] == 2
