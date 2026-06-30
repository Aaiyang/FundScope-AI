from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Document,
    DocumentChunk,
    Fund,
    FundNav,
    Holding,
    Portfolio,
    Transaction,
    User,
    WatchlistGroup,
)
from .security import hash_password
from .services import split_text
from .rag.embeddings import dumps_embedding, embedding_provider
from .rag.retriever import maybe_update_pgvector


DEMO_FUNDS = [
    {
        "fund_code": "161725",
        "fund_name": "招商中证白酒指数（演示）",
        "fund_type": "指数型-股票",
        "fund_company": "招商基金",
        "manager_name": "演示基金经理",
        "establish_date": date(2015, 5, 27),
        "risk_level": "中高风险",
        "management_fee": 1.0,
        "custodian_fee": 0.2,
        "base_nav": 0.88,
    },
    {
        "fund_code": "110022",
        "fund_name": "易方达消费行业股票（演示）",
        "fund_type": "股票型",
        "fund_company": "易方达基金",
        "manager_name": "演示基金经理",
        "establish_date": date(2010, 8, 20),
        "risk_level": "中高风险",
        "management_fee": 1.5,
        "custodian_fee": 0.25,
        "base_nav": 1.72,
    },
    {
        "fund_code": "005827",
        "fund_name": "易方达蓝筹精选混合（演示）",
        "fund_type": "混合型",
        "fund_company": "易方达基金",
        "manager_name": "演示基金经理",
        "establish_date": date(2018, 9, 5),
        "risk_level": "中高风险",
        "management_fee": 1.5,
        "custodian_fee": 0.25,
        "base_nav": 1.26,
    },
]


def seed_database(db: Session) -> None:
    for payload in DEMO_FUNDS:
        code = payload["fund_code"]
        if not db.get(Fund, code):
            fund_data = {key: value for key, value in payload.items() if key != "base_nav"}
            db.add(Fund(**fund_data, data_source="demo"))
    db.flush()

    end_date = date(2026, 6, 24)
    changes = [-0.006, 0.004, 0.009, -0.003, 0.002, -0.011, 0.007, 0.005, -0.004, 0.008, -0.002, 0.003]
    for fund_index, payload in enumerate(DEMO_FUNDS):
        if db.scalar(select(FundNav).where(FundNav.fund_code == payload["fund_code"]).limit(1)):
            continue
        nav = payload["base_nav"] / (1 + sum(changes) * (1 + fund_index * 0.1))
        for index, change in enumerate(changes):
            adjusted = change * (1 + fund_index * 0.12)
            nav *= 1 + adjusted
            db.add(
                FundNav(
                    fund_code=payload["fund_code"],
                    nav_date=end_date - timedelta(days=len(changes) - index - 1),
                    unit_nav=round(nav, 4),
                    accumulated_nav=round(nav * 1.12, 4),
                    daily_return=round(adjusted, 6),
                )
            )

    demo = db.scalar(select(User).where(User.username == "demo"))
    if not demo:
        demo = User(
            username="demo",
            email="demo@example.com",
            password_hash=hash_password("demo123456"),
            risk_preference="balanced",
        )
        db.add(demo)
        db.flush()
        portfolio = Portfolio(user_id=demo.id, name="演示基金组合", description="用于体验 MVP 的样例组合")
        db.add(portfolio)
        db.flush()
        holdings = [
            ("161725", 5000, 4600),
            ("110022", 2000, 3200),
            ("005827", 3000, 3600),
        ]
        for code, shares, cost in holdings:
            db.add(
                Holding(
                    user_id=demo.id,
                    portfolio_id=portfolio.id,
                    fund_code=code,
                    shares=shares,
                    cost_amount=cost,
                    average_cost=cost / shares,
                )
            )
            db.add(
                Transaction(
                    user_id=demo.id,
                    portfolio_id=portfolio.id,
                    fund_code=code,
                    transaction_type="buy",
                    transaction_date=date(2026, 5, 10),
                    amount=cost,
                    shares=shares,
                    nav=cost / shares,
                )
            )

    if demo and not db.scalar(
        select(WatchlistGroup).where(WatchlistGroup.user_id == demo.id).limit(1)
    ):
        db.add(WatchlistGroup(user_id=demo.id, name="重点关注", sort_order=0))

    if not db.scalar(select(Document).limit(1)):
        documents = [
            (
                "161725",
                "白酒指数基金季度观察（演示资料）",
                "quarterly_report",
                "报告认为消费场景恢复仍具有不确定性，白酒板块估值与企业盈利修复节奏是后续关注重点。"
                "组合维持指数化投资策略，行业集中度较高，短期可能受到市场风格切换影响。"
                "基金经理提示，历史持仓披露存在滞后，投资者应关注净值波动和自身风险承受能力。",
            ),
            (
                "110022",
                "消费行业基金风险说明（演示资料）",
                "announcement",
                "消费行业基金主要配置食品饮料、家电与零售等方向。行业景气度、居民收入预期和市场估值变化"
                "都可能影响基金净值。单一行业主题暴露较高时，波动可能高于宽基指数。",
            ),
            (
                "005827",
                "蓝筹混合基金投资策略摘要（演示资料）",
                "quarterly_report",
                "该演示资料强调以长期竞争力和现金流质量筛选企业，同时提示组合可能集中于消费和港股蓝筹。"
                "市场风格变化、汇率与海外流动性均可能带来阶段性回撤。",
            ),
        ]
        for code, title, doc_type, content in documents:
            doc = Document(
                fund_code=code,
                title=title,
                doc_type=doc_type,
                publish_date=date(2026, 3, 31),
                source_url="demo://local-seed",
            )
            db.add(doc)
            db.flush()
            for index, chunk in enumerate(split_text(content)):
                vector = embedding_provider.embed(chunk)
                row = DocumentChunk(
                    doc_id=doc.id,
                    chunk_index=index,
                    content=chunk,
                    token_count=len(chunk),
                    embedding=dumps_embedding(vector),
                    embedding_model=embedding_provider.name,
                )
                db.add(row)
                db.flush()
                maybe_update_pgvector(db, row.id, vector)

    db.commit()
