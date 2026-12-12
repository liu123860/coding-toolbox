"""更新检查模块：从自有服务器拉取工具清单，比对新增/更新/下架。

合规红线：只访问 manifest_url（自有服务器 JSON），绝不爬取第三方网站。
默认更新源指向工具箱独立官网（发布时会在官网目录放一份 tools.json）。
网络异常返回本地清单并附带中文说明，不再向用户显示「无法联网」错误。
"""
import json
import os
import urllib.request
from typing import Dict, List

from .logger import get_logger
from .paths import bundle_dir

logger = get_logger(__name__)

# 内置默认更新源：工具箱独立官网的 tools.json（静态站需带 sharecode 才能访问）
DEFAULT_MANIFEST_URL = "https://coding-toolbox.app.workbuddy.host/tools.json?sharecode=KMF43KSXC3"


def resolve_manifest_url(configured: str = "") -> str:
    """优先用用户配置，否则用内置默认源。"""
    return (configured or "").strip() or DEFAULT_MANIFEST_URL


def _local_manifest() -> Dict:
    path = os.path.join(bundle_dir(), "data", "tools.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {"version": data.get("version", "0.0.0"),
            "tools": data.get("tools", []), "_source": "local"}


def fetch_remote_manifest(manifest_url: str, timeout: int = 10) -> Dict:
    """拉取清单：优先远程，失败回退本地并标注来源与中文说明。"""
    url = resolve_manifest_url(manifest_url)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ToolboxAlpha/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        data["_source"] = "remote"
        return data
    except Exception as exc:  # noqa: BLE001
        logger.warning("远程清单获取失败，回退本地：%s", exc)
        data = _local_manifest()
        data["_note"] = "当前网络不可用，已使用内置清单。网络恢复后可重新检查更新。"
        return data


def diff_manifests(local: List[Dict], remote: List[Dict]) -> Dict[str, List[Dict]]:
    """比对本地与远程清单，返回新增/更新/下架三类差异。"""
    local_map = {t.get("id"): t for t in local}
    remote_map = {t.get("id"): t for t in remote}

    added = [t for tid, t in remote_map.items() if tid not in local_map]
    removed = [t for tid, t in local_map.items() if tid not in remote_map]
    updated = [
        t for tid, t in remote_map.items()
        if tid in local_map and local_map[tid].get("version") != t.get("version")
    ]
    return {"added": added, "updated": updated, "removed": removed}
