"""
实用工具函数
"""
from typing import Dict, Optional
import os
import platform


def get_shell_export_command(env_vars: Dict[str, str]) -> str:
    """
    生成 shell 导出命令

    Args:
        env_vars: 环境变量字典

    Returns:
        导出命令字符串
    """
    if platform.system() == "Windows":
        # Windows CMD
        commands = [f"set {key}={value}" for key, value in env_vars.items()]
        return " && ".join(commands)
    else:
        # Unix shell (bash/zsh)
        commands = [f"export {key}='{value}'" for key, value in env_vars.items()]
        return " && ".join(commands)


def get_shell_init_script() -> str:
    """
    生成 shell 初始化脚本

    Returns:
        shell 函数定义
    """
    if platform.system() == "Windows":
        return """
@echo off
REM AI-Nexus Shell Integration

REM 快速切换函数
doskey ai-use=ai-nexus run $* -- $T

REM 快速选择函数
doskey ai-select=ai-nexus select
"""
    else:
        return """
# AI-Nexus Shell Integration

# 快速切换函数
ai-use() {
    if [ -z "$1" ]; then
        echo "用法: ai-use <profile_name>"
        return 1
    fi

    # 导出环境变量到当前 shell
    eval $(ai-nexus export "$1")
}

# 快速选择函数
ai-select() {
    ai-nexus select
}

# 自动补全（bash）
if [ -n "$BASH_VERSION" ]; then
    _ai_nexus_complete() {
        local cur="${COMP_WORDS[COMP_CWORD]}"
        local profiles=$(ai-nexus list --names-only 2>/dev/null)
        COMPREPLY=($(compgen -W "$profiles" -- "$cur"))
    }
    complete -F _ai_nexus_complete ai-use
fi
"""


def format_env_vars(env_vars: Dict[str, str], service: str, api_key: str,
                   api_base: Optional[str] = None, model: Optional[str] = None) -> Dict[str, str]:
    """
    格式化环境变量

    Args:
        env_vars: 自定义环境变量
        service: 服务类型
        api_key: API 密钥
        api_base: API 基础 URL
        model: 模型名称

    Returns:
        完整的环境变量字典
    """
    result = env_vars.copy()

    if service == "claude":
        result["ANTHROPIC_API_KEY"] = api_key
        if api_base:
            result["ANTHROPIC_BASE_URL"] = api_base
        if model:
            result["ANTHROPIC_MODEL"] = model
    elif service == "openai":
        result["OPENAI_API_KEY"] = api_key
        if api_base:
            result["OPENAI_BASE_URL"] = api_base
        if model:
            result["OPENAI_MODEL"] = model
    elif service == "gemini":
        result["GOOGLE_API_KEY"] = api_key
        if api_base:
            result["GOOGLE_API_BASE"] = api_base
        if model:
            result["GOOGLE_MODEL"] = model

    return result


def validate_api_key(api_key: str, service: str) -> bool:
    """
    验证 API Key 格式

    Args:
        api_key: API 密钥
        service: 服务类型

    Returns:
        是否有效
    """
    if not api_key:
        return False

    if service == "claude":
        return api_key.startswith("sk-ant-")
    elif service == "openai":
        return api_key.startswith("sk-")
    elif service == "gemini":
        return api_key.startswith("AIza")
    elif service == "deepseek":
        return api_key.startswith("sk-")

    # 自定义服务不验证
    return True


def get_default_api_base(service: str) -> Optional[str]:
    """
    获取默认 API 基础 URL

    Args:
        service: 服务类型

    Returns:
        默认 URL
    """
    defaults = {
        "claude": "https://api.anthropic.com",
        "openai": "https://api.openai.com/v1",
        "deepseek": "https://api.deepseek.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1",
    }
    return defaults.get(service)


def get_default_model(service: str) -> Optional[str]:
    """
    获取默认模型

    Args:
        service: 服务类型

    Returns:
        默认模型名称
    """
    defaults = {
        "claude": "claude-4.5-sonnet",
        "openai": "gpt-4-turbo-preview",
        "deepseek": "deepseek-chat",
        "gemini": "gemini-pro",
    }
    return defaults.get(service)


def sanitize_profile_name(name: str) -> str:
    """
    清理配置名称

    Args:
        name: 原始名称

    Returns:
        清理后的名称
    """
    # 移除特殊字符，只保留字母、数字、下划线和连字符
    import re
    return re.sub(r'[^a-zA-Z0-9_-]', '', name)


def get_config_dir() -> str:
    """
    获取配置目录路径

    Returns:
        配置目录路径
    """
    return os.path.expanduser("~/.ai-nexus")


def ensure_config_dir() -> None:
    """确保配置目录存在"""
    config_dir = get_config_dir()
    os.makedirs(config_dir, exist_ok=True)

    # 设置目录权限（仅 Unix）
    if platform.system() != "Windows":
        os.chmod(config_dir, 0o700)
