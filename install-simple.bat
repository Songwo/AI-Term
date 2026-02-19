@echo off
title AI-Nexus Install

echo.
echo ========================================
echo    AI-Nexus Quick Install
echo ========================================
echo.

REM Check Python
echo [1/4] Checking Python...
python --version 2>nul
if %errorlevel% neq 0 (
    echo [X] Python not found
    echo.
    echo Please install Python 3.9-3.12
    echo Download: https://www.python.org/downloads/
    goto :error
)

REM Check Python version (must be 3.9-3.12, not 3.14)
for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYVER=%%i
echo Python version: %PYVER%
echo [!] Note: Python 3.14 may have compatibility issues
echo [!] Recommended: Python 3.9-3.12
echo [OK] Python found
echo.

REM Upgrade pip
echo [2/5] Upgrading pip...
python -m pip install --upgrade pip --quiet
if %errorlevel% neq 0 (
    echo [!] pip upgrade failed, continuing...
)
echo [OK] pip ready
echo.

REM Fix pydantic compatibility for Python 3.14
echo [3/5] Fixing compatibility...
python -c "import sys; exit(0 if sys.version_info >= (3, 14) else 1)" 2>nul
if %errorlevel% equ 0 (
    echo [!] Python 3.14 detected, installing compatible versions...
    pip uninstall pydantic pydantic-core -y --quiet 2>nul
    pip install "pydantic>=2.0,<3.0" --force-reinstall --no-cache-dir --quiet
)
echo [OK] Compatibility check done
echo.

REM Install dependencies
echo [4/5] Installing dependencies...
echo This may take a few minutes...
pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [X] Dependencies installation failed
    echo.
    echo Try using China mirror:
    echo pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    goto :error
)
echo [OK] Dependencies installed
echo.

REM Install AI-Nexus
echo [5/5] Installing AI-Nexus...
pip install -e . --quiet
if %errorlevel% neq 0 (
    echo [X] AI-Nexus installation failed
    goto :error
)
echo [OK] AI-Nexus installed
echo.

REM Verify
echo Verifying installation...
ai-nexus --help >nul 2>&1
if %errorlevel% neq 0 (
    echo [X] Verification failed
    echo.
    echo Please try reopening command prompt and run: ai-nexus --help
    goto :error
)

echo.
echo ========================================
echo    Installation Successful!
echo ========================================
echo.
echo Quick Start:
echo   ai-nexus start     Auto configure and launch (Recommended)
echo   ai-nexus add       Add configuration manually
echo   ai-nexus list      List configurations
echo.
echo View docs:
echo   type QUICKSTART.md
echo.
echo Run demo:
echo   python demo.py
echo.
goto :end

:error
echo.
echo ========================================
echo    Installation Failed
echo ========================================
echo.
echo Please check error messages above
echo.
echo Manual installation:
echo   1. pip install -r requirements.txt
echo   2. pip install -e .
echo   3. ai-nexus --help
echo.

:end
echo Press any key to exit...
pause >nul
