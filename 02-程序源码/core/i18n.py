"""中英文切换（VIP 功能）：纯字典 + 显式 retranslate 刷新。

设计说明（避坑）：
- Qt 的 tr() 在控件构造时即定稿，运行时 installTranslator 不会自动刷新已有控件；
  .qm 方案还需 lupdate/lrelease 工具链与打包资源，成本高。
- 本模块用纯文案字典 + 显式 retranslate_all() 遍历顶层窗口刷新，零外部依赖，
  无需修改 PyInstaller spec，切换即时生效并持久化到 config.json 的 language 字段。
"""
import json

LANG_ZH = "zh"
LANG_EN = "en"
SUPPORTED = (LANG_ZH, LANG_EN)

TEXTS = {
    "zh": {
        "app.name": "计算机人员专业工具箱神器",
        "main.title": "计算机人员专业工具箱神器 {ver}",
        "main.search.label": "搜索：",
        "main.search.ph": "搜索工具名称 / 类别…（列表可 Ctrl/Shift 多选）",
        "main.btn.settings": "设置",
        "main.btn.update": "检查更新",
        "main.btn.license.free": "🔓 免费版 · 升级",
        "main.btn.license.vip": "✅ VIP",
        "main.tab.builtin": "内置工具",
        "main.tab.download": "可下载工具",
        "main.tab.tasks": "下载任务",
        "main.col.name": "名称",
        "main.col.category": "类别",
        "main.col.version": "版本",
        "main.col.license": "许可",
        "main.col.status": "状态",
        "main.col.desc": "说明",
        "main.btn.launch": "启动 / 下载选中工具（可多选）",
        "main.btn.folder": "打开下载目录",
        "main.btn.site": "打开官网",
        "main.btn.vip": "VIP 功能面板",
        "main.btn.lang": "🌐 中 / EN",
        "main.dl.empty": "暂无下载任务",
        "main.dl.running": "正在下载（{n} 个任务）：{name} ← {url}",
        "st.ready": "可用",
        "st.notinstalled": "未安装",
        "st.downloaded": "已下载",
        "st.downloading": "下载中",
        "st.notdownloaded": "未下载",
        "msg.tip": "提示",
        "msg.select_tool": "请先在列表中选中工具（可 Ctrl/Shift 多选）。",
        "msg.batch.title": "批量操作需 VIP",
        "msg.batch.body": "普通用户每次只能启动 / 下载 1 个工具。\n\n「多选批量操作」是 VIP 专属功能之一（VIP 共 13 项专属功能）。\n是否前往 VIP 授权中心了解详情？",
        "msg.batch.result": "批量操作结果",
        "msg.launched": "已启动 {n} 个：",
        "msg.downloaded": "已开始下载 {n} 个：",
        "msg.opened": "已打开官网 {n} 个：",
        "msg.unhandled": "未处理 {n} 个：",
        "msg.started": "已启动",
        "msg.started.body": "「{name}」{msg}",
        "msg.startfail": "启动失败",
        "msg.startfail.body": "「{name}」{msg}",
        "msg.toolmissing": "工具缺失",
        "msg.toolmissing.body": "{name} 未找到主程序，请检查安装目录或重新安装工具箱。",
        "msg.done": "下载完成",
        "msg.done.body": "「{name}」已下载到指定目录，可直接启动使用。\n\n{path}",
        "msg.dlfail": "下载失败",
        "msg.dlfail.body": "{name} 下载失败：\n{err}",
        "msg.update": "更新检查",
        "msg.updatefail": "更新检查失败",
        "msg.updatefail.body": "读取清单时出现问题，已使用内置清单。请稍后重试。",
        "vip.panel.title": "VIP 功能面板（共 {n} 项）",
        "vip.panel.goto": "前往 VIP 授权中心",
        "vip.panel.updateall": "一键更新全部（VIP）",
        "vip.panel.stats": "使用统计（VIP）",
        "vip.panel.exclusive": "VIP 专属",
        "vip.panel.exclusive.body": "「{name}」是 VIP 专属功能，请先开通 VIP。",
        "vip.stats.title": "使用统计",
        "vip.lang.title": "中英文切换",
        "vip.lang.body": "界面语言已切换为「{lang}」。",
        "vip.lang.locked": "「中英文切换」是 VIP 专属功能（VIP 共 13 项专属功能）。\n是否前往 VIP 授权中心了解详情？",
        "set.title": "设置中心",
        "set.install_dir": "安装目录",
        "set.download_dir": "临时下载目录",
        "set.archive_dir": "用户数据冻结归档目录",
        "set.browse": "浏览…",
        "set.tier": "列表显示数量",
        "set.tier.note": "说明：仅控制列表显示数量，不代表已安装数量；15=常用工具，130=全部工具。",
        "set.concurrency": "下载并发数",
        "set.manifest": "更新源地址（留空用默认）",
        "set.sandbox": "沙箱环境变量（VIP）",
        "set.sandbox.ph": "每行 KEY=VALUE，如 TZ=Asia/Shanghai（VIP 功能）",
        "set.license": "VIP 授权中心（普通 / VIP 两级）",
        "set.manage": "VIP 工具管理：移除已安装工具 / 清理冻结数据",
        # VIP 功能项名称（与 core.license.FEATURE_MIN_RANK 的 key 对应）
        "feat.batch": "多选批量操作",
        "feat.clean_frozen": "一键清理冻结数据",
        "feat.uninstall_tool": "卸载已安装工具",
        "feat.pin_tool": "置顶常用工具",
        "feat.priority_dl": "优先下载",
        "feat.unlimited_archive": "归档不限量",
        "feat.update_all": "一键更新全部",
        "feat.launch_args": "自定义启动参数",
        "feat.config_export": "配置导入导出",
        "feat.stats": "使用统计面板",
        "feat.custom_sandbox": "自定义沙箱变量",
        "feat.auto_freeze": "退出自动冻结",
        "feat.language_switch": "中英文切换",
        # 运行期提示
        "msg.checkfail": "启动检查未通过",
        "msg.checkfail.body": "以下目录存在问题：",
        "msg.toolmissing.body2": "{name} 未找到主程序，请检查安装目录或重新安装工具箱。",
        "msg.nourl": "暂无下载地址",
        "msg.nourl.body": "「{name}」暂未提供可直接下载的文件，请在后续版本更新后再试。",
        "msg.busy.body": "{name} 正在下载中。",
        "msg.needweb": "需从官网获取",
        "msg.needweb.body": "「{name}」暂无免安装的直链程序（官网不提供可直接下载的绿色版）。",
        "msg.stats.body": "工具总数：{total} 个（内置 {b} / 可下载 {d}）\n当前显示档位：{tier} 个\n已安装工具：{inst} 个\n本次运行工具：{run} 个\n当前等级：{lv}",
        "msg.exit": "退出处理",
        "msg.exit.body": "工具「{name}」本次运行已结束。\n是否将其用户数据冻结压缩到归档目录？",
        "msg.exit2.body": "是否将「{name}」从临时下载目录删除？",
        "msg.frozen": "冻结完成",
        "msg.frozen.body": "用户数据已归档：",
        "msg.lv.vip": "VIP",
        "msg.lv.free": "普通",
    },
    "en": {
        "app.name": "Coding Toolbox Pro",
        "main.title": "Coding Toolbox Pro {ver}",
        "main.search.label": "Search:",
        "main.search.ph": "Search tool name / category… (Ctrl/Shift multi-select)",
        "main.btn.settings": "Settings",
        "main.btn.update": "Check Updates",
        "main.btn.license.free": "🔓 Free · Upgrade",
        "main.btn.license.vip": "✅ VIP",
        "main.tab.builtin": "Built-in Tools",
        "main.tab.download": "Downloadable Tools",
        "main.tab.tasks": "Downloads",
        "main.col.name": "Name",
        "main.col.category": "Category",
        "main.col.version": "Version",
        "main.col.license": "License",
        "main.col.status": "Status",
        "main.col.desc": "Description",
        "main.btn.launch": "Launch / Download Selected (multi-select)",
        "main.btn.folder": "Open Download Folder",
        "main.btn.site": "Open Website",
        "main.btn.vip": "VIP Feature Panel",
        "main.btn.lang": "🌐 中 / EN",
        "main.dl.empty": "No download tasks",
        "main.dl.running": "Downloading ({n} tasks): {name} ← {url}",
        "st.ready": "Ready",
        "st.notinstalled": "Not installed",
        "st.downloaded": "Downloaded",
        "st.downloading": "Downloading",
        "st.notdownloaded": "Not downloaded",
        "msg.tip": "Tip",
        "msg.select_tool": "Please select a tool in the list first (Ctrl/Shift multi-select).",
        "msg.batch.title": "Batch requires VIP",
        "msg.batch.body": "Free users can launch / download 1 tool at a time.\n\nMulti-select batch is a VIP feature (13 VIP features in total).\nOpen the VIP center to learn more?",
        "msg.batch.result": "Batch Results",
        "msg.launched": "Launched {n}:",
        "msg.downloaded": "Started {n} downloads:",
        "msg.opened": "Opened {n} websites:",
        "msg.unhandled": "Unhandled {n}:",
        "msg.started": "Started",
        "msg.started.body": "\"{name}\" {msg}",
        "msg.startfail": "Launch Failed",
        "msg.startfail.body": "\"{name}\" {msg}",
        "msg.toolmissing": "Tool Missing",
        "msg.toolmissing.body": "{name}: main program not found. Check the install directory or reinstall.",
        "msg.done": "Download Complete",
        "msg.done.body": "\"{name}\" downloaded to the target folder and is ready to use.\n\n{path}",
        "msg.dlfail": "Download Failed",
        "msg.dlfail.body": "{name} download failed:\n{err}",
        "msg.update": "Update Check",
        "msg.updatefail": "Update Check Failed",
        "msg.updatefail.body": "Could not read the manifest; using the built-in list. Please retry later.",
        "vip.panel.title": "VIP Feature Panel ({n} features)",
        "vip.panel.goto": "Open VIP Center",
        "vip.panel.updateall": "Update All (VIP)",
        "vip.panel.stats": "Usage Stats (VIP)",
        "vip.panel.exclusive": "VIP Only",
        "vip.panel.exclusive.body": "\"{name}\" is a VIP-only feature. Please upgrade to VIP first.",
        "vip.stats.title": "Usage Stats",
        "vip.lang.title": "Language Switch",
        "vip.lang.body": "Interface language switched to {lang}.",
        "vip.lang.locked": "Language Switch is a VIP-only feature (13 VIP features in total).\nOpen the VIP center to learn more?",
        "set.title": "Settings",
        "set.install_dir": "Install directory",
        "set.download_dir": "Temporary download directory",
        "set.archive_dir": "User data archive directory",
        "set.browse": "Browse…",
        "set.tier": "List item count",
        "set.tier.note": "Note: only controls how many tools are listed, not how many are installed; 15 = common tools, 130 = all tools.",
        "set.concurrency": "Download concurrency",
        "set.manifest": "Manifest URL (blank = default)",
        "set.sandbox": "Sandbox variables (VIP)",
        "set.sandbox.ph": "One KEY=VALUE per line, e.g. TZ=Asia/Shanghai (VIP feature)",
        "set.license": "VIP Center (Free / VIP)",
        "set.manage": "VIP Tools: remove installed / clean frozen data",
        "feat.batch": "Multi-select batch operations",
        "feat.clean_frozen": "One-click clean frozen data",
        "feat.uninstall_tool": "Uninstall installed tools",
        "feat.pin_tool": "Pin favorite tools",
        "feat.priority_dl": "Priority download",
        "feat.unlimited_archive": "Unlimited archives",
        "feat.update_all": "Update all tools",
        "feat.launch_args": "Custom launch arguments",
        "feat.config_export": "Config import / export",
        "feat.stats": "Usage statistics panel",
        "feat.custom_sandbox": "Custom sandbox variables",
        "feat.auto_freeze": "Auto-freeze on exit",
        "feat.language_switch": "Chinese / English switch",
        "msg.checkfail": "Startup check failed",
        "msg.checkfail.body": "The following directories have problems:",
        "msg.toolmissing.body2": "{name}: main program not found. Check the install directory or reinstall.",
        "msg.nourl": "No download URL",
        "msg.nourl.body": "\"{name}\" has no directly downloadable file yet. Please try in a later version.",
        "msg.busy.body": "{name} is downloading.",
        "msg.needweb": "Get from official website",
        "msg.needweb.body": "\"{name}\" has no portable direct link (the official site offers no portable build).",
        "msg.stats.body": "Total tools: {total} (built-in {b} / downloadable {d})\nList tier: {tier}\nInstalled: {inst}\nRunning this session: {run}\nCurrent tier: {lv}",
        "msg.exit": "On Exit",
        "msg.exit.body": "Tool \"{name}\" has finished this session.\nFreeze and archive its user data?",
        "msg.exit2.body": "Remove \"{name}\" from the temporary download folder?",
        "msg.frozen": "Freeze Complete",
        "msg.frozen.body": "User data archived at:",
        "msg.lv.vip": "VIP",
        "msg.lv.free": "Free",
    },
}

_current = LANG_ZH


def t(key, **kwargs):
    """取当前语言文案，缺失时回退中文，再回退 key 本身。"""
    table = TEXTS.get(_current, TEXTS[LANG_ZH])
    s = table.get(key, TEXTS[LANG_ZH].get(key, key))
    if kwargs:
        try:
            return s.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return s
    return s


def feature_label(key):
    """取 VIP 功能项的当前语言名称，缺失回退中文 FEATURE_LABEL。"""
    s = t("feat." + key)
    if s == "feat." + key:  # 字典未命中
        try:
            from core.license import FEATURE_LABEL
            return FEATURE_LABEL.get(key, key)
        except Exception:
            return key
    return s


def current_language():
    return _current


def set_language(lang):
    global _current
    _current = lang if lang in SUPPORTED else LANG_ZH


def load_from_config(cfg):
    """从 ConfigManager 读取持久化语言偏好。"""
    set_language(str(cfg.get("language", LANG_ZH) or LANG_ZH).lower())


def retranslate_all(app=None):
    """遍历所有顶层窗口，调用其 retranslate() 刷新文本（切换即时生效）。"""
    from PySide6.QtWidgets import QApplication
    app = app or QApplication.instance()
    if not app:
        return
    for w in app.topLevelWidgets():
        fn = getattr(w, "retranslate", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
