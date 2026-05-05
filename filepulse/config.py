"""
FilePulse 配置管理模块 / FilePulse Configuration Management Module

提供YAML/JSON配置文件管理、默认配置模板生成、配置验证、
环境变量覆盖和配置合并策略等功能。
Provides YAML/JSON config file management, default config template generation,
config validation, environment variable override, and config merge strategies.
"""

import os
import json
import copy
import logging
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, field

from .utils import ensure_directory, safe_path

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.config")


# ============================================================
# 默认配置 / Default Configuration
# ============================================================

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": "1.0",
    "sync": {
        "mode": "bidirectional",         # 同步模式: bidirectional, source_to_target, target_to_source
        "conflict_strategy": "newer_wins", # 冲突策略: newer_wins, source_wins, target_wins, ask, skip, rename
        "delete_orphan": True,            # 删除孤立文件 / Delete orphan files
        "preserve_permissions": True,     # 保留文件权限 / Preserve file permissions
        "preserve_timestamps": True,      # 保留时间戳 / Preserve timestamps
    },
    "watch": {
        "interval": 2.0,                  # 轮询间隔（秒）/ Polling interval (seconds)
        "max_depth": -1,                  # 最大递归深度 / Max recursion depth (-1 = unlimited)
        "auto_sync": False,               # 检测到变更后自动同步 / Auto sync on change detection
    },
    "rules": {
        "exclude": [
            "*.pyc", "*.pyo", "__pycache__", ".git", ".svn", ".hg",
            ".DS_Store", "Thumbs.db", "*.swp", "*.swo", "*~",
            ".idea", ".vscode", "node_modules", ".venv", "venv",
        ],
        "include": [],
        "file_types": [],
        "min_size": None,
        "max_size": None,
    },
    "fingerprint": {
        "chunk_size": 65536,              # 哈希分块大小 / Hash chunk size
        "db_path": "",                    # 指纹数据库路径 / Fingerprint DB path
    },
    "logging": {
        "level": "INFO",                  # 日志级别 / Log level
        "file": "",                       # 日志文件路径 / Log file path
        "verbose": False,
        "quiet": False,
    },
    "dashboard": {
        "enabled": True,                  # 启用仪表盘 / Enable dashboard
        "refresh_rate": 0.5,              # 刷新频率（秒）/ Refresh rate (seconds)
        "max_log_lines": 20,              # 最大日志行数 / Max log lines
    },
}


# ============================================================
# 配置类 / Configuration Class
# ============================================================

class Config:
    """
    配置管理器 / Configuration Manager

    管理FilePulse的所有配置，支持JSON格式读写、环境变量覆盖和配置合并。
    Manages all FilePulse configurations, supports JSON read/write,
    environment variable override, and config merging.
    """

    # 环境变量前缀 / Environment variable prefix
    ENV_PREFIX = "FILEPULSE_"

    def __init__(self, config_data: Optional[Dict[str, Any]] = None):
        """
        初始化配置 / Initialize configuration

        Args:
            config_data: 初始配置数据 / Initial config data
        """
        # 深拷贝默认配置 / Deep copy default config
        self._data = copy.deepcopy(DEFAULT_CONFIG)

        # 合并用户配置 / Merge user config
        if config_data:
            self.merge(config_data)

        # 应用环境变量覆盖 / Apply environment variable overrides
        self._apply_env_overrides()

    @property
    def data(self) -> Dict[str, Any]:
        """获取配置数据 / Get config data"""
        return self._data

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号分隔的嵌套键）/ Get config value (supports dot-separated nested keys)

        Args:
            key: 配置键，如 "sync.mode" / Config key, e.g., "sync.mode"
            default: 默认值 / Default value

        Returns:
            配置值 / Config value
        """
        keys = key.split(".")
        value = self._data
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def set(self, key: str, value: Any) -> None:
        """
        设置配置值（支持点号分隔的嵌套键）/ Set config value (supports dot-separated nested keys)

        Args:
            key: 配置键 / Config key
            value: 配置值 / Config value
        """
        keys = key.split(".")
        data = self._data
        for k in keys[:-1]:
            if k not in data or not isinstance(data[k], dict):
                data[k] = {}
            data = data[k]
        data[keys[-1]] = value

    def merge(self, other: Dict[str, Any]) -> None:
        """
        深度合并配置 / Deep merge configuration

        Args:
            other: 要合并的配置字典 / Config dict to merge
        """
        self._data = self._deep_merge(self._data, other)

    @staticmethod
    def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
        """
        深度合并两个字典 / Deep merge two dictionaries

        Args:
            base: 基础字典 / Base dictionary
            override: 覆盖字典 / Override dictionary

        Returns:
            合并后的字典 / Merged dictionary
        """
        result = copy.deepcopy(base)
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = Config._deep_merge(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
        return result

    def _apply_env_overrides(self) -> None:
        """
        应用环境变量覆盖 / Apply environment variable overrides

        环境变量格式: FILEPULSE_<SECTION>_<KEY>
        例如: FILEPULSE_SYNC_MODE=source_to_target
        """
        for key, value in os.environ.items():
            if key.startswith(self.ENV_PREFIX):
                # 解析键名 / Parse key name
                config_key = key[len(self.ENV_PREFIX):].lower()

                # 将下划线分隔转换为点号分隔 / Convert underscore to dot
                # 但保留已知的顶层键 / But preserve known top-level keys
                top_level_keys = {"sync", "watch", "rules", "fingerprint", "logging", "dashboard"}
                parts = config_key.split("_")

                # 尝试匹配顶层键 / Try to match top-level key
                if parts and parts[0] in top_level_keys:
                    section = parts[0]
                    sub_key = "_".join(parts[1:])
                    dot_key = f"{section}.{sub_key}"
                else:
                    dot_key = config_key.replace("_", ".")

                # 解析值类型 / Parse value type
                parsed_value = self._parse_env_value(value)
                self.set(dot_key, parsed_value)
                logger.debug(f"Environment override: {dot_key} = {parsed_value}")

    @staticmethod
    def _parse_env_value(value: str) -> Any:
        """
        解析环境变量值类型 / Parse environment variable value type

        Args:
            value: 字符串值 / String value

        Returns:
            解析后的值 / Parsed value
        """
        # 布尔值 / Boolean
        if value.lower() in ("true", "yes", "1", "on"):
            return True
        if value.lower() in ("false", "no", "0", "off"):
            return False

        # 数字 / Numbers
        try:
            if "." in value:
                return float(value)
            return int(value)
        except ValueError:
            pass

        # None / None
        if value.lower() in ("null", "none", ""):
            return None

        return value

    def validate(self) -> List[str]:
        """
        验证配置 / Validate configuration

        Returns:
            错误消息列表（空列表表示验证通过）/ Error message list (empty = valid)
        """
        errors = []

        # 验证同步模式 / Validate sync mode
        sync_mode = self.get("sync.mode", "")
        valid_modes = {"bidirectional", "source_to_target", "target_to_source"}
        if sync_mode not in valid_modes:
            errors.append(f"Invalid sync mode '{sync_mode}', must be one of: {valid_modes}")

        # 验证冲突策略 / Validate conflict strategy
        conflict_strategy = self.get("sync.conflict_strategy", "")
        valid_strategies = {"newer_wins", "source_wins", "target_wins", "ask", "skip", "rename"}
        if conflict_strategy not in valid_strategies:
            errors.append(f"Invalid conflict strategy '{conflict_strategy}', must be one of: {valid_strategies}")

        # 验证轮询间隔 / Validate polling interval
        interval = self.get("watch.interval", 0)
        if not isinstance(interval, (int, float)) or interval < 0.1:
            errors.append(f"Invalid watch interval '{interval}', must be >= 0.1")

        # 验证日志级别 / Validate log level
        log_level = self.get("logging.level", "")
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if log_level.upper() not in valid_levels:
            errors.append(f"Invalid log level '{log_level}', must be one of: {valid_levels}")

        # 验证规则 / Validate rules
        exclude = self.get("rules.exclude", [])
        if not isinstance(exclude, list):
            errors.append("'rules.exclude' must be a list")

        include = self.get("rules.include", [])
        if not isinstance(include, list):
            errors.append("'rules.include' must be a list")

        return errors

    def save(self, path: str) -> None:
        """
        保存配置到JSON文件 / Save configuration to JSON file

        Args:
            path: 文件路径 / File path
        """
        path = safe_path(path)
        ensure_directory(os.path.dirname(path) if os.path.dirname(path) else ".")

        with open(path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

        logger.info(f"Configuration saved to {path}")

    @classmethod
    def load(cls, path: str) -> "Config":
        """
        从JSON文件加载配置 / Load configuration from JSON file

        Args:
            path: 文件路径 / File path

        Returns:
            Config实例 / Config instance

        Raises:
            FileNotFoundError: 文件不存在 / File not found
            json.JSONDecodeError: JSON解析错误 / JSON parse error
        """
        path = safe_path(path)

        if not os.path.exists(path):
            raise FileNotFoundError(f"Config file not found: {path}")

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        logger.info(f"Configuration loaded from {path}")
        return cls(data)

    @classmethod
    def generate_default(cls, path: str) -> "Config":
        """
        生成默认配置文件 / Generate default config file

        Args:
            path: 文件路径 / File path

        Returns:
            Config实例 / Config instance
        """
        config = cls()
        config.save(path)
        logger.info(f"Default configuration generated at {path}")
        return config

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return copy.deepcopy(self._data)

    def __repr__(self) -> str:
        return f"Config(sync_mode={self.get('sync.mode')}, strategy={self.get('sync.conflict_strategy')})"
