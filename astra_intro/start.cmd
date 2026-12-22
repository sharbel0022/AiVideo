@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONUTF8=1"
if not defined FILMSTUDIO_HOME if exist "%~dp0..\home.txt" set /p "FILMSTUDIO_HOME="<"%~dp0..\home.txt"
if not defined FILMSTUDIO_HOME set "FILMSTUDIO_HOME=%~dp0.."
set "PATH=%FILMSTUDIO_HOME%\tools;%~dp0..\tools;%PATH%"
if exist "%FILMSTUDIO_HOME%\runtime\app\Scripts\python.exe" (
  "%FILMSTUDIO_HOME%\runtime\app\Scripts\python.exe" "%~dp0intro.py" %*
) else (
  where py >nul 2>nul
  if errorlevel 1 (
    python "%~dp0intro.py" %*
  ) else (
    py -3 "%~dp0intro.py" %*
  )
)
exit /b %errorlevel%
