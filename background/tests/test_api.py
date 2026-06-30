from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def register_user(client: TestClient) -> tuple[dict[str, str], str]:
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"user_{suffix}",
            "email": f"user_{suffix}@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]["id"]


def first_portfolio(client: TestClient, headers: dict[str, str]) -> str:
    response = client.get("/api/portfolios", headers=headers)
    assert response.status_code == 200
    return response.json()[0]["id"]


def test_health_auth_and_current_user(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    headers, _ = register_user(client)
    me = client.get("/api/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"].startswith("user_")

    unauthorized = client.get("/api/users/me")
    assert unauthorized.status_code == 401


def test_fund_data_nav_and_report(client: TestClient, demo_headers: dict[str, str]):
    funds = client.get("/api/funds", headers=demo_headers)
    assert funds.status_code == 200
    assert len(funds.json()) >= 3
    assert all(item["data_source"] == "demo" for item in funds.json())

    detail = client.get("/api/funds/161725", headers=demo_headers)
    assert detail.status_code == 200
    assert detail.json()["fund_code"] == "161725"

    navs = client.get("/api/funds/161725/navs", headers=demo_headers)
    assert navs.status_code == 200
    assert len(navs.json()) == 12

    report = client.get("/api/funds/161725/report", headers=demo_headers)
    assert report.status_code == 200
    assert "风险提示" in report.json()["report"]


def test_demo_portfolio_summary(client: TestClient, demo_headers: dict[str, str]):
    portfolio_id = first_portfolio(client, demo_headers)
    response = client.get(f"/api/portfolios/{portfolio_id}/summary", headers=demo_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["holding_count"] == 3
    assert body["total_market_value"] > 0
    assert "floating_profit" in body
    assert "realized_profit" in body
    assert body["risk_flags"]
    assert "daily_return" in body["holdings"][0]
    assert "week_return" in body["holdings"][0]
    assert "month_return" in body["holdings"][0]
    assert "one_year_return" in body["holdings"][0]
    assert "three_year_return" in body["holdings"][0]
    assert "fund_size" in body["holdings"][0]


def test_holding_crud(client: TestClient):
    headers, _ = register_user(client)
    portfolio_id = first_portfolio(client, headers)

    created = client.post(
        f"/api/portfolios/{portfolio_id}/holdings",
        headers=headers,
        json={
            "fund_code": "161725",
            "shares": 100,
            "cost_amount": 80,
            "account_type": "模拟账户",
            "notes": "测试持仓",
        },
    )
    assert created.status_code == 201, created.text
    holding_id = created.json()["id"]

    updated = client.put(
        f"/api/holdings/{holding_id}",
        headers=headers,
        json={"shares": 120, "cost_amount": 90},
    )
    assert updated.status_code == 200
    assert updated.json()["shares"] == 120
    assert updated.json()["average_cost"] == 0.75

    deleted = client.delete(f"/api/holdings/{holding_id}", headers=headers)
    assert deleted.status_code == 204
    holdings = client.get(f"/api/portfolios/{portfolio_id}/holdings", headers=headers)
    assert holdings.json() == []


def test_transaction_crud_recalculates_holding(client: TestClient):
    headers, _ = register_user(client)
    portfolio_id = first_portfolio(client, headers)

    created = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "portfolio_id": portfolio_id,
            "fund_code": "110022",
            "transaction_type": "buy",
            "transaction_date": "2026-06-20",
            "amount": 17,
            "shares": 10,
            "nav": 1.7,
            "fee": 0,
        },
    )
    assert created.status_code == 201, created.text
    transaction_id = created.json()["id"]

    holdings = client.get(f"/api/portfolios/{portfolio_id}/holdings", headers=headers)
    assert holdings.json()[0]["shares"] == 10

    updated = client.put(
        f"/api/transactions/{transaction_id}",
        headers=headers,
        json={"amount": 20.4, "shares": 12, "nav": 1.7},
    )
    assert updated.status_code == 200
    holdings = client.get(f"/api/portfolios/{portfolio_id}/holdings", headers=headers)
    assert holdings.json()[0]["shares"] == 12

    oversell = client.post(
        "/api/transactions",
        headers=headers,
        json={
            "portfolio_id": portfolio_id,
            "fund_code": "110022",
            "transaction_type": "sell",
            "transaction_date": "2026-06-21",
            "amount": 34,
            "shares": 20,
            "nav": 1.7,
            "fee": 0,
        },
    )
    assert oversell.status_code == 422

    deleted = client.delete(f"/api/transactions/{transaction_id}", headers=headers)
    assert deleted.status_code == 204
    holdings = client.get(f"/api/portfolios/{portfolio_id}/holdings", headers=headers)
    assert holdings.json() == []


def test_rag_agent_trace_and_feedback(client: TestClient, demo_headers: dict[str, str]):
    rag = client.post(
        "/api/rag/search",
        headers=demo_headers,
        json={"query": "基金经理提示哪些风险", "fund_code": "161725", "top_k": 3},
    )
    assert rag.status_code == 200
    assert rag.json()["results"]

    chat = client.post(
        "/api/agent/chat",
        headers=demo_headers,
        json={"session_id": "pytest", "message": "我的组合风险高不高？"},
    )
    assert chat.status_code == 200, chat.text
    body = chat.json()
    assert body["intent"] == "portfolio_risk_analysis"
    assert "HoldingTool" in body["used_tools"]
    assert "TransactionTool" in body["used_tools"]
    assert "PortfolioRiskTool" in body["used_tools"]
    assert "ReportGenerateTool" in body["used_tools"]
    assert "ComplianceCheckTool" in body["used_tools"]
    assert body["generator"] == "llm_unavailable"
    assert body["generator_error"]
    assert "大模型调用失败" in body["answer"]
    assert "不构成任何投资建议" in body["answer"]

    trace = client.get(f"/api/agent/traces/{body['trace_id']}", headers=demo_headers)
    assert trace.status_code == 200
    trace_body = trace.json()
    step_nodes = [step["node"] for step in trace_body["steps"]]
    assert step_nodes == [
        "MemoryAgent",
        "IntentRecognitionAgent",
        "PlannerAgent",
        "PortfolioAgent",
        "RiskAgent",
        "ReportAgent",
        "EvaluationMonitorAgent",
        "MemoryWriteAgent",
    ]
    assert trace_body["used_agents"] == [
        "MemoryAgent",
        "IntentRecognitionAgent",
        "PlannerAgent",
        "PortfolioAgent",
        "RiskAgent",
        "ReportAgent",
        "EvaluationMonitorAgent",
        "MemoryWriteAgent",
    ]
    assert "task_plan" in trace_body["steps"][2]["output"]
    assert trace_body["steps"][3]["tool_name"] == "HoldingTool,TransactionTool"
    assert trace_body["steps"][4]["tool_name"] == "PortfolioRiskTool"
    assert trace_body["steps"][5]["tool_name"] == "ReportGenerateTool,ComplianceCheckTool"
    assert trace_body["steps"][6]["output"]["agent"] == "EvaluationMonitorAgent"

    feedback = client.post(
        "/api/agent/feedback",
        headers=demo_headers,
        json={
            "trace_id": body["trace_id"],
            "rating": 5,
            "feedback_type": "useful",
            "comment": "测试通过",
        },
    )
    assert feedback.status_code == 201


def test_watchlist_group_and_item_management(client: TestClient):
    headers, _ = register_user(client)

    initial = client.get("/api/watchlist/groups", headers=headers)
    assert initial.status_code == 200
    assert initial.json()[0]["name"] == "重点关注"

    created_group = client.post(
        "/api/watchlist/groups",
        headers=headers,
        json={"name": "消费主题"},
    )
    assert created_group.status_code == 201
    group_id = created_group.json()["id"]

    added = client.post(
        f"/api/watchlist/groups/{group_id}/funds",
        headers=headers,
        json={"fund_code": "161725", "notes": "重点观察"},
    )
    assert added.status_code == 201, added.text
    item_id = added.json()["id"]
    assert added.json()["fund_code"] == "161725"

    renamed = client.put(
        f"/api/watchlist/groups/{group_id}",
        headers=headers,
        json={"name": "消费与白酒"},
    )
    assert renamed.status_code == 200

    groups = client.get("/api/watchlist/groups", headers=headers)
    target = next(group for group in groups.json() if group["id"] == group_id)
    assert target["item_count"] == 1
    assert target["items"][0]["notes"] == "重点观察"

    removed = client.delete(f"/api/watchlist/items/{item_id}", headers=headers)
    assert removed.status_code == 204
    deleted_group = client.delete(
        f"/api/watchlist/groups/{group_id}",
        headers=headers,
    )
    assert deleted_group.status_code == 204
