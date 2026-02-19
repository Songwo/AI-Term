from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple
import json
import os
import re

from ai_nexus.config import AIProfile
from ai_nexus.templates import CLITemplate


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _load_json_dict(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _write_settings_json_with_env(
    settings_path: Path,
    env_payload: Dict[str, str],
    env_path_in_json: str = "env",
    root_payload: Dict[str, str] | None = None,
) -> None:
    _ensure_parent(settings_path)
    data = _load_json_dict(settings_path)

    if env_path_in_json.strip():
        node: Dict[str, Any] = data
        parts = [part.strip() for part in env_path_in_json.split(".") if part.strip()]
        for part in parts:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node.update(env_payload)
    else:
        data.update(env_payload)

    if root_payload:
        for key, value in root_payload.items():
            text = str(value).strip()
            if text:
                data[key] = text

    settings_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    if os.name != "nt":
        try:
            settings_path.chmod(0o600)
        except Exception:
            pass


def _set_or_insert_top_key(content: str, name: str, value_literal: str) -> str:
    pattern = re.compile(rf"(?m)^{re.escape(name)}\s*=\s*.*$")
    line = f'{name} = {value_literal}\n'

    if pattern.search(content):
        return pattern.sub(line.strip(), content)

    first_table = re.search(r"(?m)^\[.+\]", content)
    if first_table:
        return content[:first_table.start()] + line + content[first_table.start():]
    return line + content


def _upsert_toml_table(content: str, table_name: str, kv_lines: list[str]) -> str:
    block_pattern = re.compile(
        rf"(?ms)^\[{re.escape(table_name)}\]\s*\n(?:(?!^\[).*(?:\n|$))*"
    )
    table_block = f"\n[{table_name}]\n" + "\n".join(kv_lines) + "\n"

    if block_pattern.search(content):
        return block_pattern.sub(table_block, content).rstrip() + "\n"
    return content.rstrip() + table_block + "\n"


def _sync_codex(profile: AIProfile, template: CLITemplate, write_auth_key: bool) -> Tuple[bool, str]:
    config_path = Path(os.path.expanduser(template.config_path))
    auth_path = Path(os.path.expanduser(template.auth_path or str(Path.home() / ".codex" / "auth.json")))
    _ensure_parent(config_path)

    current = ""
    if config_path.exists():
        current = config_path.read_text(encoding="utf-8")

    runtime_fields: Dict[str, str] = dict(template.static_fields)
    profile_runtime = {}
    if hasattr(profile, "cli_params"):
        profile_runtime = (profile.cli_params or {}).get(template.name, {})
    runtime_fields.update({k: str(v) for k, v in profile_runtime.items()})

    model_provider = runtime_fields.get("model_provider", template.provider_name or "sub2api")
    model = profile.model or runtime_fields.get("model", "gpt-5.3-codex")
    wire_api = runtime_fields.get("wire_api", "responses")
    requires_openai_auth = runtime_fields.get("requires_openai_auth", "true")
    provider_name = template.provider_name or model_provider
    base_url = profile.api_base or runtime_fields.get("base_url", "https://api.openai.com/v1")

    current = _set_or_insert_top_key(current, "model_provider", f"\"{model_provider}\"")
    current = _set_or_insert_top_key(current, "model", f"\"{model}\"")

    # 写入除 provider 表专有字段外的所有顶层参数，便于支持 provider 特有参数扩展
    skip_keys = {
        "model_provider", "model", "base_url", "wire_api", "requires_openai_auth",
        "auth_key_value"
    }
    for key, value in runtime_fields.items():
        if key in skip_keys:
            continue
        if str(value).lower() in {"true", "false"}:
            current = _set_or_insert_top_key(current, key, str(value).lower())
        else:
            current = _set_or_insert_top_key(current, key, f"\"{value}\"")
    current = _upsert_toml_table(
        current,
        f"model_providers.{provider_name}",
        [
            f"name = \"{provider_name}\"",
            f"base_url = \"{base_url}\"",
            f"wire_api = \"{wire_api}\"",
            f"requires_openai_auth = {requires_openai_auth}",
        ]
    )

    config_path.write_text(current, encoding="utf-8")

    if write_auth_key:
        _ensure_parent(auth_path)
        auth_value = runtime_fields.get("auth_key_value", profile.api_key)
        auth_data: Dict = {"OPENAI_API_KEY": auth_value}
        auth_path.write_text(json.dumps(auth_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True, f"已写入 {config_path} 和 {auth_path}（auth.json 已覆盖为仅 OPENAI_API_KEY）"

    return True, f"已写入 {config_path}（未改 auth.json）"


def _sync_env(profile: AIProfile, template: CLITemplate) -> Tuple[bool, str]:
    path = Path(os.path.expanduser(template.config_path))
    _ensure_parent(path)

    mapping = template.env_mapping or {}
    lines = []
    env_payload: Dict[str, str] = {}
    api_key_var = mapping.get("api_key")
    base_url_var = mapping.get("base_url")
    model_var = mapping.get("model")

    def _add_env_line(key: str, value: Any) -> None:
        if not key:
            return
        if value is None:
            return
        text = str(value).strip()
        if not text:
            return
        lines.append(f"{key}={text}")
        env_payload[key] = text

    if api_key_var:
        _add_env_line(api_key_var, profile.api_key)
    if base_url_var and profile.api_base:
        _add_env_line(base_url_var, profile.api_base)
    if model_var and profile.model:
        _add_env_line(model_var, profile.model)

    runtime = {}
    if hasattr(profile, "cli_params"):
        runtime = (profile.cli_params or {}).get(template.name, {})
    else:
        runtime = {}

    # Claude 场景下强制对齐：
    # ANTHROPIC_AUTH_TOKEN 与 ANTHROPIC_API_KEY 必须保持一致。
    if (template.cli or "").lower() == "claude":
        runtime["ANTHROPIC_AUTH_TOKEN"] = profile.api_key

    runtime_control_keys = {
        "sync_settings_json",
        "settings_json_path",
        "settings_json_env_path",
        "settings_json_model",
    }
    for k, v in runtime.items():
        if k in runtime_control_keys:
            continue
        _add_env_line(k, v)

    for k, v in profile.env_vars.items():
        _add_env_line(k, v)

    content = "\n".join(lines).strip() + "\n"
    path.write_text(content, encoding="utf-8")

    if os.name != "nt":
        try:
            path.chmod(0o600)
        except Exception:
            pass

    default_sync_settings = (template.cli or "").lower() == "claude"
    sync_settings_value = runtime.get("sync_settings_json")
    if sync_settings_value is None:
        sync_settings_value = template.static_fields.get("sync_settings_json")
    sync_settings = _as_bool(sync_settings_value, default=default_sync_settings)

    if sync_settings and env_payload:
        settings_path_raw = runtime.get("settings_json_path") or template.static_fields.get("settings_json_path")
        settings_path = (
            Path(os.path.expanduser(settings_path_raw))
            if settings_path_raw
            else path.parent / "settings.json"
        )
        env_path_in_json = runtime.get("settings_json_env_path") or template.static_fields.get(
            "settings_json_env_path",
            "env"
        )
        root_payload: Dict[str, str] = {}
        settings_json_model = runtime.get("settings_json_model")
        if settings_json_model is None:
            settings_json_model = template.static_fields.get("settings_json_model")
        if settings_json_model:
            root_payload["model"] = str(settings_json_model)

        _write_settings_json_with_env(
            settings_path=settings_path,
            env_payload=env_payload,
            env_path_in_json=env_path_in_json,
            root_payload=root_payload,
        )
        return True, f"已写入 {path} 和 {settings_path}"

    return True, f"已写入 {path}"


def _sync_json(profile: AIProfile, template: CLITemplate, write_auth_key: bool) -> Tuple[bool, str]:
    path = Path(os.path.expanduser(template.config_path))
    _ensure_parent(path)

    data = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}

    runtime = {}
    if hasattr(profile, "cli_params"):
        runtime = (profile.cli_params or {}).get(template.name, {})
    data.update(template.static_fields)
    data.update(runtime)
    data["api_base"] = profile.api_base
    data["model"] = profile.model
    if write_auth_key:
        data["api_key"] = profile.api_key
    if profile.env_vars:
        data["env_vars"] = profile.env_vars

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return True, f"已写入 {path}"


def sync_profile_to_template(
    profile: AIProfile,
    template: CLITemplate,
    write_auth_key: bool = False,
) -> Tuple[bool, str]:
    mode = (template.mode or "").lower()
    if mode == "codex":
        return _sync_codex(profile, template, write_auth_key=write_auth_key)
    if mode == "env":
        return _sync_env(profile, template)
    if mode == "json":
        return _sync_json(profile, template, write_auth_key=write_auth_key)
    return False, f"不支持的模板模式: {template.mode}"
