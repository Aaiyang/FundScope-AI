from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def auth_headers(client: TestClient) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/api/auth/register",
        json={
            "username": f"rag_{suffix}",
            "email": f"rag_{suffix}@example.com",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_rag_v1_ingest_search_and_answer(client: TestClient):
    headers = auth_headers(client)

    created = client.post(
        "/api/rag/documents",
        headers=headers,
        json={
            "fund_code": "161725",
            "title": "RAG v1 测试文档",
            "doc_type": "quarterly_report",
            "publish_date": "2026-03-31",
            "source_url": "test://rag-v1",
            "content": (
                "基金经理提示白酒消费场景恢复仍有不确定性，估值修复节奏需要持续跟踪。"
                "组合行业集中度较高，短期净值可能受到市场风格切换和白酒板块波动影响。"
                "投资者需要关注自身风险承受能力。"
            ),
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["chunks"] >= 1
    assert body["embedding_model"]
    assert body["embedding_dimension"] > 0

    searched = client.post(
        "/api/rag/search",
        headers=headers,
        json={
            "query": "白酒基金有哪些风险",
            "fund_code": "161725",
            "doc_types": ["quarterly_report"],
            "top_k": 3,
        },
    )
    assert searched.status_code == 200, searched.text
    search_body = searched.json()
    assert search_body["results"]
    assert search_body["retrieval"]["mode"] == "hybrid"
    assert search_body["results"][0]["score"] > 0
    assert "vector_score" in search_body["results"][0]
    assert "keyword_score" in search_body["results"][0]
    assert search_body["quality_metrics"]["returned_count"] >= 1
    assert search_body["quality_metrics"]["coverage"] in {"weak", "usable", "strong"}
    assert search_body["retrieval"]["advanced_mode"] in {"hybrid_mmr", "pgvector_hybrid_mmr"}
    assert search_body["retrieval"]["query_expansion"]["enabled"] is True
    assert search_body["retrieval"]["rerank"]["enabled"] is True

    evaluated = client.post(
        "/api/rag/evaluate",
        headers=headers,
        json={
            "query": "白酒基金有哪些风险",
            "fund_code": "161725",
            "doc_types": ["quarterly_report"],
            "top_k": 3,
            "expected_keywords": ["白酒", "风险", "波动"],
        },
    )
    assert evaluated.status_code == 200, evaluated.text
    evaluate_body = evaluated.json()
    assert evaluate_body["quality_metrics"]["returned_count"] >= 1
    assert evaluate_body["quality_metrics"]["expected_keyword_count"] == 3
    assert evaluate_body["quality_metrics"]["matched_keyword_count"] >= 2
    assert evaluate_body["retrieval"]["rerank"]["method"] == "mmr"

    answered = client.post(
        "/api/rag/answer",
        headers=headers,
        json={
            "query": "白酒基金主要风险是什么？",
            "fund_code": "161725",
            "top_k": 3,
        },
    )
    assert answered.status_code == 200, answered.text
    answer_body = answered.json()
    assert answer_body["answer"]
    assert "大模型调用失败" in answer_body["answer"]
    assert answer_body["generator"] == "llm_unavailable"
    assert answer_body["generator_error"]
    assert answer_body["sources"]
    assert answer_body["confidence"] in {"low", "medium", "high"}
    assert answer_body["retrieval"]["mode"] == "hybrid"
    assert "advanced_mode" in answer_body["retrieval"]
    assert "quality_metrics" in answer_body
    assert answer_body["citation_metrics"]["source_count"] >= 1
    assert answer_body["citation_metrics"]["missing_citations"] is True
