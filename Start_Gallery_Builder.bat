@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
  python "%~dp0generate_gallery_enhanced_improved.py"
  exit /b %errorlevel%
)

where py >nul 2>nul
if %errorlevel%==0 (
  py "%~dp0generate_gallery_enhanced_improved.py"
  exit /b %errorlevel%
)

echo Python was not found on PATH.
pause
exit /b 1
