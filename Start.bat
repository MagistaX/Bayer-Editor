@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "UV_PYTHON_INSTALL_DIR=%CD%\.python"
set "UV_CACHE_DIR=%CD%\.cache-uv"
set "UV_LINK_MODE=copy"
set "PYTHONHOME="
set "PYTHONPATH="
set "UVEXE=%CD%\.tools\uv.exe"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import PySide6.QtWidgets,rawpy,numpy,cv2,tifffile,exifread" >nul 2>&1 && goto run
)
if exist "%UVEXE%" goto setup
where uv.exe >nul 2>&1
if not errorlevel 1 (
    set "UVEXE=uv.exe"
    goto setup
)
echo Setting up uv for Windows x64 ...
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $file='uv-0.9.18-py3-none-win_amd64.whl'; $pkg=(Invoke-RestMethod 'https://pypi.org/pypi/uv/0.9.18/json').urls | Where-Object { $_.filename -eq $file }; $dir=New-Item -ItemType Directory -Force '.tools'; $zip=Join-Path $dir.FullName 'uv.zip'; Invoke-WebRequest -UseBasicParsing -Uri $pkg.url -OutFile $zip; if((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne 'c82b0e2e36b33e2146fba5f0ae6906b9679b3b5fe6a712e5d624e45e441e58e9'){throw 'uv checksum failed'}; Expand-Archive -LiteralPath $zip -DestinationPath $dir.FullName -Force; Move-Item -LiteralPath (Join-Path $dir.FullName 'uv-0.9.18.data\scripts\uv.exe') -Destination $env:UVEXE -Force; Remove-Item -LiteralPath $zip" || goto fail
:setup
echo Setting up Python 3.12 and .venv ...
if not exist ".venv\Scripts\python.exe" "%UVEXE%" venv --managed-python --python 3.12 .venv
if not exist ".venv\Scripts\python.exe" goto fail
"%UVEXE%" pip install --python ".venv\Scripts\python.exe" -r requirements.txt || goto fail
:run
".venv\Scripts\python.exe" studio.py %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or startup failed. See the message above and README.txt.
set /p "wait=Press Enter to close."
exit /b 1
