@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "DO_NOT_TRACK=1"
if not defined FILMSTUDIO_HOME if exist "home.txt" set /p "FILMSTUDIO_HOME="<"home.txt"
if not defined FILMSTUDIO_HOME if exist "%CD%\data\filmverkstan.sqlite3" set "FILMSTUDIO_HOME=%CD%"
if not defined FILMSTUDIO_HOME if exist "%CD%\runtime\app.ok" set "FILMSTUDIO_HOME=%CD%"
if not defined FILMSTUDIO_HOME set "FILMSTUDIO_HOME=%LOCALAPPDATA%\Filmverkstan"
for %%I in ("%FILMSTUDIO_HOME%") do set "FILMSTUDIO_HOME=%%~fI"
set "ROOT=%FILMSTUDIO_HOME%"
set "UV_CACHE_DIR=%ROOT%\runtime\uvcache"
set "UV_PYTHON_INSTALL_DIR=%ROOT%\runtime\py"
set "UV_PYTHON_BIN_DIR=%ROOT%\runtime\bin"
set "UV_SYSTEM_CERTS=1"
set "UV_NO_PROGRESS=1"
set "UV_HTTP_TIMEOUT=180"
set "UV_NO_CONFIG=1"
set "UV=%ROOT%\tools\uv.exe"
set "PY=%UV_PYTHON_INSTALL_DIR%\cpython-3.12.12-windows-x86_64-none\python.exe"
set "APP=%ROOT%\runtime\app\Scripts\python.exe"
if /I "%~1"=="--offline" set "FILMSTUDIO_OFFLINE=1"
if /I "%~1"=="--stop" goto run
for %%D in (data models cache runtime logs reports tools exports) do if not exist "%ROOT%\%%D" mkdir "%ROOT%\%%D" || goto fail
if exist "%APP%" if exist "%ROOT%\runtime\app.ok" goto run
echo Filmverkstan 1.1 - forbereder lokal installation i "%ROOT%"
nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free --format=csv
if defined FILMSTUDIO_OFFLINE goto fail
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; function Measure-FilmHash($f){ $h=[Security.Cryptography.SHA256]::Create(); try{ @{Hash=[BitConverter]::ToString($h.ComputeHash([IO.File]::ReadAllBytes($f))).Replace('-','')} } finally{ $h.Dispose() } }; $p=$env:UV; $drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($p)); if($drive.AvailableFreeSpace -lt 19GB){throw 'Minst 19 GiB ledigt diskutrymme kravs'}; if(!(Test-Path -LiteralPath $p)){[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $a=$p+'.part'; $url='https://files.pythonhosted.org/packages/30/a3/d95fda2e0bc9ac693a3f90eae673ce2c2d2f8a4c6e87d3a47dbeba9bc34d/uv-0.11.24-py3-none-win_amd64.whl'; (New-Object Net.WebClient).DownloadFile($url,$a); if((Measure-FilmHash $a).Hash -ne 'ed0c9a9d7909f0e48a9dafe666ca9ebefe2a1534e51ed05c0a7de7406465f868'){throw 'Fel kontrollsumma for uv'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; $z=[IO.Compression.ZipFile]::OpenRead($a); try{[IO.Compression.ZipFileExtensions]::ExtractToFile($z.GetEntry('uv-0.11.24.data/scripts/uv.exe'),$p)} finally{$z.Dispose()}}; if((Measure-FilmHash $p).Hash -ne '3607fac574beb43b57ffb36929df20e2ab7f8b61d07f5aa3bd5a1f5e0be14eb0'){throw 'Kan inte verifiera uv.exe'}"
if errorlevel 1 goto fail
if not exist "%PY%" "%UV%" python install 3.12.12 --no-bin --install-dir "%UV_PYTHON_INSTALL_DIR%"
if not exist "%PY%" goto fail
if not exist "%APP%" "%UV%" venv --python "%PY%" "%ROOT%\runtime\app"
if errorlevel 1 goto fail
"%UV%" pip install --only-binary=:all: --python "%APP%" -r "%CD%\requirements.lock"
if errorlevel 1 goto fail
echo 1.0>"%ROOT%\runtime\app.ok"
:run
if not exist "%APP%" goto fail
"%APP%" -B -X utf8 "%CD%\launch.py" %*
set "EXITCODE=%ERRORLEVEL%"
popd
exit /b %EXITCODE%
:fail
echo Installationen kunde inte starta. Kontrollera ledigt utrymme, skrivbehorighet och anslutning.
echo Du kan ange en skrivbar katalog via FILMSTUDIO_HOME. Inga systeminstallningar har andrats.
popd
exit /b 1
