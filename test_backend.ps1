$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
& "D:\python\env\fund_manager_agent_env\Scripts\python.exe" -m pytest background\tests -q
