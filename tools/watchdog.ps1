# AutoClip watchdog: keeps the server (start.bat, port 5177) running and warns when link comments fall behind.
# Started hidden at Windows logon by tools\install_watchdog.ps1 (Startup folder). Log: tools\watchdog.log
$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $PSScriptRoot "watchdog.log"
$created = $false
$mutex = New-Object System.Threading.Mutex($true, "Local\AutoClipWatchdog", [ref]$created)
if (-not $created) { exit }  # one watchdog per login

function Write-Log($msg) { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $msg) -Encoding utf8 }

function Test-Server {
    try { return (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:5177/clips" -TimeoutSec 20).StatusCode -eq 200 }
    catch { return $false }
}

function Start-Server {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -like "*app.py*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    $env:AC_NOBROWSER = "1"   # restarts shouldn't pop a browser tab
    Start-Process -FilePath (Join-Path $root "start.bat") -WorkingDirectory $root -WindowStyle Minimized
    Write-Log "server was down: started start.bat"
}

function Show-Alert($title, $text) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $n = New-Object System.Windows.Forms.NotifyIcon
    $n.Icon = [System.Drawing.SystemIcons]::Warning
    $n.Visible = $true
    $n.ShowBalloonTip(15000, $title, $text, [System.Windows.Forms.ToolTipIcon]::Warning)
    Start-Sleep 16
    $n.Dispose()
}

Write-Log "watchdog started"
$fails = 0
$lastBacklogCheck = Get-Date "2000-01-01"
$lastAlert = Get-Date "2000-01-01"
while ($true) {
    if (Test-Server) { $fails = 0 } else {
        $fails++
        if ($fails -ge 2) {   # two misses in a row (2 min): a busy worker still answers HTTP
            Start-Server
            $fails = 0
            Start-Sleep 60
            if (-not (Test-Server)) { Show-Alert "SORADADAUTO หยุดทำงาน" "เปิดเซิร์ฟเวอร์ใหม่ไม่ขึ้น ลองดับเบิลคลิก start.bat" }
        }
    }
    if (((Get-Date) - $lastBacklogCheck).TotalMinutes -ge 30) {
        $lastBacklogCheck = Get-Date
        $out = & python -X utf8 (Join-Path $root "tools\ac.py") backlog 2>$null
        $n = 0
        if ($out) { [int]::TryParse(($out | Select-Object -First 1), [ref]$n) | Out-Null }
        if ($n -gt 0) {
            Write-Log "link comments behind: $n"
            if (((Get-Date) - $lastAlert).TotalHours -ge 3) {
                $lastAlert = Get-Date
                Show-Alert "SORADADAUTO: คอมเมนต์ลิงก์ค้าง $n โพสต์" "คลิปขึ้นแล้วแต่ยังไม่มีลิงก์ Shopee ใต้คลิป เช็กว่า Chrome ของ SORADADAUTO ยังล็อกอิน Facebook อยู่"
            }
        }
    }
    Start-Sleep 60
}
