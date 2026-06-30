$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& "D:\python\env\fund_manager_agent_env\Scripts\python.exe" -m uvicorn background.app.main:app --reload
