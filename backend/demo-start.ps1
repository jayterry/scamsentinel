$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Get-LocalHealth([string]$url) {
    try { return Invoke-RestMethod -Uri $url -TimeoutSec 3 } catch { return $null }
}

try {
    Write-Host 'ScamSentinel Demo 環境檢查' -ForegroundColor Cyan

    $ollamaCommand = Get-Command ollama.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    $ollama = if ($ollamaCommand) { $ollamaCommand.Source } else { Join-Path $env:USERPROFILE 'Downloads\windows-amd64\ollama.exe' }
    if (-not (Test-Path -LiteralPath $ollama)) { throw '找不到 Ollama。請確認已安裝，或將 ollama.exe 放在 Downloads\windows-amd64。' }
    $tags = Get-LocalHealth 'http://127.0.0.1:11434/api/tags'
    if (-not $tags) {
        Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $PSScriptRoot 'ollama-demo.stdout.log') `
            -RedirectStandardError (Join-Path $PSScriptRoot 'ollama-demo.stderr.log') | Out-Null
        for ($attempt = 0; $attempt -lt 20 -and -not $tags; $attempt++) {
            Start-Sleep -Seconds 1
            $tags = Get-LocalHealth 'http://127.0.0.1:11434/api/tags'
        }
    }
    if (-not $tags) { throw 'Ollama 無法啟動。請查看 ollama-demo.stderr.log。' }
    Write-Host '[OK] Ollama 已啟動' -ForegroundColor Green

    $models = @($tags.models | ForEach-Object { $_.name })
    $missing = @('qwen2.5:7b', 'nomic-embed-text:latest' | Where-Object { $_ -notin $models })
    if ($missing.Count) { throw "缺少本機模型：$($missing -join '、')。請先執行 ollama pull <模型名稱>。" }
    Write-Host '[OK] 本機對話與檢索模型已備妥' -ForegroundColor Green

    $keyFile = if ($env:SCAMSENTINEL_GEMINI_KEYS_FILE) { $env:SCAMSENTINEL_GEMINI_KEYS_FILE } else { Join-Path $PSScriptRoot 'data\gemini_keys.txt' }
    $keyCount = if (Test-Path -LiteralPath $keyFile) {
        @(Get-Content -LiteralPath $keyFile -Encoding UTF8 | Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') } | Select-Object -Unique).Count
    } else { 0 }
    if ($keyCount) {
        Write-Host "[OK] 已設定 $keyCount 支 Gemini 金鑰（不顯示內容）" -ForegroundColor Green
    } else {
        Write-Host '[提醒] 未設定 Gemini 金鑰；Demo 會使用本機 Ollama' -ForegroundColor Yellow
    }

    & (Join-Path $PSScriptRoot 'restart-mobile.ps1') -Background
    $health = Get-LocalHealth 'http://127.0.0.1:8787/health'
    if (-not $health -or $health.status -ne 'ok') { throw '手機後端無法連線；請查看 mobile-api-demo.stderr.log。' }
    if ($keyCount -and $health.model_mode -ne 'gemini-first') { throw '後端未載入 Gemini 金鑰，請檢查金鑰檔。' }
    if (-not $keyCount -and $health.model_mode -ne 'ollama') { throw '後端模型設定與金鑰檔不一致。' }
    Write-Host "[OK] 手機後端已啟動（$($health.model_mode)）" -ForegroundColor Green

    $adbCommand = Get-Command adb.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    $adb = if ($adbCommand) { $adbCommand.Source } else { Join-Path $env:USERPROFILE 'AppData\Local\Android\Sdk\platform-tools\adb.exe' }
    if (-not (Test-Path -LiteralPath $adb)) { throw '找不到 adb。請確認 Android SDK platform-tools 已安裝。' }
    $deviceLines = & $adb devices
    if ($LASTEXITCODE -ne 0) { throw 'adb 無法列出手機；請重新插拔 USB。' }
    $devices = @($deviceLines | ForEach-Object { if ($_ -match '^\s*(\S+)\s+device(?:\s|$)') { $Matches[1] } })
    if ($devices.Count -eq 0) {
        if ($deviceLines -match '\s+unauthorized') { throw '手機尚未授權 USB 偵錯。請解鎖手機，按「允許」，再重跑此檔。' }
        throw '找不到已連線的手機。請接上 USB、解鎖手機，並開啟 USB 偵錯。'
    }
    if ($devices.Count -gt 1) { throw '偵測到多台裝置。請只保留 Demo 手機，再重跑此檔。' }
    $serial = $devices[0]
    Write-Host "[OK] 手機已連線：$serial" -ForegroundColor Green

    & $adb -s $serial reverse tcp:8787 tcp:8787 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw '手機 USB 轉送設定失敗。請重新插拔 USB，再重跑此檔。' }
    $reverse = & $adb -s $serial reverse --list
    if ($LASTEXITCODE -ne 0 -or -not ($reverse -match 'tcp:8787\s+tcp:8787')) { throw '手機 USB 轉送未生效。' }
    Write-Host '[OK] 手機已可連接後端' -ForegroundColor Green

    $package = & $adb -s $serial shell pm path com.example.smsagent
    if ($LASTEXITCODE -ne 0 -or -not ($package -match '^package:')) { throw '手機尚未安裝 ScamSentinel App，請先用 Android Studio 安裝。' }
    Write-Host '[OK] ScamSentinel App 已安裝' -ForegroundColor Green

    Write-Host '準備完成。請保持 USB 連接，並在手機開啟 ScamSentinel。' -ForegroundColor Cyan
    Write-Host 'Gemini 是否實際可用，請在 Demo 前送審一則測試訊息確認。' -ForegroundColor Yellow
} catch {
    Write-Host "[失敗] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
