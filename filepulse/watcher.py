"""
FilePulse 文件监控引擎模块 / FilePulse File Watcher Engine Module

提供基于轮询的文件系统变更检测，支持文件创建、修改、删除、
重命名检测，基于SHA256内容哈希的变更判断。
Provides polling-based file system change detection, supports file
creation, modification, deletion, rename detection with SHA256 content hash.
"""

import os
import json
import time
import logging
from typing import Dict, Optional, List, Callable, Any, Set
from dataclasses import dataclass, field
from enum import Enum

from .fingerprint import (
    FileFingerprintEngine, FingerprintDatabase,
    FileFingerprint, DiffType, FingerprintDiff
)
from .rules import RuleEngine
from .utils import match_glob, safe_path, format_time, format_size

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.watcher")


# ============================================================
# 变更事件类型 / Change Event Types
# ============================================================

class ChangeType(Enum):
    """变更类型 / Change type"""
    CREATED = "created"       # 文件创建 / File created
    MODIFIED = "modified"     # 文件修改 / File modified
    DELETED = "deleted"       # 文件删除 / File deleted
    RENAMED = "renamed"       # 文件重命名 / File renamed


@dataclass
class ChangeEvent:
    """
    文件变更事件 / File change event

    Attributes:
        change_type: 变更类型 / Change type
        path: 文件路径（相对）/ File path (relative)
        old_path: 旧路径（重命名时）/ Old path (for rename)
        fingerprint: 文件指纹 / File fingerprint
        old_fingerprint: 旧指纹 / Old fingerprint
        timestamp: 事件时间戳 / Event timestamp
        size: 文件大小 / File size
    """
    change_type: ChangeType
    path: str = ""
    old_path: str = ""
    fingerprint: Optional[FileFingerprint] = None
    old_fingerprint: Optional[FileFingerprint] = None
    timestamp: float = field(default_factory=time.time)
    size: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        result = {
            "change_type": self.change_type.value,
            "path": self.path,
            "timestamp": self.timestamp,
            "size": self.size,
        }
        if self.old_path:
            result["old_path"] = self.old_path
        if self.fingerprint:
            result["hash"] = self.fingerprint.hash
        if self.old_fingerprint:
            result["old_hash"] = self.old_fingerprint.hash
        return result

    def __str__(self) -> str:
        """字符串表示 / String representation"""
        icon = {
            ChangeType.CREATED: "+",
            ChangeType.MODIFIED: "~",
            ChangeType.DELETED: "-",
            ChangeType.RENAMED: "->",
        }.get(self.change_type, "?")
        if self.change_type == ChangeType.RENAMED:
            return f"[{icon}] {self.old_path} -> {self.path}"
        return f"[{icon}] {self.path}"


# ============================================================
# 文件监控器 / File Watcher
# ============================================================

class FileWatcher:
    """
    文件监控器 / File Watcher

    基于轮询的文件系统变更检测引擎，使用SHA256内容哈希判断文件是否真正变更。
    Polling-based file system change detection engine using SHA256 content hash
    to determine if files have actually changed.
    """

    # 默认轮询间隔（秒）/ Default polling interval (seconds)
    DEFAULT_INTERVAL = 2.0

    def __init__(
        self,
        directory: str,
        interval: float = DEFAULT_INTERVAL,
        exclude_patterns: Optional[List[str]] = None,
        max_depth: int = -1,
        rule_engine: Optional[RuleEngine] = None,
    ):
        """
        初始化文件监控器 / Initialize file watcher

        Args:
            directory: 要监控的目录 / Directory to watch
            interval: 轮询间隔（秒）/ Polling interval in seconds
            exclude_patterns: 排除的glob模式 / Excluded glob patterns
            max_depth: 最大递归深度 / Max recursion depth
            rule_engine: 规则引擎 / Rule engine
        """
        self._directory = safe_path(directory)
        self._interval = max(0.1, interval)
        self._exclude_patterns = exclude_patterns or []
        self._max_depth = max_depth
        self._rule_engine = rule_engine

        # 指纹引擎 / Fingerprint engine
        self._fp_engine = FileFingerprintEngine()

        # 当前快照 / Current snapshot
        self._current_db = FingerprintDatabase()

        # 事件回调列表 / Event callback list
        self._callbacks: List[Callable[[ChangeEvent], None]] = []

        # 运行状态 / Running state
        self._running = False
        self._paused = False

        # 统计 / Statistics
        self._stats = {
            "scans": 0,
            "events": 0,
            "created": 0,
            "modified": 0,
            "deleted": 0,
            "renamed": 0,
        }

        # 验证目录 / Verify directory
        if not os.path.isdir(self._directory):
            raise FileNotFoundError(f"Directory not found: {self._directory}")

        logger.info(f"FileWatcher initialized for {self._directory} (interval={self._interval}s)")

    @property
    def directory(self) -> str:
        """获取监控目录 / Get watched directory"""
        return self._directory

    @property
    def is_running(self) -> bool:
        """是否正在运行 / Whether running"""
        return self._running

    @property
    def is_paused(self) -> bool:
        """是否已暂停 / Whether paused"""
        return self._paused

    @property
    def stats(self) -> Dict[str, int]:
        """获取统计信息 / Get statistics"""
        return dict(self._stats)

    def on_change(self, callback: Callable[[ChangeEvent], None]) -> None:
        """
        注册变更事件回调 / Register change event callback

        Args:
            callback: 回调函数 / Callback function
        """
        self._callbacks.append(callback)

    def _emit_event(self, event: ChangeEvent) -> None:
        """
        发送变更事件 / Emit change event

        Args:
            event: 变更事件 / Change event
        """
        self._stats["events"] += 1
        self._stats[event.change_type.value] = self._stats.get(event.change_type.value, 0) + 1

        for callback in self._callbacks:
            try:
                callback(event)
            except Exception as e:
                logger.error(f"Event callback error: {e}")

    def _should_include(self, rel_path: str, file_size: int = 0) -> bool:
        """
        检查文件是否应被包含 / Check if file should be included

        Args:
            rel_path: 相对路径 / Relative path
            file_size: 文件大小 / File size

        Returns:
            是否包含 / Whether to include
        """
        # 检查排除模式 / Check exclude patterns
        if self._exclude_patterns and match_glob(rel_path, self._exclude_patterns):
            return False

        # 检查规则引擎 / Check rule engine
        if self._rule_engine:
            return self._rule_engine.should_include(rel_path, file_size)

        return True

    def scan(self) -> Dict[str, FileFingerprint]:
        """
        扫描目录并计算所有文件指纹 / Scan directory and compute all file fingerprints

        Returns:
            路径到指纹的映射 / Path-to-fingerprint mapping
        """
        return self._fp_engine.compute_fingerprint_for_directory(
            self._directory,
            exclude_patterns=self._exclude_patterns,
            max_depth=self._max_depth,
        )

    def take_snapshot(self) -> FingerprintDatabase:
        """
        获取当前快照 / Take current snapshot

        Returns:
            当前指纹数据库 / Current fingerprint database
        """
        return self._current_db

    def load_snapshot(self, db: FingerprintDatabase) -> None:
        """
        加载快照 / Load snapshot

        Args:
            db: 指纹数据库 / Fingerprint database
        """
        self._current_db = db

    def save_snapshot(self, path: str) -> None:
        """
        保存快照到文件 / Save snapshot to file

        Args:
            path: 文件路径 / File path
        """
        self._current_db.save(path)

    def load_snapshot_from_file(self, path: str) -> None:
        """
        从文件加载快照 / Load snapshot from file

        Args:
            path: 文件路径 / File path
        """
        self._current_db.load(path)

    def detect_changes(self) -> List[ChangeEvent]:
        """
        检测自上次扫描以来的变更 / Detect changes since last scan

        Returns:
            变更事件列表 / List of change events
        """
        self._stats["scans"] += 1

        # 扫描当前状态 / Scan current state
        new_db = FingerprintDatabase()
        new_fingerprints = self.scan()

        for path, fp in new_fingerprints.items():
            if self._should_include(path, fp.metadata.size):
                new_db.add(fp)

        # 对比差异 / Compare differences
        diffs = self._current_db.compare(new_db)

        # 转换为事件 / Convert to events
        events: List[ChangeEvent] = []
        for diff in diffs:
            if diff.diff_type == DiffType.CREATED:
                event = ChangeEvent(
                    change_type=ChangeType.CREATED,
                    path=diff.path,
                    fingerprint=diff.new_fingerprint,
                    size=diff.new_fingerprint.metadata.size if diff.new_fingerprint else 0,
                )
            elif diff.diff_type == DiffType.MODIFIED:
                event = ChangeEvent(
                    change_type=ChangeType.MODIFIED,
                    path=diff.path,
                    fingerprint=diff.new_fingerprint,
                    old_fingerprint=diff.old_fingerprint,
                    size=diff.new_fingerprint.metadata.size if diff.new_fingerprint else 0,
                )
            elif diff.diff_type == DiffType.DELETED:
                event = ChangeEvent(
                    change_type=ChangeType.DELETED,
                    path=diff.path,
                    old_fingerprint=diff.old_fingerprint,
                    size=diff.old_fingerprint.metadata.size if diff.old_fingerprint else 0,
                )
            elif diff.diff_type == DiffType.RENAMED:
                event = ChangeEvent(
                    change_type=ChangeType.RENAMED,
                    path=diff.path,
                    old_path=diff.old_path or "",
                    fingerprint=diff.new_fingerprint,
                    old_fingerprint=diff.old_fingerprint,
                    size=diff.new_fingerprint.metadata.size if diff.new_fingerprint else 0,
                )
            else:
                continue

            events.append(event)
            self._emit_event(event)

        # 更新当前快照 / Update current snapshot
        self._current_db = new_db

        return events

    def start(self, callback: Optional[Callable[[ChangeEvent], None]] = None) -> None:
        """
        开始监控（阻塞模式）/ Start watching (blocking mode)

        Args:
            callback: 可选的事件回调 / Optional event callback
        """
        if callback:
            self.on_change(callback)

        self._running = True
        logger.info(f"Started watching {self._directory}")

        # 初始扫描 / Initial scan
        self.detect_changes()

        try:
            while self._running:
                if not self._paused:
                    events = self.detect_changes()
                    if events:
                        logger.debug(f"Detected {len(events)} changes")

                time.sleep(self._interval)
        except KeyboardInterrupt:
            logger.info("Watching stopped by user")
        finally:
            self._running = False

    def stop(self) -> None:
        """停止监控 / Stop watching"""
        self._running = False
        logger.info("FileWatcher stopped")

    def pause(self) -> None:
        """暂停监控 / Pause watching"""
        self._paused = True
        logger.debug("FileWatcher paused")

    def resume(self) -> None:
        """恢复监控 / Resume watching"""
        self._paused = False
        logger.debug("FileWatcher resumed")

    def get_event_summary(self) -> Dict[str, Any]:
        """
        获取事件摘要 / Get event summary

        Returns:
            摘要字典 / Summary dictionary
        """
        return {
            "directory": self._directory,
            "scans": self._stats["scans"],
            "total_events": self._stats["events"],
            "created": self._stats["created"],
            "modified": self._stats["modified"],
            "deleted": self._stats["deleted"],
            "renamed": self._stats["renamed"],
            "files_tracked": self._current_db.count,
            "is_running": self._running,
            "is_paused": self._paused,
        }

    def export_snapshot_json(self) -> Dict[str, Any]:
        """
        导出当前快照为JSON / Export current snapshot as JSON

        Returns:
            JSON字典 / JSON dictionary
        """
        return self._current_db.export_snapshot()
