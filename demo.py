#!/usr/bin/env python3
"""
AI-Nexus 演示脚本
展示主要功能
"""

import subprocess
import time
import sys


def run_command(cmd, description):
    """运行命令并显示描述"""
    print(f"\n{'='*60}")
    print(f"📌 {description}")
    print(f"{'='*60}")
    print(f"$ {cmd}")
    print()

    time.sleep(1)

    result = subprocess.run(cmd, shell=True)
    return result.returncode == 0


def main():
    print("""
    ╔══════════════════════════════════════════════════════════╗
    ║                                                          ║
    ║              🤖 AI-Nexus 功能演示                        ║
    ║                                                          ║
    ║     优雅的 AI 环境管理工具 - 一键切换多个 AI 服务配置    ║
    ║                                                          ║
    ╚══════════════════════════════════════════════════════════╝
    """)

    demos = [
        ("ai-nexus --help", "查看帮助信息"),
        ("ai-nexus list", "列出所有配置（首次运行为空）"),
    ]

    print("\n提示：这是一个交互式演示，某些命令需要你手动输入。")
    print("建议按照以下步骤手动操作：\n")

    print("1️⃣  添加第一个配置")
    print("   $ ai-nexus add")
    print("   然后按提示输入配置信息\n")

    print("2️⃣  查看配置列表")
    print("   $ ai-nexus list\n")

    print("3️⃣  测试连通性")
    print("   $ ai-nexus test [配置名称]\n")

    print("4️⃣  使用配置运行命令")
    print("   $ ai-nexus run [配置名称] -- [命令]\n")

    print("5️⃣  交互式选择")
    print("   $ ai-nexus select\n")

    print("6️⃣  查看历史记录")
    print("   $ ai-nexus history\n")

    print("\n" + "="*60)
    print("现在运行基础命令演示...")
    print("="*60)

    for cmd, desc in demos:
        if not run_command(cmd, desc):
            print(f"⚠️  命令执行失败: {cmd}")

    print("\n" + "="*60)
    print("✅ 演示完成！")
    print("="*60)
    print("\n📚 查看完整文档：")
    print("   - README.md      项目说明")
    print("   - USAGE.md       使用指南")
    print("   - EXAMPLES.md    配置示例")
    print("   - STRUCTURE.md   项目结构")
    print("\n🚀 开始使用：")
    print("   ai-nexus add     添加你的第一个配置")
    print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 演示已取消")
        sys.exit(0)
