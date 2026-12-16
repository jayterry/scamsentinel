$ErrorActionPreference = 'Stop'
$adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
if (-not (Test-Path -LiteralPath $adb)) { throw 'Android SDK adb.exe was not found.' }
$devices = @(& $adb devices | Where-Object { $_ -match '\tdevice$' })
if ($devices.Count -ne 1) { throw 'Connect exactly one authorized Android device (USB or wireless ADB).' }
$serial = ($devices[0] -split '\s+')[0]
foreach ($name in @('ScamSentinel-Demo-debug.apk', 'ScamSentinel-DemoNotifier-debug.apk')) {
    $apk = Join-Path $PSScriptRoot ('artifacts\' + $name)
    if (-not (Test-Path -LiteralPath $apk)) { throw "APK not found: $apk" }
    & $adb -s $serial install -r $apk
    if ($LASTEXITCODE -ne 0) { throw "Installation failed: $name" }
}
& $adb -s $serial reverse tcp:8787 tcp:8787
if ($LASTEXITCODE -ne 0) { throw 'Could not forward the backend port.' }
Write-Host 'Installed. Unlock the phone, start the backend, then open the Demo control panel.'
Write-Host 'Allow notifications for Demo Notifier and notification access for ScamSentinel.'
