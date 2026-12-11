@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul

echo ============================================================
echo   Grant Radar Bot - Daily Contract ^& Grant Brief Generator
echo ============================================================
echo.

uv run --python 3.12 grant-radar %*
set EXIT_CODE=%ERRORLEVEL%

echo.
if %EXIT_CODE% NEQ 0 (
    echo [ERROR] Grant Radar Bot exited with code %EXIT_CODE%.
) else (
    echo [OK] Scan complete! Check the output\ folder for today's briefs and .eml drafts.
)
echo.
pause
exit /b %EXIT_CODE%
