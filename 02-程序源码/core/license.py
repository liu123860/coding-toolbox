"""VIP 授权判断（联网批准为主，离线验签仅作内部回退，纯标准库）。

等级体系只有两级：普通（未付费，默认）与 VIP（付费）。
界面已取消激活码入口，统一走「官网自助申请 → 管理员批准 → 软件联网检测」。
本文件保留的 RSA 验签与 load_saved_license 仅供极端离线场景内部回退，界面不暴露。
核心功能始终免费；VIP 专属功能见 FEATURE_MIN_RANK。
"""
import base64
import hashlib
import json
import os
import platform
import subprocess

try:
    from core.public_key import N, E
except ImportError:
    from public_key import N, E


# 授权等级只有两级：普通（未付费，默认）与 VIP（付费）
# 兼容旧云端数据：bronze/silver/diamond 一律视为 VIP，不再出现分级称谓。
TIER_RANK = {
    "free": 0,
    "normal": 0,
    "vip": 1,
    "bronze": 1, "silver": 1, "diamond": 1,  # 旧数据兼容，界面不展示
}
TIER_LABEL = {"free": "普通", "normal": "普通", "vip": "VIP"}
LEGACY_TIERS = ("bronze", "silver", "diamond")

# VIP 专属功能（至少 10 项）。普通用户可用基础功能，VIP 解锁以下全部。
FEATURE_MIN_RANK = {
    "batch": 1,          # 1. 多选批量操作
    "clean_frozen": 1,   # 2. 一键清理冻结数据（删除某工具的用户数据/归档）
    "uninstall_tool": 1, # 3. 卸载已安装工具（恢复为未安装）
    "pin_tool": 1,       # 4. 置顶常用工具（自定义排序）
    "priority_dl": 1,    # 5. 优先下载（更高并发/插队）
    "unlimited_archive": 1,  # 6. 冻结归档不限数量
    "update_all": 1,     # 7. 一键更新所有工具
    "launch_args": 1,    # 8. 自定义启动参数
    "config_export": 1,  # 9. 配置导入导出
    "stats": 1,          # 10. 使用统计面板（启动次数/时长）
    "custom_sandbox": 1, # 11. 自定义沙箱环境变量
    "auto_freeze": 1,    # 12. 退出自动冻结归档
    "language_switch": 1, # 13. 中英文界面切换
}
FEATURE_LABEL = {
    "batch": "多选批量操作",
    "clean_frozen": "一键清理冻结数据",
    "uninstall_tool": "卸载已安装工具",
    "pin_tool": "置顶常用工具",
    "priority_dl": "优先下载",
    "unlimited_archive": "归档不限量",
    "update_all": "一键更新全部",
    "launch_args": "自定义启动参数",
    "config_export": "配置导入导出",
    "stats": "使用统计面板",
    "custom_sandbox": "自定义沙箱变量",
    "auto_freeze": "退出自动冻结",
    "language_switch": "中英文切换",
}
VIP_FEATURES = tuple(FEATURE_MIN_RANK.keys())  # 共 13 项


def normalize_tier(tier):
    """把任意等级归一化为 vip / free 两级，供界面显示与权限判断。"""
    t = str(tier or "free").lower()
    if t in TIER_RANK and TIER_RANK[t] >= 1:
        return "vip"
    return "free"


def has_feature(rank, feature):
    """判断某授权等级是否解锁指定付费功能。"""
    return rank >= FEATURE_MIN_RANK.get(feature, 999)


def machine_id():
    """生成本机机器码：主板序列号 + 系统盘卷序列号，做 SHA256 取前 16 位。"""
    parts = []
    try:
        out = subprocess.check_output(
            ["wmic", "baseboard", "get", "SerialNumber", "/value"],
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode(errors="ignore")
        if "=" in out:
            parts.append(out.split("=", 1)[1].strip())
    except Exception:
        pass
    try:
        out = subprocess.check_output(
            ["wmic", "volume", "get", "SerialNumber", "/value"],
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode(errors="ignore")
        for line in out.splitlines():
            if "=" in line and line.strip():
                parts.append(line.split("=", 1)[1].strip())
                break
    except Exception:
        pass
    raw = "|".join(p for p in parts if p) or (platform.node() + platform.machine())
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _b64url_decode(s):
    s += "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s.encode())


def _verify_signature(payload_bytes, sig_bytes):
    """RSA-PKCS#1 v1.5 验签： pow(sig,e,n) == 00 01 FF..00 || DigestInfo(SHA256)。"""
    try:
        m = pow(int.from_bytes(sig_bytes, "big"), E, N)
        em = m.to_bytes((N.bit_length() + 7) // 8, "big")
        digest = hashlib.sha256(payload_bytes).digest()
        # SHA256 的 DigestInfo 前缀（ASN.1）
        prefix = bytes.fromhex("3031300d060960864801650304020105000420")
        expected = b"\x00\x01" + b"\xff" * (len(em) - 3 - len(prefix) - len(digest)) + b"\x00" + prefix + digest
        return em == expected
    except Exception:
        return False


def verify_license(code, expected_mid=None):
    """验证激活码，返回 (ok, info)。"""
    if not code or not isinstance(code, str):
        return False, {"reason": "激活码为空"}
    code = code.strip()
    try:
        payload_b64, sig_b64 = code.split(".", 1)
        payload_bytes = _b64url_decode(payload_b64)
        sig_bytes = _b64url_decode(sig_b64)
    except Exception:
        return False, {"reason": "激活码格式错误"}
    if not _verify_signature(payload_bytes, sig_bytes):
        return False, {"reason": "签名验证失败（激活码无效或被篡改）"}
    try:
        data = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return False, {"reason": "激活码内容解析失败"}
    tier = data.get("tier", "free")
    exp = data.get("exp", "")
    mid = data.get("mid", "")
    if tier not in TIER_RANK:
        return False, {"reason": "未知授权等级"}
    if exp and exp < __import__("datetime").date.today().isoformat():
        return False, {"reason": "授权已过期（%s）" % exp}
    check_mid = expected_mid if expected_mid is not None else machine_id()
    if mid and mid != check_mid:
        return False, {"reason": "激活码与本机不匹配（机器码不一致）"}
    norm = normalize_tier(tier)
    return True, {
        "tier": norm,
        "label": TIER_LABEL[norm],
        "exp": exp or "永久",
        "rank": TIER_RANK[norm],
    }


def load_saved_license(cfg_dir):
    """读取本地保存的激活码并验证，返回 (ok, info)。"""
    path = os.path.join(cfg_dir, "license.dat")
    if not os.path.exists(path):
        return False, {"reason": "未激活"}
    try:
        with open(path, "r", encoding="utf-8") as f:
            code = f.read().strip()
        return verify_license(code)
    except Exception as e:
        return False, {"reason": "读取授权失败: %s" % e}


def save_license(cfg_dir, code):
    ok, info = verify_license(code)
    if not ok:
        return False, info
    os.makedirs(cfg_dir, exist_ok=True)
    with open(os.path.join(cfg_dir, "license.dat"), "w", encoding="utf-8") as f:
        f.write(code.strip())
    return True, info

# ============ 联网授权查询（云端批准状态） ============
# 官网付费申请经管理员批准后，软件每次启动用本机机器码联网查询，
# 云端返回 approved + 等级即开通对应增值功能；网络异常时静默回退到本地激活码。
CLOUD_ENDPOINT = "https://coding-toolbox.app.workbuddy.host"
CLOUD_ACCESS_KEY = "wbpk_UN1wrzczmKoQKQ3LlRmSyJ_z6IVdlogFgfQK1fTCBv0LkUmtQd6g7SQ"
CLOUD_RPC = "/.cloud/database/rest/rpc/check_license"


def check_cloud_license(mid=None):
    """联网查询云端批准状态，返回 (ok, info)。不抛异常，失败返回 (False, reason)。"""
    import urllib.request
    import urllib.error
    mid = mid or machine_id()
    try:
        body = json.dumps({"p_machine_code": mid}).encode("utf-8")
        req = urllib.request.Request(
            CLOUD_ENDPOINT + CLOUD_RPC,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-wb-webapp-access-key": CLOUD_ACCESS_KEY,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8")
        rows = json.loads(raw) if raw.strip() else []
        if isinstance(rows, list) and rows:
            row = rows[0]
            status = str(row.get("status", "")).lower()
            tier = row.get("tier", "vip")
            if status == "approved" and tier in TIER_RANK:
                norm = normalize_tier(tier)
                return True, {
                    "tier": norm,
                    "label": TIER_LABEL[norm] + "（联网批准）",
                    "exp": "云端批准",
                    "rank": TIER_RANK[norm],
                    "source": "cloud",
                }
        return False, {"reason": "云端未批准或申请待审核"}
    except Exception as e:
        return False, {"reason": "联网查询失败：%s" % e}


def effective_license(cfg_dir):
    """综合授权状态：优先联网批准，未批准/失败时回退本地激活码。"""
    ok, info = check_cloud_license()
    if ok:
        return ok, info
    return load_saved_license(cfg_dir)
