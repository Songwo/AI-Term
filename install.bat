@echo off
chcp 65001 >nul 2>&1
echo AI-Nexus 安装脚本
echo ====================
echo.

REM 检查 Python 版本
echo 检查 Python 环境...
python --version 2>nul
if %errorlevel% neq 0 (
    echo [错误] Python 未安装或不在 PATH 中
    echo.
    echo 请先安装 Python 3.9 或更高版本
    echo 下载地址: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)
echo [成功] Python 已安装
echo.

REM 询问是否创建虚拟环境
set /p create_venv="是否创建虚拟环境? (y/n): "
if /i "%create_venv%"=="y" (
    echo.
    echo 创建虚拟环境...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [错误] 虚拟环境创建失败
        pause
        exit /b 1
    )
    call .venv\Scripts\activate.bat
    if %errorlevel% neq 0 (
        echo [错误] 虚拟环境激活失败
        pause
        exit /b 1
    )
    echo [成功] 虚拟环境已激活
)

REM 升级 pip
echo.
echo 升级 pip...
python -m pip install --upgrade pip >nul 2>&1

REM 安装依赖
echo.
echo 安装依赖包...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [错误] 依赖安装失败
    echo.
    echo 请检查网络连接或尝试使用国内镜像:
    echo pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    echo.
    pause
    exit /b 1
)
echo [成功] 依赖安装完成

REM 安装工具
echo.
echo 安装 AI-Nexus...
pip install -e .
if %errorlevel% neq 0 (
    echo [错误] AI-Nexus 安装失败
    pause
    exit /b 1
)
echo [成功] AI-Nexus 安装完成

REM 验证安装
echo.
echo 验证安装...
ai-nexus --help >nul 2>&1
if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo [成功] AI-Nexus 安装成功！
    echo ========================================
    echo.
    echo 快速开始:
    echo   ai-nexus start    # 自动配置并启动（推荐）
    echo   ai-nexus add      # 手动添加配置
    echo   ai-nexus list     # 查看配置
    echo.
    echo 查看完整文档:
    echo   type QUICKSTART.md
    echo   type USAGE.md
    echo.
) else (
    echo [错误] 安装验证失败
    echo.
    echo 请尝试:
    echo   1. 重新打开命令行窗口
    echo   2. 运行: pip install -e .
    echo   3. 运行: ai-nexus --help
    echo.
    pause
    exit /b 1
)

echo 按任意键退出...
pause >nul
