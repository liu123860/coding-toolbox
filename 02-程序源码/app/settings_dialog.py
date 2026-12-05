"""设置窗口：目录配置、并发数、更新源、授权管理；修改目录时询问是否迁移。"""
import os
import webbrowser

from PySide6.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QPushButton, QFileDialog,
    QSpinBox, QMessageBox, QVBoxLayout, QDialogButtonBox, QComboBox,
    QHBoxLayout, QWidget, QLabel, QGroupBox,
)

from core.config import ConfigManager, DIR_KEYS, TIER_OPTIONS
from core.logger import get_logger
from core.license import (
    machine_id, verify_license, load_saved_license, save_license,
    TIER_LABEL, FEATURE_MIN_RANK, FEATURE_LABEL, has_feature,
)

logger = get_logger(__name__)

# 授权说明页地址（工具箱独立官网）
PAY_URL = "https://v.gd/tHAYou#license"


def config_dir(cfg: ConfigManager) -> str:
    return os.path.dirname(os.path.abspath(cfg.config_path))


class LicenseDialog(QDialog):
    """授权管理对话框：显示机器码、激活码输入、授权状态、跳转付费页。"""

    def __init__(self, cfg: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("授权管理")
        self.resize(560, 360)
        self._build_ui()
        self._refresh_status()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 当前授权状态
        self.status_group = QGroupBox("当前授权状态")
        status_layout = QVBoxLayout(self.status_group)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_label)
        layout.addWidget(self.status_group)

        # 机器码
        mid_layout = QHBoxLayout()
        mid_layout.addWidget(QLabel("本机机器码："))
        mid = machine_id()
        self.mid_label = QLabel(mid)
        self.mid_label.setStyleSheet("font-family:Consolas; font-weight:bold; color:#1a5fb4;")
        mid_layout.addWidget(self.mid_label)
        btn_copy = QPushButton("复制")
        btn_copy.clicked.connect(self._copy_mid)
        mid_layout.addWidget(btn_copy)
        mid_layout.addStretch(1)
        layout.addLayout(mid_layout)
        hint = QLabel("开通增值功能：复制本机机器码 → 官网付费页填写机器码与微信信息 → 付款 → 管理员核对批准后，软件启动联网自动开通。若已批准但软件未显示，请重启软件让它重新联网检测。")
        hint.setStyleSheet("color:#57606a; font-size:12px;")
        layout.addWidget(hint)

        # 激活码输入
        code_group = QGroupBox("输入激活码")
        code_layout = QVBoxLayout(code_group)
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("粘贴激活码后点「激活」")
        code_layout.addWidget(self.code_edit)
        btn_row = QHBoxLayout()
        btn_activate = QPushButton("激活")
        btn_activate.clicked.connect(self._activate)
        btn_pay = QPushButton("前往付费页")
        btn_pay.clicked.connect(self._open_pay_page)
        btn_row.addWidget(btn_activate)
        btn_row.addWidget(btn_pay)
        btn_row.addStretch(1)
        code_layout.addLayout(btn_row)
        layout.addWidget(code_group)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def _copy_mid(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.mid_label.text())
        QMessageBox.information(self, "已复制", "机器码已复制到剪贴板。")

    def _refresh_status(self):
        from core.license import effective_license
        ok, info = effective_license(config_dir(self.cfg))
        if ok:
            rank = info.get("rank", 0)
            unlocked = [FEATURE_LABEL[f] for f in FEATURE_MIN_RANK
                        if has_feature(rank, f)]
            self.status_label.setText(
                "✅ 已激活：%s\n到期：%s\n已解锁：%s" %
                (info.get("label", info.get("tier")), info.get("exp"),
                 "、".join(unlocked) if unlocked else "基础功能")
            )
        else:
            self.status_label.setText(
                "⚠️ 未开通增值功能（免费版）：130 个工具全部可见、单个启动/下载、更新检查、目录管理、退出冻结归档均免费。\n"
                "唯一付费增值功能：批量操作（多选同时启动/下载）。在官网付费页提交机器码与微信信息，管理员核对批准后联网自动开通。\n"
                "若已批准但软件未显示，请重启软件让它重新联网检测。"
            )

    def _activate(self):
        code = self.code_edit.text().strip()
        if not code:
            QMessageBox.warning(self, "激活", "请先粘贴激活码。")
            return
        ok, info = save_license(config_dir(self.cfg), code)
        if ok:
            QMessageBox.information(
                self, "激活成功",
                "已激活：%s\n到期：%s" % (info.get("label"), info.get("exp")),
            )
            self.code_edit.clear()
            self._refresh_status()
        else:
            QMessageBox.warning(self, "激活失败", info.get("reason", "激活码无效"))

    def _open_pay_page(self):
        webbrowser.open(PAY_URL)


class SettingsDialog(QDialog):
    def __init__(self, cfg: ConfigManager, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("设置中心")
        self.resize(600, 300)

        self.edits = {}
        form = QFormLayout()

        labels = {
            "install_dir": "安装目录",
            "download_dir": "临时下载目录",
            "archive_dir": "用户数据冻结归档目录",
        }
        for key in DIR_KEYS:
            edit = QLineEdit(self.cfg.get(key, ""))
            btn = QPushButton("浏览…")
            btn.clicked.connect(lambda _=False, e=edit: self._browse(e))
            holder = QWidget()
            h = QHBoxLayout(holder)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(edit)
            h.addWidget(btn)
            form.addRow(labels[key], holder)
            self.edits[key] = edit

        # 内置应用数量：所有档位自由切换（130 个工具始终全部可见）
        self.tier = QComboBox()
        for n in TIER_OPTIONS:
            self.tier.addItem(f"{n} 个", n)
        cur_tier = int(self.cfg.get("tier", 30))
        idx = self.tier.findData(cur_tier)
        self.tier.setCurrentIndex(idx if idx >= 0 else 0)
        form.addRow("内置应用数量", self.tier)

        self.concurrency = QSpinBox()
        self.concurrency.setRange(1, 10)
        self.concurrency.setValue(int(self.cfg.get("concurrency", 3)))
        form.addRow("下载并发数", self.concurrency)

        self.manifest = QLineEdit(self.cfg.get("manifest_url", ""))
        form.addRow("更新源地址", self.manifest)

        # 授权管理入口
        btn_license = QPushButton("授权管理（付费增值功能）")
        btn_license.clicked.connect(self._open_license)
        form.addRow("", btn_license)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _open_license(self):
        dlg = LicenseDialog(self.cfg, self)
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
        old_tier = int(self.cfg.get("tier", 30))
        self.cfg.set("tier", new_tier)
        self.cfg.set("concurrency", self.concurrency.value())
        self.cfg.set("manifest_url", self.manifest.text().strip())
        self.cfg.save()
        if new_tier != old_tier:
            logger.info("内置应用数量由 %d 调整为 %d", old_tier, new_tier)
            QMessageBox.information(
                self, "内置应用数量已更新",
                f"内置应用数量已调整为 {new_tier} 个。\n"
                f"新增显示的工具可按需下载到临时下载目录。")
        logger.info("设置已保存")
        self.accept()
