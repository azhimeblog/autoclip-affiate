# AutoClip setup for a new machine: installs the Python packages and checks the other requirements.
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Write-Host "=== SORADADAUTO setup ===`n"
$ok = $true

if (Get-Command python -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Python"
    python -m pip install --upgrade pip | Out-Null
    python -m pip install -r requirements.txt
    if ($LASTEXITCODE -eq 0) { Write-Host "[OK] แพ็กเกจ Python (flask, playwright, numpy, faster-whisper)" }
    else { Write-Host "[X] ลงแพ็กเกจ Python ไม่สำเร็จ - ดูข้อความด้านบน"; $ok = $false }
} else {
    Write-Host "[X] ไม่เจอ Python - ลงจาก https://www.python.org/downloads/ (ติ๊ก Add python.exe to PATH) แล้วรัน setup.bat ใหม่"
    $ok = $false
}

if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Write-Host "[OK] ffmpeg" }
else { Write-Host "[X] ไม่เจอ ffmpeg - รัน  winget install Gyan.FFmpeg  แล้วเปิดหน้าต่างใหม่"; $ok = $false }

if (Test-Path "C:\Program Files\Google\Chrome\Application\chrome.exe") { Write-Host "[OK] Google Chrome" }
else { Write-Host "[X] ไม่เจอ Chrome ที่ C:\Program Files\Google\Chrome - ลง Google Chrome ก่อน"; $ok = $false }

$key = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY", "User")
if ($key) { Write-Host "[OK] มีคีย์ GEMINI_API_KEY" }
else {
    Write-Host "[!] ยังไม่มีคีย์ GEMINI_API_KEY (ใช้กับเสียงพากย์ Google)"
    Write-Host "    สร้างคีย์ที่ https://aistudio.google.com/apikey แล้วรัน (ใส่คีย์ของคุณแทน KEY):  setx GEMINI_API_KEY KEY"
    Write-Host "    ไม่มีคีย์ก็ใช้งานได้ ถ้าใช้เสียง meta.ai"
}

if (-not (Test-Path "catalog.db")) { Write-Host "[!] ไม่เจอ catalog.db - คลังสินค้าจะว่าง (ถ้าจะใช้คลังเดิม รอ OneDrive ซิงก์ก่อน)" }

$skillSrc = Join-Path $PSScriptRoot "tools\skill\SKILL.md"
if (Test-Path $skillSrc) {
    $skillDir = Join-Path $env:USERPROFILE ".claude\skills\autoclip"
    New-Item -ItemType Directory -Force $skillDir | Out-Null
    Copy-Item $skillSrc (Join-Path $skillDir "SKILL.md") -Force
    Write-Host "[OK] ติดตั้งสกิล autoclip ให้ Claude Code แล้ว ($skillDir)"
}
if (-not (Test-Path "face_yunet.onnx")) { Write-Host "[!] ไม่เจอ face_yunet.onnx - ป้ายข้อความจะไม่หลบหน้า (ก๊อปไฟล์จากเครื่องเดิมมาด้วย)" }

Write-Host ""
if ($ok) {
    Write-Host "เสร็จแล้ว ขั้นต่อไป:"
    Write-Host " 1. ดับเบิลคลิก start.bat"
    Write-Host " 2. ในหน้าเว็บ กดปุ่มล็อกอิน meta.ai, Shopee และ Facebook ทีละเว็บ"
    Write-Host " 3. ห้ามเปิด SORADADAUTO พร้อมกันสองเครื่อง"
} else {
    Write-Host "ยังขาดบางอย่าง (รายการที่มี [X]) - แก้แล้วรัน setup.bat อีกครั้ง"
}
