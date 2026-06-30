$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

@'
from background.app.database import SessionLocal
from background.app.market_service import sync_fund_data
from background.app.models import Holding
from sqlalchemy import distinct, select

with SessionLocal() as db:
    codes = list(db.scalars(select(distinct(Holding.fund_code))))
    for code in codes:
        try:
            result = sync_fund_data(db, code, history_days=1095)
            print(
                f"{code} {result['fund_name']} "
                f"latest={result['latest_nav']}@{result['latest_nav_date']} "
                f"inserted={result['inserted_navs']} updated={result['updated_navs']}"
            )
        except Exception as exc:
            print(f"{code} sync failed: {exc}")
'@ | & "D:\python\env\fund_manager_agent_env\Scripts\python.exe" -
