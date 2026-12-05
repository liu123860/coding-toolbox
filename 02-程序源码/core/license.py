"""商业授权验证（离线验签，纯标准库，无任何第三方依赖）。

设计原则：
- 只内置 RSA 公钥 (n, e)，可公开；私钥由发布者离线保管，绝不随软件分发。
- 激活码 = base64url(payload) + "." + base64url(sig)，payload 为 JSON：
    {"tier": "bronze|silver|diamond", "exp": "YYYY-MM-DD", "mid": "<机器码哈希>", "nonce": "..."}
- sig 为发布者用 RSA-2048 私钥对 payload 字节的 SHA256 摘要签名（PKCS#1 v1.5）。
- 本地验证：pow(int(sig), e, n) 还原编码摘要，与 payload 的 SHA256 比对。
- 机器码绑定：激活码与本机机器码必须一致，防止一码多机传播。

付费功能（商业授权）范围见 COMMERCIAL.md；核心功能始终免费可用。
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


# 授权等级 -> 可解锁的最高档位
TIER_RANK = {"free": 0, "bronze": 1, "silver": 2, "diamond": 3}
TIER_LABEL = {"bronze": "青铜 VIP", "silver": "星耀 VIP", "diamond": "钻石 VIP"}
# 付费增值功能 -> 所需最低等级 rank
FEATURE_MIN_RANK = {
    "batch": 1,     # 批量操作（多选同时启动/下载）：青铜及以上（唯一付费增值功能）
    # 退出冻结归档已改为免费功能，不再需要授权
}
FEATURE_LABEL = {"batch": "批量操作"}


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
    return True, {
        "tier": tier,
        "label": TIER_LABEL.get(tier, tier),
        "exp": exp or "永久",
        "rank": TIER_RANK[tier],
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
            tier = row.get("tier", "bronze")
            if status == "approved" and tier in TIER_RANK:
                return True, {
                    "tier": tier,
                    "label": TIER_LABEL.get(tier, tier) + "（联网批准）",
                    "exp": "云端批准",
                    "rank": TIER_RANK[tier],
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
