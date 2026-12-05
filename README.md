# 计算机人员专业工具箱神器（Coding Toolbox）

开箱即用、无账号、无广告的 Windows 开发者工具箱。常用工具内置即用，不常用工具按需下载，统一运行环境与目录管理。核心功能永久免费开源（MIT），唯一付费增值功能为批量操作（见 [COMMERCIAL.md](COMMERCIAL.md)）。

- 版本：Beta v0.3
- 平台：Windows 10 / 11（仅 x64）
- 官网：https://v.gd/tHAYou
- 仓库：https://github.com/liu123860/coding-toolbox

## 功能特性

- **工具中心**：共 130 个工具，其中 30 个内置开箱即用，100 个可按需下载到指定目录；列表支持 Ctrl/Shift 多选，单选启动 / 下载免费，**批量启动 / 下载为商业授权增值功能**（见 [COMMERCIAL.md](COMMERCIAL.md)）。
- **内置应用数量**：设置中可在 30 / 50 / 60 / 80 / 100 / 130 之间调整，工具库随数量扩展。
- **自带 Python 运行时**：内置 embeddable Python + PySide6，无需在目标电脑安装 Python 即可运行。
- **统一运行环境**：在工具箱内统一启动各类工具。
- **更新检查**：启动时从官方 JSON 清单检查新增 / 更新 / 下架工具，不爬取第三方网站。
- **退出冻结归档（免费）**：退出时可压缩冻结用户数据、清理临时下载，对所有用户免费开放。
- **目录管理**：安装 / 下载 / 归档目录可自定义，修改时询问迁移，启动时检查可用性。
- **许可合规**：内置工具仅收录许可明确允许再分发的白名单，随包附带许可文本。

> 免费用户可使用完整的工具展示、搜索、单选启动 / 下载、档位切换、目录管理与退出冻结归档；付费仅解锁批量操作。

## 目录结构

```
.
├── 01-产品文档/        产品需求说明书、变更说明
├── 02-程序源码/        Python 源码（PySide6 / Qt6）
│   ├── app/           主窗口、设置对话框、入口
│   ├── core/          路径、配置、工具注册表
│   ├── data/          tools.json（130 个工具清单）
│   ├── requirements.txt
│   └── toolbox.spec   PyInstaller 打包配置（onedir）
├── 03-资源文件/        内置工具下载/展开脚本与 exe 路径映射
├── 04-安装包/          Inno Setup 脚本（仅 x64）
├── 05-官网/            官网静态页面 index.html
└── 06-测试与日志/      各版本测试报告
```

> 第三方工具二进制与 PyInstaller 构建产物不在本仓库内（见 `.gitignore`）。安装包v0.3 以 Release 资产形式提供（525MB，超出普通 Git 单文件上限），下载地址见下节。

## 下载安装包（Beta v0.3，x64）

- **GitHub Release**（点击直接下载）：[计算机人员专业工具箱神器 Beta v0.3](https://github.com/liu123860/coding-toolbox/releases/download/Beta-v0.3/Toolbox-Beta-v0.3-x64-Setup.exe)
- **官网短链**：https://v.gd/tHAYou
- 文件名：`Toolbox-Beta-v0.3-x64-Setup.exe`
- 大小：550,091,889 字节（525MB），Inno Setup 制作，仅 x64；含应用图标与安装时自动创建三个默认目录。
- SHA256：`6ca9cca2af9136977dacab3dd1d1a42da3ca779bd47901c1091f556ddb4b794f`
- 未签名：SmartScreen 提示「未知发布者」属正常，选「更多信息 → 仍要运行」，可用 SHA256 校验完整性。
- Windows 11 智能应用控制（SAC）：若安装或启动提示「应用程序控制策略已阻止此文件」或错误码 4551，需临时把智能应用控制改为「评估模式」或「关闭」，安装并首次启动完成后再调回「开启」。评估模式用过后通常无法再切回，部分新版系统支持随时开关，请以 Windows 实际可选项为准。**完整图文步骤见官网教程页** [`05-官网/sac-guide.html`](05-官网/sac-guide.html)（线上：https://coding-toolbox.app.workbuddy.host/sac-guide.html?sharecode=KMF43KSXC3 ）。
- 默认目录：安装时会自动创建 `toolbox/`、`toolbox/downloads/`、`toolbox/archives/`；即使目录被删除，软件启动时也会自动补齐，无需手动创建。
- 应用图标：`03-资源文件/toolbox.ico`（16/24/32/48/64/96/128/256 多尺寸真 ICO），已用于 exe、安装/卸载程序、开始菜单与桌面快捷方式、窗口标题栏/任务栏；官网 favicon 同款。

## 从源码运行

需要 Python 3.13（x64）：

```bash
cd 02-程序源码
pip install -r requirements.txt
python -m app.main
```

## 从源码构建

1. 用 PyInstaller 按 `toolbox.spec` 打包（onedir）：

   ```bash
   pyinstaller toolbox.spec
   ```

2. 将 `dist/` 产物与 `03-资源文件/builtin-payload/` 中的 30 个内置工具放入安装包源目录。
3. 用 `04-安装包/toolbox-x64.iss` 通过 Inno Setup 6 编译，生成 x64 安装包。

内置工具的下载与展开脚本位于 `03-资源文件/`（`fetch_*.py`、`rebuild_builtin.py`），
`builtin_exe_map.json` 记录每个内置工具主程序的准确路径。

## 开源与商业授权

本软件采用 **Open Core** 模式，**核心功能开源免费（MIT），部分增值功能付费且不开源**。完整边界见 [COMMERCIAL.md](COMMERCIAL.md)。

- **开源免费（MIT）**：130 工具清单、30 内置 + 100 可下载、搜索 / 单选启动下载、档位切换、目录管理、更新检查、内置 Python、激活码验签模块。
- **付费增值（不开源，唯一一项）**：批量操作（多选同时启动/下载，青铜 VIP）。其实现不在本仓库内，仓库只保留可公开审计的验签接口。
- **授权方式**：[独立官网付费页](https://v.gd/tHAYou#pay)填写机器码与微信信息 → 扫码付款 → 管理员核对批准后，软件启动联网自动开通；断网时回退到本地 RSA-2048 离线激活码。

> 免费用户的核心功能完全不受影响；付费仅解锁自动化 / 数据管理类增值能力。

仓库中的工具清单只记录第三方工具的名称、来源与许可信息，不包含其二进制文件。
内置与可下载的第三方工具分别遵循其各自的原始许可（MIT / GPL / LGPL / Apache / BSD / PSF 等），
许可文本随官方安装包附带，版权归各自所有者所有。本仓库不也无法重新授权这些第三方工具。
