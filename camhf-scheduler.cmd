@echo off
setlocal
where py >nul 2>&1
if errorlevel 1 (
    python -u "%~dp0scheduler.py" %*
) else (
    py -3 -u "%~dp0scheduler.py" %*
)
exit /b %errorlevel%
