@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $rows=@(Get-Content -LiteralPath 'SHA256SUMS.txt'); if ($rows.Count -ne 14) {throw 'Incomplete manifest'}; foreach($r in $rows){$hash,$file=$r -split '  ',2; if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $hash){throw ('Mismatch '+$file)}; Write-Host ('OK  '+$file)}"
if errorlevel 1 goto fail
echo All listed files match the SHA-256 manifest.
pause
exit /b 0
:fail
echo Verification failed. Check the archive checksum and extract a fresh copy.
pause
exit /b 1
