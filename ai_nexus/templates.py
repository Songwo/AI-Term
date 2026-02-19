from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional
import json

from pydantic import BaseModel, Field


class TemplateParam(BaseModel):
    """模板参数定义"""
    key: str
    label: str
    description: Optional[str] = None
    kind: str = Field(default="text", description="text/password/bool/select")
    required: bool = False
    default: Optional[str] = None
    choices: List[str] = Field(default_factory=list)
    recommended: List[str] = Field(default_factory=list)
    target: str = Field(default="profile", description="profile/static")
    profile_field: Optional[str] = None
    static_field: Optional[str] = None
    normalize_base_url: bool = False


class CLITemplate(BaseModel):
    """CLI 同步模板"""
    name: str
    cli: str = Field(..., description="目标 CLI 类型，如 codex/claude/gemini/custom")
    mode: str = Field(..., description="同步模式：codex/env/json")
    config_path: str
    auth_path: Optional[str] = None
    command_default: Optional[str] = None
    provider_name: Optional[str] = None
    static_fields: Dict[str, str] = Field(default_factory=dict)
    env_mapping: Dict[str, str] = Field(default_factory=dict)
    params: List[TemplateParam] = Field(default_factory=list)
    description: Optional[str] = None
    is_builtin: bool = False


class TemplateStore(BaseModel):
    templates: List[CLITemplate] = Field(default_factory=list)
    disabled_builtins: List[str] = Field(default_factory=list)


class TemplateManager:
    """模板管理器（内置模板 + 用户模板 + 禁用内置模板）"""

    def __init__(self, config_dir: Path = None):
        self.config_dir = config_dir or Path.home() / ".ai-nexus"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.template_file = self.config_dir / "templates.json"

    def _builtin_templates(self) -> List[CLITemplate]:
        home = str(Path.home())
        return [
            CLITemplate(
                name="codex-official",
                cli="codex",
                mode="codex",
                config_path=f"{home}/.codex/config.toml",
                auth_path=f"{home}/.codex/auth.json",
                command_default="codex",
                provider_name="sub2api",
                static_fields={
                    "model_provider": "sub2api",
                    "model": "gpt-5.3-codex",
                    "model_reasoning_effort": "high",
                    "network_access": "enabled",
                    "disable_response_storage": "true",
                    "streaming": "true",
                    "windows_wsl_setup_acknowledged": "true",
                    "model_verbosity": "high",
                    "wire_api": "responses",
                    "requires_openai_auth": "true",
                },
                params=[
                    TemplateParam(
                        key="api_key",
                        label="API Key",
                        kind="password",
                        required=True,
                        target="profile",
                        profile_field="api_key",
                    ),
                    TemplateParam(
                        key="api_base",
                        label="API Base URL",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="api_base",
                        normalize_base_url=True,
                    ),
                    TemplateParam(
                        key="model",
                        label="Model",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="model",
                        recommended=["gpt-5.3-codex", "gpt-4o", "gpt-4.1"],
                    ),
                    TemplateParam(
                        key="model_reasoning_effort",
                        label="推理等级",
                        kind="select",
                        choices=["high", "medium", "low"],
                        default="high",
                        target="static",
                        static_field="model_reasoning_effort",
                    ),
                    TemplateParam(
                        key="model_verbosity",
                        label="verbosity",
                        kind="select",
                        choices=["high", "medium", "low"],
                        default="high",
                        target="static",
                        static_field="model_verbosity",
                    ),
                    TemplateParam(
                        key="network_access",
                        label="启用网络",
                        kind="select",
                        choices=["enabled", "disabled"],
                        default="enabled",
                        target="static",
                        static_field="network_access",
                    ),
                    TemplateParam(
                        key="disable_response_storage",
                        label="禁用 response storage",
                        kind="bool",
                        default="true",
                        target="static",
                        static_field="disable_response_storage",
                    ),
                    TemplateParam(
                        key="streaming",
                        label="启用 streaming",
                        kind="bool",
                        default="true",
                        target="static",
                        static_field="streaming",
                    ),
                    TemplateParam(
                        key="wire_api",
                        label="wire_api",
                        kind="select",
                        choices=["responses", "chat_completions"],
                        default="responses",
                        target="static",
                        static_field="wire_api",
                    ),
                ],
                description="Codex 官方文件同步模板",
                is_builtin=True,
            ),
            CLITemplate(
                name="claude-env",
                cli="claude",
                mode="env",
                config_path=f"{home}/.claude/.env",
                command_default="claude",
                static_fields={
                    "sync_settings_json": "true",
                    "settings_json_env_path": "env",
                },
                env_mapping={
                    "api_key": "ANTHROPIC_API_KEY",
                    "base_url": "ANTHROPIC_BASE_URL",
                    "model": "ANTHROPIC_MODEL",
                },
                params=[
                    TemplateParam(
                        key="api_key",
                        label="API Key",
                        kind="password",
                        required=True,
                        target="profile",
                        profile_field="api_key",
                    ),
                    TemplateParam(
                        key="api_base",
                        label="API Base URL",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="api_base",
                        normalize_base_url=True,
                    ),
                    TemplateParam(
                        key="model",
                        label="Model",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="model",
                        recommended=["claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest"],
                    ),
                    TemplateParam(
                        key="ANTHROPIC_DEFAULT_OPUS_MODEL",
                        label="默认 Opus 模型 (可选)",
                        kind="text",
                        required=False,
                        target="static",
                        static_field="ANTHROPIC_DEFAULT_OPUS_MODEL",
                    ),
                    TemplateParam(
                        key="ANTHROPIC_DEFAULT_SONNET_MODEL",
                        label="默认 Sonnet 模型 (可选)",
                        kind="text",
                        required=False,
                        target="static",
                        static_field="ANTHROPIC_DEFAULT_SONNET_MODEL",
                    ),
                    TemplateParam(
                        key="ANTHROPIC_DEFAULT_HAIKU_MODEL",
                        label="默认 Haiku 模型 (可选)",
                        kind="text",
                        required=False,
                        target="static",
                        static_field="ANTHROPIC_DEFAULT_HAIKU_MODEL",
                    ),
                    TemplateParam(
                        key="CLAUDE_CODE_SUBAGENT_MODEL",
                        label="Subagent 模型 (可选)",
                        kind="text",
                        required=False,
                        target="static",
                        static_field="CLAUDE_CODE_SUBAGENT_MODEL",
                    ),
                    TemplateParam(
                        key="settings_json_model",
                        label="settings.json 顶层 model (可选)",
                        kind="select",
                        required=False,
                        choices=["haiku", "sonnet", "opus"],
                        default="sonnet",
                        target="static",
                        static_field="settings_json_model",
                    ),
                ],
                description="Claude 环境变量模板（可改路径）",
                is_builtin=True,
            ),
            CLITemplate(
                name="gemini-env",
                cli="gemini",
                mode="env",
                config_path=f"{home}/.gemini/.env",
                command_default="gemini",
                env_mapping={
                    "api_key": "GOOGLE_API_KEY",
                    "base_url": "GOOGLE_API_BASE",
                    "model": "GOOGLE_MODEL",
                },
                params=[
                    TemplateParam(
                        key="api_key",
                        label="API Key",
                        kind="password",
                        required=True,
                        target="profile",
                        profile_field="api_key",
                    ),
                    TemplateParam(
                        key="api_base",
                        label="API Base URL",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="api_base",
                        normalize_base_url=True,
                    ),
                    TemplateParam(
                        key="model",
                        label="Model",
                        kind="text",
                        required=True,
                        target="profile",
                        profile_field="model",
                        recommended=["gemini-2.0-flash", "gemini-1.5-pro"],
                    ),
                ],
                description="Gemini 环境变量模板（可改路径）",
                is_builtin=True,
            ),
        ]

    def _load_store(self) -> TemplateStore:
        if not self.template_file.exists():
            return TemplateStore()
        try:
            raw = json.loads(self.template_file.read_text(encoding="utf-8"))
            return TemplateStore(**raw)
        except Exception:
            return TemplateStore()

    def _save_store(self, store: TemplateStore) -> None:
        self.template_file.write_text(
            store.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

    def list_templates(self, cli: Optional[str] = None) -> List[CLITemplate]:
        store = self._load_store()
        disabled = set(store.disabled_builtins)
        builtins = [t for t in self._builtin_templates() if t.name not in disabled]
        user_map = {t.name: t for t in store.templates}

        merged: List[CLITemplate] = []
        for bt in builtins:
            if bt.name in user_map:
                merged.append(user_map[bt.name])
                del user_map[bt.name]
            else:
                merged.append(bt)
        merged.extend(user_map.values())

        if cli:
            cli = cli.lower()
            merged = [t for t in merged if t.cli.lower() == cli]
        return merged

    def get_template(self, name: str) -> Optional[CLITemplate]:
        for t in self.list_templates():
            if t.name == name:
                return t
        return None

    def add_or_update_user_template(self, template: CLITemplate) -> None:
        store = self._load_store()
        template.is_builtin = False
        replaced = False
        for i, t in enumerate(store.templates):
            if t.name == template.name:
                store.templates[i] = template
                replaced = True
                break
        if not replaced:
            store.templates.append(template)
        self._save_store(store)

    def delete_template(self, name: str) -> bool:
        store = self._load_store()

        for i, t in enumerate(store.templates):
            if t.name == name:
                del store.templates[i]
                self._save_store(store)
                return True

        if any(t.name == name for t in self._builtin_templates()):
            if name not in store.disabled_builtins:
                store.disabled_builtins.append(name)
            self._save_store(store)
            return True

        return False

    def restore_builtin(self, name: str) -> bool:
        store = self._load_store()
        if name in store.disabled_builtins:
            store.disabled_builtins = [n for n in store.disabled_builtins if n != name]
            self._save_store(store)
            return True
        return False
