$ErrorActionPreference = "Stop"

$redisDirectory = "F:\software\Redis-x64-5.0.14.1"
$redisCli = Join-Path $redisDirectory "redis-cli.exe"
$redisServer = Join-Path $redisDirectory "redis-server.exe"
$redisConfig = Join-Path $redisDirectory "redis.windows.conf"

$current = & $redisCli -h 127.0.0.1 -p 6379 ping 2>$null
if ($current -eq "PONG") {
    Write-Host "Redis 已运行：127.0.0.1:6379"
    exit 0
}

Start-Process `
    -FilePath $redisServer `
    -ArgumentList $redisConfig `
    -WorkingDirectory $redisDirectory `
    -WindowStyle Hidden

for ($attempt = 0; $attempt -lt 20; $attempt++) {
    Start-Sleep -Milliseconds 250
    $result = & $redisCli -h 127.0.0.1 -p 6379 ping 2>$null
    if ($result -eq "PONG") {
        Write-Host "Redis 启动成功：127.0.0.1:6379"
        exit 0
    }
}

throw "Redis 未能在预期时间内启动"
