"""主窗口：工具中心（按内置应用数量筛选）、内置启动、按需下载、启动检查、退出处理。"""
import os
import subprocess
import sys
import webbrowser

from PySide6.QtCore import Qt, QUrl, QThread, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QTabWidget, QTableWidget,
    QTableWidgetItem, QPushButton, QHBoxLayout, QLabel, QMessageBox,
    QProgressBar, QHeaderView, QAbstractItemView, QLineEdit,
)

from core.config import ConfigManager
from core.downloader import DownloadWorker
from core.freezer import freeze_userdata, remove_from_download_dir
from core.logger import get_logger
from core.paths import bundle_dir
from core.registry import ToolRegistry
from core.updater import fetch_remote_manifest, diff_manifests
from core.license import effective_license, has_feature
from core.launcher import launch_tool, _friendly_error
from core.i18n import (t, current_language, set_language, load_from_config,
                       retranslate_all, LANG_ZH, LANG_EN)
from app.settings_dialog import SettingsDialog, config_dir, PAY_URL

logger = get_logger(__name__)

BASE_DIR = bundle_dir()
VERSION = "Beta v0.3"
APP_NAME = "计算机人员专业工具箱神器"
# 视为「可直接下载的文件」的扩展名；其余 download_url 视为网页，用浏览器打开
FILE_EXT = (".exe", ".zip", ".msi", ".7z", ".rar", ".tar.gz", ".dmg", ".pkg")


class LicenseCheckWorker(QThread):
    """后台查询云端授权，不阻塞主窗口显示。"""
    done = Signal(bool, dict)

    def __init__(self, cfg_dir, parent=None):
        super().__init__(parent)
        self.cfg_dir = cfg_dir

    def run(self):
        try:
            from core.license import effective_license
            ok, info = effective_license(self.cfg_dir)
        except Exception:
            ok, info = False, {}
        self.done.emit(ok, info)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        _ico_candidates = [
            os.path.join(BASE_DIR, "toolbox.ico"),
            os.path.join(BASE_DIR, "..", "03-资源文件", "toolbox.ico"),
        ]
        for _ico in _ico_candidates:
            if os.path.isfile(_ico):
                self.setWindowIcon(QIcon(_ico))
                break
        self.resize(1060, 660)

        self.cfg = ConfigManager()
        load_from_config(self.cfg)  # 恢复用户界面语言偏好（VIP 功能）
        self.setWindowTitle(t("main.title", ver=VERSION))  # 标题随持久化语言（英文模式下重启也生效）
        self.registry = ToolRegistry(os.path.join(BASE_DIR, "data", "tools.json"))
        self.downloads = {}       # tool_id -> DownloadWorker
        self.running_tools = {}   # tool_id -> userdata_dir

        # 授权状态先用本地快速判定，窗口先显示；联网批准放到后台线程，
        # 避免启动时同步联网（最多 8 秒）卡住窗口出现。
        from core.license import load_saved_license
        self.lic_ok, self.lic_info = load_saved_license(config_dir(self.cfg))
        self._license_worker = None

        self._build_ui()
        self._startup_check()
        self._refresh_tables()
        self._start_license_check()

    def _start_license_check(self):
        """后台联网检测授权，完成后静默刷新界面（后台启动、再弹窗口）。"""
        self._license_worker = LicenseCheckWorker(config_dir(self.cfg), self)
        self._license_worker.done.connect(self._on_license_checked)
        self._license_worker.start()

    def _on_license_checked(self, ok, info):
        changed = (ok != self.lic_ok) or (info != self.lic_info)
        self.lic_ok, self.lic_info = ok, info
        if changed:
            self._reload_license()

    # ---------- UI ----------
    def _build_ui(self):
        central = QWidget()
        layout = QVBoxLayout(central)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.textChanged.connect(self._refresh_tables)
        self.btn_settings = QPushButton(t("main.btn.settings"))
        self.btn_settings.clicked.connect(self._open_settings)
        self.btn_update = QPushButton(t("main.btn.update"))
        self.btn_update.clicked.connect(self._check_updates)
        self.btn_license = QPushButton("")
        self.btn_license.clicked.connect(self._open_license)
        self.lbl_search = QLabel(t("main.search.label"))
        self.btn_lang = QPushButton(t("main.btn.lang"))
        self.btn_lang.setToolTip("中英文切换（VIP）")
        self.btn_lang.clicked.connect(self._toggle_language)
        top.addWidget(self.lbl_search)
        top.addWidget(self.search, 1)
        top.addWidget(self.btn_license)
        top.addWidget(self.btn_lang)
        top.addWidget(self.btn_settings)
        top.addWidget(self.btn_update)
        layout.addLayout(top)

        self.tabs = QTabWidget()
        self._headers = [t("main.col.name"), t("main.col.category"),
                         t("main.col.version"), t("main.col.license"),
                         t("main.col.status"), t("main.col.desc")]
        self.builtin_table = self._make_table(self._headers)
        self.download_table = self._make_table(self._headers)
        self.download_tab = QWidget()
        dl_layout = QVBoxLayout(self.download_tab)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.dl_label = QLabel(t("main.dl.empty"))
        dl_layout.addWidget(self.dl_label)
        dl_layout.addWidget(self.progress)
        dl_layout.addStretch(1)

        self.tabs.addTab(self.builtin_table, t("main.tab.builtin"))
        self.tabs.addTab(self.download_table, t("main.tab.download"))
        self.tabs.addTab(self.download_tab, t("main.tab.tasks"))
        layout.addWidget(self.tabs)

        btns = QHBoxLayout()
        self.btn_launch = QPushButton(t("main.btn.launch"))
        self.btn_launch.clicked.connect(self._launch_selected)
        self.btn_folder = QPushButton(t("main.btn.folder"))
        self.btn_folder.clicked.connect(self._open_download_dir)
        self.btn_site = QPushButton(t("main.btn.site"))
        self.btn_site.clicked.connect(self._open_website)
        self.btn_vip = QPushButton(t("main.btn.vip"))
        self.btn_vip.clicked.connect(self._open_vip_panel)
        btns.addWidget(self.btn_launch)
        btns.addWidget(self.btn_folder)
        btns.addWidget(self.btn_site)
        btns.addWidget(self.btn_vip)
        btns.addStretch(1)
        layout.addLayout(btns)

        self.setCentralWidget(central)
        self._apply_license_button_text()

    def _apply_license_button_text(self):
        if self.lic_ok:
            self.btn_license.setText("✅ " + self.lic_info.get("label", "已授权"))
        else:
            self.btn_license.setText(t("main.btn.license.free"))

    def retranslate(self):
        """切换语言后刷新主窗口全部可见文本（Qt 的 tr() 不会自动刷新已有控件）。"""
        self.setWindowTitle(t("main.title", ver=VERSION))
        self.lbl_search.setText(t("main.search.label"))
        self.search.setPlaceholderText(t("main.search.ph"))
        self.btn_settings.setText(t("main.btn.settings"))
        self.btn_update.setText(t("main.btn.update"))
        self.btn_lang.setText(t("main.btn.lang"))
        self.btn_launch.setText(t("main.btn.launch"))
        self.btn_folder.setText(t("main.btn.folder"))
        self.btn_site.setText(t("main.btn.site"))
        self.btn_vip.setText(t("main.btn.vip"))
        self.tabs.setTabText(0, t("main.tab.builtin"))
        self.tabs.setTabText(1, t("main.tab.download"))
        self.tabs.setTabText(2, t("main.tab.tasks"))
        self._headers = [t("main.col.name"), t("main.col.category"),
                         t("main.col.version"), t("main.col.license"),
                         t("main.col.status"), t("main.col.desc")]
        self.builtin_table.setHorizontalHeaderLabels(self._headers)
        self.download_table.setHorizontalHeaderLabels(self._headers)
        self._apply_license_button_text()
        self._refresh_tables()

    def _toggle_language(self):
        """中英文切换（VIP 专属）：即时刷新全部顶层窗口并持久化偏好。"""
        rank = self.lic_info.get("rank", 0) if self.lic_ok else 0
        if not (self.lic_ok and has_feature(rank, "language_switch")):
            from PySide6.QtWidgets import QMessageBox
            ret = QMessageBox.question(
                self, t("vip.panel.exclusive"), t("vip.lang.locked"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret == QMessageBox.Yes:
                webbrowser.open(PAY_URL)
            return
        new_lang = LANG_EN if current_language() == LANG_ZH else LANG_ZH
        set_language(new_lang)
        self.cfg.set("language", new_lang)
        self.cfg.save()
        retranslate_all()
        from PySide6.QtWidgets import QMessageBox
        label = "中文" if new_lang == LANG_ZH else "English"
        QMessageBox.information(self, t("vip.lang.title"), t("vip.lang.body", lang=label))

    def _make_table(self, headers):
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # Ctrl/Shift 多选
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        return table

    def _fill_table(self, table, tools, status_fn):
        keyword = self.search.text().strip().lower()
        shown = [t for t in tools if not keyword
                 or keyword in t.get("name", "").lower()
                 or keyword in t.get("category", "").lower()]
        table.setRowCount(len(shown))
        for row, tool in enumerate(shown):
            values = [tool.get("name", ""), tool.get("category", ""),
                      tool.get("version", ""), tool.get("license", ""),
                      status_fn(tool), tool.get("description", "")]
            for col, val in enumerate(values):
                table.setItem(row, col, QTableWidgetItem(str(val)))
            tool["_row"] = row
        table._shown_tools = shown

    def _refresh_tables(self):
        tier = int(self.cfg.get("tier", 30))
        active = self.registry.tools_for_tier(tier)
        builtin = [t for t in active if t.get("source") == "builtin"]
        download = [t for t in active if t.get("source") in ("download", "link")]

        def builtin_status(tool):
            exe = self.registry.builtin_executable(tool, self.cfg.get("install_dir", ""))
            return t("st.ready") if exe and os.path.exists(exe) else t("st.notinstalled")

        def download_status(tool):
            local = self._downloaded_exe(tool)
            return t("st.downloaded") if local else (
                t("st.downloading") if tool["id"] in self.downloads else t("st.notdownloaded"))

        self._fill_table(self.builtin_table, builtin, builtin_status)
        self._fill_table(self.download_table, download, download_status)

    # ---------- 启动检查 ----------
    def _startup_check(self):
        # 首次启动时自动创建默认目录，避免弹出"目录不存在"警告
        for key in ("install_dir", "download_dir", "archive_dir"):
            path = self.cfg.get(key, "")
            if path:
                try:
                    os.makedirs(path, exist_ok=True)
                except OSError:
                    pass
        problems = self.cfg.check_directories()
        for p in problems:
            logger.error("目录检查失败：%s (%s) - %s", p["key"], p["path"], p["reason"])
        if problems:
            text = "\n\n".join(
                f"• {p['path']}\n  原因：{p['reason']}\n  建议：{p['suggestion']}"
                for p in problems)
            QMessageBox.warning(self, t("msg.checkfail"), t("msg.checkfail.body") + "\n\n" + text)
        else:
            logger.info("启动目录检查全部通过")

    # ---------- 工具选择 ----------
    def _selected_tools(self):
        """返回当前列表中选中的全部工具（支持多选）。"""
        table = self.tabs.currentWidget()
        if table not in (self.builtin_table, self.download_table):
            return []
        shown = getattr(table, "_shown_tools", [])
        rows = sorted({idx.row() for idx in table.selectedIndexes()})
        if not rows:
            row = table.currentRow()
            if row >= 0 and row < len(shown):
                return [shown[row]]
            return []
        return [shown[r] for r in rows if r < len(shown)]

    def _downloaded_exe(self, tool):
        """在下载目录里找该工具已下载的主程序。"""
        dest = os.path.join(self.cfg.get("download_dir", ""), tool["id"])
        if not os.path.isdir(dest):
            return ""
        exes = []
        for dp, _dirs, files in os.walk(dest):
            for fn in files:
                if fn.lower().endswith(".exe"):
                    exes.append(os.path.join(dp, fn))
        if not exes:
            return ""
        # 优先与工具 id 或名称相近的 exe
        key = tool["id"].lower().replace("-", "")
        for e in exes:
            if key in os.path.basename(e).lower().replace("-", ""):
                return e
        return exes[0]

    # ---------- 行为 ----------
    def _launch_selected(self):
        tools = self._selected_tools()
        if not tools:
            QMessageBox.information(self, t("msg.tip"), t("msg.select_tool"))
            return
        # 批量操作（一次选中 2 个及以上）属于 VIP 功能
        batch_ok = self.lic_ok and has_feature(self.lic_info.get("rank", 0), "batch")
        if len(tools) > 1 and not batch_ok:
            ret = QMessageBox.question(
                self, t("msg.batch.title"), t("msg.batch.body"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret == QMessageBox.Yes:
                webbrowser.open(PAY_URL)
            return
        launched, started_dl, opened, errors = [], [], [], []
        for tool in tools:
            if tool.get("source") == "builtin":
                if self._launch_builtin(tool, quiet=True):
                    launched.append(tool["name"])
                else:
                    errors.append(tool["name"])
            else:
                result = self._handle_download_tool(tool, quiet=True)
                if result == "launched":
                    launched.append(tool["name"])
                elif result == "download":
                    started_dl.append(tool["name"])
                elif result == "link":
                    opened.append(tool["name"])
                elif result == "busy":
                    errors.append(f"{tool['name']}（正在下载中）")
                else:
                    errors.append(tool["name"])
        parts = []
        if launched:
            parts.append(f"已启动 {len(launched)} 个：\n" + "、".join(launched))
        if started_dl:
            parts.append(f"已开始下载 {len(started_dl)} 个：\n" + "、".join(started_dl))
        if opened:
            parts.append(f"已打开官网 {len(opened)} 个：\n" + "、".join(opened))
        if errors:
            parts.append(f"未处理 {len(errors)} 个：\n" + "、".join(errors))
        if parts:
            QMessageBox.information(self, "批量操作结果", "\n\n".join(parts))

    def _launch_builtin(self, tool, quiet=False):
        exe = self.registry.builtin_executable(tool, self.cfg.get("install_dir", ""))
        if not os.path.exists(exe):
            if not quiet:
                QMessageBox.warning(self, t("msg.toolmissing"),
                                    t("msg.toolmissing.body2", name=tool['name']))
            else:
                logger.warning("工具缺失：%s", tool["name"])
            return False
        userdata_dir = os.path.join(self.cfg.get("install_dir", ""), "userdata", tool["id"])
        os.makedirs(userdata_dir, exist_ok=True)
        ok, msg = launch_tool(exe, workdir=userdata_dir,
                              console=bool(tool.get("console", False)),
                              title=tool.get("name", ""),
                              extra_env=str(self.cfg.get("sandbox_env", "")))
        if ok:
            self.running_tools[tool["id"]] = userdata_dir
            logger.info("已启动工具：%s（%s）", tool["name"], msg)
            if not quiet:
                QMessageBox.information(self, t("msg.started"),
                                        t("msg.started.body", name=tool['name'], msg=msg))
        else:
            if not quiet:
                QMessageBox.critical(self, t("msg.startfail"),
                                     t("msg.startfail.body", name=tool['name'], msg=msg))
            logger.error("启动失败：%s - %s", tool["name"], msg)
        return ok

    def _handle_download_tool(self, tool, quiet=False):
        """返回 'launched' | 'download' | 'busy' | 'link' | 'error'。"""
        local = self._downloaded_exe(tool)
        if local:
            userdata_dir = os.path.join(
                self.cfg.get("install_dir", ""), "userdata", tool["id"])
            os.makedirs(userdata_dir, exist_ok=True)
            ok, msg = launch_tool(local, workdir=userdata_dir,
                                  console=bool(tool.get("console", False)),
                                  title=tool.get("name", ""),
                                  extra_env=str(self.cfg.get("sandbox_env", "")))
            if ok:
                self.running_tools[tool["id"]] = userdata_dir
                logger.info("已启动已下载工具：%s（%s）", tool["name"], msg)
                if not quiet:
                    QMessageBox.information(self, t("msg.started"),
                                        t("msg.started.body", name=tool['name'], msg=msg))
                return "launched"
            if not quiet:
                QMessageBox.critical(self, t("msg.startfail"),
                                     t("msg.startfail.body", name=tool['name'], msg=msg))
            logger.error("启动失败：%s - %s", tool["name"], msg)
            return "error"

        url = tool.get("download_url") or tool.get("website")
        if not url:
            if not quiet:
                QMessageBox.warning(self, t("msg.nourl"),
                                    t("msg.nourl.body", name=tool['name']))
            return "error"
        if tool["id"] in self.downloads:
            if not quiet:
                QMessageBox.information(self, t("msg.tip"), t("msg.busy.body", name=tool['name']))
            return "busy"
        # 直链判定：文件扩展名，或已知的重定向型下载地址（API 会返回真实文件）
        lower = url.lower()
        is_file = lower.split("?")[0].endswith(FILE_EXT) or any(
            h in lower for h in (
                "api.adoptium.net/v3/binary/", "sourceforge.net/projects/",
                "win.rustup.rs", "github.com/", "/releases/download/",
                "go.dev/dl/", "nodejs.org/dist/", "windows.php.net/downloads/releases/",
            ))
        if not is_file:
            # 无直链工具：明确说明，并由用户主动选择是否打开官网下载页。
            # 不再"静默什么都不做"，也不再自动弹官网。
            if not quiet:
                ret = QMessageBox.question(
                    self, "需从官网获取",
                    f"「{tool['name']}」暂无免安装的直链程序（官网不提供可直接下载的绿色版）。\n\n"
                    f"是否现在打开它的官方下载页？下载后把程序放到：\n"
                    f"{os.path.join(self.cfg.get('download_dir', ''), tool['id'])}\n\n"
                    f"放好后它会自动出现在「已下载」列表并可启动。",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
                if ret == QMessageBox.Yes and tool.get("website"):
                    QDesktopServices.openUrl(QUrl(tool["website"]))
                    return "link"
            logger.info("工具无直链，已提示用户：%s", tool["name"])
            return "error" if quiet else "link"
        self._start_download(tool, url)
        return "download"

    def _start_download(self, tool, url):
        dest = os.path.join(self.cfg.get("download_dir", ""), tool["id"])
        worker = DownloadWorker(url, dest, parent=self)
        worker.progress.connect(self.progress.setValue)
        worker.finished_ok.connect(lambda p, t=tool: self._download_done(t, p))
        worker.failed.connect(lambda e, t=tool: self._download_failed(t, e))
        self.downloads[tool["id"]] = worker
        n = len(self.downloads)
        self.dl_label.setText(f"正在下载（{n} 个任务）：{tool['name']} ← {url}")
        self.tabs.setCurrentWidget(self.download_tab)
        worker.start()

    def _download_done(self, tool, path):
        # 若下载的是压缩包，尝试自动解压到同目录，保证下载后可直接使用
        if path.lower().endswith((".zip", ".7z", ".rar")):
            self._extract_archive(path, os.path.dirname(path))
        self.downloads.pop(tool["id"], None)
        remain = len(self.downloads)
        self.dl_label.setText(
            f"下载完成：{path}" + (f"（仍有 {remain} 个任务进行中）" if remain else ""))
        self._refresh_tables()
        if not remain:
            self.progress.setValue(100)
        logger.info("下载完成：%s -> %s", tool["name"], path)
        QMessageBox.information(
            self, "下载完成",
            f"「{tool['name']}」已下载到指定目录，可直接启动使用。\n\n{path}")

    def _extract_archive(self, archive, dest):
        try:
            if archive.lower().endswith(".zip"):
                import zipfile
                with zipfile.ZipFile(archive) as z:
                    z.extractall(dest)
            else:
                # 7z/rar 用内置 7z.exe 解压
                from core.paths import app_root
                candidate = os.path.join(app_root(), "builtin", "7-Zip", "7z.exe")
                if os.path.exists(candidate):
                    subprocess.run([candidate, "x", "-y", f"-o{dest}", archive],
                                   capture_output=True, timeout=300)
        except Exception as exc:  # noqa: BLE001
            logger.warning("自动解压失败：%s", exc)

    def _download_failed(self, tool, err):
        self.downloads.pop(tool["id"], None)
        remain = len(self.downloads)
        err_cn = _friendly_error(Exception(err))
        self.dl_label.setText(
            f"下载失败：{tool['name']} - {err_cn}" + (f"（仍有 {remain} 个任务进行中）" if remain else ""))
        logger.warning("下载失败：%s - %s", tool["name"], err)
        if not remain:
            QMessageBox.warning(self, "下载失败", f"{tool['name']} 下载失败：\n{err_cn}")

    def _open_download_dir(self):
        dest = self.cfg.get("download_dir", "")
        os.makedirs(dest, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(dest))

    def _open_website(self):
        tools = self._selected_tools()
        if tools:
            for tool in tools:
                url = tool.get("website", "")
                if url:
                    QDesktopServices.openUrl(QUrl(url))

    def _open_vip_panel(self):
        """VIP 功能面板：列出全部 VIP 功能，VIP 可直接使用对应操作。"""
        from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QPushButton
        from core.license import VIP_FEATURES, has_feature
        from core.i18n import feature_label
        rank = self.lic_info.get("rank", 0) if self.lic_ok else 0
        dlg = QDialog(self)
        dlg.setWindowTitle(t("vip.panel.title", n=len(VIP_FEATURES)))
        dlg.resize(520, 520)
        lay = QVBoxLayout(dlg)
        lst = QListWidget()
        for i, f in enumerate(VIP_FEATURES, 1):
            unlocked = has_feature(rank, f)
            mark = "✅" if unlocked else "🔒"
            lst.addItem(QListWidgetItem(f"{mark} {i:>2}. {feature_label(f)}"))
        lay.addWidget(lst)
        row = QHBoxLayout()
        if not (self.lic_ok and rank >= 1):
            b = QPushButton(t("vip.panel.goto"))
            b.clicked.connect(lambda: (dlg.accept(), self._open_license()))
            row.addWidget(b)
        b2 = QPushButton(t("vip.panel.updateall"))
        b2.clicked.connect(lambda: self._vip_update_all(dlg))
        row.addWidget(b2)
        b3 = QPushButton(t("vip.panel.stats"))
        b3.clicked.connect(lambda: self._vip_stats(dlg))
        row.addWidget(b3)
        lay.addLayout(row)
        dlg.exec()

    def _vip_update_all(self, dlg):
        from core.license import has_feature
        if not (self.lic_ok and has_feature(self.lic_info.get("rank", 0), "update_all")):
            QMessageBox.information(dlg, t("vip.panel.exclusive"),
                                    t("vip.panel.exclusive.body", name=t("vip.panel.updateall").split("（")[0]))
            return
        self._check_updates()

    def _vip_stats(self, dlg):
        from core.license import has_feature
        if not (self.lic_ok and has_feature(self.lic_info.get("rank", 0), "stats")):
            QMessageBox.information(dlg, t("vip.panel.exclusive"),
                                    t("vip.panel.exclusive.body", name=t("vip.panel.stats").split("（")[0]))
            return
        total_builtin = len([t for t in self.registry.tools if t.get("source") == "builtin"])
        total_dl = len([t for t in self.registry.tools if t.get("source") == "download"])
        dl_dir = self.cfg.get("download_dir", "")
        installed = 0
        if os.path.isdir(dl_dir):
            installed = len([n for n in os.listdir(dl_dir)
                             if os.path.isdir(os.path.join(dl_dir, n))])
        launched = len(self.running_tools)
        QMessageBox.information(
            dlg, "使用统计",
            f"工具总数：{total_builtin + total_dl} 个（内置 {total_builtin} / 可下载 {total_dl}）\n"
            f"当前显示档位：{self.cfg.get('tier', 15)} 个\n"
            f"已安装工具：{installed} 个\n"
            f"本次运行工具：{launched} 个\n"
            f"当前等级：{'VIP' if self.lic_ok else '普通'}")

    def _open_license(self):
        """打开授权管理，关闭后刷新授权状态和界面。"""
        from app.settings_dialog import LicenseDialog
        dlg = LicenseDialog(self.cfg, self)
        dlg.exec()
        self._reload_license()

    def _reload_license(self):
        """重新读取授权状态并刷新标题按钮文字。"""
        self.lic_ok, self.lic_info = effective_license(config_dir(self.cfg))
        self._apply_license_button_text()
        self._refresh_tables()

    def _open_settings(self):
        dlg = SettingsDialog(self.cfg, self)
        if dlg.exec():
            self._reload_license()
            self._startup_check()
            self._refresh_tables()

    def _check_updates(self):
        try:
            remote = fetch_remote_manifest(self.cfg.get("manifest_url", ""))
            diff = diff_manifests(self.registry.tools, remote.get("tools", []))
            source_note = "（在线清单）" if remote.get("_source") == "remote" else "（内置清单）"
            note = remote.get("_note", "")
            msg = (
                f"当前清单：{remote.get('version', '?')}（本地 {self.registry.manifest_version}）{source_note}\n"
                f"新增工具：{len(diff['added'])} 个\n"
                f"版本更新：{len(diff['updated'])} 个\n"
                f"已下架：{len(diff['removed'])} 个"
                + (f"\n\n{note}" if note else "")
            )
            QMessageBox.information(self, "更新检查", msg)
            logger.info("更新检查完成：+%d ~%d -%d（%s）",
                        len(diff['added']), len(diff['updated']), len(diff['removed']),
                        remote.get("_source"))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "更新检查失败",
                                "读取清单时出现问题，已使用内置清单。请稍后重试。")
            logger.warning("更新检查失败：%s", exc)

    # ---------- 退出处理 ----------
    def closeEvent(self, event):
        archive_dir = self.cfg.get("archive_dir", "")
        download_dir = self.cfg.get("download_dir", "")
        for tool_id, userdata_dir in list(self.running_tools.items()):
            tool = self.registry.get(tool_id)
            name = tool.get("name", tool_id)
            # 退出冻结归档：免费功能，所有用户可用
            ret = QMessageBox.question(
                self, "退出处理",
                f"工具「{name}」本次运行已结束。\n是否将其用户数据冻结压缩到归档目录？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if ret == QMessageBox.Yes:
                zip_path = freeze_userdata(tool_id, userdata_dir, archive_dir)
                if zip_path:
                    QMessageBox.information(self, "冻结完成", f"用户数据已归档：\n{zip_path}")

            ret2 = QMessageBox.question(
                self, "退出处理",
                f"是否将「{name}」从临时下载目录删除？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret2 == QMessageBox.Yes:
                remove_from_download_dir(tool_id, download_dir)

        logger.info("工具箱已退出")
        event.accept()
