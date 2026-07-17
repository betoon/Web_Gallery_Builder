@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON_CMD=python"
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        set "PYTHON_CMD=py"
    ) else (
        echo Python was not found on PATH.
        echo Please install Python or add it to PATH, then run this again.
        pause
        exit /b 1
    )
)

%PYTHON_CMD% -m PyInstaller --version >nul 2>nul
if %errorlevel% neq 0 (
    echo PyInstaller is not installed. Installing it now...
    %PYTHON_CMD% -m pip install pyinstaller
    if %errorlevel% neq 0 (
        echo Could not install PyInstaller.
        pause
        exit /b 1
    )
)

echo Building Gallery Builder with no command window...
%PYTHON_CMD% -m PyInstaller --noconfirm --clean --windowed --name Gallery_Builder "%~dp0generate_gallery_enhanced_improved.py"
if %errorlevel% neq 0 (
    echo.
    echo Build failed.
    pause
    exit /b %errorlevel%
)

echo.
echo Build complete:
echo %~dp0dist\Gallery_Builder\Gallery_Builder.exe
echo.
echo This EXE should open without a command window.
pause
