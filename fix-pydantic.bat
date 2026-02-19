@echo off
title Fix Pydantic Compatibility

echo.
echo ========================================
echo    Fix Pydantic Compatibility Issue
echo ========================================
echo.
echo This script fixes the pydantic_core DLL error
echo for Python 3.14
echo.

REM Check Python version
python --version
echo.

echo [1/3] Uninstalling old pydantic...
pip uninstall pydantic pydantic-core -y
echo.

echo [2/3] Installing compatible pydantic...
pip install "pydantic>=2.0,<3.0" --force-reinstall --no-cache-dir
if %errorlevel% neq 0 (
    echo [X] Installation failed
    echo.
    echo Try with China mirror:
    echo pip install "pydantic>=2.0,<3.0" --force-reinstall --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple
    pause
    exit /b 1
)
echo.

echo [3/3] Reinstalling AI-Nexus...
pip install -e .
echo.

echo Testing...
ai-nexus --help >nul 2>&1
if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo    Fix Successful!
    echo ========================================
    echo.
    echo You can now use: ai-nexus --help
) else (
    echo.
    echo ========================================
    echo    Fix Failed
    echo ========================================
    echo.
    echo Recommended: Use Python 3.9-3.12 instead of 3.14
    echo Download: https://www.python.org/downloads/
)

echo.
pause
