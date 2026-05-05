"""
FilePulse CLI入口模块 / FilePulse CLI Entry Module

使用argparse实现完整的命令行接口，支持watch、sync、status、
config、history等子命令和全局参数。
Implements complete CLI using argparse, supports watch, sync, status,
config, history subcommands and global parameters.
"""

import os
import sys
import argparse
import logging
import time
from typing import Optional, List

from . import __version__
from .config import Config
from .watcher import FileWatcher, ChangeEvent, ChangeType
from .syncer import FileSyncer, SyncMode
from .rules import RuleEngine, SyncRule, RuleAction
from .conflict import ConflictResolver, ConflictStrategy
from .fingerprint import FileFingerprintEngine, FingerprintDatabase
from .dashboard import Dashboard
from .utils import (
    Color, colored, success, error, warning, info, dim, bold, header,
    setup_logger, draw_table, format_size, format_time, format_duration,
    format_time_absolute, safe_path, ensure_directory
)


# ============================================================
# CLI应用类 / CLI Application Class
# ============================================================

class FilePulseCLI:
    """
    FilePulse命令行应用 / FilePulse CLI Application

    解析命令行参数并执行对应的操作。
    Parses command line arguments and executes corresponding operations.
    """

    def __init__(self):
        """初始化CLI / Initialize CLI"""
        self._logger: Optional[logging.Logger] = None
        self._config: Optional[Config] = None
        self._dashboard: Optional[Dashboard] = None

    def run(self, args: Optional[List[str]] = None) -> int:
        """
        运行CLI / Run CLI

        Args:
            args: 命令行参数（默认使用sys.argv）/ Command line args (default: sys.argv)

        Returns:
            退出码 / Exit code
        """
        parser = self._build_parser()
        parsed = parser.parse_args(args)

        # 处理全局参数 / Handle global parameters
        self._setup_global(parsed)

        # 分发到子命令 / Dispatch to subcommand
        if not hasattr(parsed, "func"):
            parser.print_help()
            return 0

        try:
            return parsed.func(parsed)
        except KeyboardInterrupt:
            print(f"\n{warning('操作已取消 / Operation cancelled')}")
            return 130
        except Exception as e:
            if self._logger:
                self._logger.error(f"Unexpected error: {e}", exc_info=True)
            print(f"\n{error(f'错误/Error: {e}')}")
            return 1

    def _build_parser(self) -> argparse.ArgumentParser:
        """
        构建命令行参数解析器 / Build CLI argument parser

        Returns:
            ArgumentParser实例 / ArgumentParser instance
        """
        parser = argparse.ArgumentParser(
            prog="filepulse",
            description="FilePulse - 轻量级本地文件智能变更检测与自动同步引擎\n"
                        "Lightweight local file intelligent change detection & auto sync engine",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
示例/Examples:
  filepulse watch ./src                    监控目录变更 / Watch directory changes
  filepulse sync ./src ./backup            同步目录 / Sync directories
  filepulse sync ./src ./backup --dry-run  预览同步 / Preview sync
  filepulse status                         显示状态 / Show status
  filepulse config generate                生成配置 / Generate config
  filepulse history                        查看历史 / View history
            """,
        )

        parser.add_argument(
            "-v", "--version",
            action="version",
            version=f"FilePulse v{__version__}",
        )

        # 全局参数 / Global parameters
        global_group = parser.add_argument_group("全局选项/Global Options")
        global_group.add_argument(
            "--config", "-c",
            type=str, default=None,
            help="配置文件路径 / Config file path",
        )
        global_group.add_argument(
            "--verbose",
            action="store_true", default=False,
            help="详细输出模式 / Verbose output mode",
        )
        global_group.add_argument(
            "--quiet", "-q",
            action="store_true", default=False,
            help="安静模式（仅输出错误）/ Quiet mode (errors only)",
        )
        global_group.add_argument(
            "--color",
            action="store_true", default=True,
            help="启用彩色输出（默认）/ Enable colored output (default)",
        )
        global_group.add_argument(
            "--no-color",
            action="store_true", default=False,
            help="禁用彩色输出 / Disable colored output",
        )
        global_group.add_argument(
            "--dry-run", "-n",
            action="store_true", default=False,
            help="预览模式，不执行实际操作 / Dry-run mode, no actual changes",
        )

        # 子命令 / Subcommands
        subparsers = parser.add_subparsers(dest="command", help="子命令/Subcommands")

        # === watch 命令 / watch command ===
        watch_parser = subparsers.add_parser(
            "watch",
            help="实时监控目录变更 / Watch directory changes in real-time",
            description="实时监控目录变更并输出变更事件 / Watch directory changes and output change events",
        )
        watch_parser.add_argument(
            "directory",
            type=str, nargs="?", default=".",
            help="要监控的目录（默认当前目录）/ Directory to watch (default: current)",
        )
        watch_parser.add_argument(
            "--interval", "-i",
            type=float, default=2.0,
            help="轮询间隔秒数（默认2.0）/ Polling interval in seconds (default: 2.0)",
        )
        watch_parser.add_argument(
            "--exclude", "-e",
            type=str, nargs="*", default=[],
            help="排除的glob模式 / Exclude glob patterns",
        )
        watch_parser.add_argument(
            "--max-depth", "-d",
            type=int, default=-1,
            help="最大递归深度（-1无限制）/ Max recursion depth (-1 unlimited)",
        )
        watch_parser.add_argument(
            "--snapshot",
            type=str, default=None,
            help="快照文件路径 / Snapshot file path",
        )
        watch_parser.add_argument(
            "--auto-sync",
            action="store_true", default=False,
            help="检测到变更后自动同步 / Auto sync on change detection",
        )
        watch_parser.add_argument(
            "--target",
            type=str, default=None,
            help="自动同步目标目录 / Auto sync target directory",
        )
        watch_parser.set_defaults(func=self._cmd_watch)

        # === sync 命令 / sync command ===
        sync_parser = subparsers.add_parser(
            "sync",
            help="执行文件同步 / Execute file sync",
            description="在两个目录之间同步文件 / Sync files between two directories",
        )
        sync_parser.add_argument(
            "source",
            type=str,
            help="源目录 / Source directory",
        )
        sync_parser.add_argument(
            "target",
            type=str,
            help="目标目录 / Target directory",
        )
        sync_parser.add_argument(
            "--mode", "-m",
            type=str, default="source_to_target",
            choices=["bidirectional", "source_to_target", "target_to_source"],
            help="同步模式（默认source_to_target）/ Sync mode (default: source_to_target)",
        )
        sync_parser.add_argument(
            "--strategy", "-s",
            type=str, default=None,
            choices=["newer_wins", "source_wins", "target_wins", "ask", "skip", "rename"],
            help="冲突解决策略 / Conflict resolution strategy",
        )
        sync_parser.add_argument(
            "--exclude", "-e",
            type=str, nargs="*", default=[],
            help="排除的glob模式 / Exclude glob patterns",
        )
        sync_parser.add_argument(
            "--no-delete",
            action="store_true", default=False,
            help="不删除目标端多余文件 / Don't delete extra files on target",
        )
        sync_parser.add_argument(
            "--verify",
            action="store_true", default=True,
            help="同步后验证文件内容（默认）/ Verify file content after sync (default)",
        )
        sync_parser.add_argument(
            "--no-verify",
            action="store_true", default=False,
            help="跳过同步后验证 / Skip post-sync verification",
        )
        sync_parser.set_defaults(func=self._cmd_sync)

        # === status 命令 / status command ===
        status_parser = subparsers.add_parser(
            "status",
            help="显示同步状态摘要 / Show sync status summary",
            description="显示目录的同步状态摘要 / Show sync status summary for directories",
        )
        status_parser.add_argument(
            "directory",
            type=str, nargs="?", default=".",
            help="目录路径（默认当前目录）/ Directory path (default: current)",
        )
        status_parser.add_argument(
            "--snapshot",
            type=str, default=None,
            help="对比的快照文件 / Snapshot file to compare",
        )
        status_parser.add_argument(
            "--json",
            action="store_true", default=False,
            help="JSON格式输出 / Output in JSON format",
        )
        status_parser.set_defaults(func=self._cmd_status)

        # === config 命令 / config command ===
        config_parser = subparsers.add_parser(
            "config",
            help="管理配置文件 / Manage configuration",
            description="生成、验证和查看配置文件 / Generate, validate and view config files",
        )
        config_sub = config_parser.add_subparsers(dest="config_command")

        # config generate
        gen_parser = config_sub.add_parser(
            "generate",
            help="生成默认配置文件 / Generate default config file",
        )
        gen_parser.add_argument(
            "path",
            type=str, nargs="?", default="filepulse.json",
            help="配置文件路径（默认filepulse.json）/ Config file path",
        )
        gen_parser.set_defaults(func=self._cmd_config_generate)

        # config validate
        val_parser = config_sub.add_parser(
            "validate",
            help="验证配置文件 / Validate config file",
        )
        val_parser.add_argument(
            "path",
            type=str, nargs="?", default="filepulse.json",
            help="配置文件路径 / Config file path",
        )
        val_parser.set_defaults(func=self._cmd_config_validate)

        # config show
        show_parser = config_sub.add_parser(
            "show",
            help="显示当前配置 / Show current configuration",
        )
        show_parser.set_defaults(func=self._cmd_config_show)

        # === history 命令 / history command ===
        history_parser = subparsers.add_parser(
            "history",
            help="显示同步历史记录 / Show sync history",
            description="显示文件同步的历史记录 / Show file sync history records",
        )
        history_parser.add_argument(
            "--count", "-n",
            type=int, default=10,
            help="显示最近N条记录（默认10）/ Show last N records (default: 10)",
        )
        history_parser.add_argument(
            "--json",
            action="store_true", default=False,
            help="JSON格式输出 / Output in JSON format",
        )
        history_parser.add_argument(
            "--clear",
            action="store_true", default=False,
            help="清空历史记录 / Clear history",
        )
        history_parser.set_defaults(func=self._cmd_history)

        return parser

    def _setup_global(self, args: argparse.Namespace) -> None:
        """
        设置全局配置 / Setup global configuration

        Args:
            args: 解析后的参数 / Parsed arguments
        """
        # 颜色设置 / Color settings
        if args.no_color or not sys.stdout.isatty():
            Color.disable()
        else:
            Color.enable()

        # 加载配置文件 / Load config file
        self._config = Config()
        if args.config:
            try:
                self._config = Config.load(args.config)
            except FileNotFoundError:
                print(warning(f"配置文件未找到，使用默认配置 / Config file not found, using defaults"))
            except Exception as e:
                print(warning(f"加载配置失败: {e} / Failed to load config: {e}"))
        elif os.path.exists("filepulse.json"):
            try:
                self._config = Config.load("filepulse.json")
            except Exception:
                pass

        # 设置日志 / Setup logging
        log_file = self._config.get("logging.file", "")
        self._logger = setup_logger(
            verbose=args.verbose,
            quiet=args.quiet,
            log_file=log_file if log_file else None,
        )

    # ============================================================
    # 子命令实现 / Subcommand Implementations
    # ============================================================

    def _cmd_watch(self, args: argparse.Namespace) -> int:
        """
        watch子命令：实时监控目录变更
        watch subcommand: watch directory changes in real-time

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        directory = safe_path(args.directory)

        if not os.path.isdir(directory):
            print(error(f"目录不存在: {directory} / Directory not found"))
            return 1

        # 构建规则引擎 / Build rule engine
        rule_engine = RuleEngine()
        if args.exclude:
            rule_engine.add_rule(SyncRule.create_exclude(
                name="cli_excludes",
                patterns=args.exclude,
                priority=500,
            ))

        # 加载快照（如果有）/ Load snapshot if available
        watcher = FileWatcher(
            directory=directory,
            interval=args.interval,
            exclude_patterns=args.exclude,
            max_depth=args.max_depth,
            rule_engine=rule_engine,
        )

        if args.snapshot and os.path.exists(args.snapshot):
            watcher.load_snapshot_from_file(args.snapshot)
            print(info(f"已加载快照: {args.snapshot} / Snapshot loaded"))

        # 创建仪表盘 / Create dashboard
        self._dashboard = Dashboard(
            refresh_rate=max(0.5, args.interval * 0.5),
            enabled=not args.quiet and sys.stdout.isatty(),
        )

        # 自动同步目标 / Auto sync target
        syncer = None
        if args.auto_sync and args.target:
            target = safe_path(args.target)
            if not os.path.isdir(target):
                os.makedirs(target, exist_ok=True)

            syncer = FileSyncer(
                source_dir=directory,
                target_dir=target,
                mode=SyncMode.SOURCE_TO_TARGET,
                config=self._config,
                rule_engine=rule_engine,
            )

        # 事件回调 / Event callback
        def on_change(event: ChangeEvent) -> None:
            """变更事件处理 / Change event handler"""
            if self._dashboard:
                icons = {
                    ChangeType.CREATED: ("+", "success"),
                    ChangeType.MODIFIED: ("~", "warning"),
                    ChangeType.DELETED: ("-", "error"),
                    ChangeType.RENAMED: (">", "info"),
                }
                icon, level = icons.get(event.change_type, ("?", "info"))

                if event.change_type == ChangeType.RENAMED:
                    msg = f"{icon} {event.old_path} -> {event.path}"
                else:
                    msg = f"{icon} {event.path}"

                self._dashboard.add_log(msg, level)

                # 更新统计 / Update stats
                stats = self._dashboard._stats
                stats["total"] += 1
                if event.change_type == ChangeType.CREATED:
                    stats["pending"] += 1
                elif event.change_type == ChangeType.MODIFIED:
                    stats["pending"] += 1
                elif event.change_type == ChangeType.DELETED:
                    stats["pending"] += 1

            # 自动同步 / Auto sync
            if syncer and args.auto_sync:
                try:
                    syncer.sync()
                except Exception as e:
                    if self._logger:
                        self._logger.error(f"Auto sync error: {e}")

        watcher.on_change(on_change)

        # 显示启动信息 / Show startup info
        print(header(f" FilePulse Watch - 监控目录 / Watching Directory "))
        print(f"  目录/Directory: {bold(directory)}")
        print(f"  间隔/Interval:  {args.interval}s")
        print(f"  深度/Depth:     {'无限制/Unlimited' if args.max_depth < 0 else args.max_depth}")
        if args.exclude:
            print(f"  排除/Exclude:   {', '.join(args.exclude)}")
        if args.auto_sync and args.target:
            print(f"  自动同步/Auto:  {args.target}")
        print(f"\n{dim('按 Ctrl+C 停止 / Press Ctrl+C to stop')}\n")

        if self._dashboard and self._dashboard.enabled:
            self._dashboard.set_status("scanning", "监控中... / Watching...")
            self._dashboard.start()
        else:
            # 简单模式输出 / Simple mode output
            try:
                watcher.start()
            except KeyboardInterrupt:
                pass

        # 保存快照 / Save snapshot
        if args.snapshot:
            watcher.save_snapshot(args.snapshot)
            print(info(f"快照已保存: {args.snapshot} / Snapshot saved"))

        # 显示统计 / Show statistics
        summary = watcher.get_event_summary()
        print(f"\n{header(' 监控统计 / Watch Statistics ')}")
        print(f"  扫描次数/Scans:     {summary['scans']}")
        print(f"  总事件/Events:      {summary['total_events']}")
        print(f"  创建/Created:       {summary['created']}")
        print(f"  修改/Modified:      {summary['modified']}")
        print(f"  删除/Deleted:       {summary['deleted']}")
        print(f"  重命名/Renamed:     {summary['renamed']}")
        print(f"  跟踪文件/Tracked:   {summary['files_tracked']}")

        return 0

    def _cmd_sync(self, args: argparse.Namespace) -> int:
        """
        sync子命令：执行文件同步
        sync subcommand: execute file sync

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        source = safe_path(args.source)
        target = safe_path(args.target)

        # 验证源目录 / Verify source directory
        if not os.path.isdir(source):
            print(error(f"源目录不存在: {source} / Source directory not found"))
            return 1

        # 构建规则引擎 / Build rule engine
        rule_engine = RuleEngine()
        if args.exclude:
            rule_engine.add_rule(SyncRule.create_exclude(
                name="cli_excludes",
                patterns=args.exclude,
                priority=500,
            ))

        # 加载配置中的规则 / Load rules from config
        if self._config:
            rule_engine.load_rules_from_config(self._config.to_dict())

        # 冲突策略 / Conflict strategy
        strategy = ConflictStrategy.NEWER_WINS
        if args.strategy:
            strategy = ConflictStrategy(args.strategy)
        elif self._config:
            config_strategy = self._config.get("sync.conflict_strategy")
            if config_strategy:
                try:
                    strategy = ConflictStrategy(config_strategy)
                except ValueError:
                    pass

        conflict_resolver = ConflictResolver(strategy)

        # 同步模式 / Sync mode
        mode = SyncMode(args.mode)

        # 创建同步器 / Create syncer
        syncer = FileSyncer(
            source_dir=source,
            target_dir=target,
            mode=mode,
            config=self._config,
            rule_engine=rule_engine,
            conflict_resolver=conflict_resolver,
        )

        # Dry-run模式 / Dry-run mode
        if args.dry_run:
            syncer.dry_run = True

        # 不删除多余文件 / Don't delete orphan files
        if args.no_delete:
            self._config.set("sync.delete_orphan", False)

        # 显示同步信息 / Show sync info
        print(header(f" FilePulse Sync - 文件同步 / File Sync "))
        print(f"  源/Source:      {bold(source)}")
        print(f"  目标/Target:    {bold(target)}")
        print(f"  模式/Mode:      {args.mode}")
        print(f"  策略/Strategy:  {strategy.value}")
        if args.dry_run:
            print(f"  {warning('[DRY-RUN] 预览模式，不会执行实际操作 / Preview mode')}")
        print()

        # 进度回调 / Progress callback
        def on_progress(current: int, total: int, path: str) -> None:
            """进度回调 / Progress callback"""
            if not args.quiet:
                if total > 0:
                    pct = current / total * 100
                    sys.stdout.write(f"\r  进度/Progress: [{pct:5.1f}%] {current}/{total} {dim(path)}")
                    sys.stdout.flush()

        syncer.on_progress(on_progress)

        # 执行同步 / Execute sync
        stats = syncer.sync()

        # 清除进度行 / Clear progress line
        if not args.quiet:
            sys.stdout.write("\r" + " " * 80 + "\r")
            sys.stdout.flush()

        # 显示结果 / Show results
        print(f"\n{header(' 同步完成 / Sync Complete ')}")
        result_headers = ["指标/Metric", "值/Value"]
        result_rows = [
            ["总文件/Total Files", str(stats.total_files)],
            ["已复制/Copied", success(str(stats.copied))],
            ["已删除/Deleted", str(stats.deleted)],
            ["已跳过/Skipped", str(stats.skipped)],
            ["冲突/Conflicts", warning(str(stats.conflicts))],
            ["错误/Errors", error(str(stats.errors))],
            ["传输量/Transferred", format_size(stats.bytes_transferred)],
            ["耗时/Duration", format_duration(stats.duration)],
        ]
        print(draw_table(result_headers, result_rows))

        # 冲突报告 / Conflict report
        if conflict_resolver.conflict_count > 0:
            print()
            print(conflict_resolver.format_report_text())

        return 1 if stats.errors > 0 else 0

    def _cmd_status(self, args: argparse.Namespace) -> int:
        """
        status子命令：显示同步状态
        status subcommand: show sync status

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        directory = safe_path(args.directory)

        if not os.path.isdir(directory):
            print(error(f"目录不存在: {directory} / Directory not found"))
            return 1

        # 计算当前指纹 / Compute current fingerprints
        print(info(f"正在扫描目录... / Scanning directory: {directory}"))

        fp_engine = FileFingerprintEngine()
        fingerprints = fp_engine.compute_fingerprint_for_directory(
            directory,
            callback=lambda c, t, p: None,  # 静默进度 / Silent progress
        )

        # 统计信息 / Statistics
        total_files = len(fingerprints)
        total_size = sum(fp.metadata.size for fp in fingerprints.values())
        file_types: dict = {}

        for fp in fingerprints.values():
            _, ext = os.path.splitext(fp.path)
            ext = ext.lower() or "(无扩展名/no ext)"
            file_types[ext] = file_types.get(ext, 0) + 1

        # 对比快照 / Compare with snapshot
        changes = []
        if args.snapshot and os.path.exists(args.snapshot):
            old_db = FingerprintDatabase()
            old_db.load(args.snapshot)
            new_db = FingerprintDatabase()
            for fp in fingerprints.values():
                new_db.add(fp)

            diffs = old_db.compare(new_db)
            for diff in diffs:
                changes.append({
                    "type": diff.diff_type.value,
                    "path": diff.path,
                    "old_path": diff.old_path,
                })

        # JSON输出 / JSON output
        if args.json:
            import json
            output = {
                "directory": directory,
                "total_files": total_files,
                "total_size": total_size,
                "file_types": file_types,
                "changes": changes,
            }
            print(json.dumps(output, indent=2, ensure_ascii=False))
            return 0

        # 表格输出 / Table output
        print(f"\n{header(' 目录状态 / Directory Status ')}")
        print(f"  目录/Directory:  {bold(directory)}")
        print(f"  文件数/Files:    {total_files}")
        print(f"  总大小/Size:     {format_size(total_size)}")

        # 文件类型统计 / File type statistics
        if file_types:
            print(f"\n{bold('文件类型统计 / File Type Statistics:')}")
            type_headers = ["扩展名/Extension", "数量/Count"]
            type_rows = sorted(
                [[ext, str(count)] for ext, count in file_types.items()],
                key=lambda x: x[1], reverse=True,
            )
            print(draw_table(type_headers, type_rows))

        # 变更列表 / Change list
        if changes:
            print(f"\n{bold('变更列表 / Changes:')}")

            change_icons = {
                "created": success("+"),
                "modified": warning("~"),
                "deleted": error("-"),
                "renamed": info(">"),
            }

            change_headers = ["操作/Action", "路径/Path"]
            change_rows = []
            for c in changes:
                icon = change_icons.get(c["type"], "?")
                path = c["path"]
                if c["type"] == "renamed" and c.get("old_path"):
                    path = f"{c['old_path']} -> {c['path']}"
                change_rows.append([icon, path])
            print(draw_table(change_headers, change_rows))
        elif args.snapshot:
            print(f"\n{success('无变更 / No changes')}")

        return 0

    def _cmd_config_generate(self, args: argparse.Namespace) -> int:
        """
        config generate子命令：生成默认配置文件
        config generate subcommand: generate default config file

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        path = args.path

        if os.path.exists(path):
            print(warning(f"配置文件已存在: {path} / Config file already exists"))
            try:
                choice = input("是否覆盖? / Overwrite? [y/N]: ").strip().lower()
                if choice != "y":
                    print("已取消 / Cancelled")
                    return 0
            except (EOFError, KeyboardInterrupt):
                print("\n已取消 / Cancelled")
                return 0

        Config.generate_default(path)
        print(success(f"配置文件已生成: {path} / Config file generated"))
        return 0

    def _cmd_config_validate(self, args: argparse.Namespace) -> int:
        """
        config validate子命令：验证配置文件
        config validate subcommand: validate config file

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        path = args.path

        if not os.path.exists(path):
            print(error(f"配置文件不存在: {path} / Config file not found"))
            return 1

        try:
            config = Config.load(path)
            errors = config.validate()

            if errors:
                print(error(f"配置验证失败 / Config validation failed:"))
                for err in errors:
                    print(f"  - {err}")
                return 1
            else:
                print(success(f"配置验证通过 / Config validation passed: {path}"))
                print(f"\n{header(' 当前配置 / Current Configuration ')}")
                print(f"  同步模式/Sync Mode:       {config.get('sync.mode')}")
                print(f"  冲突策略/Strategy:       {config.get('sync.conflict_strategy')}")
                print(f"  删除孤立/Delete Orphan:  {config.get('sync.delete_orphan')}")
                print(f"  轮询间隔/Interval:       {config.get('watch.interval')}s")
                print(f"  日志级别/Log Level:      {config.get('logging.level')}")
                return 0

        except Exception as e:
            print(error(f"加载配置失败: {e} / Failed to load config"))
            return 1

    def _cmd_config_show(self, args: argparse.Namespace) -> int:
        """
        config show子命令：显示当前配置
        config show subcommand: show current configuration

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        import json

        config = self._config or Config()
        print(header(" 当前配置 / Current Configuration "))
        print(json.dumps(config.to_dict(), indent=2, ensure_ascii=False))
        return 0

    def _cmd_history(self, args: argparse.Namespace) -> int:
        """
        history子命令：显示同步历史
        history subcommand: show sync history

        Args:
            args: 命令参数 / Command arguments

        Returns:
            退出码 / Exit code
        """
        from .syncer import SyncHistory

        # 查找历史文件 / Find history file
        history_paths = [
            self._config.get("sync.history_path") if self._config else None,
            ".filepulse_history.json",
            os.path.expanduser("~/.filepulse_history.json"),
        ]

        history = None
        for path in history_paths:
            if path and os.path.exists(path):
                history = SyncHistory(path)
                break

        # 清空历史 / Clear history
        if args.clear:
            if history:
                history.clear()
                print(success("历史记录已清空 / History cleared"))
            else:
                print(warning("没有找到历史记录文件 / No history file found"))
            return 0

        if not history or history.count == 0:
            print(info("没有同步历史记录 / No sync history"))
            return 0

        entries = history.get_recent(args.count)

        # JSON输出 / JSON output
        if args.json:
            import json
            output = [e.to_dict() for e in entries]
            print(json.dumps(output, indent=2, ensure_ascii=False))
            return 0

        # 表格输出 / Table output
        print(header(f" 同步历史 / Sync History (最近 {len(entries)} 条 / last {len(entries)}) "))

        headers = ["时间/Time", "源/Source", "目标/Target", "模式/Mode", "统计/Stats"]
        rows = []
        for entry in entries:
            ts = format_time_absolute(entry.timestamp)
            stats = entry.stats
            stats_str = f"复制/Copied:{stats.copied} 冲突/Conflicts:{stats.conflicts}" if stats else "N/A"
            rows.append([
                ts,
                entry.source_dir or "-",
                entry.target_dir or "-",
                entry.mode or "-",
                stats_str,
            ])

        print(draw_table(headers, rows))
        return 0


# ============================================================
# 入口函数 / Entry Point
# ============================================================

def main(args: Optional[List[str]] = None) -> int:
    """
    CLI入口函数 / CLI entry point function

    Args:
        args: 命令行参数 / Command line arguments

    Returns:
        退出码 / Exit code
    """
    cli = FilePulseCLI()
    return cli.run(args)


if __name__ == "__main__":
    sys.exit(main())
