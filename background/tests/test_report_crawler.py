from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from background.app.providers.eastmoney import FundAnnouncementContent, FundAnnouncementItem


class FakeReportProvider:
    def __init__(self) -> None:
        self.item = FundAnnouncementItem(
            fund_code="000001",
            title="测试基金2026年第1季度报告",
            category="定期报告",
            publish_date=date(2026, 4, 20),
            detail_url="http://fund.eastmoney.com/gonggao/000001,AN202604200001.html",
            pdf_url="http://pdf.dfcfw.com/pdf/H2_AN202604200001_1.pdf",
            announcement_id="AN202604200001",
        )

    def fetch_fund_announcements(
        self,
        fund_code: str,
        *,
        page: int,
        per_page: int,
        announcement_type: int = 0,
    ):
        return [self.item], 1

    def fetch_fund_announcement_content(self, item: FundAnnouncementItem):
        return FundAnnouncementContent(
            fund_code=item.fund_code,
            announcement_id=item.announcement_id,
            title=item.title,
            content=(
                "本季度基金维持较高权益仓位，重点关注人工智能、半导体和高端制造方向。"
                "报告期内组合波动主要来自成长板块估值调整，基金经理提示需要关注流动性风险。"
            ),
            publish_date=item.publish_date,
            pdf_url=item.pdf_url,
            source_url=item.detail_url,
            category=item.category,
        )


def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={
            "username": "report_crawler",
            "email": "report_crawler@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_crawl_fund_reports_ingests_to_rag(client: TestClient, monkeypatch):
    import background.app.report_crawler as report_crawler

    monkeypatch.setattr(report_crawler, "eastmoney_provider", FakeReportProvider())
    headers = auth_headers(client)

    crawled = client.post(
        "/api/rag/crawl/fund-reports",
        headers=headers,
        json={
            "fund_code": "000001",
            "pages": 1,
            "per_page": 10,
            "max_documents": 1,
            "report_only": True,
        },
    )
    assert crawled.status_code == 200, crawled.text
    body = crawled.json()
    assert body["summary"]["ingested"] == 1, body
    assert body["ingested"][0]["doc_type"] == "fund_periodic_report"

    listed = client.get(
        "/api/rag/documents",
        headers=headers,
        params={"fund_code": "000001", "doc_type": "fund_periodic_report"},
    )
    assert listed.status_code == 200, listed.text
    listed_body = listed.json()
    assert listed_body
    assert listed_body[0]["chunk_count"] >= 1

    searched = client.post(
        "/api/rag/search",
        headers=headers,
        json={
            "query": "这个基金本季度关注什么方向和风险",
            "fund_code": "000001",
            "doc_types": ["fund_periodic_report"],
            "top_k": 3,
        },
    )
    assert searched.status_code == 200, searched.text
    assert searched.json()["results"]

    duplicated = client.post(
        "/api/rag/crawl/fund-reports",
        headers=headers,
        json={
            "fund_code": "000001",
            "pages": 1,
            "per_page": 10,
            "max_documents": 1,
            "report_only": True,
        },
    )
    assert duplicated.status_code == 200, duplicated.text
    duplicate_body = duplicated.json()
    assert duplicate_body["summary"]["ingested"] == 0
    assert duplicate_body["summary"]["skipped"] == 1
