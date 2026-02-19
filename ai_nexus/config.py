from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
import json
from pydantic import BaseModel, Field
from cryptography.fernet import Fernet
import base64
import hashlib


class AIProfile(BaseModel):
    """AI服务配置模型"""
    name: str = Field(..., description="配置名称")
    service: str = Field(..., description="服务类型 (claude/openai/gemini)")
    api_key: str = Field(..., description="API密钥（加密存储）")
    api_base: Optional[str] = Field(None, description="API基础URL")
    model: Optional[str] = Field(None, description="默认模型")
    env_vars: Dict[str, str] = Field(default_factory=dict, description="额外环境变量")
    cli_params: Dict[str, Dict[str, str]] = Field(default_factory=dict, description="按模板存储的额外参数")
    created_at: datetime = Field(default_factory=datetime.now)
    last_used: Optional[datetime] = None


class HistoryEntry(BaseModel):
    """历史记录条目"""
    timestamp: datetime = Field(default_factory=datetime.now)
    profile: str
    command: str
    success: bool


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_dir: Path = None):
        self.config_dir = config_dir or Path.home() / ".ai-nexus"
        self.config_dir.mkdir(parents=True, exist_ok=True)

        self.config_file = self.config_dir / "config.json"
        self.history_file = self.config_dir / "history.log"
        self.key_file = self.config_dir / ".key"

        self._cipher = self._init_cipher()

    def _init_cipher(self) -> Fernet:
        """初始化加密器"""
        if self.key_file.exists():
            key = self.key_file.read_bytes()
        else:
            key = Fernet.generate_key()
            self.key_file.write_bytes(key)
            # 设置文件权限（仅所有者可读写）
            self.key_file.chmod(0o600)
        return Fernet(key)

    def _encrypt(self, data: str) -> str:
        """加密数据"""
        return self._cipher.encrypt(data.encode()).decode()

    def _decrypt(self, data: str) -> str:
        """解密数据"""
        return self._cipher.decrypt(data.encode()).decode()

    def load_profiles(self) -> List[AIProfile]:
        """加载所有配置"""
        if not self.config_file.exists():
            return []

        with open(self.config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        profiles = []
        for item in data:
            # 解密API密钥
            item['api_key'] = self._decrypt(item['api_key'])
            profiles.append(AIProfile(**item))

        return profiles

    def save_profiles(self, profiles: List[AIProfile]):
        """保存所有配置"""
        data = []
        for profile in profiles:
            profile_dict = profile.model_dump(mode='json')
            # 加密API密钥
            profile_dict['api_key'] = self._encrypt(profile.api_key)
            data.append(profile_dict)

        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add_profile(self, profile: AIProfile):
        """添加配置"""
        profiles = self.load_profiles()

        # 检查是否已存在
        if any(p.name == profile.name for p in profiles):
            raise ValueError(f"配置 '{profile.name}' 已存在")

        profiles.append(profile)
        self.save_profiles(profiles)

    def get_profile(self, name: str) -> Optional[AIProfile]:
        """获取指定配置"""
        profiles = self.load_profiles()
        for profile in profiles:
            if profile.name == name:
                return profile
        return None

    def update_profile(self, name: str, updated_profile: AIProfile):
        """更新配置"""
        profiles = self.load_profiles()

        for i, profile in enumerate(profiles):
            if profile.name == name:
                profiles[i] = updated_profile
                self.save_profiles(profiles)
                return

        raise ValueError(f"配置 '{name}' 不存在")

    def delete_profile(self, name: str):
        """删除配置"""
        profiles = self.load_profiles()
        profiles = [p for p in profiles if p.name != name]
        self.save_profiles(profiles)

    def update_last_used(self, name: str):
        """更新最后使用时间"""
        profile = self.get_profile(name)
        if profile:
            profile.last_used = datetime.now()
            self.update_profile(name, profile)

    def add_history(self, entry: HistoryEntry):
        """添加历史记录"""
        with open(self.history_file, 'a', encoding='utf-8') as f:
            f.write(entry.model_dump_json() + '\n')

    def load_history(self, limit: int = 50) -> List[HistoryEntry]:
        """加载历史记录"""
        if not self.history_file.exists():
            return []

        with open(self.history_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        # 只返回最近的记录
        entries = []
        for line in lines[-limit:]:
            try:
                entries.append(HistoryEntry(**json.loads(line)))
            except:
                continue

        return entries
