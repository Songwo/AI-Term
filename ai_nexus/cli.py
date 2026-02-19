import typer
import questionary
from typing import Optional, List, Dict
import subprocess
import os
import sys
import time
import json
from pathlib import Path
from importlib import metadata
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from ai_nexus.config import ConfigManager, AIProfile, HistoryEntry
from ai_nexus.ui import UIRenderer
from ai_nexus.checker import ConnectivityChecker
from ai_nexus.templates import TemplateManager, CLITemplate, TemplateParam
from ai_nexus.sync_engine import sync_profile_to_template
import asyncio
import tomllib


def _configure_typer_help_compat() -> None:
    """Disable rich help when Click/Typer versions are incompatible."""
    try:
        import typer.core

        click_version = metadata.version("click")
        major, minor = (int(part) for part in click_version.split(".")[:2])
        is_non_utf8_windows_console = (
            os.name == "nt" and (sys.stdout.encoding or "").lower() != "utf-8"
        )

        if (major, minor) >= (8, 2) or is_non_utf8_windows_console:
            typer.core.rich = None
    except Exception:
        # Best effort only, never block CLI startup.
        pass


_configure_typer_help_compat()

app = typer.Typer(
    name="ai-nexus",
    help="AI环境管理工具 - 优雅地管理多个AI服务配置",
    add_completion=False
)

config_manager = ConfigManager()
template_manager = TemplateManager()
ui = UIRenderer()
checker = ConnectivityChecker()


def _service_model_choices(service: str) -> list:
    service = (service or "").lower()
    mapping = {
        "claude": ["claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
        "openai": ["gpt-4o", "gpt-4.1", "o3-mini"],
        "deepseek": ["deepseek-chat", "deepseek-reasoner"],
        "gemini": ["gemini-2.0-flash", "gemini-1.5-pro", "gemini-1.5-flash"],
    }
    return mapping.get(service, [])


def _prompt_model(service: str, current: str = "", allow_keep_current: bool = False) -> Optional[str]:
    options = _service_model_choices(service)
    if not options:
        model = questionary.text(
            "默认模型 (留空使用默认):",
            default=current or ""
        ).ask()
        if model:
            return model
        if allow_keep_current and current:
            return current
        return None

    selector_choices = []
    if allow_keep_current and current:
        selector_choices.append(f"保持当前 ({current})")
    selector_choices.extend(options)
    selector_choices.extend(["自定义输入", "留空使用服务默认"])
    selected = questionary.select(
        "选择默认模型:",
        choices=selector_choices,
        default=selector_choices[0]
    ).ask()

    if not selected or selected == "留空使用服务默认":
        return None

    if selected.startswith("保持当前 ("):
        return current or None

    if selected == "自定义输入":
        model = questionary.text(
            "输入自定义模型名:",
            default=current or ""
        ).ask()
        return model or None

    return selected


def _profile_env_vars(profile: AIProfile) -> dict:
    """根据配置构建需要注入的环境变量"""
    env = {}

    if profile.service == "claude":
        env["ANTHROPIC_API_KEY"] = profile.api_key
        if profile.api_base:
            env["ANTHROPIC_BASE_URL"] = profile.api_base
        if profile.model:
            env["ANTHROPIC_MODEL"] = profile.model
    elif profile.service == "openai":
        env["OPENAI_API_KEY"] = profile.api_key
        if profile.api_base:
            env["OPENAI_BASE_URL"] = profile.api_base
        if profile.model:
            env["OPENAI_MODEL"] = profile.model
    elif profile.service == "deepseek":
        env["DEEPSEEK_API_KEY"] = profile.api_key
        env["OPENAI_API_KEY"] = profile.api_key
        if profile.api_base:
            env["DEEPSEEK_BASE_URL"] = profile.api_base
            env["OPENAI_BASE_URL"] = profile.api_base
        if profile.model:
            env["DEEPSEEK_MODEL"] = profile.model
            env["OPENAI_MODEL"] = profile.model
    elif profile.service == "gemini":
        env["GOOGLE_API_KEY"] = profile.api_key
        if profile.api_base:
            env["GOOGLE_API_BASE"] = profile.api_base
        if profile.model:
            env["GOOGLE_MODEL"] = profile.model

    env.update(profile.env_vars)
    return env


def _build_runtime_env(profile: AIProfile) -> dict:
    """构建运行时环境变量（系统环境 + 配置注入）"""
    runtime_env = os.environ.copy()
    runtime_env.update(_profile_env_vars(profile))
    return runtime_env


def _run_with_profile(profile_name: str, command: str) -> int:
    """使用指定配置执行命令并记录历史"""
    profile = config_manager.get_profile(profile_name)

    if not profile:
        ui.print_error(f"配置 '{profile_name}' 不存在")
        return 1

    env = _build_runtime_env(profile)

    ui.print_info(f"使用配置: {profile_name}")
    ui.print_info(f"执行命令: {command}")

    try:
        result = subprocess.run(
            command,
            shell=True,
            env=env
        )
        success = result.returncode == 0

        config_manager.add_history(HistoryEntry(
            profile=profile_name,
            command=command,
            success=success
        ))
        config_manager.update_last_used(profile_name)
        return result.returncode

    except Exception as e:
        ui.print_error(f"执行失败: {str(e)}")
        config_manager.add_history(HistoryEntry(
            profile=profile_name,
            command=command,
            success=False
        ))
        return 1


def _infer_cli_from_command(command: str) -> Optional[str]:
    token = (command or "").strip().split(" ")[0].lower()
    if "codex" in token:
        return "codex"
    if "claude" in token:
        return "claude"
    if "gemini" in token:
        return "gemini"
    return None


def _prompt_template_data(existing: Optional[CLITemplate] = None) -> CLITemplate:
    existing = existing or CLITemplate(
        name="",
        cli="custom",
        mode="env",
        config_path="~/.ai-tool/.env",
    )

    name = questionary.text("模板名称:", default=existing.name or "").ask() or existing.name
    cli = questionary.select(
        "目标 CLI:",
        choices=["codex", "claude", "gemini", "custom"],
        default=existing.cli or "custom"
    ).ask() or existing.cli
    mode = questionary.select(
        "模板模式:",
        choices=["codex", "env", "json"],
        default=existing.mode or "env"
    ).ask() or existing.mode
    config_path = questionary.text(
        "配置文件路径:",
        default=existing.config_path
    ).ask() or existing.config_path
    command_default = questionary.text(
        "默认启动命令 (可留空):",
        default=existing.command_default or ""
    ).ask() or None
    auth_path = None
    provider_name = existing.provider_name
    static_fields = dict(existing.static_fields)
    env_mapping = dict(existing.env_mapping)

    if mode == "codex":
        auth_path = questionary.text(
            "auth.json 路径:",
            default=existing.auth_path or "~/.codex/auth.json"
        ).ask() or existing.auth_path
        provider_name = questionary.text(
            "provider_name:",
            default=existing.provider_name or "sub2api"
        ).ask() or "sub2api"
        model = questionary.text(
            "默认 model:",
            default=existing.static_fields.get("model", "gpt-5.3-codex")
        ).ask() or "gpt-5.3-codex"
        static_fields = {
            "model_provider": provider_name,
            "model": model,
            "model_reasoning_effort": questionary.select(
                "model_reasoning_effort:",
                choices=["high", "medium", "low"],
                default=existing.static_fields.get("model_reasoning_effort", "high")
            ).ask() or "high",
            "network_access": questionary.select(
                "network_access:",
                choices=["enabled", "disabled"],
                default=existing.static_fields.get("network_access", "enabled")
            ).ask() or "enabled",
            "disable_response_storage": "true" if questionary.confirm(
                "disable_response_storage?",
                default=existing.static_fields.get("disable_response_storage", "true") == "true"
            ).ask() else "false",
            "windows_wsl_setup_acknowledged": "true" if questionary.confirm(
                "windows_wsl_setup_acknowledged?",
                default=existing.static_fields.get("windows_wsl_setup_acknowledged", "true") == "true"
            ).ask() else "false",
            "model_verbosity": questionary.select(
                "model_verbosity:",
                choices=["high", "medium", "low"],
                default=existing.static_fields.get("model_verbosity", "high")
            ).ask() or "high",
            "wire_api": questionary.select(
                "wire_api:",
                choices=["responses", "chat_completions"],
                default=existing.static_fields.get("wire_api", "responses")
            ).ask() or "responses",
            "requires_openai_auth": "true" if questionary.confirm(
                "requires_openai_auth?",
                default=existing.static_fields.get("requires_openai_auth", "true") == "true"
            ).ask() else "false",
        }
        params = [
            TemplateParam(key="api_key", label="API Key", kind="password", required=True, target="profile", profile_field="api_key"),
            TemplateParam(key="api_base", label="API Base URL", kind="text", required=True, target="profile", profile_field="api_base", normalize_base_url=True),
            TemplateParam(key="model", label="Model", kind="text", required=True, target="profile", profile_field="model"),
        ]
    elif mode == "env":
        env_mapping = {
            "api_key": questionary.text(
                "API Key 变量名:",
                default=existing.env_mapping.get("api_key", "API_KEY")
            ).ask() or "API_KEY",
            "base_url": questionary.text(
                "Base URL 变量名:",
                default=existing.env_mapping.get("base_url", "API_BASE_URL")
            ).ask() or "API_BASE_URL",
            "model": questionary.text(
                "Model 变量名:",
                default=existing.env_mapping.get("model", "MODEL")
            ).ask() or "MODEL",
        }
        params = [
            TemplateParam(key="api_key", label="API Key", kind="password", required=True, target="profile", profile_field="api_key"),
            TemplateParam(key="api_base", label="API Base URL", kind="text", required=True, target="profile", profile_field="api_base", normalize_base_url=True),
            TemplateParam(key="model", label="Model", kind="text", required=True, target="profile", profile_field="model"),
        ]
    else:
        params = existing.params.copy()

    add_provider_params = questionary.confirm("是否添加 Provider 特有参数?", default=False).ask()
    if add_provider_params:
        while True:
            k = questionary.text("参数 key (留空结束):").ask()
            if not k:
                break
            d = questionary.text("参数说明:", default="").ask() or None
            default_v = questionary.text("默认值 (可留空):", default="").ask() or None
            params.append(
                TemplateParam(
                    key=k,
                    label=k,
                    description=d,
                    kind="text",
                    required=False,
                    default=default_v,
                    target="static",
                    static_field=k,
                )
            )
            if default_v is not None:
                static_fields[k] = default_v

    description = questionary.text(
        "模板描述 (可留空):",
        default=existing.description or ""
    ).ask() or None

    return CLITemplate(
        name=name,
        cli=cli,
        mode=mode,
        config_path=config_path,
        auth_path=auth_path,
        command_default=command_default,
        provider_name=provider_name,
        static_fields=static_fields,
        env_mapping=env_mapping,
        params=params,
        description=description,
        is_builtin=False,
    )


def _normalize_base_url(url: str) -> str:
    return (url or "").strip().rstrip("/")


def _param_current_value(
    profile: AIProfile,
    template: CLITemplate,
    param: TemplateParam,
    runtime_override: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    if param.target == "profile" and param.profile_field:
        value = getattr(profile, param.profile_field, None)
        return str(value) if value is not None else None

    runtime = runtime_override if runtime_override is not None else (profile.cli_params or {}).get(template.name, {})
    static_key = param.static_field or param.key
    return runtime.get(static_key) or template.static_fields.get(static_key) or param.default


def _apply_claude_model_quick_preset(profile: AIProfile, runtime: Dict[str, str]) -> None:
    fill_keys = [
        "ANTHROPIC_DEFAULT_OPUS_MODEL",
        "ANTHROPIC_DEFAULT_SONNET_MODEL",
        "ANTHROPIC_DEFAULT_HAIKU_MODEL",
        "CLAUDE_CODE_SUBAGENT_MODEL",
    ]
    preset = questionary.select(
        "Claude 模型快捷预设:",
        choices=[
            "不使用预设（逐项手动）",
            "用当前主模型填充全部扩展模型",
            "输入统一模型并填充全部扩展模型",
            "清空全部扩展模型字段",
        ],
        default="不使用预设（逐项手动）",
    ).ask()

    if preset == "用当前主模型填充全部扩展模型":
        value = (profile.model or "").strip()
        if not value:
            value = (questionary.text("当前未设置主模型，请输入统一模型名:").ask() or "").strip()
        if value:
            for key in fill_keys:
                runtime[key] = value
            ui.print_info(f"已预填扩展模型: {value}")
        else:
            ui.print_warning("未输入模型名，已跳过快捷预设填充。")
    elif preset == "输入统一模型并填充全部扩展模型":
        value = (questionary.text("输入统一模型名:").ask() or "").strip()
        if value:
            for key in fill_keys:
                runtime[key] = value
            ui.print_info(f"已预填扩展模型: {value}")
        else:
            ui.print_warning("未输入模型名，已跳过快捷预设填充。")
    elif preset == "清空全部扩展模型字段":
        for key in fill_keys:
            runtime[key] = ""
        ui.print_info("已清空扩展模型字段。")

    top_model = questionary.select(
        "settings.json 顶层 model 预设:",
        choices=["保持当前", "haiku", "sonnet", "opus", "清空"],
        default="保持当前",
    ).ask()
    if top_model in {"haiku", "sonnet", "opus"}:
        runtime["settings_json_model"] = top_model
    elif top_model == "清空":
        runtime["settings_json_model"] = ""


def _prompt_template_params(profile: AIProfile, template: CLITemplate) -> tuple[AIProfile, bool]:
    """按模板参数逐项询问并写回 profile。"""
    runtime = dict((profile.cli_params or {}).get(template.name, {}))
    write_auth_key = False

    if template.cli == "claude" and template.mode == "env":
        _apply_claude_model_quick_preset(profile, runtime)

    for param in template.params:
        current_value = _param_current_value(profile, template, param, runtime_override=runtime) or ""
        prompt_text = f"{param.label}"
        if param.description:
            prompt_text = f"{prompt_text} ({param.description})"

        value = None
        if param.kind == "password":
            entered = questionary.password(
                f"{prompt_text} (留空保持当前):",
                default=""
            ).ask()
            value = entered if entered else current_value
        elif param.kind == "bool":
            default_bool = str(current_value).lower() == "true"
            bool_value = questionary.confirm(prompt_text, default=default_bool).ask()
            value = "true" if bool_value else "false"
        elif param.kind == "select":
            options = param.choices or []
            if current_value and current_value not in options:
                options = [current_value] + options
            selected = questionary.select(
                prompt_text,
                choices=options,
                default=current_value or (options[0] if options else None)
            ).ask()
            value = selected or current_value
        else:
            if param.recommended:
                keep = f"保持当前 ({current_value})" if current_value else None
                choices = []
                if keep:
                    choices.append(keep)
                choices.extend(param.recommended)
                choices.extend(["自定义输入", "留空"])
                pick = questionary.select(
                    f"{prompt_text} (推荐可选，自定义也可):",
                    choices=choices,
                    default=keep or param.recommended[0]
                ).ask()
                if pick == "自定义输入":
                    typed = questionary.text(prompt_text, default=current_value).ask()
                    value = typed if typed is not None else current_value
                elif pick == "留空":
                    value = ""
                elif pick and pick.startswith("保持当前 ("):
                    value = current_value
                else:
                    value = pick
            else:
                typed = questionary.text(
                    f"{prompt_text} (回车保持当前):",
                    default=current_value
                ).ask()
                value = typed if typed is not None else current_value

        if param.normalize_base_url and value:
            value = _normalize_base_url(value)

        if param.required and not value:
            ui.print_warning(f"{param.label} 不能为空")
            return _prompt_template_params(profile, template)

        if param.target == "profile" and param.profile_field:
            setattr(profile, param.profile_field, value if value != "" else None)
        else:
            runtime[param.static_field or param.key] = str(value)

    # 通用安全选项：仅在模板写文件前询问是否写入 API Key
    if template.mode in ("codex", "json"):
        write_auth_key = bool(questionary.confirm(
            "是否写入 API Key 到目标官方配置文件?",
            default=False
        ).ask())
        if write_auth_key and template.mode == "codex":
            typed_auth_value = questionary.password(
                "auth.json 的 OPENAI_API_KEY 值 (留空使用当前 Profile 的 API Key):",
                default=""
            ).ask()
            if typed_auth_value:
                runtime["auth_key_value"] = typed_auth_value
        if not write_auth_key:
            runtime.pop("auth_key_value", None)

    if template.mode == "codex":
        runtime.pop("auth_key_field", None)

    # 关键字段校验与规范化
    profile.api_key = (profile.api_key or "").strip()
    profile.api_base = _normalize_base_url(profile.api_base or "")
    if not profile.api_key:
        ui.print_warning("API Key 不能为空")
        return _prompt_template_params(profile, template)
    if not profile.api_base:
        ui.print_warning("API Base URL 不能为空")
        return _prompt_template_params(profile, template)

    profile.cli_params[template.name] = runtime
    return profile, write_auth_key


def _resolve_auth_path_for_template(template: CLITemplate) -> Path:
    raw = template.auth_path or str(Path.home() / ".codex" / "auth.json")
    return Path(os.path.expanduser(raw))


def _auth_status_text(auth_path: Path) -> str:
    status_text = "登录状态检查: 检测到已有 auth.json 配置。"
    try:
        loaded = json.loads(auth_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            keys = sorted(str(k) for k in loaded.keys())
            openai_key = str(loaded.get("OPENAI_API_KEY", "")).strip()
            if openai_key:
                status_text = "登录状态检查: 检测到当前已登录 (OPENAI_API_KEY 已存在)。"
            elif keys:
                status_text = f"登录状态检查: 检测到已有配置字段: {', '.join(keys)}。"
            else:
                status_text = "登录状态检查: auth.json 存在但内容为空。"
        else:
            status_text = "登录状态检查: auth.json 不是对象结构，视为已有配置。"
    except Exception:
        status_text = "登录状态检查: auth.json 解析失败，视为已有配置。"
    return status_text


def _delete_auth_file(auth_path: Path) -> bool:
    if not auth_path.exists():
        ui.print_info(f"未检测到 {auth_path}，无需删除。")
        return True
    try:
        auth_path.unlink()
        ui.print_success(f"已删除已有配置: {auth_path}")
        return True
    except Exception as e:
        ui.print_error(f"删除失败: {e}")
        return False


def _confirm_auth_overwrite(auth_path: Path, allow_delete_only: bool = False) -> str:
    """
    返回:
    - write: 继续覆盖写入新 OPENAI_API_KEY
    - delete: 仅删除已有 auth.json，不写入
    - cancel: 取消本次操作
    """
    if not auth_path.exists():
        ui.print_info(f"登录状态检查: 未检测到 {auth_path}，将创建新的 auth.json。")
        return "write"

    ui.print_warning(f"{_auth_status_text(auth_path)}\n目标文件: {auth_path}")
    choices = ["退出并覆盖为新配置（仅保留 OPENAI_API_KEY）", "取消（保留当前配置）"]
    if allow_delete_only:
        choices.insert(1, "仅删除已有配置（不写入新 Key）")

    selected = questionary.select(
        "检测到已有配置，请选择操作:",
        choices=choices,
        default=choices[0]
    ).ask()

    if selected == "退出并覆盖为新配置（仅保留 OPENAI_API_KEY）":
        return "write"
    if selected == "仅删除已有配置（不写入新 Key）":
        return "delete"
    return "cancel"


def _confirm_logout_before_auth_write(template: CLITemplate, write_auth_key: bool) -> bool:
    if not write_auth_key or template.mode != "codex":
        return write_auth_key
    auth_path = _resolve_auth_path_for_template(template)
    decision = _confirm_auth_overwrite(auth_path, allow_delete_only=True)
    if decision == "write":
        return True
    if decision == "delete":
        _delete_auth_file(auth_path)
        ui.print_warning("已仅删除旧配置，本次不会写入新的 auth.json。")
        return False
    ui.print_warning("已取消写入 auth.json，保留当前登录配置。")
    return False


@app.command()
def add():
    """添加新的AI配置"""
    ui.print_banner()

    try:
        # 交互式输入
        name = questionary.text(
            "配置名称:",
            validate=lambda x: len(x) > 0 or "名称不能为空"
        ).ask()

        if not name:
            return

        service = questionary.select(
            "选择服务类型:",
            choices=[
                "claude",
                "openai",
                "deepseek",
                "gemini",
                "custom"
            ]
        ).ask()

        api_key = questionary.password(
            "API Key:",
            validate=lambda x: len(x) > 0 or "API Key不能为空"
        ).ask()

        if not api_key:
            return

        api_base = questionary.text(
            "API Base URL:",
            default="",
            validate=lambda x: len((x or "").strip()) > 0 or "API Base URL 不能为空"
        ).ask()

        model = _prompt_model(service, "")

        # 额外环境变量
        add_env = questionary.confirm(
            "是否添加额外环境变量?",
            default=False
        ).ask()

        env_vars = {}
        if add_env:
            while True:
                key = questionary.text("环境变量名 (留空结束):").ask()
                if not key:
                    break
                value = questionary.text(f"{key} 的值:").ask()
                env_vars[key] = value

        # 创建配置
        profile = AIProfile(
            name=name,
            service=service,
            api_key=api_key,
            api_base=_normalize_base_url(api_base) or None,
            model=model or None,
            env_vars=env_vars
        )

        config_manager.add_profile(profile)
        ui.print_success(f"配置 '{name}' 已添加成功！")

        # 询问是否测试连通性
        if questionary.confirm("是否测试连通性?", default=True).ask():
            test_profile(name)

    except ValueError as e:
        ui.print_error(str(e))
    except KeyboardInterrupt:
        ui.print_warning("操作已取消")


@app.command()
def list():
    """列出所有配置"""
    ui.print_banner()

    profiles = config_manager.load_profiles()

    if not profiles:
        ui.print_warning("暂无配置，使用 'ai-nexus add' 添加配置")
        return

    # 检查是否需要测试连通性
    check_connectivity = questionary.confirm(
        "是否检测连通性? (可能需要几秒钟)",
        default=False
    ).ask()

    status_map = {}
    if check_connectivity:
        for profile in profiles:
            if profile.api_base:
                is_available, latency, error = asyncio.run(
                    checker.check_api(profile.api_base, profile.api_key, service=profile.service)
                )
                status_map[profile.name] = checker.get_status_indicator(is_available, latency)
            else:
                status_map[profile.name] = "N/A"

    ui.render_profiles_table(profiles, status_map)


@app.command()
def show(name: str):
    """显示配置详情"""
    profile = config_manager.get_profile(name)

    if not profile:
        ui.print_error(f"配置 '{name}' 不存在")
        return

    ui.render_profile_detail(profile)


def _delete_profile(name_parts: Optional[List[str]] = None) -> None:
    """删除配置（支持带空格名称；name_parts=None 时走交互）"""
    name = ""
    if name_parts:
        name = " ".join(name_parts).strip()
    else:
        profiles = config_manager.load_profiles()
        if not profiles:
            ui.print_warning("暂无配置，使用 'ai-nexus add' 添加配置")
            return

        choice_map = {}
        for idx, profile_item in enumerate(profiles, start=1):
            display = f"{profile_item.name} ({profile_item.service})"
            if display in choice_map:
                display = f"{display} #{idx}"
            choice_map[display] = profile_item.name

        selected = questionary.select(
            "选择要删除的配置:",
            choices=[*choice_map.keys()]
        ).ask()
        if not selected:
            ui.print_info("操作已取消")
            return
        name = choice_map[selected]

    if not name:
        ui.print_warning("配置名称不能为空")
        return

    profile = config_manager.get_profile(name)

    if not profile:
        ui.print_error(f"配置 '{name}' 不存在")
        return

    if questionary.confirm(f"确认删除配置 '{name}'?", default=False).ask():
        config_manager.delete_profile(name)
        ui.print_success(f"配置 '{name}' 已删除")
    else:
        ui.print_info("操作已取消")


@app.command()
def delete(
    name_parts: Optional[List[str]] = typer.Argument(
        None,
        help="配置名称（支持带空格）；留空则交互选择"
    )
):
    """删除配置（支持带空格名称）"""
    _delete_profile(name_parts=name_parts)


@app.command()
def run(
    profile_name: str = typer.Argument(..., help="配置名称"),
    command: str = typer.Argument(..., help="要执行的命令")
):
    """
    使用指定配置运行命令

    示例: ai-nexus run claude-profile "claude-code --prowriter"
    """
    code = _run_with_profile(profile_name, command)
    sys.exit(code)


@app.command()
def test(profile_name: Optional[str] = None):
    """测试API连通性"""
    if profile_name:
        # 测试单个配置
        test_profile(profile_name)
    else:
        # 测试所有配置
        profiles = config_manager.load_profiles()

        if not profiles:
            ui.print_warning("暂无配置")
            return

        for profile in profiles:
            test_profile(profile.name)
            print()


def test_profile(profile_name: str):
    """测试单个配置的连通性"""
    profile = config_manager.get_profile(profile_name)

    if not profile:
        ui.print_error(f"配置 '{profile_name}' 不存在")
        return

    if not profile.api_base:
        ui.print_warning(f"配置 '{profile_name}' 未设置 API Base URL，跳过测试")
        return

    is_available, latency, error = asyncio.run(
        checker.check_with_spinner(profile.api_base, profile.api_key, profile.name, service=profile.service)
    )

    ui.render_connectivity_result(profile.name, is_available, latency, error)


@app.command()
def history(limit: int = 20):
    """查看使用历史"""
    ui.print_banner()

    entries = config_manager.load_history(limit)

    if not entries:
        ui.print_warning("暂无历史记录")
        return

    ui.render_history_table(entries)


@app.command()
def select():
    """交互式选择并运行配置"""
    profiles = config_manager.load_profiles()

    if not profiles:
        ui.print_warning("暂无配置，使用 'ai-nexus add' 添加配置")
        return

    # 选择配置
    choices = [f"{p.name} ({p.service})" for p in profiles]
    selected = questionary.select(
        "选择配置:",
        choices=choices
    ).ask()

    if not selected:
        return

    profile_name = selected.split(" (")[0]

    # 输入命令
    command = questionary.text(
        "输入要执行的命令:",
        default="claude"
    ).ask()

    if command:
        code = _run_with_profile(profile_name, command)
        if code != 0:
            sys.exit(code)


@app.command()
def export(profile_name: str):
    """导出配置的环境变量（用于 shell 集成）"""
    profile = config_manager.get_profile(profile_name)

    if not profile:
        ui.print_error(f"配置 '{profile_name}' 不存在")
        sys.exit(1)

    env_vars = _profile_env_vars(profile)

    # 输出 export 命令
    for key, value in env_vars.items():
        print(f"export {key}='{value}'")


@app.command()
def template_list(cli: Optional[str] = None):
    """列出可用 CLI 模板"""
    templates = template_manager.list_templates(cli=cli)
    if not templates:
        ui.print_warning("没有可用模板")
        return

    from rich.table import Table
    from rich import box

    table = Table(title="CLI 模板", box=box.ROUNDED, header_style="bold magenta")
    table.add_column("名称", style="green")
    table.add_column("CLI", style="yellow")
    table.add_column("模式", style="cyan")
    table.add_column("路径", style="white")
    table.add_column("来源", style="dim")

    for t in templates:
        table.add_row(
            t.name,
            t.cli,
            t.mode,
            t.config_path,
            "builtin" if t.is_builtin else "user",
        )
    ui.console.print(table)


@app.command()
def template_add():
    """新增模板（交互式）"""
    template = _prompt_template_data()
    if not template.name:
        ui.print_warning("模板名称不能为空")
        return
    template_manager.add_or_update_user_template(template)
    ui.print_success(f"模板已保存: {template.name}")


@app.command()
def template_edit(name: str):
    """编辑模板"""
    template = template_manager.get_template(name)
    if not template:
        ui.print_error(f"模板 '{name}' 不存在")
        return
    if template.is_builtin:
        ui.print_warning("内置模板将复制为同名用户模板进行覆盖编辑。")
    edited = _prompt_template_data(existing=template)
    template_manager.add_or_update_user_template(edited)
    ui.print_success(f"模板已更新: {edited.name}")


@app.command()
def template_delete(name: str):
    """删除模板（用户模板删除，内置模板禁用）"""
    if not questionary.confirm(f"确认删除模板 '{name}' ?", default=False).ask():
        ui.print_info("操作已取消")
        return
    if template_manager.delete_template(name):
        ui.print_success(f"模板已删除/禁用: {name}")
    else:
        ui.print_error(f"模板 '{name}' 不存在")


@app.command()
def template_restore(name: str):
    """恢复已禁用的内置模板"""
    if template_manager.restore_builtin(name):
        ui.print_success(f"内置模板已恢复: {name}")
    else:
        ui.print_warning(f"内置模板 '{name}' 未被禁用或不存在")


@app.command()
def sync(
    profile_name: Optional[str] = typer.Option(None, "--profile", "-p", help="配置名称"),
    template_name: Optional[str] = typer.Option(None, "--template", "-t", help="模板名称"),
    write_auth_key: bool = typer.Option(False, "--write-auth-key", help="允许写入密钥到目标 auth 文件"),
):
    """将 AI 配置同步到指定 CLI 模板"""
    profiles = config_manager.load_profiles()
    if not profiles:
        ui.print_warning("暂无配置，先执行 ai-nexus add")
        return

    if not profile_name:
        selected = questionary.select(
            "选择配置:",
            choices=[f"{p.name} ({p.service})" for p in profiles]
        ).ask()
        if not selected:
            return
        profile_name = selected.split(" (")[0]

    profile = config_manager.get_profile(profile_name)
    if not profile:
        ui.print_error(f"配置 '{profile_name}' 不存在")
        return

    templates = template_manager.list_templates()
    if not templates:
        ui.print_warning("无可用模板，先执行 ai-nexus template-add")
        return

    if not template_name:
        selected_tpl = questionary.select(
            "选择模板:",
            choices=[f"{t.name} [{t.cli}/{t.mode}]" for t in templates]
        ).ask()
        if not selected_tpl:
            return
        template_name = selected_tpl.split(" [")[0]

    template = template_manager.get_template(template_name)
    if not template:
        ui.print_error(f"模板 '{template_name}' 不存在")
        return

    profile, prompted_write_auth_key = _prompt_template_params(profile, template)
    config_manager.update_profile(profile.name, profile)
    if not write_auth_key:
        write_auth_key = prompted_write_auth_key
    if write_auth_key:
        write_auth_key = _confirm_logout_before_auth_write(template, write_auth_key)

    ok, msg = sync_profile_to_template(profile, template, write_auth_key=write_auth_key)
    if ok:
        ui.print_success(msg)
    else:
        ui.print_error(msg)


def _overwrite_codex_config_from_paste(skip_confirm: bool = False) -> tuple[bool, str]:
    target = Path.home() / ".codex" / "config.toml"
    target.parent.mkdir(parents=True, exist_ok=True)

    ui.print_info("请粘贴 config.toml 内容，完成后单独输入一行 END 并回车。")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        lines.append(line)

    content = "\n".join(lines).strip()
    if not content:
        return False, "未检测到内容，已取消。"

    try:
        tomllib.loads(content)
    except Exception as e:
        return False, f"TOML 格式校验失败: {e}"

    if not skip_confirm:
        confirmed = questionary.confirm(
            f"确认覆盖写入 {target} ? 这会替换当前文件全部内容。",
            default=False
        ).ask()
        if not confirmed:
            return False, "操作已取消"

    target.write_text(content + "\n", encoding="utf-8")
    return True, f"已覆盖写入: {target}"


@app.command()
def codex_config_overwrite(
    yes: bool = typer.Option(False, "--yes", "-y", help="跳过二次确认直接覆盖"),
):
    """直接粘贴 TOML 内容并覆盖 ~/.codex/config.toml"""
    ok, msg = _overwrite_codex_config_from_paste(skip_confirm=yes)
    if ok:
        ui.print_success(msg)
    else:
        ui.print_warning(msg)


@app.command()
def codex_auth_set(
    key_value: Optional[str] = typer.Option(None, "--value", "-v", help="OPENAI_API_KEY 字段值"),
    yes: bool = typer.Option(False, "--yes", "-y", help="检测到已有配置时跳过二次确认"),
    clear: bool = typer.Option(False, "--clear", help="仅删除已有 ~/.codex/auth.json，不写入新 Key"),
):
    """覆盖写入 ~/.codex/auth.json，仅保留 OPENAI_API_KEY"""
    auth_path = Path.home() / ".codex" / "auth.json"
    auth_path.parent.mkdir(parents=True, exist_ok=True)

    if clear:
        if not yes and not bool(questionary.confirm(
            f"确认删除 {auth_path} ?",
            default=False
        ).ask()):
            ui.print_info("操作已取消")
            return
        _delete_auth_file(auth_path)
        return

    value = key_value
    if value is None:
        value = questionary.password("输入 OPENAI_API_KEY 值:").ask()
    if not value:
        ui.print_warning("字段值不能为空，已取消。")
        return

    if not yes:
        decision = _confirm_auth_overwrite(auth_path, allow_delete_only=True)
        if decision == "cancel":
            ui.print_warning("已取消写入 auth.json，保留当前登录配置。")
            return
        if decision == "delete":
            _delete_auth_file(auth_path)
            ui.print_warning("已仅删除旧配置，未写入新的 OPENAI_API_KEY。")
            return

    auth_path.write_text(
        json.dumps({"OPENAI_API_KEY": value}, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    ui.print_success(f"已覆盖写入 {auth_path}（仅保留 OPENAI_API_KEY）")


@app.command()
def start(
    profile: Optional[str] = typer.Option(None, "--profile", "-p", help="直接指定配置名"),
    cmd: Optional[str] = typer.Option(None, "--cmd", "-c", help="直接指定启动命令"),
    template_name: Optional[str] = typer.Option(None, "--template", "-t", help="启动前同步到指定模板"),
    write_auth_key: bool = typer.Option(False, "--write-auth-key", help="同步时允许写入密钥"),
):
    """自动配置并启动 AI CLI（命令行模式）"""
    ui.print_banner()

    profiles = config_manager.load_profiles()
    selected_profile_name = profile

    if not profiles:
        ui.print_warning("还没有可用配置，先创建一个。")
        add()
        profiles = config_manager.load_profiles()
        if not profiles:
            ui.print_warning("未创建配置，已取消。")
            return

    if not selected_profile_name:
        while True:
            actions = [
                "直接加载配置并启动",
                "先编辑已有配置再启动",
                "新建配置再启动",
                "删除已有配置",
            ]
            action = questionary.select("请选择启动方式:", choices=actions).ask()
            if not action:
                return

            if action == "删除已有配置":
                _delete_profile()
                profiles = config_manager.load_profiles()
                if not profiles:
                    should_add = bool(questionary.confirm(
                        "当前已无可用配置，是否立即新建一个?",
                        default=True
                    ).ask())
                    if should_add:
                        add()
                        profiles = config_manager.load_profiles()
                if not profiles:
                    ui.print_warning("未创建配置，已取消。")
                    return
                continue

            if action == "新建配置再启动":
                add()
                profiles = config_manager.load_profiles()
                if not profiles:
                    ui.print_warning("未创建配置，已取消。")
                    return

            profile_choices = [f"{p.name} ({p.service})" for p in profiles]
            selected = questionary.select("选择配置:", choices=profile_choices).ask()
            if not selected:
                return
            selected_profile_name = selected.split(" (")[0]

            if action == "先编辑已有配置再启动":
                edit(selected_profile_name)
            break

    selected_profile = config_manager.get_profile(selected_profile_name)
    if not selected_profile:
        ui.print_error(f"配置 '{selected_profile_name}' 不存在")
        sys.exit(1)

    command = cmd or questionary.text(
        "输入启动命令 (例如 claude / codex / gemini):",
        default="claude"
    ).ask()

    if not command:
        ui.print_warning("未输入命令，已取消。")
        return

    selected_template = None
    if template_name:
        selected_template = template_manager.get_template(template_name)
        if not selected_template:
            ui.print_error(f"模板 '{template_name}' 不存在")
            return
    else:
        should_sync = bool(questionary.confirm(
            "是否在启动前同步到某个 CLI 模板配置文件?",
            default=False
        ).ask())
        if should_sync:
            cli_hint = _infer_cli_from_command(command)
            templates = template_manager.list_templates(cli=cli_hint) if cli_hint else template_manager.list_templates()
            if not templates:
                ui.print_warning("没有可用模板，跳过同步。")
            else:
                selected_tpl = questionary.select(
                    "选择同步模板:",
                    choices=[f"{t.name} [{t.cli}/{t.mode}]" for t in templates]
                ).ask()
                if selected_tpl:
                    template_name = selected_tpl.split(" [")[0]
                    selected_template = template_manager.get_template(template_name)

    skip_template_sync = False
    if selected_template and selected_template.cli == "codex":
        codex_mode = questionary.select(
            "Codex 配置方式:",
            choices=[
                "参数交互并同步模板",
                "直接粘贴覆盖 ~/.codex/config.toml",
            ],
            default="参数交互并同步模板",
        ).ask()
        if codex_mode == "直接粘贴覆盖 ~/.codex/config.toml":
            ok, msg = _overwrite_codex_config_from_paste(skip_confirm=False)
            if ok:
                ui.print_success(msg)
            else:
                ui.print_warning(msg)
            skip_template_sync = True

    if selected_template and not skip_template_sync:
        selected_profile, prompted_write_auth_key = _prompt_template_params(selected_profile, selected_template)
        config_manager.update_profile(selected_profile.name, selected_profile)
        if not write_auth_key:
            write_auth_key = prompted_write_auth_key
        if write_auth_key:
            write_auth_key = _confirm_logout_before_auth_write(selected_template, write_auth_key)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=ui.console,
    ) as progress:
        task = progress.add_task("准备配置...", total=100)
        progress.update(task, advance=25, description="读取并校验配置...")
        time.sleep(0.15)

        _ = _profile_env_vars(selected_profile)
        progress.update(task, advance=25, description="注入环境变量...")
        time.sleep(0.15)

        if selected_template and not skip_template_sync:
            progress.update(task, description=f"同步模板: {selected_template.name} ...")
            sync_ok, sync_msg = sync_profile_to_template(
                selected_profile,
                selected_template,
                write_auth_key=write_auth_key
            )

            if sync_ok:
                ui.print_success(f"模板同步成功: {sync_msg}")
            else:
                ui.print_warning(f"模板同步失败: {sync_msg}，仍将继续启动命令。")

        if selected_profile.api_base:
            progress.update(task, description="检测 API 连通性...")
            is_available, latency, error = asyncio.run(
                checker.check_api(
                    selected_profile.api_base,
                    selected_profile.api_key,
                    service=selected_profile.service
                )
            )
            if is_available:
                latency_text = f"{latency:.0f}ms" if latency else "N/A"
                ui.print_success(f"API 可用，延迟: {latency_text}")
            else:
                ui.print_warning(f"API 连通性检测失败: {error or '未知错误'}，仍将继续启动命令。")
        else:
            ui.print_warning("未设置 API Base URL，跳过连通性检测。")

        progress.update(task, advance=25, description="即将启动 AI CLI...")
        time.sleep(0.15)
        progress.update(task, completed=100, description="启动中...")

    code = _run_with_profile(selected_profile_name, command)
    sys.exit(code)


@app.command()
def shell_init():
    """生成 shell 集成脚本"""
    from ai_nexus.utils import get_shell_init_script

    script = get_shell_init_script()
    print(script)

    ui.print_info("\n将以上内容添加到你的 shell 配置文件:")
    ui.print_info("  bash: ~/.bashrc")
    ui.print_info("  zsh:  ~/.zshrc")
    ui.print_info("\n或直接运行: ai-nexus shell-init >> ~/.bashrc")


@app.command()
def edit(name: str):
    """编辑配置"""
    profile = config_manager.get_profile(name)

    if not profile:
        ui.print_error(f"配置 '{name}' 不存在")
        return

    ui.print_info(f"编辑配置: {name}")

    # 交互式编辑
    new_api_key = questionary.password(
        f"API Key (留空保持不变):",
        default=""
    ).ask()

    new_api_base = questionary.text(
        f"API Base URL (当前: {profile.api_base or '默认'}):",
        default=profile.api_base or ""
    ).ask()

    ui.print_info(f"当前模型: {profile.model or '默认'}")
    new_model = _prompt_model(profile.service, profile.model or "", allow_keep_current=True)

    # 更新配置
    if new_api_key:
        profile.api_key = new_api_key
    if new_api_base is not None:
        profile.api_base = _normalize_base_url(new_api_base)
    profile.model = new_model

    config_manager.update_profile(name, profile)
    ui.print_success(f"配置 '{name}' 已更新")


@app.command()
def clone(source: str, target: str):
    """克隆配置"""
    profile = config_manager.get_profile(source)

    if not profile:
        ui.print_error(f"配置 '{source}' 不存在")
        return

    # 创建新配置
    new_profile = AIProfile(
        name=target,
        service=profile.service,
        api_key=profile.api_key,
        api_base=profile.api_base,
        model=profile.model,
        env_vars=profile.env_vars.copy()
    )

    try:
        config_manager.add_profile(new_profile)
        ui.print_success(f"配置已克隆: {source} -> {target}")
    except ValueError as e:
        ui.print_error(str(e))


@app.command()
def rename(old_name: str, new_name: str):
    """重命名配置"""
    profile = config_manager.get_profile(old_name)

    if not profile:
        ui.print_error(f"配置 '{old_name}' 不存在")
        return

    # 检查新名称是否已存在
    if config_manager.get_profile(new_name):
        ui.print_error(f"配置 '{new_name}' 已存在")
        return

    # 更新名称
    profile.name = new_name
    config_manager.delete_profile(old_name)
    config_manager.add_profile(profile)

    ui.print_success(f"配置已重命名: {old_name} -> {new_name}")


@app.command()
def info():
    """显示系统信息"""
    import platform
    from pathlib import Path

    config_dir = Path.home() / ".ai-nexus"

    info_text = f"""
[bold cyan]系统信息[/bold cyan]

[yellow]平台:[/yellow] {platform.system()} {platform.release()}
[yellow]Python:[/yellow] {platform.python_version()}
[yellow]配置目录:[/yellow] {config_dir}

[bold cyan]配置文件[/bold cyan]

[yellow]配置:[/yellow] {config_dir / 'config.json'} {'[OK]' if (config_dir / 'config.json').exists() else '[X]'}
[yellow]历史:[/yellow] {config_dir / 'history.log'} {'[OK]' if (config_dir / 'history.log').exists() else '[X]'}
[yellow]密钥:[/yellow] {config_dir / '.key'} {'[OK]' if (config_dir / '.key').exists() else '[X]'}

[bold cyan]统计[/bold cyan]

[yellow]配置数量:[/yellow] {len(config_manager.load_profiles())}
[yellow]历史记录:[/yellow] {len(config_manager.load_history(limit=1000))}
"""

    from rich.panel import Panel
    ui.console.print(Panel(info_text.strip(), title="AI-Nexus 信息", border_style="cyan"))


if __name__ == "__main__":
    app()
