"""
FilePulse TUI仪表盘模块 / FilePulse TUI Dashboard Module

使用纯终端字符绘制的实时仪表盘，展示同步状态、变更日志、
进度条和统计面板，支持ANSI彩色输出和键盘快捷键。
Pure terminal character-based real-time dashboard showing sync status,
change log, progress bar, and statistics panel with ANSI color support
and keyboard shortcuts.
"""

import os
import sys
import time
import threading
import select
import logging
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime

from .utils import (
    Color, colored, success, error, warning, info, dim, bold, header,
    draw_progress_bar, draw_table, get_terminal_size,
    clear_line, move_cursor_up, hide_cursor, show_cursor,
    format_size, format_time, format_duration, strip_ansi
)

# 模块日志 / Module logger
logger = logging.getLogger("filepulse.dashboard")


# ============================================================
# 日志条目 / Log Entry
# ============================================================

class LogEntry:
    """
    仪表盘日志条目 / Dashboard log entry

    Attributes:
        message: 日志消息 / Log message
        level: 日志级别 / Log level
        timestamp: 时间戳 / Timestamp
        color: 颜色代码 / Color code
    """
    def __init__(
        self,
        message: str,
        level: str = "info",
        timestamp: Optional[float] = None,
        color: str = "",
    ):
        self.message = message
        self.level = level
        self.timestamp = timestamp or time.time()
        self.color = color or self._level_color(level)

    @staticmethod
    def _level_color(level: str) -> str:
        """获取级别对应颜色 / Get color for level"""
        colors = {
            "info": Color.BRIGHT_BLUE,
            "success": Color.BRIGHT_GREEN,
            "warning": Color.BRIGHT_YELLOW,
            "error": Color.BRIGHT_RED,
            "debug": Color.GRAY,
        }
        return colors.get(level.lower(), Color.RESET)

    def format(self) -> str:
        """格式化日志条目 / Format log entry"""
        ts = datetime.fromtimestamp(self.timestamp).strftime("%H:%M:%S")
        level_tag = self.level.upper().ljust(7)
        return f"{dim(ts)} {colored(level_tag, self.color)} {self.message}"


# ============================================================
# 仪表盘 / Dashboard
# ============================================================

class Dashboard:
    """
    TUI仪表盘 / TUI Dashboard

    实时展示同步状态的终端仪表盘，使用纯字符绘制，不依赖任何外部库。
    Real-time terminal dashboard showing sync status, drawn with pure
    characters, no external dependencies.
    """

    # 默认刷新间隔 / Default refresh interval
    DEFAULT_REFRESH_RATE = 0.5

    # 最大日志行数 / Max log lines
    DEFAULT_MAX_LOG_LINES = 15

    def __init__(
        self,
        refresh_rate: float = DEFAULT_REFRESH_RATE,
        max_log_lines: int = DEFAULT_MAX_LOG_LINES,
        enabled: bool = True,
    ):
        """
        初始化仪表盘 / Initialize dashboard

        Args:
            refresh_rate: 刷新频率（秒）/ Refresh rate in seconds
            max_log_lines: 最大日志行数 / Max log lines
            enabled: 是否启用 / Whether enabled
        """
        self._refresh_rate = max(0.1, refresh_rate)
        self._max_log_lines = max(20, max_log_lines)
        self._enabled = enabled

        # 日志缓冲 / Log buffer
        self._logs: List[LogEntry] = []

        # 统计数据 / Statistics data
        self._stats = {
            "total": 0,
            "synced": 0,
            "pending": 0,
            "conflicts": 0,
            "skipped": 0,
            "errors": 0,
            "bytes_transferred": 0,
        }

        # 进度数据 / Progress data
        self._progress_current = 0
        self._progress_total = 0
        self._progress_path = ""

        # 状态 / State
        self._status = "idle"  # idle, scanning, syncing, paused, done
        self._status_message = "就绪 / Ready"

        # 运行控制 / Run control
        self._running = False
        self._paused = False
        self._lock = threading.Lock()

        # 终端尺寸缓存 / Terminal size cache
        self._term_width, self._term_height = get_terminal_size()

        # 仪表盘行数（用于清除）/ Dashboard line count (for clearing)
        self._display_lines = 0

        # 键盘输入线程 / Keyboard input thread
        self._input_thread: Optional[threading.Thread] = None

    @property
    def enabled(self) -> bool:
        """是否启用 / Whether enabled"""
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        """设置启用状态 / Set enabled state"""
        self._enabled = value

    @property
    def is_running(self) -> bool:
        """是否正在运行 / Whether running"""
        return self._running

    @property
    def is_paused(self) -> bool:
        """是否暂停 / Whether paused"""
        return self._paused

    def add_log(self, message: str, level: str = "info") -> None:
        """
        添加日志条目 / Add log entry

        Args:
            message: 日志消息 / Log message
            level: 日志级别 / Log level
        """
        with self._lock:
            entry = LogEntry(message, level)
            self._logs.append(entry)

            # 限制日志数量 / Limit log count
            if len(self._logs) > self._max_log_lines * 2:
                self._logs = self._logs[-self._max_log_lines:]

    def update_stats(self, stats: Dict[str, Any]) -> None:
        """
        更新统计数据 / Update statistics

        Args:
            stats: 统计字典 / Statistics dictionary
        """
        with self._lock:
            self._stats.update(stats)

    def update_progress(self, current: int, total: int, path: str = "") -> None:
        """
        更新进度 / Update progress

        Args:
            current: 当前进度 / Current progress
            total: 总数 / Total
            path: 当前文件路径 / Current file path
        """
        with self._lock:
            self._progress_current = current
            self._progress_total = total
            self._progress_path = path

    def set_status(self, status: str, message: str = "") -> None:
        """
        设置状态 / Set status

        Args:
            status: 状态标识 / Status identifier
            message: 状态消息 / Status message
        """
        with self._lock:
            self._status = status
            if message:
                self._status_message = message

    def _clear_display(self) -> None:
        """清除上一次的仪表盘显示 / Clear previous dashboard display"""
        if self._display_lines > 0:
            for _ in range(self._display_lines):
                clear_line()
                if self._display_lines > 1:
                    move_cursor_up(1)
            self._display_lines = 0

    def _draw(self) -> None:
        """绘制仪表盘 / Draw dashboard"""
        with self._lock:
            self._term_width, self._term_height = get_terminal_size()
            width = self._term_width

            lines = []

            # === 标题栏 / Title bar ===
            title = header(" FilePulse - 文件同步仪表盘 / File Sync Dashboard ")
            lines.append(title)
            lines.append(dim("=" * min(width, 60)))

            # === 状态栏 / Status bar ===
            status_colors = {
                "idle": Color.GRAY,
                "scanning": Color.BRIGHT_CYAN,
                "syncing": Color.BRIGHT_GREEN,
                "paused": Color.BRIGHT_YELLOW,
                "done": Color.BRIGHT_GREEN,
                "error": Color.BRIGHT_RED,
            }
            status_color = status_colors.get(self._status, Color.RESET)
            status_text = colored(f" [{self._status.upper()}] ", status_color)
            lines.append(f"状态/Status: {status_text} {self._status_message}")

            # === 进度条 / Progress bar ===
            if self._progress_total > 0:
                progress_text = draw_progress_bar(
                    self._progress_current,
                    self._progress_total,
                    width=min(width - 10, 50),
                    prefix="进度/Progress:",
                )
                lines.append(progress_text)
                if self._progress_path:
                    display_path = self._progress_path
                    if len(display_path) > width - 5:
                        display_path = "..." + display_path[-(width - 8):]
                    lines.append(f"  当前/Current: {dim(display_path)}")
            else:
                lines.append(f"进度/Progress: {dim('等待中... / Waiting...')}")

            lines.append("")

            # === 统计面板 / Statistics panel ===
            stats = self._stats
            stats_lines = [
                f"  总计/Total:     {bold(str(stats['total']))}",
                f"  已同步/Synced:  {success(str(stats['synced']))}",
                f"  待处理/Pending: {info(str(stats['pending']))}",
                f"  冲突/Conflicts: {warning(str(stats['conflicts']))}",
                f"  跳过/Skipped:   {dim(str(stats['skipped']))}",
                f"  错误/Errors:    {error(str(stats['errors']))}",
                f"  传输/Transfer:  {bold(format_size(stats['bytes_transferred']))}",
            ]

            # 两列布局 / Two-column layout
            col_width = min(width // 2 - 2, 35)
            left_col = stats_lines[:4]
            right_col = stats_lines[4:]

            for i in range(max(len(left_col), len(right_col))):
                left = left_col[i] if i < len(left_col) else " " * col_width
                right = right_col[i] if i < len(right_col) else ""
                line = left.ljust(col_width + 4) + right
                lines.append(line)

            lines.append("")

            # === 日志面板 / Log panel ===
            log_header = bold("--- 变更日志 / Change Log ---")
            lines.append(log_header)

            # 显示最近的日志 / Show recent logs
            recent_logs = self._logs[-self._max_log_lines:]
            for entry in recent_logs:
                log_line = entry.format()
                # 截断过长的行 / Truncate long lines
                visible_len = len(strip_ansi(log_line))
                if visible_len > width:
                    log_line = log_line[:width - 3] + "..."
                lines.append(log_line)

            # 填充空行以保持布局稳定 / Fill empty lines for layout stability
            min_log_lines = min(self._max_log_lines, self._term_height - len(lines) - 3)
            while len(lines) < min_log_lines + len(lines) - len(recent_logs):
                lines.append("")

            # === 快捷键提示 / Keyboard shortcut hints ===
            lines.append(dim("-" * min(width, 60)))
            shortcuts = "快捷键/Keys: [Q]退出/Quit  [P]暂停/Pause  [R]刷新/Refresh"
            lines.append(dim(shortcuts))

            # === 渲染 / Render ===
            output = "\n".join(lines)
            self._display_lines = len(lines)

            # 清除旧显示并绘制新内容 / Clear old display and draw new content
            sys.stdout.write("\r\033[K")
            if self._display_lines > 1:
                sys.stdout.write(f"\033[{self._display_lines - 1}A")
            sys.stdout.write(output + "\n")
            sys.stdout.flush()

    def _input_loop(self) -> None:
        """键盘输入循环 / Keyboard input loop"""
        while self._running:
            try:
                # 非阻塞检查输入 / Non-blocking input check
                if sys.stdin in select.select([sys.stdin], [], [], 0.1)[0]:
                    key = sys.stdin.read(1).lower()

                    if key == "q":
                        self.add_log("用户退出 / User quit", "warning")
                        self._running = False
                        break
                    elif key == "p":
                        self._paused = not self._paused
                        if self._paused:
                            self.set_status("paused", "已暂停 / Paused")
                            self.add_log("已暂停 / Paused", "warning")
                        else:
                            self.set_status("syncing", "同步中... / Syncing...")
                            self.add_log("已恢复 / Resumed", "success")
                    elif key == "r":
                        self.add_log("手动刷新 / Manual refresh", "info")
            except (IOError, OSError, ValueError):
                # 输入不可用（例如管道模式）/ Input unavailable (e.g., pipe mode)
                time.sleep(0.5)
                break
            except Exception as e:
                logger.debug(f"Input loop error: {e}")
                break

    def start(self) -> None:
        """
        启动仪表盘（非阻塞）/ Start dashboard (non-blocking)

        在后台线程中运行仪表盘刷新循环。
        Runs the dashboard refresh loop in a background thread.
        """
        if not self._enabled:
            return

        self._running = True
        hide_cursor()

        # 启动输入线程 / Start input thread
        self._input_thread = threading.Thread(target=self._input_loop, daemon=True)
        self._input_thread.start()

        # 主刷新循环 / Main refresh loop
        try:
            while self._running:
                self._draw()
                time.sleep(self._refresh_rate)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        """
        停止仪表盘 / Stop dashboard

        恢复终端状态并显示光标。
        Restores terminal state and shows cursor.
        """
        self._running = False
        show_cursor()

        # 清除仪表盘显示 / Clear dashboard display
        self._clear_display()

        # 等待输入线程结束 / Wait for input thread to finish
        if self._input_thread and self._input_thread.is_alive():
            self._input_thread.join(timeout=1.0)

        logger.debug("Dashboard stopped")

    def render_once(self) -> str:
        """
        渲染一次仪表盘并返回字符串 / Render dashboard once and return string

        用于非交互模式（如日志输出）。
        For non-interactive mode (e.g., log output).

        Returns:
            仪表盘字符串 / Dashboard string
        """
        with self._lock:
            lines = []

            # 标题 / Title
            lines.append(header(" FilePulse 同步报告 / Sync Report "))
            lines.append("")

            # 状态 / Status
            status_colors = {
                "idle": Color.GRAY,
                "scanning": Color.BRIGHT_CYAN,
                "syncing": Color.BRIGHT_GREEN,
                "paused": Color.BRIGHT_YELLOW,
                "done": Color.BRIGHT_GREEN,
                "error": Color.BRIGHT_RED,
            }
            status_color = status_colors.get(self._status, Color.RESET)
            lines.append(f"状态/Status: {colored(self._status.upper(), status_color)} - {self._status_message}")

            # 统计 / Statistics
            stats = self._stats
            headers = ["指标/Metric", "值/Value"]
            rows = [
                ["总计/Total", str(stats["total"])],
                ["已同步/Synced", str(stats["synced"])],
                ["冲突/Conflicts", str(stats["conflicts"])],
                ["跳过/Skipped", str(stats["skipped"])],
                ["错误/Errors", str(stats["errors"])],
                ["传输/Transferred", format_size(stats["bytes_transferred"])],
            ]
            lines.append(draw_table(headers, rows, title="统计/Statistics"))

            # 日志 / Logs
            if self._logs:
                lines.append("")
                lines.append(bold("变更日志 / Change Log:"))
                for entry in self._logs[-20:]:
                    lines.append(f"  {entry.format()}")

            return "\n".join(lines)

    def reset(self) -> None:
        """重置仪表盘状态 / Reset dashboard state"""
        with self._lock:
            self._logs.clear()
            self._stats = {
                "total": 0,
                "synced": 0,
                "pending": 0,
                "conflicts": 0,
                "skipped": 0,
                "errors": 0,
                "bytes_transferred": 0,
            }
            self._progress_current = 0
            self._progress_total = 0
            self._progress_path = ""
            self._status = "idle"
            self._status_message = "就绪 / Ready"
