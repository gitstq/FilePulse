"""
FilePulse 冲突解决引擎模块 / FilePulse Conflict Resolution Engine Module

提供文件同步冲突检测、多种解决策略、冲突记录与报告等功能。
Provides file sync conflict detection, multiple resolution strategies,
conflict logging and reporting.
"""

import os
import json
import time
import logging
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass, field
from enum import Enum

from .utils import format_time_absolute, format_size, ensure_directory

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.conflict")


# ============================================================
# 冲突策略枚举 / Conflict Strategy Enumeration
# ============================================================

class ConflictStrategy(Enum):
    """
    冲突解决策略 / Conflict resolution strategy

    NEWER_WINS: 保留较新的文件 / Keep the newer file
    SOURCE_WINS: 保留源端文件 / Keep source file
    TARGET_WINS: 保留目标端文件 / Keep target file
    ASK: 交互式询问 / Interactive prompt
    SKIP: 跳过冲突文件 / Skip conflicting file
    RENAME: 自动重命名（添加时间戳后缀）/ Auto-rename with timestamp suffix
    """
    NEWER_WINS = "newer_wins"
    SOURCE_WINS = "source_wins"
    TARGET_WINS = "target_wins"
    ASK = "ask"
    SKIP = "skip"
    RENAME = "rename"


# ============================================================
# 冲突记录 / Conflict Record
# ============================================================

@dataclass
class ConflictRecord:
    """
    冲突记录 / Conflict record

    Attributes:
        path: 冲突文件路径 / Conflict file path
        source_hash: 源端文件哈希 / Source file hash
        target_hash: 目标端文件哈希 / Target file hash
        source_mtime: 源端修改时间 / Source modification time
        target_mtime: 目标端修改时间 / Target modification time
        source_size: 源端文件大小 / Source file size
        target_size: 目标端文件大小 / Target file size
        strategy: 使用的解决策略 / Resolution strategy used
        resolution: 解决结果 / Resolution result
        resolved_path: 解决后的路径（用于重命名）/ Resolved path (for rename)
        timestamp: 冲突检测时间 / Conflict detection time
    """
    path: str = ""
    source_hash: str = ""
    target_hash: str = ""
    source_mtime: float = 0.0
    target_mtime: float = 0.0
    source_size: int = 0
    target_size: int = 0
    strategy: str = ""
    resolution: str = ""
    resolved_path: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return {
            "path": self.path,
            "source_hash": self.source_hash,
            "target_hash": self.target_hash,
            "source_mtime": self.source_mtime,
            "target_mtime": self.target_mtime,
            "source_size": self.source_size,
            "target_size": self.target_size,
            "strategy": self.strategy,
            "resolution": self.resolution,
            "resolved_path": self.resolved_path,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConflictRecord":
        """从字典创建 / Create from dictionary"""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ============================================================
# 冲突解决结果 / Conflict Resolution Result
# ============================================================

@dataclass
class ResolutionResult:
    """
    冲突解决结果 / Conflict resolution result

    Attributes:
        action: 解决动作（"keep_source", "keep_target", "skip", "rename"）
        resolved_path: 解决后的最终路径 / Final resolved path
        record: 冲突记录 / Conflict record
    """
    action: str = ""
    resolved_path: str = ""
    record: Optional[ConflictRecord] = None


# ============================================================
# 冲突解决器 / Conflict Resolver
# ============================================================

class ConflictResolver:
    """
    冲突解决器 / Conflict Resolver

    检测并解决文件同步过程中的冲突，支持多种策略和自定义回调。
    Detects and resolves conflicts during file sync, supports multiple
    strategies and custom callbacks.
    """

    def __init__(self, strategy: ConflictStrategy = ConflictStrategy.NEWER_WINS):
        """
        初始化冲突解决器 / Initialize conflict resolver

        Args:
            strategy: 默认冲突解决策略 / Default conflict resolution strategy
        """
        self._strategy = strategy
        self._conflicts: List[ConflictRecord] = []
        self._custom_callback: Optional[Callable[[ConflictRecord], ResolutionResult]] = None
        self._rename_counter: Dict[str, int] = {}

    @property
    def strategy(self) -> ConflictStrategy:
        """获取当前策略 / Get current strategy"""
        return self._strategy

    @strategy.setter
    def strategy(self, value: ConflictStrategy) -> None:
        """设置策略 / Set strategy"""
        self._strategy = value

    @property
    def conflicts(self) -> List[ConflictRecord]:
        """获取所有冲突记录 / Get all conflict records"""
        return list(self._conflicts)

    @property
    def conflict_count(self) -> int:
        """获取冲突数量 / Get conflict count"""
        return len(self._conflicts)

    def set_custom_callback(
        self,
        callback: Callable[[ConflictRecord], ResolutionResult]
    ) -> None:
        """
        设置自定义冲突解决回调 / Set custom conflict resolution callback

        Args:
            callback: 回调函数，接收ConflictRecord，返回ResolutionResult
        """
        self._custom_callback = callback

    def detect_conflict(
        self,
        path: str,
        source_hash: str,
        target_hash: str,
        source_mtime: float = 0.0,
        target_mtime: float = 0.0,
        source_size: int = 0,
        target_size: int = 0,
    ) -> bool:
        """
        检测是否存在冲突 / Detect if a conflict exists

        当源端和目标端文件内容不同（哈希不同）时视为冲突。
        A conflict exists when source and target file contents differ (different hashes).

        Args:
            path: 文件路径 / File path
            source_hash: 源端哈希 / Source hash
            target_hash: 目标端哈希 / Target hash
            source_mtime: 源端修改时间 / Source mtime
            target_mtime: 目标端修改时间 / Target mtime
            source_size: 源端大小 / Source size
            target_size: 目标端大小 / Target size

        Returns:
            是否存在冲突 / Whether a conflict exists
        """
        return source_hash != target_hash and source_hash != "" and target_hash != ""

    def resolve(
        self,
        path: str,
        source_hash: str,
        target_hash: str,
        source_mtime: float = 0.0,
        target_mtime: float = 0.0,
        source_size: int = 0,
        target_size: int = 0,
        strategy: Optional[ConflictStrategy] = None,
    ) -> ResolutionResult:
        """
        解决冲突 / Resolve conflict

        Args:
            path: 文件路径 / File path
            source_hash: 源端哈希 / Source hash
            target_hash: 目标端哈希 / Target hash
            source_mtime: 源端修改时间 / Source mtime
            target_mtime: 目标端修改时间 / Target mtime
            source_size: 源端大小 / Source size
            target_size: 目标端大小 / Target size
            strategy: 覆盖策略（可选）/ Override strategy (optional)

        Returns:
            解决结果 / Resolution result
        """
        active_strategy = strategy or self._strategy

        # 创建冲突记录 / Create conflict record
        record = ConflictRecord(
            path=path,
            source_hash=source_hash,
            target_hash=target_hash,
            source_mtime=source_mtime,
            target_mtime=target_mtime,
            source_size=source_size,
            target_size=target_size,
            strategy=active_strategy.value,
        )

        # 如果有自定义回调，优先使用 / Use custom callback if available
        if self._custom_callback:
            try:
                result = self._custom_callback(record)
                record.resolution = result.action
                record.resolved_path = result.resolved_path
                self._conflicts.append(record)
                return result
            except Exception as e:
                logger.warning(f"Custom conflict callback error: {e}, falling back to strategy")

        # 根据策略解决 / Resolve based on strategy
        if active_strategy == ConflictStrategy.NEWER_WINS:
            result = self._resolve_newer_wins(record)
        elif active_strategy == ConflictStrategy.SOURCE_WINS:
            result = self._resolve_source_wins(record)
        elif active_strategy == ConflictStrategy.TARGET_WINS:
            result = self._resolve_target_wins(record)
        elif active_strategy == ConflictStrategy.SKIP:
            result = self._resolve_skip(record)
        elif active_strategy == ConflictStrategy.RENAME:
            result = self._resolve_rename(record)
        elif active_strategy == ConflictStrategy.ASK:
            result = self._resolve_ask(record)
        else:
            result = self._resolve_newer_wins(record)

        self._conflicts.append(record)
        return result

    def _resolve_newer_wins(self, record: ConflictRecord) -> ResolutionResult:
        """
        较新文件优先策略 / Newer file wins strategy

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        if record.source_mtime >= record.target_mtime:
            record.resolution = "keep_source"
            logger.debug(f"Conflict resolved (newer_wins): keeping source for {record.path}")
            return ResolutionResult(
                action="keep_source",
                resolved_path=record.path,
                record=record,
            )
        else:
            record.resolution = "keep_target"
            logger.debug(f"Conflict resolved (newer_wins): keeping target for {record.path}")
            return ResolutionResult(
                action="keep_target",
                resolved_path=record.path,
                record=record,
            )

    def _resolve_source_wins(self, record: ConflictRecord) -> ResolutionResult:
        """
        源端优先策略 / Source wins strategy

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        record.resolution = "keep_source"
        logger.debug(f"Conflict resolved (source_wins): keeping source for {record.path}")
        return ResolutionResult(
            action="keep_source",
            resolved_path=record.path,
            record=record,
        )

    def _resolve_target_wins(self, record: ConflictRecord) -> ResolutionResult:
        """
        目标端优先策略 / Target wins strategy

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        record.resolution = "keep_target"
        logger.debug(f"Conflict resolved (target_wins): keeping target for {record.path}")
        return ResolutionResult(
            action="keep_target",
            resolved_path=record.path,
            record=record,
        )

    def _resolve_skip(self, record: ConflictRecord) -> ResolutionResult:
        """
        跳过策略 / Skip strategy

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        record.resolution = "skipped"
        logger.debug(f"Conflict resolved (skip): skipping {record.path}")
        return ResolutionResult(
            action="skip",
            resolved_path=record.path,
            record=record,
        )

    def _resolve_rename(self, record: ConflictRecord) -> ResolutionResult:
        """
        自动重命名策略 / Auto-rename strategy

        为冲突文件添加时间戳后缀，保留两个版本。
        Adds timestamp suffix to conflicting file, keeping both versions.

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        # 生成重命名路径 / Generate renamed path
        new_path = self._generate_rename_path(record.path)

        record.resolution = "renamed"
        record.resolved_path = new_path
        logger.debug(f"Conflict resolved (rename): {record.path} -> {new_path}")

        return ResolutionResult(
            action="rename",
            resolved_path=new_path,
            record=record,
        )

    def _resolve_ask(self, record: ConflictRecord) -> ResolutionResult:
        """
        交互式询问策略 / Interactive ask strategy

        在终端提示用户选择解决方案。
        Prompts user in terminal to choose resolution.

        Args:
            record: 冲突记录 / Conflict record

        Returns:
            解决结果 / Resolution result
        """
        from .utils import colored, Color

        print(f"\n{colored('=== 冲突检测 / Conflict Detected ===', Color.BRIGHT_YELLOW)}")
        print(f"  文件/File: {record.path}")
        print(f"  源端/Source: {format_size(record.source_size)}, "
              f"修改于/modified {format_time_absolute(record.source_mtime)}")
        print(f"  目标/Target: {format_size(record.target_size)}, "
              f"修改于/modified {format_time_absolute(record.target_mtime)}")
        print(f"  源端哈希/Source hash: {record.source_hash[:16]}...")
        print(f"  目标哈希/Target hash: {record.target_hash[:16]}...")
        print(f"\n  选择操作/Choose action:")
        print(f"  [s] 保留源端 / Keep source")
        print(f"  [t] 保留目标 / Keep target")
        print(f"  [k] 跳过 / Skip")
        print(f"  [r] 重命名 / Rename")

        while True:
            try:
                choice = input(f"  请选择/Please choose [s/t/k/r]: ").strip().lower()
                if choice == "s":
                    record.resolution = "keep_source"
                    return ResolutionResult(action="keep_source", resolved_path=record.path, record=record)
                elif choice == "t":
                    record.resolution = "keep_target"
                    return ResolutionResult(action="keep_target", resolved_path=record.path, record=record)
                elif choice == "k":
                    record.resolution = "skipped"
                    return ResolutionResult(action="skip", resolved_path=record.path, record=record)
                elif choice == "r":
                    new_path = self._generate_rename_path(record.path)
                    record.resolution = "renamed"
                    record.resolved_path = new_path
                    return ResolutionResult(action="rename", resolved_path=new_path, record=record)
                else:
                    print("  无效选择，请重试 / Invalid choice, please retry")
            except (EOFError, KeyboardInterrupt):
                print("\n  中断，跳过冲突 / Interrupted, skipping conflict")
                record.resolution = "skipped"
                return ResolutionResult(action="skip", resolved_path=record.path, record=record)

    def _generate_rename_path(self, path: str) -> str:
        """
        生成重命名路径 / Generate rename path

        添加时间戳后缀以避免冲突。例如: file.txt -> file_20240101_120000.txt
        Adds timestamp suffix to avoid conflicts.

        Args:
            path: 原始路径 / Original path

        Returns:
            重命名后的路径 / Renamed path
        """
        # 追踪每个路径的重命名次数 / Track rename count per path
        self._rename_counter[path] = self._rename_counter.get(path, 0) + 1
        count = self._rename_counter[path]

        # 分离文件名和扩展名 / Separate filename and extension
        base, ext = os.path.splitext(path)

        # 生成时间戳 / Generate timestamp
        timestamp = time.strftime("%Y%m%d_%H%M%S")

        # 构建新路径 / Build new path
        if count > 1:
            new_path = f"{base}_{timestamp}_{count}{ext}"
        else:
            new_path = f"{base}_{timestamp}{ext}"

        return new_path

    def clear_conflicts(self) -> None:
        """清空冲突记录 / Clear conflict records"""
        self._conflicts.clear()
        self._rename_counter.clear()

    def get_conflicts_by_resolution(self, resolution: str) -> List[ConflictRecord]:
        """
        按解决结果筛选冲突 / Filter conflicts by resolution

        Args:
            resolution: 解决结果类型 / Resolution type

        Returns:
            匹配的冲突列表 / Matching conflict list
        """
        return [c for c in self._conflicts if c.resolution == resolution]

    def generate_report(self) -> Dict[str, Any]:
        """
        生成冲突统计报告 / Generate conflict statistics report

        Returns:
            报告字典 / Report dictionary
        """
        total = len(self._conflicts)
        resolutions: Dict[str, int] = {}

        for conflict in self._conflicts:
            resolutions[conflict.resolution] = resolutions.get(conflict.resolution, 0) + 1

        return {
            "total_conflicts": total,
            "strategy_used": self._strategy.value,
            "resolutions": resolutions,
            "conflicts": [c.to_dict() for c in self._conflicts],
        }

    def save_report(self, path: str) -> None:
        """
        保存冲突报告到文件 / Save conflict report to file

        Args:
            path: 文件路径 / File path
        """
        ensure_directory(os.path.dirname(path) if os.path.dirname(path) else ".")

        report = self.generate_report()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        logger.debug(f"Conflict report saved to {path}")

    def format_report_text(self) -> str:
        """
        格式化冲突报告为文本 / Format conflict report as text

        Returns:
            格式化的报告文本 / Formatted report text
        """
        from .utils import draw_table, colored, Color

        report = self.generate_report()

        lines = []
        lines.append(colored("冲突解决报告 / Conflict Resolution Report", Color.BOLD + Color.CYAN))
        lines.append(f"策略/Strategy: {report['strategy_used']}")
        lines.append(f"总冲突数/Total: {report['total_conflicts']}")
        lines.append("")

        # 统计表格 / Statistics table
        headers = ["解决方式/Resolution", "数量/Count"]
        rows = [[k, str(v)] for k, v in report["resolutions"].items()]
        if rows:
            lines.append(draw_table(headers, rows))
        else:
            lines.append("无冲突 / No conflicts")

        # 冲突详情 / Conflict details
        if report["conflicts"]:
            lines.append("")
            lines.append(colored("冲突详情 / Conflict Details", Color.BOLD))
            detail_headers = ["文件/File", "解决/Resolution", "源端大小/Src Size", "目标大小/Tgt Size"]
            detail_rows = []
            for c in report["conflicts"]:
                detail_rows.append([
                    c["path"],
                    c["resolution"],
                    format_size(c["source_size"]),
                    format_size(c["target_size"]),
                ])
            lines.append(draw_table(detail_headers, detail_rows))

        return "\n".join(lines)
