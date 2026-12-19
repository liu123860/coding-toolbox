"""设置窗口：目录配置、并发数、更新源、授权管理；修改目录时询问是否迁移。"""
import os
import webbrowser

from PySide6.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QPushButton, QFileDialog,
    QSpinBox, QMessageBox, QVBoxLayout, QDialogButtonBox, QComboBox,
    QHBoxLayout, QWidget, QLabel, QGroupBox, QListWidget, QListWidgetItem,
    QAbstractItemView,
)

from core.config import ConfigManager, DIR_KEYS, TIER_OPTIONS
from core.logger import get_logger
from core.license import (
    machine_id, check_cloud_license, load_saved_license,
    TIER_LABEL, FEATURE_MIN_RANK, FEATURE_LABEL, has_feature, VIP_FEATURES,
)
from core.i18n import t, feature_label

logger = get_logger(__name__)

# 授权说明页地址（工具箱独立官网）
PAY_URL = "https://v.gd/tHAYou#license"


def config_dir(cfg: ConfigManager) -> str:
    return os.path.dirname(os.path.abspath(cfg.config_path))


class LicenseDialog(QDialog):
    """授权管理：机器码、网络VIP刷新、功能清单、跳转付费页。无激活码入口。"""

    def __init__(self, cfg: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("VIP 授权中心")
        self.resize(640, 560)
        self._build_ui()
        self._refresh_status()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 当前等级
        self.status_group = QGroupBox("当前等级")
        status_layout = QVBoxLayout(self.status_group)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)
        layout.addWidget(self.status_group)

        # 机器码
        mid_layout = QHBoxLayout()
        mid_layout.addWidget(QLabel("本机机器码："))
        self.mid_label = QLabel(machine_id())
        self.mid_label.setStyleSheet("font-family:Consolas; font-weight:bold; color:#1a5fb4;")
        mid_layout.addWidget(self.mid_label)
        btn_copy = QPushButton("复制")
        btn_copy.clicked.connect(self._copy_mid)
        mid_layout.addWidget(btn_copy)
        mid_layout.addStretch(1)
        layout.addLayout(mid_layout)
        hint = QLabel("开通 VIP：复制机器码 → 官网付费页填写机器码与微信信息 → 付款 → 管理员核对批准 → 回到本页点「立即刷新 VIP 状态」联网开通。")
        hint.setStyleSheet("color:#57606a; font-size:12px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # 刷新网络VIP按钮
        btn_row = QHBoxLayout()
        self.btn_refresh = QPushButton("🔄 立即刷新 VIP 状态（联网检测）")
        self.btn_refresh.setStyleSheet("font-size:13px; font-weight:bold; padding:6px;")
        self.btn_refresh.clicked.connect(self._refresh_network)
        btn_pay = QPushButton("前往付费页")
        btn_pay.clicked.connect(self._open_pay_page)
        btn_row.addWidget(self.btn_refresh)
        btn_row.addWidget(btn_pay)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        # VIP 功能清单
        feat_group = QGroupBox("VIP 专属功能（普通用户免费使用基础功能）")
        feat_layout = QVBoxLayout(feat_group)
        self.feat_list = QListWidget()
        self.feat_list.setSelectionMode(QAbstractItemView.NoSelection)
        feat_layout.addWidget(self.feat_list)
        layout.addWidget(feat_group)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def _copy_mid(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.mid_label.text())
        QMessageBox.information(self, "已复制", "机器码已复制到剪贴板。")

    def _fill_features(self, rank):
        self.feat_list.clear()
        for i, f in enumerate(VIP_FEATURES, 1):
            unlocked = has_feature(rank, f)
            mark = "✅" if unlocked else "🔒"
            item = QListWidgetItem(f"{mark} {i:>2}. {feature_label(f)}")
            if not unlocked:
                item.setForeground(__import__("PySide6").QtGui.QColor("#888888"))
            self.feat_list.addItem(item)

    def _refresh_status(self):
        from core.license import effective_license
        ok, info = effective_license(config_dir(self.cfg))
        rank = info.get("rank", 0) if ok else 0
        if ok:
            self.status_label.setText(
                "✅ 当前等级：VIP　｜　来源：%s\n已解锁 %d 项 VIP 专属功能。" %
                ("联网批准" if info.get("source") == "cloud" else "本地", len(VIP_FEATURES)))
        else:
            self.status_label.setText(
                "当前等级：普通（未付费）。\n"
                "130 个工具全部可见、单个启动/下载、更新检查、目录管理等基础功能免费。\n"
                "开通 VIP 可解锁 %d 项专属功能（见下方清单）。" % len(VIP_FEATURES))
        self._fill_features(rank)

    def _refresh_network(self):
        """点击即联网查询云端批准状态，实时更新等级。"""
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("正在联网检测…")
        ok, info = check_cloud_license()
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("🔄 立即刷新 VIP 状态（联网检测）")
        if ok:
            self.cfg.set("vip_rank", 1)
            self.cfg.save()
            self.status_label.setText("✅ 已检测到 VIP（联网批准），%d 项专属功能已解锁。" % len(VIP_FEATURES))
            self._fill_features(1)
            QMessageBox.information(self, "刷新成功", "已联网检测到 VIP，专属功能全部解锁。")
        else:
            reason = info.get("reason", "未查询到批准记录")
            if "未批准" in reason or "待审核" in reason:
                msg = "云端还没有你的 VIP 批准记录。\n请确认已付款并在官网提交申请，等待管理员批准后再刷新。"
            else:
                msg = "联网检测失败：%s\n请检查网络后重试。" % reason
            QMessageBox.information(self, "刷新结果", msg)

    def _open_pay_page(self):
        webbrowser.open(PAY_URL)


class ToolManageDialog(QDialog):
    """VIP 工具管理：移除已安装工具（恢复未安装）、清理冻结用户数据。"""

    def __init__(self, cfg: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("VIP 工具管理")
        self.resize(620, 480)
        from core.registry import ToolRegistry
        from core.paths import bundle_dir
        self.registry = ToolRegistry(os.path.join(bundle_dir(), "data", "tools.json"))
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("① 已安装工具（点击移除后恢复为未安装，可重新下载安装）："))
        self.installed_list = QListWidget()
        self.installed_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        layout.addWidget(self.installed_list)
        row1 = QHBoxLayout()
        btn_remove = QPushButton("移除选中的已安装工具")
        btn_remove.clicked.connect(self._remove_installed)
        row1.addWidget(btn_remove)
        row1.addStretch(1)
        layout.addLayout(row1)

        layout.addWidget(QLabel("② 冻结的用户数据归档（点击清理后永久删除）："))
        self.archive_list = QListWidget()
        self.archive_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        layout.addWidget(self.archive_list)
        row2 = QHBoxLayout()
        btn_clean = QPushButton("清理选中的冻结数据")
        btn_clean.clicked.connect(self._clean_frozen)
        btn_refresh = QPushButton("刷新列表")
        btn_refresh.clicked.connect(self._refresh)
        row2.addWidget(btn_clean)
        row2.addWidget(btn_refresh)
        row2.addStretch(1)
        layout.addLayout(row2)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def _refresh(self):
        import shutil
        self.installed_list.clear()
        dl_dir = self.cfg.get("download_dir", "")
        if os.path.isdir(dl_dir):
            for name in sorted(os.listdir(dl_dir)):
                p = os.path.join(dl_dir, name)
                if os.path.isdir(p):
                    tool = self.registry.get(name)
                    label = tool.get("name", name) if tool else name
                    self.installed_list.addItem(QListWidgetItem(f"{label}  [{name}]"))
        if self.installed_list.count() == 0:
            self.installed_list.addItem(QListWidgetItem("（暂无已安装工具）"))
        self.archive_list.clear()
        arc_dir = self.cfg.get("archive_dir", "")
        if os.path.isdir(arc_dir):
            for name in sorted(os.listdir(arc_dir)):
                p = os.path.join(arc_dir, name)
                if os.path.isfile(p) and name.lower().endswith((".zip", ".7z")):
                    self.archive_list.addItem(QListWidgetItem(name))
                elif os.path.isdir(p):
                    self.archive_list.addItem(QListWidgetItem(name + "/"))
        if self.archive_list.count() == 0:
            self.archive_list.addItem(QListWidgetItem("（暂无冻结数据）"))

    def _remove_installed(self):
        import shutil
        items = [x.text() for x in self.installed_list.selectedItems()]
        if not items or "暂无" in items[0]:
            QMessageBox.information(self, "提示", "请先选中要移除的已安装工具。")
            return
        ret = QMessageBox.question(
            self, "确认移除",
            "确定移除选中的 %d 个已安装工具吗？\n移除后它们会回到「未安装」状态，可重新下载安装。" % len(items),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        dl_dir = self.cfg.get("download_dir", "")
        for text in items:
            tid = text.split("[")[-1].rstrip("]") if "[" in text else text
            target = os.path.join(dl_dir, tid)
            if os.path.isdir(target):
                try:
                    shutil.rmtree(target)
                    logger.info("已移除工具：%s", tid)
                except OSError as exc:
                    logger.error("移除失败：%s - %s", tid, exc)
        QMessageBox.information(self, "完成", "已移除选中的工具，它们现在显示为未安装。")
        self._refresh()

    def _clean_frozen(self):
        import shutil
        items = [x.text() for x in self.archive_list.selectedItems()]
        if not items or "暂无" in items[0]:
            QMessageBox.information(self, "提示", "请先选中要清理的冻结数据。")
            return
        ret = QMessageBox.warning(
            self, "⚠️ 确认清理",
            "确定永久删除选中的 %d 项冻结数据吗？此操作不可恢复！" % len(items),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        arc_dir = self.cfg.get("archive_dir", "")
        for text in items:
            name = text.rstrip("/")
            target = os.path.join(arc_dir, name)
            try:
                if os.path.isdir(target):
                    shutil.rmtree(target)
                elif os.path.isfile(target):
                    os.remove(target)
                logger.info("已清理冻结数据：%s", name)
            except OSError as exc:
                logger.error("清理失败：%s - %s", name, exc)
        QMessageBox.information(self, "完成", "已清理选中的冻结数据。")
        self._refresh()


class SettingsDialog(QDialog):
    def __init__(self, cfg: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle(t("set.title"))
        self.resize(600, 300)

        self.edits = {}
        form = QFormLayout()

        labels = {
            "install_dir": t("set.install_dir"),
            "download_dir": t("set.download_dir"),
            "archive_dir": t("set.archive_dir"),
        }
        for key in DIR_KEYS:
            edit = QLineEdit(self.cfg.get(key, ""))
            btn = QPushButton(t("set.browse"))
            btn.clicked.connect(lambda _=False, e=edit: self._browse(e))
            holder = QWidget()
            h = QHBoxLayout(holder)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(edit)
            h.addWidget(btn)
            form.addRow(labels[key], holder)
            self.edits[key] = edit

        # 显示数量档位：只控制列表显示多少工具，不代表已安装数量
        self.tier = QComboBox()
        for n in TIER_OPTIONS:
            label = f"{n} 个（常用）" if n == 15 else (f"{n} 个（全部）" if n == 130 else f"{n} 个")
            self.tier.addItem(label, n)
        cur_tier = int(self.cfg.get("tier", 15))
        idx = self.tier.findData(cur_tier)
        self.tier.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow(t("set.tier"), self.tier)
        form.addRow("", QLabel(t("set.tier.note")))

        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 10)
        self.concurrency.setValue(int(self.cfg.get("concurrency", 3)))
        form.addRow(t("set.concurrency"), self.concurrency)

        self.manifest = QLineEdit(self.cfg.get("manifest_url", ""))
        form.addRow(t("set.manifest"), self.manifest)

        # VIP：自定义沙箱环境变量
        self.sandbox_env = QLineEdit(self.cfg.get("sandbox_env", ""))
        self.sandbox_env.setPlaceholderText(t("set.sandbox.ph"))
        form.addRow(t("set.sandbox"), self.sandbox_env)

        # 授权管理入口
        btn_license = QPushButton(t("set.license"))
        btn_license.clicked.connect(self._open_license)
        form.addRow("", btn_license)

        # VIP 功能：工具与数据管理（普通用户也可点，但未开通会提示）
        btn_manage = QPushButton(t("set.manage"))
        btn_manage.clicked.connect(self._open_manage)
        form.addRow("", btn_manage)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _open_license(self):
        dlg = LicenseDialog(self.cfg, self)
        dlg.exec()

    def _open_manage(self):
        """VIP 工具管理：移除已安装工具、清理冻结数据。"""
        from core.license import effective_license
        ok, info = effective_license(config_dir(self.cfg))
        if not (ok and has_feature(info.get("rank", 0), "uninstall_tool")):
            ret = QMessageBox.question(
                self, "VIP 专属功能",
                "工具管理（移除已安装工具、清理冻结数据）是 VIP 专属功能。\n\n是否前往 VIP 授权中心了解详情？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ret == QMessageBox.Yes:
                self._open_license()
            return
        dlg = ToolManageDialog(self.cfg, self)
        dlg.exec()

    def _browse(self, edit: QLineEdit):
        path = QFileDialog.getExistingDirectory(self, "选择目录", edit.text())
        if path:
            edit.setText(path)

    def _on_save(self):
        # 目录变更：逐个询问是否迁移
        for key in DIR_KEYS:
            old = self.cfg.get(key, "")
            new = self.edits[key].text().strip()
            if not new:
                QMessageBox.warning(self, "设置", f"{key} 不能为空。")
                return
            if new != old and os.path.exists(old):
                ret = QMessageBox.question(
                    self, "目录变更",
                    f"目录已从\n{old}\n改为\n{new}\n\n是否将已有文件迁移到新目录？",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
                )
                if ret == QMessageBox.Yes:
                    result = self.cfg.migrate_directory(key, new)
                    if result["error"]:
                        QMessageBox.critical(self, "迁移失败", result["error"])
                        return
                    logger.info("目录 %s 已迁移 %d 个文件到 %s", key, result["files"], new)
                else:
                    self.cfg.set(key, new)
            else:
                self.cfg.set(key, new)

        new_tier = int(self.tier.currentData())
        old_tier = int(self.cfg.get("tier", 15))
        self.cfg.set("tier", new_tier)
        self.cfg.set("concurrency", self.concurrency.value())
        self.cfg.set("manifest_url", self.manifest.text().strip())
        self.cfg.set("sandbox_env", self.sandbox_env.text().strip())
        self.cfg.save()
        if new_tier != old_tier:
            logger.info("内置应用数量由 %d 调整为 %d", old_tier, new_tier)
            QMessageBox.information(
                self, "内置应用数量已更新",
                f"内置应用数量已调整为 {new_tier} 个。\n"
                f"新增显示的工具可按需下载到临时下载目录。")
        logger.info("设置已保存")
        self.accept()
