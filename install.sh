#!/bin/bash

echo "🤖 AI-Nexus 安装脚本"
echo "===================="
echo ""

# 检查 Python 版本
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "✓ Python 版本: $python_version"

# 创建虚拟环境（可选）
read -p "是否创建虚拟环境? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]
then
    echo "创建虚拟环境..."
    python3 -m venv .venv
    source .venv/bin/activate
    echo "✓ 虚拟环境已激活"
fi

# 安装依赖
echo ""
echo "安装依赖..."
pip install -r requirements.txt

# 安装工具
echo ""
echo "安装 AI-Nexus..."
pip install -e .

# 验证安装
echo ""
echo "验证安装..."
if command -v ai-nexus &> /dev/null
then
    echo "✅ AI-Nexus 安装成功！"
    echo ""
    echo "快速开始："
    echo "  ai-nexus start    # 自动配置并启动（推荐）"
    echo "  ai-nexus add      # 手动添加配置"
    echo "  ai-nexus list     # 查看配置"
    echo ""
    echo "查看完整文档: cat USAGE.md"
else
    echo "❌ 安装失败，请检查错误信息"
    exit 1
fi
