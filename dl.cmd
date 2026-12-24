@echo off
REM dl - download wrapper (calls dl.py with this folder's python)
REM Put this folder on PATH, then run:  dl <url>
where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0dl.py" %*
    goto end
)
where py >nul 2>nul
if %errorlevel%==0 (
    py "%~dp0dl.py" %*
    goto end
)
echo Python not found. Install Python 3.9+ and check "Add to PATH".
exit /b 1
:end
