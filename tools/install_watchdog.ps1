# Put the AutoClip watchdog in this Windows user's Startup folder (runs hidden at logon) and start it now.
# Remove: delete "AutoClip watchdog.vbs" from shell:startup.
$watch = Join-Path $PSScriptRoot "watchdog.ps1"
$startup = [Environment]::GetFolderPath("Startup")
$vbs = Join-Path $startup "AutoClip watchdog.vbs"
$cmd = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File ""$watch"""
Set-Content -Path $vbs -Encoding Unicode -Value ('CreateObject("WScript.Shell").Run "' + $cmd.Replace('"', '""') + '", 0, False')
Start-Process -FilePath "wscript.exe" -ArgumentList ('"' + $vbs + '"')
Write-Host "[OK] watchdog ติดตั้งแล้ว (เปิดเองทุกครั้งที่เข้า Windows): $vbs"
