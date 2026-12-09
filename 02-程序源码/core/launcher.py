"""统一工具启动模块（Windows）。

解决的问题（2026-12-09）：
1. 主程序用 PyInstaller --noconsole 打包，没有控制台；子进程 Popen 若不重定向
   stdin/stdout/stderr，会抛 OSError [Errno 6] 句柄无效而秒退，界面却显示"已启动"。
2. 内置工具中大量是命令行程序（python.exe / git.exe / rg.exe / nvim.exe 等），
   直接双击式启动没有窗口，用户以为"启动了但没反应"。这类工具应在可见的
   命令行窗口里启动，并保持窗口不关闭。
3. 报错统一中文。

约定：GUI 程序（extensions 中带 GUI 标志，或按名称白名单）直接启动；
其余一律用 conhost/cmd 打开可见终端运行，窗口标题与工作目录清晰。
"""
import os
import subprocess
import sys
from typing import Tuple

from .logger import get_logger

logger = get_logger(__name__)

# 需要"可见命令行窗口"的工具路径关键字（大小写不敏感）
CLI_HINTS = (
    "python", "git/bin/git.exe", "git\\bin\\git.exe", "rg.exe", "fd.exe",
    "jq.exe", "7z.exe", "make.exe", "cmake.exe", "ninja.exe", "curl.exe",
    "wget.exe", "nvim.exe", "micro.exe", "lazygit.exe", "lazydocker.exe",
    "fastfetch.exe", "glow.exe", "fzf.exe", "zoxide.exe", "starship.exe",
    "procs.exe", "lsd.exe", "hyperfine.exe", "scc.exe", "deno.exe",
    "bun.exe", "node.exe", "hugo.exe", "delta.exe", "zstd.exe",
)
# 明确是 GUI 的工具（直接启动，不弹终端）
GUI_HINTS = (
    "vscodium.exe", "notepad++.exe", "notepad4.exe", "code.exe",
    "idea64.exe", "pycharm64.exe", "qtcreator.exe", "thony.exe",
    "cmder.exe", "windows terminal", "wt.exe",
)


def _is_windows() -> bool:
    return os.name == "nt"


def _subprocess_kwargs(cwd: str, console: bool, stdin_keep: bool = False) -> dict:
    """构造安全的 Popen 参数，避免 --noconsole 下的句柄无效问题。"""
    kwargs = {
        "cwd": cwd or None,
        "env": os.environ.copy(),
        "close_fds": True,
    }
    if _is_windows():
        # 冻结程序没有控制台：把标准句柄重定向到 DEVNULL，避免 OSError 6。
        if not stdin_keep:
            kwargs["stdin"] = subprocess.DEVNULL
        kwargs["stdout"] = subprocess.DEVNULL
        kwargs["stderr"] = subprocess.DEVNULL
        si = subprocess.STARTUPINFO()
        # 用 CREATE_NEW_CONSOLE 让命令行工具拥有自己的可见窗口；
        # GUI 工具用 STARTF_USESHOWWINDOW 保持安静。
        if console:
            kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        else:
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = subprocess.SW_SHOWNORMAL
            kwargs["startupinfo"] = si
    return kwargs


def _needs_console(exe: str, force_console: bool = False) -> bool:
    low = exe.lower()
    if force_console:
        return True
    if any(h.lower() in low for h in GUI_HINTS):
        return False
    if any(h.lower() in low for h in CLI_HINTS):
        return True
    # 默认：无法判断时按 GUI 直接启动，避免误弹黑窗；命令行工具已覆盖在白名单。
    return False


def launch_tool(exe: str, workdir: str = "", console: bool = False,
                title: str = "") -> Tuple[bool, str]:
    """启动单个工具。返回 (是否成功, 中文说明)。"""
    if not exe or not os.path.isfile(exe):
        return False, "未找到工具主程序，请检查安装目录或重新下载。"
    cwd = workdir or os.path.dirname(exe)
    try:
        os.makedirs(cwd, exist_ok=True)
    except OSError:
        cwd = os.path.dirname(exe) or os.getcwd()

    if _needs_console(exe, console):
        # 用 cmd /K 打开持久终端：显示工作目录，用户可直接输入命令，窗口不自动关闭。
        # /D 禁用 AutoRun，避免用户配置干扰；start 的标题参数用中文。
        label = title or os.path.basename(exe)
        cmdline = (
            'cmd /D /K "title ' + label.replace('"', '') +
            ' && cd /d "' + cwd + '" && "' + exe + '""'
        )
        try:
            subprocess.Popen(cmdline, **_subprocess_kwargs(cwd, console=True))
            logger.info("已在命令行窗口启动工具：%s（工作目录：%s）", exe, cwd)
            return True, "已在命令行窗口启动，可直接输入命令使用。"
        except OSError as exc:
            msg = "启动命令行窗口失败：" + _friendly_error(exc)
            logger.error("%s：%s", msg, exc)
            return False, msg

    try:
        subprocess.Popen([exe], **_subprocess_kwargs(cwd, console=False))
        logger.info("已启动图形工具：%s", exe)
        return True, "已启动。"
    except OSError as exc:
        msg = "启动失败：" + _friendly_error(exc)
        logger.error("%s：%s", msg, exc)
        return False, msg


def _friendly_error(exc: Exception) -> str:
    """把常见系统异常翻译成中文，避免英文报错出现在界面。"""
    text = str(exc)
    low = text.lower()
    if "access is denied" in low or "permission denied" in low or "0x5" in low:
        return "没有访问权限，请以管理员身份运行工具箱。"
    if "the system cannot find the file" in low or "no such file" in low or "0x2" in low:
        return "找不到指定的程序文件，请检查安装目录。"
    if "invalid handle" in low or "0x6" in low:
        return "系统句柄无效，请重启工具箱后重试。"
    if "not a valid win32 application" in low or "0xc1" in low:
        return "程序与当前系统位数不匹配，本工具箱仅支持 64 位系统。"
    if "timeout" in low or "timed out" in low:
        return "操作超时，请稍后重试。"
    return "系统错误，请重启工具箱后重试。"
