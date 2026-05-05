"""
FilePulse 规则引擎模块 / FilePulse Rule Engine Module

提供同步规则定义、规则匹配与执行、文件过滤等功能。
Supports sync rule definition, rule matching and execution, file filtering, etc.
"""

import os
import re
import fnmatch
import logging
from typing import List, Optional, Dict, Any, Callable, Pattern
from dataclasses import dataclass, field
from enum import Enum

from .utils import match_glob, parse_size

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.rules")


# ============================================================
# 规则动作枚举 / Rule Action Enumeration
# ============================================================

class RuleAction(Enum):
    """规则动作 / Rule action"""
    INCLUDE = "include"     # 包含 / Include
    EXCLUDE = "exclude"     # 排除 / Exclude
    SKIP = "skip"           # 跳过 / Skip


# ============================================================
# 同步规则 / Sync Rule
# ============================================================

@dataclass
class SyncRule:
    """
    同步规则 / Sync rule

    定义文件同步的匹配条件和动作。
    Defines matching conditions and actions for file sync.

    Attributes:
        name: 规则名称 / Rule name
        action: 规则动作 / Rule action
        priority: 优先级（数值越大优先级越高）/ Priority (higher = higher priority)
        patterns: glob匹配模式列表 / Glob pattern list
        regex_patterns: 正则表达式模式列表 / Regex pattern list
        file_types: 文件扩展名列表（如 [".py", ".txt"]）/ File extension list
        min_size: 最小文件大小 / Minimum file size
        max_size: 最大文件大小 / Maximum file size
        enabled: 是否启用 / Whether enabled
        description: 规则描述 / Rule description
    """
    name: str = ""
    action: RuleAction = RuleAction.INCLUDE
    priority: int = 0
    patterns: List[str] = field(default_factory=list)
    regex_patterns: List[str] = field(default_factory=list)
    file_types: List[str] = field(default_factory=list)
    min_size: Optional[int] = None
    max_size: Optional[int] = None
    enabled: bool = True
    description: str = ""

    # 编译后的正则表达式缓存 / Compiled regex cache
    _compiled_regex: List[Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        """初始化后编译正则表达式 / Compile regex patterns after initialization"""
        self._compile_regex()

    def _compile_regex(self) -> None:
        """编译所有正则表达式模式 / Compile all regex patterns"""
        self._compiled_regex = []
        for pattern in self.regex_patterns:
            try:
                self._compiled_regex.append(re.compile(pattern))
            except re.error as e:
                logger.warning(f"Invalid regex pattern '{pattern}': {e}")

    def matches(self, path: str, file_size: int = 0) -> bool:
        """
        检查文件是否匹配此规则 / Check if file matches this rule

        Args:
            path: 文件路径 / File path
            file_size: 文件大小（字节）/ File size in bytes

        Returns:
            是否匹配 / Whether it matches
        """
        if not self.enabled:
            return False

        filename = os.path.basename(path)
        _, ext = os.path.splitext(filename)

        # 检查glob模式 / Check glob patterns
        if self.patterns:
            if not match_glob(path, self.patterns):
                return False

        # 检查正则表达式 / Check regex patterns
        if self._compiled_regex:
            matched = False
            for regex in self._compiled_regex:
                if regex.search(path) or regex.search(filename):
                    matched = True
                    break
            if not matched:
                return False

        # 检查文件类型 / Check file types
        if self.file_types:
            ext_lower = ext.lower()
            type_matched = False
            for ft in self.file_types:
                if ft.startswith("."):
                    if ext_lower == ft.lower():
                        type_matched = True
                        break
                else:
                    if ext_lower == f".{ft.lower()}":
                        type_matched = True
                        break
            if not type_matched:
                return False

        # 检查文件大小 / Check file size
        if self.min_size is not None and file_size < self.min_size:
            return False
        if self.max_size is not None and file_size > self.max_size:
            return False

        return True

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return {
            "name": self.name,
            "action": self.action.value,
            "priority": self.priority,
            "patterns": self.patterns,
            "regex_patterns": self.regex_patterns,
            "file_types": self.file_types,
            "min_size": self.min_size,
            "max_size": self.max_size,
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SyncRule":
        """从字典创建规则 / Create rule from dictionary"""
        action_str = data.get("action", "include")
        action = RuleAction(action_str) if isinstance(action_str, str) else action_str

        return cls(
            name=data.get("name", ""),
            action=action,
            priority=data.get("priority", 0),
            patterns=data.get("patterns", []),
            regex_patterns=data.get("regex_patterns", []),
            file_types=data.get("file_types", []),
            min_size=data.get("min_size"),
            max_size=data.get("max_size"),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )

    @classmethod
    def create_exclude(cls, name: str, patterns: List[str], priority: int = 0) -> "SyncRule":
        """
        快捷方法：创建排除规则 / Shortcut: create exclude rule

        Args:
            name: 规则名称 / Rule name
            patterns: glob模式列表 / Glob pattern list
            priority: 优先级 / Priority

        Returns:
            SyncRule实例 / SyncRule instance
        """
        return cls(name=name, action=RuleAction.EXCLUDE, patterns=patterns, priority=priority)

    @classmethod
    def create_include(cls, name: str, patterns: List[str], priority: int = 0) -> "SyncRule":
        """
        快捷方法：创建包含规则 / Shortcut: create include rule

        Args:
            name: 规则名称 / Rule name
            patterns: glob模式列表 / Glob pattern list
            priority: 优先级 / Priority

        Returns:
            SyncRule实例 / SyncRule instance
        """
        return cls(name=name, action=RuleAction.INCLUDE, patterns=patterns, priority=priority)


# ============================================================
# 规则引擎 / Rule Engine
# ============================================================

class RuleEngine:
    """
    规则引擎 / Rule Engine

    管理和执行同步规则链，支持规则优先级和链式处理。
    Manages and executes sync rule chains with priority and chain processing.
    """

    # 默认排除模式 / Default exclude patterns
    DEFAULT_EXCLUDES = [
        "*.pyc", "*.pyo", "__pycache__", ".git", ".svn", ".hg",
        ".DS_Store", "Thumbs.db", "*.swp", "*.swo", "*~",
        ".idea", ".vscode", "node_modules", ".venv", "venv",
    ]

    def __init__(self):
        """初始化规则引擎 / Initialize rule engine"""
        self._rules: List[SyncRule] = []
        self._custom_callbacks: List[Callable[[str, int], bool]] = []

        # 添加默认排除规则 / Add default exclude rules
        self.add_rule(SyncRule.create_exclude(
            name="default_excludes",
            patterns=self.DEFAULT_EXCLUDES,
            priority=1000
        ))

    @property
    def rules(self) -> List[SyncRule]:
        """获取所有规则 / Get all rules"""
        return list(self._rules)

    def add_rule(self, rule: SyncRule) -> None:
        """
        添加规则 / Add rule

        Args:
            rule: 同步规则 / Sync rule
        """
        self._rules.append(rule)
        # 按优先级排序（高优先级在前）/ Sort by priority (highest first)
        self._rules.sort(key=lambda r: r.priority, reverse=True)
        logger.debug(f"Rule added: {rule.name} (priority={rule.priority}, action={rule.action.value})")

    def remove_rule(self, name: str) -> bool:
        """
        按名称移除规则 / Remove rule by name

        Args:
            name: 规则名称 / Rule name

        Returns:
            是否成功移除 / Whether successfully removed
        """
        original_count = len(self._rules)
        self._rules = [r for r in self._rules if r.name != name]
        return len(self._rules) < original_count

    def get_rule(self, name: str) -> Optional[SyncRule]:
        """
        按名称获取规则 / Get rule by name

        Args:
            name: 规则名称 / Rule name

        Returns:
            SyncRule或None / SyncRule or None
        """
        for rule in self._rules:
            if rule.name == name:
                return rule
        return None

    def clear_rules(self) -> None:
        """清空所有规则（保留默认排除）/ Clear all rules (keep default excludes)"""
        self._rules = [r for r in self._rules if r.name == "default_excludes"]

    def add_custom_filter(self, callback: Callable[[str, int], bool]) -> None:
        """
        添加自定义过滤回调 / Add custom filter callback

        Args:
            callback: 回调函数 callback(path, size) -> bool
                      返回True表示包含，False表示排除
        """
        self._custom_callbacks.append(callback)

    def evaluate(self, path: str, file_size: int = 0) -> Optional[RuleAction]:
        """
        评估文件路径匹配的规则 / Evaluate which rule matches the file path

        按优先级从高到低评估规则，返回第一个匹配规则的动作。
        Evaluates rules from highest to lowest priority, returns the action
        of the first matching rule.

        Args:
            path: 文件路径 / File path
            file_size: 文件大小 / File size

        Returns:
            匹配的规则动作，无匹配返回None / Matched rule action, None if no match
        """
        for rule in self._rules:
            if rule.matches(path, file_size):
                logger.debug(f"Rule '{rule.name}' matched for {path} -> {rule.action.value}")
                return rule.action

        # 检查自定义回调 / Check custom callbacks
        for callback in self._custom_callbacks:
            try:
                result = callback(path, file_size)
                if result is False:
                    return RuleAction.EXCLUDE
            except Exception as e:
                logger.warning(f"Custom filter callback error: {e}")

        # 默认包含 / Default include
        return RuleAction.INCLUDE

    def should_include(self, path: str, file_size: int = 0) -> bool:
        """
        检查文件是否应被包含 / Check if file should be included

        Args:
            path: 文件路径 / File path
            file_size: 文件大小 / File size

        Returns:
            是否应包含 / Whether to include
        """
        action = self.evaluate(path, file_size)
        return action in (RuleAction.INCLUDE, None)

    def should_exclude(self, path: str, file_size: int = 0) -> bool:
        """
        检查文件是否应被排除 / Check if file should be excluded

        Args:
            path: 文件路径 / File path
            file_size: 文件大小 / File size

        Returns:
            是否应排除 / Whether to exclude
        """
        action = self.evaluate(path, file_size)
        return action == RuleAction.EXCLUDE

    def filter_paths(self, paths: List[str], sizes: Optional[Dict[str, int]] = None) -> List[str]:
        """
        过滤路径列表 / Filter path list

        Args:
            paths: 路径列表 / Path list
            sizes: 路径到文件大小的映射 / Path to file size mapping

        Returns:
            过滤后的路径列表 / Filtered path list
        """
        sizes = sizes or {}
        return [p for p in paths if self.should_include(p, sizes.get(p, 0))]

    def load_rules_from_config(self, config: Dict[str, Any]) -> None:
        """
        从配置字典加载规则 / Load rules from config dictionary

        支持两种格式：
        1. 规则字典列表: [{"name": "...", "action": "...", ...}, ...]
        2. 简化格式: {"exclude": ["*.log"], "include": ["*.txt"], ...}

        Args:
            config: 配置字典，包含 "rules" 键 / Config dict with "rules" key
        """
        rules_config = config.get("rules", {})

        # 格式1：规则字典列表 / Format 1: list of rule dicts
        if isinstance(rules_config, list):
            for rule_data in rules_config:
                try:
                    rule = SyncRule.from_dict(rule_data)
                    self.add_rule(rule)
                except (ValueError, TypeError) as e:
                    logger.warning(f"Failed to load rule from config: {e}")
            return

        # 格式2：简化格式 / Format 2: simplified format
        if isinstance(rules_config, dict):
            exclude_patterns = rules_config.get("exclude", [])
            include_patterns = rules_config.get("include", [])
            file_types = rules_config.get("file_types", [])
            min_size = rules_config.get("min_size")
            max_size = rules_config.get("max_size")

            if exclude_patterns:
                self.add_rule(SyncRule.create_exclude(
                    name="config_excludes",
                    patterns=exclude_patterns,
                    priority=100,
                ))

            if include_patterns:
                self.add_rule(SyncRule.create_include(
                    name="config_includes",
                    patterns=include_patterns,
                    priority=50,
                ))

            if file_types:
                rule = SyncRule(
                    name="config_file_types",
                    action=RuleAction.INCLUDE,
                    file_types=file_types,
                    priority=40,
                )
                self.add_rule(rule)

            if min_size is not None or max_size is not None:
                rule = SyncRule(
                    name="config_size_filter",
                    action=RuleAction.INCLUDE,
                    min_size=min_size,
                    max_size=max_size,
                    priority=30,
                )
                self.add_rule(rule)

    def to_dict(self) -> Dict[str, Any]:
        """导出规则配置 / Export rule configuration"""
        return {
            "rules": [r.to_dict() for r in self._rules],
        }

    def get_matching_rules(self, path: str, file_size: int = 0) -> List[SyncRule]:
        """
        获取匹配指定路径的所有规则 / Get all rules matching a path

        Args:
            path: 文件路径 / File path
            file_size: 文件大小 / File size

        Returns:
            匹配的规则列表 / List of matching rules
        """
        return [r for r in self._rules if r.matches(path, file_size)]

    def summary(self) -> Dict[str, Any]:
        """
        生成规则摘要 / Generate rule summary

        Returns:
            规则摘要字典 / Rule summary dictionary
        """
        include_count = sum(1 for r in self._rules if r.action == RuleAction.INCLUDE)
        exclude_count = sum(1 for r in self._rules if r.action == RuleAction.EXCLUDE)
        skip_count = sum(1 for r in self._rules if r.action == RuleAction.SKIP)
        enabled_count = sum(1 for r in self._rules if r.enabled)

        return {
            "total_rules": len(self._rules),
            "enabled_rules": enabled_count,
            "include_rules": include_count,
            "exclude_rules": exclude_count,
            "skip_rules": skip_count,
            "custom_filters": len(self._custom_callbacks),
            "rules": [
                {
                    "name": r.name,
                    "action": r.action.value,
                    "priority": r.priority,
                    "enabled": r.enabled,
                }
                for r in self._rules
            ],
        }
