#!/usr/bin/env python3
"""安装脚本"""
from setuptools import setup, find_packages

setup(
    name="ai-nexus",
    version="0.1.0",
    description="AI环境管理工具 - 优雅地管理多个AI服务配置",
    author="Your Name",
    author_email="your.email@example.com",
    packages=find_packages(),
    install_requires=[
        "typer>=0.9.0",
        "click>=8.1,<8.2",
        "rich>=13.7.0",
        "questionary>=2.0.1",
        "pydantic>=2.5.0",
        "cryptography>=41.0.7",
        "pyfiglet>=1.0.2",
        "httpx>=0.28.1",
    ],
    entry_points={
        "console_scripts": [
            "ai-nexus=ai_nexus.cli:app",
        ],
    },
    python_requires=">=3.9",
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
)
