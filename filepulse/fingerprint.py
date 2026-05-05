"""
FilePulse 文件指纹引擎模块 / FilePulse File Fingerprint Engine Module

提供文件SHA256哈希计算、大文件分块哈希、文件元数据提取、
指纹数据库管理和指纹差异对比等功能。
Provides file SHA256 hash calculation, chunked hashing for large files,
file metadata extraction, fingerprint database management,
and fingerprint diff comparison.
"""

import os
import json
import hashlib
import logging
from typing import Dict, Optional, List, Any, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum

from .utils import format_size, format_time_absolute, safe_path, ensure_directory

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.fingerprint")


# ============================================================
# 数据类 / Data Classes
# ============================================================

@dataclass
class FileMetadata:
    """
    文件元数据 / File metadata

    Attributes:
        path: 文件路径 / File path
        size: 文件大小（字节）/ File size in bytes
        mtime: 最后修改时间 / Last modification time
        ctime: 创建时间 / Creation time
        mode: 文件权限模式 / File permission mode
        is_dir: 是否为目录 / Whether it is a directory
        is_file: 是否为文件 / Whether it is a file
    """
    path: str = ""
    size: int = 0
    mtime: float = 0.0
    ctime: float = 0.0
    mode: int = 0
    is_dir: bool = False
    is_file: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FileMetadata":
        """从字典创建 / Create from dictionary"""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    @classmethod
    def from_stat(cls, path: str, stat_result: os.stat_result) -> "FileMetadata":
        """
        从os.stat结果创建元数据 / Create metadata from os.stat result

        Args:
            path: 文件路径 / File path
            stat_result: os.stat结果 / os.stat result

        Returns:
            FileMetadata实例 / FileMetadata instance
        """
        return cls(
            path=path,
            size=stat_result.st_size,
            mtime=stat_result.st_mtime,
            ctime=stat_result.st_ctime,
            mode=stat_result.st_mode,
            is_dir=os.path.isdir(path),
            is_file=os.path.isfile(path),
        )


@dataclass
class FileFingerprint:
    """
    文件指纹 / File fingerprint

    包含文件哈希和元数据的完整指纹信息。
    Contains complete fingerprint info with file hash and metadata.

    Attributes:
        path: 文件相对路径 / Relative file path
        hash: SHA256哈希值 / SHA256 hash value
        metadata: 文件元数据 / File metadata
        chunk_size: 分块大小（字节）/ Chunk size in bytes
    """
    path: str = ""
    hash: str = ""
    metadata: FileMetadata = field(default_factory=FileMetadata)
    chunk_size: int = 65536  # 64KB default

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        result = {
            "path": self.path,
            "hash": self.hash,
            "chunk_size": self.chunk_size,
            "metadata": self.metadata.to_dict(),
        }
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FileFingerprint":
        """从字典创建 / Create from dictionary"""
        metadata_data = data.pop("metadata", {})
        metadata = FileMetadata.from_dict(metadata_data)
        return cls(metadata=metadata, **{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


class DiffType(Enum):
    """差异类型枚举 / Diff type enumeration"""
    CREATED = "created"       # 新创建 / Newly created
    MODIFIED = "modified"     # 已修改 / Modified
    DELETED = "deleted"       # 已删除 / Deleted
    RENAMED = "renamed"       # 已重命名 / Renamed
    UNCHANGED = "unchanged"   # 未变更 / Unchanged


@dataclass
class FingerprintDiff:
    """
    指纹差异 / Fingerprint difference

    Attributes:
        diff_type: 差异类型 / Diff type
        path: 文件路径 / File path
        old_fingerprint: 旧指纹 / Old fingerprint
        new_fingerprint: 新指纹 / New fingerprint
        old_path: 旧路径（用于重命名）/ Old path (for rename)
    """
    diff_type: DiffType
    path: str = ""
    old_fingerprint: Optional[FileFingerprint] = None
    new_fingerprint: Optional[FileFingerprint] = None
    old_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典 / Convert to dictionary"""
        result = {
            "diff_type": self.diff_type.value,
            "path": self.path,
        }
        if self.old_fingerprint:
            result["old_fingerprint"] = self.old_fingerprint.to_dict()
        if self.new_fingerprint:
            result["new_fingerprint"] = self.new_fingerprint.to_dict()
        if self.old_path:
            result["old_path"] = self.old_path
        return result


# ============================================================
# 文件指纹引擎 / File Fingerprint Engine
# ============================================================

class FileFingerprintEngine:
    """
    文件指纹引擎 / File Fingerprint Engine

    负责计算文件SHA256哈希、提取元数据、管理指纹数据库和对比指纹差异。
    Responsible for computing file SHA256 hashes, extracting metadata,
    managing fingerprint databases, and comparing fingerprint differences.
    """

    # 默认分块大小：64KB / Default chunk size: 64KB
    DEFAULT_CHUNK_SIZE = 65536

    # 最大分块大小：1MB / Maximum chunk size: 1MB
    MAX_CHUNK_SIZE = 1048576

    def __init__(self, chunk_size: int = DEFAULT_CHUNK_SIZE):
        """
        初始化指纹引擎 / Initialize fingerprint engine

        Args:
            chunk_size: 哈希计算分块大小 / Hash computation chunk size
        """
        self.chunk_size = min(max(chunk_size, 4096), self.MAX_CHUNK_SIZE)

    def compute_hash(self, file_path: str) -> str:
        """
        计算文件的SHA256哈希值 / Compute SHA256 hash of a file

        使用分块读取方式，避免大文件导致内存溢出。
        Uses chunked reading to avoid memory overflow for large files.

        Args:
            file_path: 文件路径 / File path

        Returns:
            SHA256哈希值（十六进制字符串）/ SHA256 hash (hex string)

        Raises:
            FileNotFoundError: 文件不存在 / File not found
            IOError: 文件读取错误 / File read error
        """
        file_path = safe_path(file_path)

        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        sha256 = hashlib.sha256()

        try:
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(self.chunk_size)
                    if not chunk:
                        break
                    sha256.update(chunk)
        except IOError as e:
            raise IOError(f"Failed to read file {file_path}: {e}")

        return sha256.hexdigest()

    def compute_hash_incremental(self, file_path: str, callback=None) -> str:
        """
        增量计算文件哈希（带进度回调）/ Incrementally compute file hash with progress callback

        Args:
            file_path: 文件路径 / File path
            callback: 进度回调函数 callback(bytes_read, total_size) / Progress callback

        Returns:
            SHA256哈希值 / SHA256 hash value
        """
        file_path = safe_path(file_path)

        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        total_size = os.path.getsize(file_path)
        sha256 = hashlib.sha256()
        bytes_read = 0

        try:
            with open(file_path, "rb") as f:
                while True:
                    chunk = f.read(self.chunk_size)
                    if not chunk:
                        break
                    sha256.update(chunk)
                    bytes_read += len(chunk)
                    if callback:
                        callback(bytes_read, total_size)
        except IOError as e:
            raise IOError(f"Failed to read file {file_path}: {e}")

        return sha256.hexdigest()

    def extract_metadata(self, file_path: str) -> FileMetadata:
        """
        提取文件元数据 / Extract file metadata

        Args:
            file_path: 文件路径 / File path

        Returns:
            FileMetadata实例 / FileMetadata instance

        Raises:
            FileNotFoundError: 文件不存在 / File not found
        """
        file_path = safe_path(file_path)

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Path not found: {file_path}")

        stat_result = os.stat(file_path)
        return FileMetadata.from_stat(file_path, stat_result)

    def compute_fingerprint(self, file_path: str, relative_to: Optional[str] = None) -> FileFingerprint:
        """
        计算文件完整指纹 / Compute complete file fingerprint

        Args:
            file_path: 文件路径 / File path
            relative_to: 基准路径（用于生成相对路径）/ Base path for relative path

        Returns:
            FileFingerprint实例 / FileFingerprint instance
        """
        file_path = safe_path(file_path)

        # 计算哈希 / Compute hash
        file_hash = self.compute_hash(file_path)

        # 提取元数据 / Extract metadata
        metadata = self.extract_metadata(file_path)

        # 计算相对路径 / Compute relative path
        if relative_to:
            rel_path = os.path.relpath(file_path, relative_to)
        else:
            rel_path = file_path

        return FileFingerprint(
            path=rel_path,
            hash=file_hash,
            metadata=metadata,
            chunk_size=self.chunk_size,
        )

    def compute_fingerprint_for_directory(
        self,
        directory: str,
        exclude_patterns: Optional[List[str]] = None,
        max_depth: int = -1,
        callback=None
    ) -> Dict[str, FileFingerprint]:
        """
        计算目录下所有文件的指纹 / Compute fingerprints for all files in a directory

        Args:
            directory: 目录路径 / Directory path
            exclude_patterns: 排除的glob模式 / Excluded glob patterns
            max_depth: 最大递归深度（-1表示无限制）/ Max recursion depth (-1 for unlimited)
            callback: 进度回调 callback(current, total, path) / Progress callback

        Returns:
            路径到指纹的映射字典 / Path-to-fingerprint mapping dictionary
        """
        directory = safe_path(directory)

        if not os.path.isdir(directory):
            raise FileNotFoundError(f"Directory not found: {directory}")

        from .utils import match_glob

        fingerprints: Dict[str, FileFingerprint] = {}

        # 收集所有文件 / Collect all files
        all_files = []
        for root, dirs, files in os.walk(directory):
            # 计算当前深度 / Calculate current depth
            rel_root = os.path.relpath(root, directory)
            if rel_root == ".":
                depth = 0
            else:
                depth = rel_root.count(os.sep) + 1

            # 检查深度限制 / Check depth limit
            if max_depth >= 0 and depth > max_depth:
                dirs.clear()
                continue

            # 过滤排除的目录 / Filter excluded directories
            if exclude_patterns:
                dirs[:] = [
                    d for d in dirs
                    if not match_glob(os.path.join(rel_root, d) if rel_root != "." else d, exclude_patterns)
                ]

            for filename in files:
                file_path = os.path.join(root, filename)
                rel_path = os.path.relpath(file_path, directory)

                # 检查排除模式 / Check exclude patterns
                if exclude_patterns and match_glob(rel_path, exclude_patterns):
                    continue

                all_files.append((file_path, rel_path))

        # 计算指纹 / Compute fingerprints
        total = len(all_files)
        for i, (file_path, rel_path) in enumerate(all_files):
            try:
                fp = self.compute_fingerprint(file_path, relative_to=directory)
                fingerprints[rel_path] = fp
            except (IOError, PermissionError) as e:
                logger.warning(f"Failed to compute fingerprint for {file_path}: {e}")

            if callback:
                callback(i + 1, total, rel_path)

        return fingerprints


# ============================================================
# 指纹数据库 / Fingerprint Database
# ============================================================

class FingerprintDatabase:
    """
    指纹数据库 / Fingerprint Database

    管理文件指纹的持久化存储，支持JSON格式导入导出。
    Manages persistent storage of file fingerprints, supports JSON import/export.
    """

    def __init__(self, db_path: Optional[str] = None):
        """
        初始化指纹数据库 / Initialize fingerprint database

        Args:
            db_path: 数据库文件路径 / Database file path
        """
        self.db_path = db_path
        self._fingerprints: Dict[str, FileFingerprint] = {}
        self._created_at: Optional[float] = None
        self._updated_at: Optional[float] = None

        if db_path and os.path.exists(db_path):
            self.load(db_path)

    @property
    def fingerprints(self) -> Dict[str, FileFingerprint]:
        """获取所有指纹 / Get all fingerprints"""
        return self._fingerprints

    @property
    def count(self) -> int:
        """获取指纹数量 / Get fingerprint count"""
        return len(self._fingerprints)

    def add(self, fingerprint: FileFingerprint) -> None:
        """
        添加或更新指纹 / Add or update fingerprint

        Args:
            fingerprint: 文件指纹 / File fingerprint
        """
        self._fingerprints[fingerprint.path] = fingerprint
        try:
            self._updated_at = os.path.getmtime(fingerprint.metadata.path) if fingerprint.metadata.path else None
        except (OSError, FileNotFoundError):
            import time
            self._updated_at = time.time()

    def remove(self, path: str) -> bool:
        """
        移除指纹 / Remove fingerprint

        Args:
            path: 文件路径 / File path

        Returns:
            是否成功移除 / Whether successfully removed
        """
        if path in self._fingerprints:
            del self._fingerprints[path]
            return True
        return False

    def get(self, path: str) -> Optional[FileFingerprint]:
        """
        获取指纹 / Get fingerprint

        Args:
            path: 文件路径 / File path

        Returns:
            文件指纹或None / File fingerprint or None
        """
        return self._fingerprints.get(path)

    def clear(self) -> None:
        """清空所有指纹 / Clear all fingerprints"""
        self._fingerprints.clear()

    def save(self, path: Optional[str] = None) -> None:
        """
        保存指纹数据库到JSON文件 / Save fingerprint database to JSON file

        Args:
            path: 文件路径（默认使用初始化路径）/ File path (default: init path)
        """
        save_path = path or self.db_path
        if not save_path:
            raise ValueError("No database path specified")

        ensure_directory(os.path.dirname(save_path) if os.path.dirname(save_path) else ".")

        import time
        data = {
            "version": "1.0",
            "created_at": self._created_at or time.time(),
            "updated_at": time.time(),
            "count": self.count,
            "fingerprints": {
                k: v.to_dict() for k, v in self._fingerprints.items()
            },
        }

        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.debug(f"Fingerprint database saved to {save_path} ({self.count} entries)")

    def load(self, path: Optional[str] = None) -> None:
        """
        从JSON文件加载指纹数据库 / Load fingerprint database from JSON file

        Args:
            path: 文件路径（默认使用初始化路径）/ File path (default: init path)
        """
        load_path = path or self.db_path
        if not load_path:
            raise ValueError("No database path specified")

        if not os.path.exists(load_path):
            raise FileNotFoundError(f"Database file not found: {load_path}")

        with open(load_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._created_at = data.get("created_at")
        self._updated_at = data.get("updated_at")
        self._fingerprints.clear()

        for path_key, fp_data in data.get("fingerprints", {}).items():
            try:
                self._fingerprints[path_key] = FileFingerprint.from_dict(fp_data)
            except (TypeError, KeyError) as e:
                logger.warning(f"Failed to load fingerprint for {path_key}: {e}")

        logger.debug(f"Fingerprint database loaded from {load_path} ({self.count} entries)")

    def export_snapshot(self) -> Dict[str, Any]:
        """
        导出指纹快照 / Export fingerprint snapshot

        Returns:
            快照字典 / Snapshot dictionary
        """
        import time
        return {
            "version": "1.0",
            "timestamp": time.time(),
            "count": self.count,
            "fingerprints": {
                k: v.to_dict() for k, v in self._fingerprints.items()
            },
        }

    def import_snapshot(self, snapshot: Dict[str, Any]) -> None:
        """
        导入指纹快照 / Import fingerprint snapshot

        Args:
            snapshot: 快照字典 / Snapshot dictionary
        """
        self._fingerprints.clear()

        for path_key, fp_data in snapshot.get("fingerprints", {}).items():
            try:
                self._fingerprints[path_key] = FileFingerprint.from_dict(fp_data)
            except (TypeError, KeyError) as e:
                logger.warning(f"Failed to import fingerprint for {path_key}: {e}")

        self._created_at = snapshot.get("timestamp")
        self._updated_at = snapshot.get("timestamp")

    def compare(self, other: "FingerprintDatabase") -> List[FingerprintDiff]:
        """
        对比两个指纹数据库 / Compare two fingerprint databases

        Args:
            other: 另一个指纹数据库 / Another fingerprint database

        Returns:
            差异列表 / List of differences
        """
        diffs = []
        self_paths = set(self._fingerprints.keys())
        other_paths = set(other._fingerprints.keys())

        # 检测新增和修改 / Detect created and modified
        for path in other_paths:
            if path not in self_paths:
                # 新创建的文件 / Newly created file
                diffs.append(FingerprintDiff(
                    diff_type=DiffType.CREATED,
                    path=path,
                    new_fingerprint=other.get(path),
                ))
            else:
                # 检查是否有修改 / Check for modifications
                old_fp = self.get(path)
                new_fp = other.get(path)
                if old_fp and new_fp and old_fp.hash != new_fp.hash:
                    diffs.append(FingerprintDiff(
                        diff_type=DiffType.MODIFIED,
                        path=path,
                        old_fingerprint=old_fp,
                        new_fingerprint=new_fp,
                    ))

        # 检测删除 / Detect deletions
        for path in self_paths:
            if path not in other_paths:
                diffs.append(FingerprintDiff(
                    diff_type=DiffType.DELETED,
                    path=path,
                    old_fingerprint=self.get(path),
                ))

        # 尝试检测重命名 / Try to detect renames
        deleted_paths = {d.path: d for d in diffs if d.diff_type == DiffType.DELETED}
        created_paths = {d.path: d for d in diffs if d.diff_type == DiffType.CREATED}

        rename_candidates = []
        for del_path, del_diff in deleted_paths.items():
            for cre_path, cre_diff in created_paths.items():
                if del_diff.old_fingerprint and cre_diff.new_fingerprint:
                    if del_diff.old_fingerprint.hash == cre_diff.new_fingerprint.hash:
                        rename_candidates.append((del_path, cre_path, del_diff, cre_diff))

        # 处理重命名 / Process renames
        used_deleted = set()
        used_created = set()
        for old_path, new_path, del_diff, cre_diff in rename_candidates:
            if old_path not in used_deleted and new_path not in used_created:
                diffs.append(FingerprintDiff(
                    diff_type=DiffType.RENAMED,
                    path=new_path,
                    old_fingerprint=del_diff.old_fingerprint,
                    new_fingerprint=cre_diff.new_fingerprint,
                    old_path=old_path,
                ))
                used_deleted.add(old_path)
                used_created.add(new_path)

        # 移除已识别为重命名的创建和删除 / Remove renames from created/deleted
        diffs = [d for d in diffs if not (
            (d.diff_type == DiffType.DELETED and d.path in used_deleted) or
            (d.diff_type == DiffType.CREATED and d.path in used_created)
        )]

        return diffs
