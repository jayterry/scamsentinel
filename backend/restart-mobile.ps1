param([switch]$Background)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw '找不到 .venv，請先在專案目錄執行 uv sync。' }

$listener = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if (-not $processInfo -or $processInfo.CommandLine -notmatch 'scamsentinel\.mobile_api') {
        throw '8787 埠由其他程式使用，未停止該程序。'
    }
    $dataDir = if ($env:SCAMSENTINEL_DATA) { $env:SCAMSENTINEL_DATA } else { Join-Path $PSScriptRoot 'data' }
    $database = Join-Path $dataDir 'scamsentinel.sqlite'
    if (Test-Path -LiteralPath $database) {
        $running = & $python -c "import sqlite3,json,sys; db=sqlite3.connect(sys.argv[1]); print(sum(json.loads(r[0]).get('status') == 'running' for r in db.execute('select body from mobile_jobs')))" $database
        if ($LASTEXITCODE -ne 0 -or $running -ne '0') { throw '目前有評估執行中，請等它完成後再重啟。' }
    }
    Stop-Process -Id $listener.OwningProcess
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if (-not (Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 100
    }
}

if ($Background) {
    Start-Process -FilePath $python -ArgumentList '-m', 'scamsentinel.mobile_api' `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $PSScriptRoot 'mobile-api-demo.stdout.log') `
        -RedirectStandardError (Join-Path $PSScriptRoot 'mobile-api-demo.stderr.log') | Out-Null
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 500
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/health' -TimeoutSec 2
            if ($health.status -eq 'ok') { return }
        } catch { }
    }
    throw '手機後端啟動失敗，請查看 mobile-api-demo.stderr.log。'
}

Write-Host 'ScamSentinel 手機服務啟動中；請保持此視窗開啟。'
& $python -m scamsentinel.mobile_api
