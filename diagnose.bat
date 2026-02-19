@echo off
title AI-Nexus Diagnostic Tool

echo.
echo ========================================
echo    AI-Nexus Diagnostic Tool
echo ========================================
echo.

echo [Checking Python]
python --version 2>nul
if %errorlevel% neq 0 (
    echo [X] Python not found
    echo Please install Python 3.9-3.12
    goto :end
) else (
    echo [OK] Python found
)
echo.

echo [Checking Python Version]
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYVER=%%i
echo Version: %PYVER%
echo %PYVER% | findstr /C:"3.14" >nul
if %errorlevel% equ 0 (
    echo [!] WARNING: Python 3.14 has compatibility issues
    echo [!] Recommended: Python 3.9-3.12
    echo [!] Run fix-pydantic.bat to fix
) else (
    echo [OK] Compatible Python version
)
echo.

echo [Checking pip]
pip --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] pip not found
) else (
    echo [OK] pip found
)
echo.

echo [Checking dependencies]
python -c "import typer" 2>nul
if %errorlevel% neq 0 (
    echo [X] typer not installed
) else (
    echo [OK] typer
)

python -c "import click,sys; sys.exit(0 if click.__version__.startswith('8.1.') else 1)" 2>nul
if %errorlevel% neq 0 (
    echo [!] click version may be incompatible with typer 0.9.x
    echo [!] Recommended: pip install "click>=8.1,<8.2"
) else (
    echo [OK] click version compatible
)

python -c "import rich" 2>nul
if %errorlevel% neq 0 (
    echo [X] rich not installed
) else (
    echo [OK] rich
)

python -c "import questionary" 2>nul
if %errorlevel% neq 0 (
    echo [X] questionary not installed
) else (
    echo [OK] questionary
)

python -c "import pydantic" 2>nul
if %errorlevel% neq 0 (
    echo [X] pydantic not installed
    echo [!] Run: pip install pydantic
) else (
    echo [OK] pydantic
)

python -c "import cryptography" 2>nul
if %errorlevel% neq 0 (
    echo [X] cryptography not installed
) else (
    echo [OK] cryptography
)
echo.

echo [Checking AI-Nexus]
ai-nexus --help >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] ai-nexus command not found
    echo [!] Run: pip install -e .
) else (
    echo [OK] ai-nexus installed
)
echo.

echo [Checking config directory]
if exist "%USERPROFILE%\.ai-nexus" (
    echo [OK] Config directory exists
    dir "%USERPROFILE%\.ai-nexus" /b
) else (
    echo [!] Config directory not created yet
    echo [!] Will be created on first use
)
echo.

echo ========================================
echo    Diagnostic Complete
echo ========================================
echo.
echo Next steps:
echo   - If Python 3.14: Run fix-pydantic.bat
echo   - If dependencies missing: Run install-simple.bat
echo   - If ai-nexus not found: pip install -e .
echo.

:end
pause
