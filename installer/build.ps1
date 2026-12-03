# Builds dist\SORADADAUTO-Setup.exe with the C# compiler that ships with Windows (.NET Framework 4). No downloads.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$fw = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
New-Item -ItemType Directory -Force "..\dist" | Out-Null
& "$fw\csc.exe" /nologo /target:winexe /optimize+ /codepage:65001 /win32icon:app.ico `
    /out:..\dist\SORADADAUTO-Setup.exe `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.IO.Compression.dll `
    /r:System.IO.Compression.FileSystem.dll /r:System.Web.Extensions.dll /r:Microsoft.CSharp.dll /r:System.Core.dll `
    SORADADAUTO.cs
if ($LASTEXITCODE -ne 0) { throw "build failed" }
Get-Item ..\dist\SORADADAUTO-Setup.exe | Select-Object Name, Length
