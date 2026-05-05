"""
FilePulse 智能同步引擎模块 / FilePulse Smart Sync Engine Module

提供双向/单向文件同步、智能冲突解决、增量同步、
文件内容校验和同步统计等功能。
Provides bidirectional/unidirectional file sync, smart conflict resolution,
incremental sync, file content verification, and sync statistics.
"""

import os
import json
import time
import shutil
import logging
from typing import Dict, Optional, List, Callable, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum

from .fingerprint import (
    FileFingerprintEngine, FingerprintDatabase,
    FileFingerprint, DiffType, FingerprintDiff
)
from .rules import RuleEngine, RuleAction
from .conflict import ConflictResolver, ConflictStrategy, ResolutionResult
from .config import Config
from .utils import (
    format_size, format_duration, format_time_absolute,
    safe_path, ensure_directory, is_file_writable, match_glob
)

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.syncer")


# ============================================================
# 同步模式 / Sync Mode
# ============================================================

class SyncMode(Enum):
    """同步模式 / Sync mode"""
    BIDIRECTIONAL = "bidirectional"           # 双向同步 / Bidirectional sync
    SOURCE_TO_TARGET = "source_to_target"     # 源到目标 / Source to target
    TARGET_TO_SOURCE = "target_to_source"     # 目标到源 / Target to source


# ============================================================
# 同步操作类型 / Sync Operation Type
# ============================================================

class SyncOperation(Enum):
    """同步操作类型 / Sync operation type"""
    COPY = "copy"           # 复制文件 / Copy file
    DELETE = "delete"       # 删除文件 / Delete file
    SKIP = "skip"           # 跳过 / Skip
    CONFLICT = "conflict"   # 冲突 / Conflict
    RENAME = "rename"       # 重命名 / Rename


# ============================================================
# 同步结果 / Sync Result
# ============================================================

@dataclass
class SyncResult:
    """
    同步结果 / Sync result

    Attributes:
        operation: 操作类型 / Operation type
        source_path: 源路径 / Source path
        target_path: 目标路径 / Target path
        file_size: 文件大小 / File size
        success: 是否成功 / Whether successful
        error: 错误信息 / Error message
        duration: 耗时（秒）/ Duration in seconds
    """
    operation: SyncOperation
    source_path: str = ""
    target_path: str = ""
    file_size: int = 0
    success: bool = True
    error: str = ""
    duration: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return {
            "operation": self.operation.value,
            "source_path": self.source_path,
            "target_path": self.target_path,
            "file_size": self.file_size,
            "success": self.success,
            "error": self.error,
            "duration": self.duration,
        }


# ============================================================
# 同步统计 / Sync Statistics
# ============================================================

@dataclass
class SyncStats:
    """
    同步统计 / Sync statistics

    Attributes:
        total_files: 总文件数 / Total file count
        copied: 复制数 / Copy count
        deleted: 删除数 / Delete count
        skipped: 跳过数 / Skip count
        conflicts: 冲突数 / Conflict count
        renamed: 重命名数 / Rename count
        errors: 错误数 / Error count
        bytes_transferred: 传输字节数 / Bytes transferred
        duration: 总耗时 / Total duration
    """
    total_files: int = 0
    copied: int = 0
    deleted: int = 0
    skipped: int = 0
    conflicts: int = 0
    renamed: int = 0
    errors: int = 0
    bytes_transferred: int = 0
    duration: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return {
            "total_files": self.total_files,
            "copied": self.copied,
            "deleted": self.deleted,
            "skipped": self.skipped,
            "conflicts": self.conflicts,
            "renamed": self.renamed,
            "errors": self.errors,
            "bytes_transferred": self.bytes_transferred,
            "duration": self.duration,
        }

    def summary_text(self) -> str:
        """
        生成统计摘要文本 / Generate statistics summary text

        Returns:
            摘要文本 / Summary text
        """
        parts = [
            f"文件/Files: {self.total_files}",
            f"复制/Copied: {self.copied}",
            f"删除/Deleted: {self.deleted}",
            f"跳过/Skipped: {self.skipped}",
            f"冲突/Conflicts: {self.conflicts}",
            f"重命名/Renamed: {self.renamed}",
            f"错误/Errors: {self.errors}",
            f"传输/Transferred: {format_size(self.bytes_transferred)}",
            f"耗时/Duration: {format_duration(self.duration)}",
        ]
        return " | ".join(parts)


# ============================================================
# 同步历史记录 / Sync History
# ============================================================

@dataclass
class SyncHistoryEntry:
    """
    同步历史记录条目 / Sync history entry

    Attributes:
        timestamp: 同步时间 / Sync timestamp
        source_dir: 源目录 / Source directory
        target_dir: 目标目录 / Target directory
        mode: 同步模式 / Sync mode
        stats: 同步统计 / Sync statistics
        results: 同步结果列表 / Sync result list
    """
    timestamp: float = field(default_factory=time.time)
    source_dir: str = ""
    target_dir: str = ""
    mode: str = ""
    stats: Optional[SyncStats] = None
    results: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return {
            "timestamp": self.timestamp,
            "source_dir": self.source_dir,
            "target_dir": self.target_dir,
            "mode": self.mode,
            "stats": self.stats.to_dict() if self.stats else {},
            "results": self.results,
        }


class SyncHistory:
    """
    同步历史管理 / Sync history management

    管理同步操作的历史记录，支持持久化存储。
    Manages sync operation history, supports persistent storage.
    """

    def __init__(self, history_path: Optional[str] = None, max_entries: int = 100):
        """
        初始化同步历史 / Initialize sync history

        Args:
            history_path: 历史文件路径 / History file path
            max_entries: 最大记录数 / Max entries
        """
        self._history_path = history_path
        self._max_entries = max_entries
        self._entries: List[SyncHistoryEntry] = []

        if history_path and os.path.exists(history_path):
            self._load()

    def add(self, entry: SyncHistoryEntry) -> None:
        """
        添加历史记录 / Add history entry

        Args:
            entry: 历史记录条目 / History entry
        """
        self._entries.append(entry)

        # 限制最大记录数 / Limit max entries
        if len(self._entries) > self._max_entries:
            self._entries = self._entries[-self._max_entries:]

        # 自动保存 / Auto save
        if self._history_path:
            self._save()

    @property
    def entries(self) -> List[SyncHistoryEntry]:
        """获取所有记录 / Get all entries"""
        return list(self._entries)

    @property
    def count(self) -> int:
        """获取记录数量 / Get entry count"""
        return len(self._entries)

    def get_recent(self, count: int = 10) -> List[SyncHistoryEntry]:
        """
        获取最近的记录 / Get recent entries

        Args:
            count: 数量 / Count

        Returns:
            最近的记录列表 / Recent entry list
        """
        return list(reversed(self._entries[-count:]))

    def clear(self) -> None:
        """清空历史记录 / Clear history"""
        self._entries.clear()
        if self._history_path:
            self._save()

    def _save(self) -> None:
        """保存到文件 / Save to file"""
        if not self._history_path:
            return

        ensure_directory(os.path.dirname(self._history_path) if os.path.dirname(self._history_path) else ".")

        data = {
            "version": "1.0",
            "entries": [e.to_dict() for e in self._entries],
        }

        with open(self._history_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _load(self) -> None:
        """从文件加载 / Load from file"""
        if not self._history_path or not os.path.exists(self._history_path):
            return

        try:
            with open(self._history_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            for entry_data in data.get("entries", []):
                stats_data = entry_data.get("stats", {})
                stats = SyncStats(**{k: v for k, v in stats_data.items() if k in SyncStats.__dataclass_fields__})
                entry = SyncHistoryEntry(
                    timestamp=entry_data.get("timestamp", 0),
                    source_dir=entry_data.get("source_dir", ""),
                    target_dir=entry_data.get("target_dir", ""),
                    mode=entry_data.get("mode", ""),
                    stats=stats,
                    results=entry_data.get("results", []),
                )
                self._entries.append(entry)
        except (json.JSONDecodeError, TypeError, KeyError) as e:
            logger.warning(f"Failed to load sync history: {e}")


# ============================================================
# 文件同步器 / File Syncer
# ============================================================

class FileSyncer:
    """
    文件同步器 / File Syncer

    智能文件同步引擎，支持双向/单向同步、增量同步、冲突解决和内容校验。
    Smart file sync engine supporting bidirectional/unidirectional sync,
    incremental sync, conflict resolution, and content verification.
    """

    def __init__(
        self,
        source_dir: str,
        target_dir: str,
        mode: SyncMode = SyncMode.SOURCE_TO_TARGET,
        config: Optional[Config] = None,
        rule_engine: Optional[RuleEngine] = None,
        conflict_resolver: Optional[ConflictResolver] = None,
    ):
        """
        初始化文件同步器 / Initialize file syncer

        Args:
            source_dir: 源目录 / Source directory
            target_dir: 目标目录 / Target directory
            mode: 同步模式 / Sync mode
            config: 配置 / Configuration
            rule_engine: 规则引擎 / Rule engine
            conflict_resolver: 冲突解决器 / Conflict resolver
        """
        self._source_dir = safe_path(source_dir)
        self._target_dir = safe_path(target_dir)
        self._mode = mode
        self._config = config or Config()
        self._rule_engine = rule_engine or RuleEngine()

        # 冲突解决器 / Conflict resolver
        strategy_str = self._config.get("sync.conflict_strategy", "newer_wins")
        try:
            strategy = ConflictStrategy(strategy_str)
        except ValueError:
            strategy = ConflictStrategy.NEWER_WINS
        self._conflict_resolver = conflict_resolver or ConflictResolver(strategy)

        # 指纹引擎 / Fingerprint engine
        chunk_size = self._config.get("fingerprint.chunk_size", 65536)
        self._fp_engine = FileFingerprintEngine(chunk_size=chunk_size)

        # 同步状态 / Sync state
        self._dry_run = False
        self._running = False
        self._cancelled = False

        # 进度回调 / Progress callback
        self._progress_callback: Optional[Callable[[int, int, str], None]] = None

        # 事件回调 / Event callback
        self._event_callback: Optional[Callable[[str, Dict[str, Any]], None]] = None

        # 同步历史 / Sync history
        history_path = self._config.get("sync.history_path")
        self._history = SyncHistory(history_path)

        # 验证目录 / Verify directories
        if not os.path.isdir(self._source_dir):
            raise FileNotFoundError(f"Source directory not found: {self._source_dir}")
        if not os.path.isdir(self._target_dir):
            logger.info(f"Target directory does not exist, creating: {self._target_dir}")
            os.makedirs(self._target_dir, exist_ok=True)

    @property
    def source_dir(self) -> str:
        """获取源目录 / Get source directory"""
        return self._source_dir

    @property
    def target_dir(self) -> str:
        """获取目标目录 / Get target directory"""
        return self._target_dir

    @property
    def mode(self) -> SyncMode:
        """获取同步模式 / Get sync mode"""
        return self._mode

    @property
    def dry_run(self) -> bool:
        """是否为dry-run模式 / Whether in dry-run mode"""
        return self._dry_run

    @dry_run.setter
    def dry_run(self, value: bool) -> None:
        """设置dry-run模式 / Set dry-run mode"""
        self._dry_run = value

    def on_progress(self, callback: Callable[[int, int, str], None]) -> None:
        """
        设置进度回调 / Set progress callback

        Args:
            callback: 回调函数 callback(current, total, path) / Callback function
        """
        self._progress_callback = callback

    def on_event(self, callback: Callable[[str, Dict[str, Any]], None]) -> None:
        """
        设置事件回调 / Set event callback

        Args:
            callback: 回调函数 callback(event_type, event_data) / Callback function
        """
        self._event_callback = callback

    def _emit_event(self, event_type: str, data: Dict[str, Any]) -> None:
        """发送事件 / Emit event"""
        if self._event_callback:
            try:
                self._event_callback(event_type, data)
            except Exception as e:
                logger.error(f"Event callback error: {e}")

    def _report_progress(self, current: int, total: int, path: str = "") -> None:
        """报告进度 / Report progress"""
        if self._progress_callback:
            try:
                self._progress_callback(current, total, path)
            except Exception as e:
                logger.error(f"Progress callback error: {e}")

    def _compute_dir_fingerprints(self, directory: str) -> Dict[str, FileFingerprint]:
        """
        计算目录指纹 / Compute directory fingerprints

        Args:
            directory: 目录路径 / Directory path

        Returns:
            指纹映射 / Fingerprint mapping
        """
        fingerprints: Dict[str, FileFingerprint] = {}

        for root, dirs, files in os.walk(directory):
            # 过滤排除的目录 / Filter excluded directories
            rel_root = os.path.relpath(root, directory)
            if rel_root == ".":
                rel_root = ""

            dirs[:] = [
                d for d in dirs
                if self._rule_engine.should_include(
                    os.path.join(rel_root, d) if rel_root else d
                )
            ]

            for filename in files:
                file_path = os.path.join(root, filename)
                rel_path = os.path.relpath(file_path, directory)

                # 检查规则 / Check rules
                file_size = os.path.getsize(file_path) if os.path.isfile(file_path) else 0
                if not self._rule_engine.should_include(rel_path, file_size):
                    continue

                try:
                    fp = self._fp_engine.compute_fingerprint(file_path, relative_to=directory)
                    fingerprints[rel_path] = fp
                except (IOError, PermissionError) as e:
                    logger.warning(f"Failed to fingerprint {file_path}: {e}")

        return fingerprints

    def sync(self) -> SyncStats:
        """
        执行同步 / Execute sync

        Returns:
            同步统计 / Sync statistics
        """
        start_time = time.time()
        stats = SyncStats()
        results: List[SyncResult] = []

        self._running = True
        self._cancelled = False

        self._emit_event("sync_start", {
            "source": self._source_dir,
            "target": self._target_dir,
            "mode": self._mode.value,
            "dry_run": self._dry_run,
        })

        logger.info(f"Starting sync: {self._source_dir} -> {self._target_dir} (mode={self._mode.value})")

        try:
            if self._mode == SyncMode.SOURCE_TO_TARGET:
                results = self._sync_source_to_target(stats)
            elif self._mode == SyncMode.TARGET_TO_SOURCE:
                results = self._sync_target_to_source(stats)
            elif self._mode == SyncMode.BIDIRECTIONAL:
                results = self._sync_bidirectional(stats)
        except Exception as e:
            logger.error(f"Sync error: {e}")
            stats.errors += 1
        finally:
            self._running = False
            stats.duration = time.time() - start_time

        # 保存历史 / Save history
        history_entry = SyncHistoryEntry(
            source_dir=self._source_dir,
            target_dir=self._target_dir,
            mode=self._mode.value,
            stats=stats,
            results=[r.to_dict() for r in results],
        )
        self._history.add(history_entry)

        self._emit_event("sync_complete", {
            "stats": stats.to_dict(),
            "dry_run": self._dry_run,
        })

        logger.info(f"Sync complete: {stats.summary_text()}")
        return stats

    def _sync_source_to_target(self, stats: SyncStats) -> List[SyncResult]:
        """
        源到目标同步 / Source to target sync

        Args:
            stats: 同步统计 / Sync statistics

        Returns:
            同步结果列表 / Sync result list
        """
        results: List[SyncResult] = []

        # 计算两端指纹 / Compute fingerprints for both sides
        source_fps = self._compute_dir_fingerprints(self._source_dir)
        target_fps = self._compute_dir_fingerprints(self._target_dir)

        source_paths = set(source_fps.keys())
        target_paths = set(target_fps.keys())

        stats.total_files = len(source_paths) + len(target_paths)
        processed = 0

        # 1. 复制新文件和修改的文件 / Copy new and modified files
        for path in source_paths:
            if self._cancelled:
                break

            processed += 1
            self._report_progress(processed, stats.total_files, path)

            source_fp = source_fps[path]
            source_file = os.path.join(self._source_dir, path)
            target_file = os.path.join(self._target_dir, path)

            if path not in target_paths:
                # 新文件：复制 / New file: copy
                result = self._copy_file(source_file, target_file, path, stats)
                results.append(result)
            elif source_fp.hash != target_fps[path].hash:
                # 文件已修改：检查冲突 / File modified: check conflict
                if self._conflict_resolver.detect_conflict(
                    path, source_fp.hash, target_fps[path].hash,
                    source_fp.metadata.mtime, target_fps[path].metadata.mtime,
                    source_fp.metadata.size, target_fps[path].metadata.size,
                ):
                    resolution = self._conflict_resolver.resolve(
                        path, source_fp.hash, target_fps[path].hash,
                        source_fp.metadata.mtime, target_fps[path].metadata.mtime,
                        source_fp.metadata.size, target_fps[path].metadata.size,
                    )
                    stats.conflicts += 1

                    if resolution.action == "keep_source":
                        result = self._copy_file(source_file, target_file, path, stats)
                        results.append(result)
                    elif resolution.action == "rename":
                        new_target = os.path.join(self._target_dir, resolution.resolved_path)
                        result = self._copy_file(source_file, new_target, resolution.resolved_path, stats)
                        results.append(result)
                    elif resolution.action == "skip":
                        stats.skipped += 1
                        results.append(SyncResult(
                            operation=SyncOperation.SKIP,
                            source_path=path,
                            target_path=path,
                        ))
                    else:
                        stats.skipped += 1
                        results.append(SyncResult(
                            operation=SyncOperation.SKIP,
                            source_path=path,
                            target_path=path,
                        ))
                else:
                    result = self._copy_file(source_file, target_file, path, stats)
                    results.append(result)
            else:
                # 文件未变更：跳过 / File unchanged: skip
                stats.skipped += 1

        # 2. 删除目标端孤立文件 / Delete orphan files on target
        delete_orphan = self._config.get("sync.delete_orphan", True)
        if delete_orphan:
            for path in target_paths - source_paths:
                if self._cancelled:
                    break

                processed += 1
                target_file = os.path.join(self._target_dir, path)

                result = self._delete_file(target_file, path, stats)
                results.append(result)

        return results

    def _sync_target_to_source(self, stats: SyncStats) -> List[SyncResult]:
        """
        目标到源同步 / Target to source sync

        Args:
            stats: 同步统计 / Sync statistics

        Returns:
            同步结果列表 / Sync result list
        """
        # 交换源和目标 / Swap source and target
        original_source = self._source_dir
        original_target = self._target_dir
        self._source_dir = original_target
        self._target_dir = original_source

        try:
            results = self._sync_source_to_target(stats)
        finally:
            self._source_dir = original_source
            self._target_dir = original_target

        return results

    def _sync_bidirectional(self, stats: SyncStats) -> List[SyncResult]:
        """
        双向同步 / Bidirectional sync

        Args:
            stats: 同步统计 / Sync statistics

        Returns:
            同步结果列表 / Sync result list
        """
        results: List[SyncResult] = []

        # 计算两端指纹 / Compute fingerprints for both sides
        source_fps = self._compute_dir_fingerprints(self._source_dir)
        target_fps = self._compute_dir_fingerprints(self._target_dir)

        source_paths = set(source_fps.keys())
        target_paths = set(target_fps.keys())
        all_paths = source_paths | target_paths

        stats.total_files = len(all_paths)
        processed = 0

        for path in all_paths:
            if self._cancelled:
                break

            processed += 1
            self._report_progress(processed, stats.total_files, path)

            source_file = os.path.join(self._source_dir, path)
            target_file = os.path.join(self._target_dir, path)

            in_source = path in source_paths
            in_target = path in target_paths

            if in_source and not in_target:
                # 仅在源端：复制到目标 / Only in source: copy to target
                result = self._copy_file(source_file, target_file, path, stats)
                results.append(result)

            elif in_target and not in_source:
                # 仅在目标端：复制到源 / Only in target: copy to source
                result = self._copy_file(target_file, source_file, path, stats)
                results.append(result)

            elif in_source and in_target:
                # 两端都有：检查是否一致 / In both: check if consistent
                if source_fps[path].hash == target_fps[path].hash:
                    stats.skipped += 1
                else:
                    # 冲突 / Conflict
                    stats.conflicts += 1
                    resolution = self._conflict_resolver.resolve(
                        path,
                        source_fps[path].hash,
                        target_fps[path].hash,
                        source_fps[path].metadata.mtime,
                        target_fps[path].metadata.mtime,
                        source_fps[path].metadata.size,
                        target_fps[path].metadata.size,
                    )

                    if resolution.action == "keep_source":
                        result = self._copy_file(source_file, target_file, path, stats)
                        results.append(result)
                    elif resolution.action == "keep_target":
                        result = self._copy_file(target_file, source_file, path, stats)
                        results.append(result)
                    elif resolution.action == "rename":
                        new_target = os.path.join(self._target_dir, resolution.resolved_path)
                        result = self._copy_file(source_file, new_target, resolution.resolved_path, stats)
                        results.append(result)
                    elif resolution.action == "skip":
                        stats.skipped += 1
                        results.append(SyncResult(
                            operation=SyncOperation.SKIP,
                            source_path=path,
                            target_path=path,
                        ))
                    else:
                        stats.skipped += 1

        return results

    def _copy_file(
        self,
        source_path: str,
        target_path: str,
        rel_path: str,
        stats: SyncStats,
    ) -> SyncResult:
        """
        复制文件 / Copy file

        Args:
            source_path: 源文件路径 / Source file path
            target_path: 目标文件路径 / Target file path
            rel_path: 相对路径 / Relative path
            stats: 同步统计 / Sync statistics

        Returns:
            同步结果 / Sync result
        """
        start_time = time.time()

        if self._dry_run:
            logger.info(f"[DRY-RUN] Would copy: {rel_path}")
            stats.copied += 1
            file_size = os.path.getsize(source_path) if os.path.isfile(source_path) else 0
            stats.bytes_transferred += file_size
            return SyncResult(
                operation=SyncOperation.COPY,
                source_path=rel_path,
                target_path=rel_path,
                file_size=file_size,
                success=True,
                duration=time.time() - start_time,
            )

        try:
            # 确保目标目录存在 / Ensure target directory exists
            target_dir = os.path.dirname(target_path)
            if target_dir:
                ensure_directory(target_dir)

            # 复制文件 / Copy file
            shutil.copy2(source_path, target_path)

            # 验证内容 / Verify content
            preserve_perms = self._config.get("sync.preserve_permissions", True)
            if preserve_perms:
                try:
                    src_stat = os.stat(source_path)
                    os.chmod(target_path, src_stat.st_mode)
                except (OSError, PermissionError) as e:
                    logger.warning(f"Failed to set permissions for {target_path}: {e}")

            # 内容校验 / Content verification
            try:
                source_hash = self._fp_engine.compute_hash(source_path)
                target_hash = self._fp_engine.compute_hash(target_path)

                if source_hash != target_hash:
                    stats.errors += 1
                    logger.error(f"Content verification failed for {rel_path}")
                    return SyncResult(
                        operation=SyncOperation.COPY,
                        source_path=rel_path,
                        target_path=rel_path,
                        success=False,
                        error="Content verification failed",
                        duration=time.time() - start_time,
                    )
            except Exception as e:
                logger.warning(f"Content verification skipped for {rel_path}: {e}")

            file_size = os.path.getsize(source_path)
            stats.copied += 1
            stats.bytes_transferred += file_size

            self._emit_event("file_copied", {
                "path": rel_path,
                "size": file_size,
            })

            logger.debug(f"Copied: {rel_path} ({format_size(file_size)})")

            return SyncResult(
                operation=SyncOperation.COPY,
                source_path=rel_path,
                target_path=rel_path,
                file_size=file_size,
                success=True,
                duration=time.time() - start_time,
            )

        except (IOError, OSError, PermissionError) as e:
            stats.errors += 1
            logger.error(f"Failed to copy {rel_path}: {e}")
            return SyncResult(
                operation=SyncOperation.COPY,
                source_path=rel_path,
                target_path=rel_path,
                success=False,
                error=str(e),
                duration=time.time() - start_time,
            )

    def _delete_file(
        self,
        target_path: str,
        rel_path: str,
        stats: SyncStats,
    ) -> SyncResult:
        """
        删除文件 / Delete file

        Args:
            target_path: 目标文件路径 / Target file path
            rel_path: 相对路径 / Relative path
            stats: 同步统计 / Sync statistics

        Returns:
            同步结果 / Sync result
        """
        start_time = time.time()

        if self._dry_run:
            logger.info(f"[DRY-RUN] Would delete: {rel_path}")
            stats.deleted += 1
            return SyncResult(
                operation=SyncOperation.DELETE,
                source_path=rel_path,
                target_path=rel_path,
                success=True,
                duration=time.time() - start_time,
            )

        try:
            if os.path.isfile(target_path):
                os.remove(target_path)
                stats.deleted += 1
                logger.debug(f"Deleted: {rel_path}")

                self._emit_event("file_deleted", {"path": rel_path})
            elif os.path.isdir(target_path):
                shutil.rmtree(target_path)
                stats.deleted += 1
                logger.debug(f"Deleted directory: {rel_path}")

            return SyncResult(
                operation=SyncOperation.DELETE,
                source_path=rel_path,
                target_path=rel_path,
                success=True,
                duration=time.time() - start_time,
            )

        except (IOError, OSError, PermissionError) as e:
            stats.errors += 1
            logger.error(f"Failed to delete {rel_path}: {e}")
            return SyncResult(
                operation=SyncOperation.DELETE,
                source_path=rel_path,
                target_path=rel_path,
                success=False,
                error=str(e),
                duration=time.time() - start_time,
            )

    def cancel(self) -> None:
        """取消同步 / Cancel sync"""
        self._cancelled = True
        logger.info("Sync cancelled")

    def get_history(self) -> SyncHistory:
        """
        获取同步历史 / Get sync history

        Returns:
            同步历史 / Sync history
        """
        return self._history

    def get_status(self) -> Dict[str, Any]:
        """
        获取同步器状态 / Get syncer status

        Returns:
            状态字典 / Status dictionary
        """
        return {
            "source_dir": self._source_dir,
            "target_dir": self._target_dir,
            "mode": self._mode.value,
            "dry_run": self._dry_run,
            "running": self._running,
            "conflict_strategy": self._conflict_resolver.strategy.value,
            "history_count": self._history.count,
        }
