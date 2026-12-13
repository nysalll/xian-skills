"""Conservative limits for static client evidence. No role implies runtime reachability."""

from __future__ import annotations

import json
import re
from pathlib import Path

from xian_skills.errors import XianError
from xian_skills.query.engine import search_text


def check_sources(provenance: dict, tables: Path | None, lua: Path | None, channel: str) -> list[str]:
    """Catch mixed builds before combining evidence. Catalog copies may live outside the workspace."""
    warnings = []
    expected = dict(provenance)
    if channel:
        if expected.get("channel") and channel != expected["channel"]:
            raise XianError(f"请求渠道 {channel} 与索引渠道 {expected['channel']} 不一致，请更换索引。")
        expected["channel"] = channel
    parents = {p.parent for p in (tables, lua) if p}
    for root in sorted(parents):
        path = root / "build_report.json"
        if not path.is_file():
            warnings.append("缺少构建报告，导表与源码是否同版需单独核实。")
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise XianError(f"无法核对构建报告 {path}：{exc}") from exc
        if not isinstance(report, dict):
            raise XianError(f"构建报告结构异常：{path}")
        for key in ("channel", "version", "snapshot"):
            value = report.get(key)
            if value and expected.get(key) and value != expected[key]:
                raise XianError(f"来源冲突：{key}={expected[key]} 与 {path} 中的 {value} 不一致，停止合并。")
            if value:
                expected[key] = value
            else:
                warnings.append(f"构建报告缺少 {key}，需核对来源。")
        if report.get("ok") is False or report.get("warnings"):
            warnings.append("构建存在缺口或冲突，未命中不代表废弃。请核对 build_report.json 的 warnings。")
    if len(parents) > 1:
        warnings.append("导表和源码来自不同工作区，不能仅按目录名推定同版。")
    return list(dict.fromkeys(warnings))


_LEGACY = re.compile(r"(?:^|[/_.])(?:old|legacy|deprecated|obsolete|bak|unused|test|mock)(?:$|[/_.])")
_DISPLAY = re.compile(
    r"(?:^|[/_.])(?:window|windows|ui|view|views|red_dot|redpoint|desc_mgr|tips?)(?:[/_.]|$)"
)
_REMOTE = re.compile(r"\b(?:msg|rsp|resp|response|s2c|server_data|server_info|packet)\s*[.:\[]", re.I)
_SEND = re.compile(r"\b(?:send|request|send_msg|send_message|send_request|rpc)\s*\(", re.I)
_UI_CALL = re.compile(r"\b(?:set_text|settext|set_label|show_tip|set_red_dot|set_visible)\s*\(", re.I)

ROLES = {
    "legacy_hint": "疑似历史或测试分支，需找到本版调用入口；不能仅凭命名判定废弃。",
    "definition": "只定位到定义，需查调用者和入口条件。",
    "remote_hint": "消息或回包字段线索，需区分下发值和本地加工；不能反推服务端生成算法。",
    "request": "请求参数只说明客户端想做什么，不能证明服务端接受或实际扣除。",
    "state": "角色或缓存状态读取；追踪写入来源，不把当前值或缺省值当成固定规则。",
    "display": "界面、红点或描述线索，只核对显示条件，不能外推实际效果。",
    "write": "赋值或初始化线索；默认值可能被覆盖，需找后续写入和读取。",
    "reference": "代码引用候选，需核对完整函数、调用方、条件及结果用途。",
}


def _role(rel: str, code: str, term: str) -> str:
    path = rel.lower()
    if _LEGACY.search(path) or _LEGACY.search(term.lower()) or re.search(r"\bif\s+false\s+then\b", code):
        return "legacy_hint"
    key = re.escape(term)
    if re.search(rf"\bfunction\s+[\w.:]*\b{key}\s*\(|\b{key}\s*=\s*function\b", code, re.I):
        return "definition"
    if _SEND.search(code):
        return "request"
    if _REMOTE.search(code) or re.search(r"(?:^|/)(?:messages?|s2c|msg)(?:/|_)", path):
        return "remote_hint"
    if _DISPLAY.search(path) or _UI_CALL.search(code):
        return "display"
    if re.search(r"\b(?:ME_MGR|PLAYER_MGR|ROLE_MGR)\s*[.:]\s*query\s*\(|\b(?:get_dbase|query)\s*\(", code):
        return "state"
    if re.search(rf"""\b{key}\b(?:['"]\s*\])?\s*=(?!=)""", code, re.I):
        return "write"
    return "reference"


def find_references(root: Path, terms: list[str]) -> tuple[list[dict], list[str]]:
    """Search all keys in one pass; keep separate roles even for a shared key."""
    keys = sorted(set(filter(None, terms)), key=len, reverse=True)
    if not keys:
        return [], ["没有可用检索词，需提供具体内部字段或函数名。"]
    pattern = "|".join(
        rf"(?<![a-zA-Z0-9_]){re.escape(k)}(?![a-zA-Z0-9_])" if k.isascii() else re.escape(k) for k in keys
    )
    rx = re.compile(pattern)
    result = search_text(root, pattern, limit=24, regex=True, logic_only=True, context=1)
    groups = {}
    warnings = []
    for hit in result["matches"]:
        code = hit.pop("code", hit["snippet"])
        for term in dict.fromkeys(m[0] for m in rx.finditer(code)):
            role = _role(hit["rel"], code, term)
            groups.setdefault((term, role), []).append(hit)
    if result["skipped_oversize"] or result["unreadable_files"]:
        warnings.append(
            f"检索跳过 {result['skipped_oversize']} 个过大文件、{result['unreadable_files']} 个不可读文件。"
        )
    if result["limited"] or any(len(hits) > 6 for hits in groups.values()):
        warnings.append("检索达到抽样上限，不能排除其他入口或反例。")
    if not groups:
        warnings.append(
            "未找到静态引用。可能存在动态键、别名、旧表或反编译缺口，不能判定废弃或仅服务端实现。"
        )
    else:
        missing = sorted(set(keys) - {term for term, role in groups})
        if missing:
            warnings.append(f"未命中的检索词：{'、'.join(missing[:6])}。不能用其他字段的命中替代。")
    return [
        {"term": term, "role": role, "matches": hits[:6]} for (term, role), hits in groups.items()
    ], warnings


def assess(groups: list[dict], tables: list[dict], warnings: list[str]) -> dict:
    """Return a small, machine-readable answer ceiling for the caller, not a confidence score."""
    roles = {g["role"] for g in groups}
    if "reference" in roles:
        scope = "client_candidate"
        summary = "仅有客户端引用候选，尚未证明本版可达、采用哪条分支或实际结算。"
    elif roles:
        scope = "indirect_only"
        summary = "只有间接线索，不能确认机制生效。"
    elif any(t["matched_rows"] for t in tables):
        scope = "config_only"
        summary = "只核对到配置记录，不能确认当前客户端使用。"
    else:
        scope = "insufficient"
        summary = "证据不足，不能确认机制存在、废弃或具体数值。"
    return {
        "scope": scope,
        "summary": summary,
        "mechanic_verified": False,
        "server_rule": "unknown",
        "roles": {role: tip for role, tip in ROLES.items() if role in roles},
        "warnings": list(dict.fromkeys(warnings)),
    }
