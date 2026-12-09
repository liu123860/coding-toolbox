"""下载模块：后台线程下载文件到指定下载目录，带进度与失败重试。

2026-12-09 改进：
- 支持 302 重定向（Adoptium / SourceForge 等），从最终 URL 或 Content-Disposition
  推断真实文件名，避免保存成 download.bin；
- 报错统一转成中文，不把英文网络异常直接显示给用户。
"""
import os
import re
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QThread, Signal

from .logger import get_logger

logger = get_logger(__name__)


def friendly_network_error(exc: Exception) -> str:
    """把常见网络异常翻译成中文。"""
    text = str(exc).lower()
    if "timed out" in text or "timeout" in text:
        return "连接超时，请检查网络后重试。"
    if "refused" in text or "unreachable" in text or "网络不可达" in text:
        return "无法连接下载服务器，请检查网络后重试。"
    if "404" in text or "not found" in text:
        return "下载地址不存在，请稍后再试或反馈给作者。"
    if "403" in text:
        return "服务器拒绝访问，请稍后重试。"
    if "ssl" in text or "certificate" in text:
        return "安全证书校验失败，请检查系统时间或网络后重试。"
    if "no such file" in text or "permission" in text:
        return "无法写入下载目录，请检查目录权限。"
    return "下载失败，请检查网络后重试。"


class DownloadWorker(QThread):
    progress = Signal(int)          # 0-100
    finished_ok = Signal(str)       # 文件保存路径
    failed = Signal(str)            # 错误信息（中文）

    def __init__(self, url: str, dest_dir: str, filename: str = "", retries: int = 2, parent=None):
        super().__init__(parent)
        self.url = url
        self.dest_dir = dest_dir
        self.retries = retries
        self.filename = filename  # 空则运行时从响应推断
        self.filepath = ""

    def _filename_from(self, resp, fallback: str) -> str:
        # 优先 Content-Disposition 里的 filename
        cd = resp.headers.get("Content-Disposition", "") or ""
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd, re.I)
        if m:
            name = os.path.basename(urllib.parse.unquote(m.group(1).strip()))
            if name and "." in name:
                return name
        # 其次用最终 URL（跟随重定向后）
        final = getattr(resp, "geturl", lambda: self.url)() or self.url
        name = os.path.basename(urllib.parse.urlparse(final).path)
        if name and "." in name:
            return name
        return fallback or "download.bin"

    def run(self):
        os.makedirs(self.dest_dir, exist_ok=True)
        last_err = "下载失败，请检查网络后重试。"
        for attempt in range(self.retries + 1):
            try:
                self.filepath = self._download_once()
                logger.info("下载完成：%s", self.filepath)
                self.finished_ok.emit(self.filepath)
                return
            except Exception as exc:  # noqa: BLE001 - 网络异常统一兜底
                last_err = friendly_network_error(exc)
                logger.warning("下载第 %d 次失败：%s", attempt + 1, exc)
                time.sleep(1)
        self.failed.emit(last_err)

    def _download_once(self) -> str:
        req = urllib.request.Request(
            self.url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            filename = self.filename or self._filename_from(
                resp, os.path.basename(self.url.split("?")[0]))
            path = os.path.join(self.dest_dir, filename)
            with open(path, "wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        self.progress.emit(min(100, int(downloaded * 100 / total)))
        self.progress.emit(100)
        return path
