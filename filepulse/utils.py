"""
FilePulse 工具函数模块 / FilePulse Utility Functions Module

提供通用的辅助函数，包括文件大小格式化、时间格式化、
ANSI颜色工具、进度条绘制、表格绘制和日志工具等。
Provides common utility functions including file size formatting,
time formatting, ANSI color tools, progress bar rendering,
table drawing, and logging utilities.
"""

import os
import sys
import time
import math
import logging
import fnmatch
import platform
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple

# ============================================================
# ANSI 颜色工具 / ANSI Color Utilities
# ============================================================

# ANSI颜色代码常量 / ANSI color code constants
class Color:
    """ANSI终端颜色代码 / ANSI terminal color codes"""

    # 重置 / Reset
    RESET = "\033[0m"

    # 前景色 / Foreground colors
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    GRAY = "\033[90m"

    # 亮色 / Bright colors
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    # 背景色 / Background colors
    BG_BLACK = "\033[40m"
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"
    BG_MAGENTA = "\033[45m"
    BG_CYAN = "\033[46m"
    BG_WHITE = "\033[47m"

    # 样式 / Styles
    BOLD = "\033[1m"
    DIM = "\033[2m"
    UNDERLINE = "\033[4m"
    BLINK = "\033[5m"
    REVERSE = "\033[7m"

    # 全局颜色开关 / Global color toggle
    _enabled = True

    @classmethod
    def enable(cls) -> None:
        """启用彩色输出 / Enable colored output"""
        cls._enabled = True

    @classmethod
    def disable(cls) -> None:
        """禁用彩色输出 / Disable colored output"""
        cls._enabled = False

    @classmethod
    def is_enabled(cls) -> bool:
        """检查彩色输出是否启用 / Check if colored output is enabled"""
        return cls._enabled

    @classmethod
    def wrap(cls, text: str, color: str) -> str:
        """
        用指定颜色包裹文本 / Wrap text with specified color

        Args:
            text: 要包裹的文本 / Text to wrap
            color: ANSI颜色代码 / ANSI color code

        Returns:
            带颜色代码的文本 / Text with color codes
        """
        if not cls._enabled:
            return text
        return f"{color}{text}{cls.RESET}"

    @classmethod
    def supports_color(cls) -> bool:
        """
        检测终端是否支持颜色 / Detect if terminal supports colors

        Returns:
            终端是否支持颜色 / Whether terminal supports colors
        """
        # 如果颜色被显式禁用 / If color is explicitly disabled
        if not cls._enabled:
            return False

        # Windows 10+ 支持 ANSI 颜色 / Windows 10+ supports ANSI colors
        if platform.system() == "Windows":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                return kernel32.GetConsoleMode(kernel32.GetStdHandle(-11)) & 0x0004
            except Exception:
                return os.environ.get("ANSICON") is not None or os.environ.get("WT_SESSION") is not None

        # Unix-like 系统：检查是否为TTY / Unix-like: check if TTY
        if hasattr(sys.stdout, "isatty") and sys.stdout.isatty():
            return True

        # 检查环境变量 / Check environment variables
        return os.environ.get("COLORTERM") is not None or os.environ.get("TERM", "").lower() in (
            "xterm", "xterm-256color", "screen", "screen-256color",
            "tmux", "tmux-256color", "vt100", "ansi"
        )


# 快捷颜色函数 / Shortcut color functions
def colored(text: str, color: str) -> str:
    """
    用指定颜色包裹文本（快捷函数） / Wrap text with color (shortcut function)

    Args:
        text: 要着色的文本 / Text to colorize
        color: ANSI颜色代码 / ANSI color code

    Returns:
        着色后的文本 / Colorized text
    """
    return Color.wrap(text, color)


def success(text: str) -> str:
    """绿色成功文本 / Green success text"""
    return Color.wrap(text, Color.BRIGHT_GREEN)


def error(text: str) -> str:
    """红色错误文本 / Red error text"""
    return Color.wrap(text, Color.BRIGHT_RED)


def warning(text: str) -> str:
    """黄色警告文本 / Yellow warning text"""
    return Color.wrap(text, Color.BRIGHT_YELLOW)


def info(text: str) -> str:
    """蓝色信息文本 / Blue info text"""
    return Color.wrap(text, Color.BRIGHT_BLUE)


def dim(text: str) -> str:
    """灰色暗淡文本 / Gray dim text"""
    return Color.wrap(text, Color.GRAY)


def bold(text: str) -> str:
    """粗体文本 / Bold text"""
    return Color.wrap(text, Color.BOLD)


def header(text: str) -> str:
    """标题文本（粗体青色）/ Header text (bold cyan)"""
    return Color.wrap(text, Color.BOLD + Color.CYAN)


# ============================================================
# 文件大小格式化 / File Size Formatting
# ============================================================

def format_size(size_bytes: int) -> str:
    """
    格式化文件大小为人类可读格式 / Format file size to human-readable format

    Args:
        size_bytes: 文件大小（字节）/ File size in bytes

    Returns:
        格式化后的字符串，如 "1.5 MB" / Formatted string like "1.5 MB"
    """
    if size_bytes < 0:
        return "0 B"

    # 大小单位 / Size units
    units = ["B", "KB", "MB", "GB", "TB", "PB"]

    # 特殊情况：0字节 / Special case: 0 bytes
    if size_bytes == 0:
        return "0 B"

    # 计算合适的单位 / Calculate appropriate unit
    exponent = min(
        int(math.floor(math.log(size_bytes, 1024))),
        len(units) - 1
    )
    unit = units[exponent]
    value = size_bytes / (1024 ** exponent)

    # 根据大小选择小数位数 / Choose decimal places based on size
    if exponent == 0:
        return f"{int(value)} {unit}"
    elif value < 10:
        return f"{value:.2f} {unit}"
    elif value < 100:
        return f"{value:.1f} {unit}"
    else:
        return f"{int(value)} {unit}"


def parse_size(size_str: str) -> int:
    """
    解析人类可读的文件大小字符串为字节数
    Parse human-readable file size string to bytes

    Args:
        size_str: 大小字符串，如 "1.5 MB", "512KB", "100" / Size string

    Returns:
        字节数 / Number of bytes

    Raises:
        ValueError: 无法解析的格式 / Unparseable format
    """
    size_str = size_str.strip().upper()

    # 单位映射 / Unit mapping
    units = {
        "B": 1,
        "KB": 1024,
        "MB": 1024 ** 2,
        "GB": 1024 ** 3,
        "TB": 1024 ** 4,
        "PB": 1024 ** 5,
    }

    # 纯数字 / Pure number
    if size_str.isdigit():
        return int(size_str)

    # 解析单位和数值 / Parse unit and value
    for unit_name in sorted(units.keys(), key=len, reverse=True):
        if size_str.endswith(unit_name):
            value_str = size_str[:-len(unit_name)].strip()
            try:
                value = float(value_str)
                return int(value * units[unit_name])
            except ValueError:
                raise ValueError(f"Invalid size format: {size_str}")

    raise ValueError(f"Invalid size format: {size_str}")


# ============================================================
# 时间格式化 / Time Formatting
# ============================================================

def format_time(timestamp: float) -> str:
    """
    格式化时间戳为可读字符串 / Format timestamp to readable string

    Args:
        timestamp: Unix时间戳 / Unix timestamp

    Returns:
        格式化的时间字符串 / Formatted time string
    """
    dt = datetime.fromtimestamp(timestamp)
    now = datetime.now()
    delta = now - dt

    # 相对时间 / Relative time
    if delta.total_seconds() < 60:
        return "刚刚" if delta.total_seconds() >= 0 else f"{abs(int(delta.total_seconds()))}秒后"
    elif delta.total_seconds() < 3600:
        minutes = int(delta.total_seconds() / 60)
        return f"{minutes}分钟前" if delta.total_seconds() >= 0 else f"{minutes}分钟后"
    elif delta.total_seconds() < 86400:
        hours = int(delta.total_seconds() / 3600)
        return f"{hours}小时前" if delta.total_seconds() >= 0 else f"{hours}小时后"
    elif delta.days < 7:
        return f"{delta.days}天前" if delta.days >= 0 else f"{abs(delta.days)}天后"
    else:
        return dt.strftime("%Y-%m-%d %H:%M:%S")


def format_time_absolute(timestamp: float) -> str:
    """
    格式化时间戳为绝对时间字符串 / Format timestamp to absolute time string

    Args:
        timestamp: Unix时间戳 / Unix timestamp

    Returns:
        绝对时间字符串 / Absolute time string
    """
    dt = datetime.fromtimestamp(timestamp)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def format_duration(seconds: float) -> str:
    """
    格式化持续时间为可读字符串 / Format duration to readable string

    Args:
        seconds: 持续时间（秒）/ Duration in seconds

    Returns:
        格式化的持续时间 / Formatted duration
    """
    if seconds < 0:
        return "0s"

    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"

    if seconds < 60:
        return f"{seconds:.1f}s"

    minutes = int(seconds // 60)
    secs = seconds % 60

    if minutes < 60:
        return f"{minutes}m {secs:.0f}s"

    hours = int(minutes // 60)
    mins = minutes % 60
    return f"{hours}h {mins}m {secs:.0f}s"


# ============================================================
# 路径工具 / Path Utilities
# ============================================================

def safe_path(path: str) -> str:
    """
    安全化路径，防止路径遍历攻击 / Sanitize path to prevent path traversal

    Args:
        path: 输入路径 / Input path

    Returns:
        安全化后的绝对路径 / Sanitized absolute path
    """
    # 转换为绝对路径 / Convert to absolute path
    abs_path = os.path.abspath(path)

    # 规范化路径（解析 .. 和 .）/ Normalize path (resolve .. and .)
    normalized = os.path.normpath(abs_path)

    return normalized


def is_subpath(child: str, parent: str) -> bool:
    """
    检查路径是否为另一个路径的子路径
    Check if a path is a subpath of another path

    Args:
        child: 子路径 / Child path
        parent: 父路径 / Parent path

    Returns:
        是否为子路径 / Whether it is a subpath
    """
    child = os.path.normpath(os.path.abspath(child))
    parent = os.path.normpath(os.path.abspath(parent))
    return child.startswith(parent + os.sep)


def relative_path(path: str, base: str) -> str:
    """
    计算相对于基准路径的相对路径 / Calculate relative path from base path

    Args:
        path: 目标路径 / Target path
        base: 基准路径 / Base path

    Returns:
        相对路径 / Relative path
    """
    return os.path.relpath(os.path.abspath(path), os.path.abspath(base))


# ============================================================
# 进度条 / Progress Bar
# ============================================================

def draw_progress_bar(
    current: int,
    total: int,
    width: int = 40,
    prefix: str = "",
    suffix: str = "",
    fill_char: str = "=",
    empty_char: str = "-",
    head_char: str = ">",
    show_percent: bool = True,
    show_count: bool = True
) -> str:
    """
    绘制终端进度条 / Draw terminal progress bar

    Args:
        current: 当前进度 / Current progress
        total: 总数 / Total count
        width: 进度条宽度（字符数）/ Progress bar width in characters
        prefix: 前缀文本 / Prefix text
        suffix: 后缀文本 / Suffix text
        fill_char: 填充字符 / Fill character
        empty_char: 空白字符 / Empty character
        head_char: 头部字符 / Head character
        show_percent: 是否显示百分比 / Whether to show percentage
        show_count: 是否显示计数 / Whether to show count

    Returns:
        进度条字符串 / Progress bar string
    """
    if total <= 0:
        percent = 100.0
    else:
        percent = min(100.0, current / total * 100)

    filled = int(width * percent / 100)

    # 构建进度条 / Build progress bar
    bar = ""
    if filled > 0:
        if filled >= width:
            bar = fill_char * width
        else:
            bar = fill_char * (filled - 1) + head_char
    bar += empty_char * (width - len(bar))

    # 构建完整输出 / Build full output
    parts = []
    if prefix:
        parts.append(prefix)
    parts.append(f"[{bar}]")

    if show_percent:
        parts.append(f"{percent:.1f}%")

    if show_count:
        parts.append(f"({current}/{total})")

    if suffix:
        parts.append(suffix)

    return " ".join(parts)


# ============================================================
# 表格绘制 / Table Drawing
# ============================================================

def draw_table(
    headers: List[str],
    rows: List[List[str]],
    padding: int = 2,
    title: Optional[str] = None,
    border_style: str = "ascii"
) -> str:
    """
    绘制终端对齐表格 / Draw terminal-aligned table

    Args:
        headers: 表头列表 / Header list
        rows: 数据行列表 / Data row list
        padding: 单元格内边距 / Cell padding
        title: 表格标题 / Table title
        border_style: 边框样式 ("ascii" 或 "unicode") / Border style

    Returns:
        表格字符串 / Table string
    """
    # 选择边框字符 / Choose border characters
    if border_style == "unicode":
        tl, tr, bl, br = "┌", "┐", "└", "┘"
        h, v, lj, rj, tj, bj = "─", "│", "├", "┤", "┬", "┴"
        cross = "┼"
    else:
        tl, tr, bl, br = "+", "+", "+", "+"
        h, v, lj, rj, tj, bj = "-", "|", "+", "+", "+", "+"
        cross = "+"

    # 计算列宽 / Calculate column widths
    all_rows = [headers] + rows
    col_count = len(headers)
    col_widths = [0] * col_count

    for row in all_rows:
        for i, cell in enumerate(row):
            if i < col_count:
                # 计算可见字符宽度（去除ANSI码）/ Calculate visible character width
                visible_len = len(strip_ansi(str(cell)))
                col_widths[i] = max(col_widths[i], visible_len)

    # 添加内边距 / Add padding
    col_widths = [w + padding * 2 for w in col_widths]

    # 构建分隔线 / Build separator line
    def sep(left: str, mid: str, right: str) -> str:
        parts = [left]
        for i, w in enumerate(col_widths):
            parts.append(h * w)
            if i < col_count - 1:
                parts.append(mid)
        parts.append(right)
        return "".join(parts)

    # 构建数据行 / Build data row
    def build_row(cells: List[str]) -> str:
        parts = [v]
        for i, cell in enumerate(cells):
            if i < col_count:
                visible_len = len(strip_ansi(str(cell)))
                pad_total = col_widths[i] - visible_len
                left_pad = padding
                right_pad = pad_total - padding
                parts.append(" " * left_pad + str(cell) + " " * right_pad + v)
        return "".join(parts)

    # 组装表格 / Assemble table
    lines = []

    if title:
        title_line = f" {title} "
        title_sep = tl + h + title_line + h * (sum(col_widths) + col_count - 1 - len(title_line) - 2) + tr
        lines.append(title_sep)
    else:
        lines.append(sep(tl, tj, tr))

    # 表头 / Header
    lines.append(build_row(headers))
    lines.append(sep(lj, cross, rj))

    # 数据行 / Data rows
    for row in rows:
        lines.append(build_row(row))

    # 底部边框 / Bottom border
    lines.append(sep(bl, bj, br))

    return "\n".join(lines)


def strip_ansi(text: str) -> str:
    """
    去除字符串中的ANSI转义码 / Strip ANSI escape codes from string

    Args:
        text: 输入文本 / Input text

    Returns:
        去除ANSI码后的纯文本 / Plain text without ANSI codes
    """
    import re
    ansi_escape = re.compile(r"\033\[[0-9;]*[a-zA-Z]")
    return ansi_escape.sub("", text)


# ============================================================
# 日志工具 / Logging Utilities
# ============================================================

def setup_logger(
    name: str = "filepulse",
    level: int = logging.INFO,
    log_file: Optional[str] = None,
    verbose: bool = False,
    quiet: bool = False,
    use_color: bool = True
) -> logging.Logger:
    """
    配置日志记录器 / Configure logger

    Args:
        name: 日志器名称 / Logger name
        level: 日志级别 / Log level
        log_file: 日志文件路径 / Log file path
        verbose: 详细模式 / Verbose mode
        quiet: 安静模式 / Quiet mode
        use_color: 使用彩色输出 / Use colored output

    Returns:
        配置好的日志记录器 / Configured logger
    """
    logger = logging.getLogger(name)

    # 避免重复添加处理器 / Avoid adding duplicate handlers
    if logger.handlers:
        return logger

    # 确定日志级别 / Determine log level
    if quiet:
        log_level = logging.ERROR
    elif verbose:
        log_level = logging.DEBUG
    else:
        log_level = level

    logger.setLevel(log_level)

    # 创建格式化器 / Create formatter
    if use_color and Color.supports_color():
        formatter = ColoredFormatter()
    else:
        formatter = PlainFormatter()

    # 控制台处理器 / Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件处理器 / File handler
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(PlainFormatter())
        logger.addHandler(file_handler)

    return logger


class ColoredFormatter(logging.Formatter):
    """彩色日志格式化器 / Colored log formatter"""

    # 日志级别颜色映射 / Log level color mapping
    LEVEL_COLORS = {
        logging.DEBUG: Color.GRAY,
        logging.INFO: Color.BRIGHT_BLUE,
        logging.WARNING: Color.BRIGHT_YELLOW,
        logging.ERROR: Color.BRIGHT_RED,
        logging.CRITICAL: Color.BOLD + Color.BRIGHT_RED,
    }

    def format(self, record: logging.LogRecord) -> str:
        """
        格式化日志记录 / Format log record

        Args:
            record: 日志记录 / Log record

        Returns:
            格式化后的字符串 / Formatted string
        """
        # 保存原始方法 / Save original method
        original_func = getattr(record, "getMessage", None)

        # 获取颜色 / Get color
        color = self.LEVEL_COLORS.get(record.levelno, Color.RESET)

        # 格式化时间 / Format time
        timestamp = datetime.now().strftime("%H:%M:%S")

        # 构建输出 / Build output
        level_name = record.levelname.ljust(8)
        message = record.getMessage()

        return f"{dim(timestamp)} {Color.wrap(level_name, color)} {message}"


class PlainFormatter(logging.Formatter):
    """纯文本日志格式化器 / Plain text log formatter"""

    def format(self, record: logging.LogRecord) -> str:
        """
        格式化日志记录 / Format log record

        Args:
            record: 日志记录 / Log record

        Returns:
            格式化后的字符串 / Formatted string
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        level_name = record.levelname.ljust(8)
        message = record.getMessage()
        return f"[{timestamp}] {level_name} {message}"


# ============================================================
# Glob 匹配工具 / Glob Matching Utilities
# ============================================================

def match_glob(path: str, patterns: List[str]) -> bool:
    """
    检查路径是否匹配任意glob模式 / Check if path matches any glob pattern

    支持匹配文件名、完整路径和路径中的任意目录组件。
    Supports matching filename, full path, and any directory component in path.

    Args:
        path: 文件路径 / File path
        patterns: glob模式列表 / Glob pattern list

    Returns:
        是否匹配 / Whether it matches
    """
    if not patterns:
        return False

    # 使用文件名和完整路径分别匹配 / Match with filename and full path
    filename = os.path.basename(path)
    # 获取路径中的所有组件 / Get all components in path
    parts = path.replace(os.sep, "/").split("/")

    for pattern in patterns:
        # 匹配文件名 / Match filename
        if fnmatch.fnmatch(filename, pattern):
            return True
        # 匹配完整路径 / Match full path
        if fnmatch.fnmatch(path, pattern):
            return True
        # 匹配正斜杠路径 / Match forward-slash path
        if os.sep in path:
            if fnmatch.fnmatch(path.replace(os.sep, "/"), pattern):
                return True
        # 匹配路径中的任意目录组件 / Match any directory component in path
        for part in parts:
            if part and fnmatch.fnmatch(part, pattern):
                return True
    return False


# ============================================================
# 终端工具 / Terminal Utilities
# ============================================================

def get_terminal_size() -> Tuple[int, int]:
    """
    获取终端大小 / Get terminal size

    Returns:
        (宽度, 高度) 元组 / (width, height) tuple
    """
    try:
        size = os.get_terminal_size()
        return size.columns, size.lines
    except (OSError, ValueError):
        return 80, 24


def clear_line() -> None:
    """清除当前行 / Clear current line"""
    sys.stdout.write("\r\033[K")
    sys.stdout.flush()


def move_cursor_up(lines: int = 1) -> None:
    """
    将光标上移指定行数 / Move cursor up by specified lines

    Args:
        lines: 行数 / Number of lines
    """
    sys.stdout.write(f"\033[{lines}A")
    sys.stdout.flush()


def move_cursor_down(lines: int = 1) -> None:
    """
    将光标下移指定行数 / Move cursor down by specified lines

    Args:
        lines: 行数 / Number of lines
    """
    sys.stdout.write(f"\033[{lines}B")
    sys.stdout.flush()


def hide_cursor() -> None:
    """隐藏光标 / Hide cursor"""
    sys.stdout.write("\033[?25l")
    sys.stdout.flush()


def show_cursor() -> None:
    """显示光标 / Show cursor"""
    sys.stdout.write("\033[?25h")
    sys.stdout.flush()


# ============================================================
# 文件操作工具 / File Operation Utilities
# ============================================================

def ensure_directory(path: str) -> None:
    """
    确保目录存在，不存在则创建 / Ensure directory exists, create if not

    Args:
        path: 目录路径 / Directory path
    """
    os.makedirs(path, exist_ok=True)


def is_file_readable(path: str) -> bool:
    """
    检查文件是否可读 / Check if file is readable

    Args:
        path: 文件路径 / File path

    Returns:
        是否可读 / Whether readable
    """
    return os.path.isfile(path) and os.access(path, os.R_OK)


def is_file_writable(path: str) -> bool:
    """
    检查文件/目录是否可写 / Check if file/directory is writable

    Args:
        path: 文件或目录路径 / File or directory path

    Returns:
        是否可写 / Whether writable
    """
    if os.path.exists(path):
        return os.access(path, os.W_OK)
    else:
        # 检查父目录 / Check parent directory
        parent = os.path.dirname(path)
        return os.path.isdir(parent) and os.access(parent, os.W_OK)
