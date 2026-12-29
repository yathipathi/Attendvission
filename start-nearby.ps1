$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$privateNetworks=@(Get-NetIPConfiguration | Where-Object {$_.IPv4DefaultGateway -and $_.NetProfile.NetworkCategory -in @("Private","DomainAuthenticated")})
if($privateNetworks.Count -ne 1){throw "Connect to one trusted private network first. Public networks are not enabled."}
$env:AV_HOST=$privateNetworks[0].IPv4Address[0].IPAddress
$listener=Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if($listener){
    $process=Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    $expected='"'+$PSScriptRoot+'\.venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 8000'
    if($process.CommandLine.Trim() -ne $expected){throw "Stop the existing server first. Run only one server."}
    if((Read-Host "Switch the local app to trusted Wi-Fi? This signs out active sessions. Type YES") -ne "YES"){return}
    Stop-Process -Id $process.ProcessId
    Start-Sleep -Seconds 2
}
$env:AV_TLS_CERT="$PSScriptRoot\private\nearby-tls.pem"
$env:AV_TLS_KEY="$PSScriptRoot\private\nearby-tls.key"
.\.venv\Scripts\python.exe android_tls.py $env:AV_HOST
if($LASTEXITCODE){throw "TLS setup failed"}
Write-Host "Enter this address in AttendVision Nearby on both phones: https://${env:AV_HOST}:8000"
.\.venv\Scripts\python.exe -m uvicorn app:app --host $env:AV_HOST --port 8000 --ssl-keyfile $env:AV_TLS_KEY --ssl-certfile $env:AV_TLS_CERT
