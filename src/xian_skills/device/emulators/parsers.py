"""Dedicated, read-only configuration file parsers for Android emulators.

Each brand format has its own focused parser with encoding fallback and corruption tolerance:
- VirtualBox / Nemu / MEmu XML (`.vbox`, `.nemu`, `.memu`)
- MuMu 12 JSON configs (`vm_config.json`, `extra_config.json`, `customer_config.json`)
- LDPlayer JSON instance configs (`leidian<N>.config`)
- BlueStacks key-value config (`bluestacks.conf`)
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from xian_skills.device.emulators.models import is_loopback_bind_host


def read_text_tolerant(path: Path, max_bytes: int = 2 * 1024 * 1024) -> tuple[str | None, str]:
    """Read a text configuration file safely across UTF-8 (with/without BOM), UTF-16, and GB18030."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, f"无法读取配置文件 {path.name}: {exc}"
    if len(raw) > max_bytes:
        raw = raw[:max_bytes]
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        for enc in ("utf-16", "utf-8-sig"):
            try:
                return raw.decode(enc), ""
            except UnicodeDecodeError:
                continue
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc), ""
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), ""


def _valid_port(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if 1 <= raw <= 65535 else None
    text = str(raw).strip()
    if text.isdigit():
        val = int(text)
        return val if 1 <= val <= 65535 else None
    return None


def _strip_xml_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def parse_vbox_adb_ports(path: Path, guest_ports: tuple[str, ...] = ("5555",)) -> dict[str, Any]:
    """Parse `.vbox`, `.nemu`, or `.memu` XML files for NAT `<Forwarding>` rules to Android adbd.

    Returns:
        {
            "ports": [int, ...],
            "host_ip": str,
            "vm_name": str,
            "error": str,
        }
    """
    text, read_err = read_text_tolerant(path)
    if text is None:
        return {"ports": [], "host_ip": "127.0.0.1", "vm_name": "", "error": read_err}
    if not text.strip():
        return {"ports": [], "host_ip": "127.0.0.1", "vm_name": "", "error": f"配置文件为空: {path.name}"}

    ports: list[int] = []
    host_ip = "127.0.0.1"
    vm_name = ""

    try:
        root = ET.fromstring(text)
        for elem in root.iter():
            tag = _strip_xml_ns(elem.tag)
            if tag == "Machine" and not vm_name:
                vm_name = (elem.attrib.get("name") or "").strip()
            elif tag == "Forwarding":
                attribs = {k.lower(): v for k, v in elem.attrib.items()}
                gport = (attribs.get("guestport") or "").strip()
                proto = (attribs.get("proto") or "1").strip().lower()
                # VirtualBox proto: "1" or "tcp" is TCP; "0" or "udp" is UDP
                if proto in {"0", "udp"}:
                    continue
                if gport in guest_ports:
                    port = _valid_port(attribs.get("hostport"))
                    if port is not None and port not in ports:
                        ports.append(port)
                    hip = (attribs.get("hostip") or "").strip()
                    if hip in {"127.0.0.1", "localhost", "0.0.0.0", ""}:
                        host_ip = "127.0.0.1"
                    elif hip:
                        host_ip = hip
        return {"ports": ports, "host_ip": host_ip, "vm_name": vm_name, "error": ""}
    except ET.ParseError as exc:
        # Structured tag-level fallback for slightly truncated XML, still strictly scoped to <Forwarding .../>
        forwarding_tags = re.findall(r"<Forwarding\b[^>]*>", text, flags=re.I)
        for tag_text in forwarding_tags:
            kv = {m.group(1).lower(): m.group(2) for m in re.finditer(r'(\w+)\s*=\s*"([^"]*)"', tag_text)}
            proto = (kv.get("proto") or "1").strip().lower()
            if proto in {"0", "udp"}:
                continue
            if (kv.get("guestport") or "").strip() in guest_ports:
                port = _valid_port(kv.get("hostport"))
                if port is not None and port not in ports:
                    ports.append(port)
        if ports:
            return {
                "ports": ports,
                "host_ip": host_ip,
                "vm_name": vm_name,
                "error": f"XML 存在格式瑕疵但已提取 Forwarding 节点: {exc}",
            }
        return {"ports": [], "host_ip": host_ip, "vm_name": vm_name, "error": f"XML 解析失败 ({path.name}): {exc}"}


def _extract_mumu_json_adb_port(data: Any) -> int | None:
    """Extract ADB host port from MuMu 12 `vm_config.json` / `extra_config.json` structures."""
    if not isinstance(data, dict):
        return None
    # Standard MuMu 12 vm_config.json: {"vm": {"nat": {"port_forward": {"adb": {"host_port": "16384"}}}}}
    vm_node = data.get("vm")
    if isinstance(vm_node, dict):
        nat_node = vm_node.get("nat")
        if isinstance(nat_node, dict):
            pf_node = nat_node.get("port_forward")
            if isinstance(pf_node, dict):
                adb_node = pf_node.get("adb")
                if isinstance(adb_node, dict):
                    port = _valid_port(adb_node.get("host_port"))
                    if port is not None:
                        return port
    # Direct / flat keys used in some MuMu config revisions
    for key in ("adb_port", "adb_host_port", "adbport"):
        if key in data:
            port = _valid_port(data.get(key))
            if port is not None:
                return port
    # Recursive search only for explicit adb port keys
    for k, val in data.items():
        low = str(k).lower()
        if low in {"adb_port", "adb_host_port", "adbport"}:
            port = _valid_port(val)
            if port is not None:
                return port
        elif isinstance(val, dict):
            nested = _extract_mumu_json_adb_port(val)
            if nested is not None:
                return nested
    return None


def parse_mumu_instance_dir(instance_dir: Path) -> dict[str, Any]:
    """Parse MuMu 12 / MuMu X instance configuration folder (`vms/<instance_name>`).

    Inspects `configs/vm_config.json`, `configs/customer_config.json`, `configs/extra_config.json`,
    and `*.nemu` / `*.vbox` files inside `instance_dir`.
    """
    result: dict[str, Any] = {
        "port": None,
        "config_path": "",
        "display_name": "",
        "network_bridge": False,
        "errors": [],
    }
    configs_dir = instance_dir / "configs"
    for fname in ("vm_config.json", "extra_config.json", "customer_config.json"):
        fpath = configs_dir / fname
        if not fpath.is_file():
            continue
        text, err = read_text_tolerant(fpath)
        if text is None:
            result["errors"].append(err)
            continue
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            result["errors"].append(f"JSON 解析失败 ({fname}): {exc}")
            continue
        if not isinstance(parsed, dict):
            continue
        if result["port"] is None:
            port = _extract_mumu_json_adb_port(parsed)
            if port is not None:
                result["port"] = port
                result["config_path"] = str(fpath)
        customer = parsed.get("customer") if isinstance(parsed.get("customer"), dict) else parsed
        if isinstance(customer, dict):
            if (
                str(customer.get("network_bridge_opened", "")).lower() == "true"
                or str(customer.get("network_bridged", "")).lower() == "true"
            ):
                result["network_bridge"] = True
            for name_key in ("player_name", "playerName", "vm_name", "vmName", "title"):
                val = customer.get(name_key)
                if isinstance(val, str) and val.strip() and not result["display_name"]:
                    result["display_name"] = val.strip()
        for top_name_key in ("player_name", "playerName", "vm_name", "vmName"):
            val = parsed.get(top_name_key)
            if isinstance(val, str) and val.strip() and not result["display_name"]:
                result["display_name"] = val.strip()

    # Check .nemu / .vbox XML files if JSON did not yield a confirmed port
    try:
        xml_files = sorted(
            p for p in instance_dir.iterdir() if p.is_file() and p.suffix.lower() in {".nemu", ".vbox"}
        )
    except OSError:
        xml_files = []

    for xfile in xml_files:
        vbox_info = parse_vbox_adb_ports(xfile)
        if vbox_info["error"] and not vbox_info["ports"]:
            result["errors"].append(vbox_info["error"])
        if result["port"] is None and vbox_info["ports"]:
            if is_loopback_bind_host(vbox_info.get("host_ip")):
                result["port"] = vbox_info["ports"][0]
                result["config_path"] = str(xfile)
            else:
                result["errors"].append("实例 XML 的 ADB 转发绑定在非本机地址，已忽略，不会自动连接。")
        if not result["display_name"] and vbox_info["vm_name"]:
            result["display_name"] = vbox_info["vm_name"]

    return result


def parse_ldplayer_config(config_path: Path) -> dict[str, Any]:
    """Parse LDPlayer `vms/config/leidian<N>.config` JSON file."""
    out: dict[str, Any] = {
        "display_name": "",
        "adb_debug": None,  # True | False | None
        "mac_address": "",
        "error": "",
    }
    text, err = read_text_tolerant(config_path)
    if text is None:
        out["error"] = err
        return out
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        out["error"] = f"JSON 解析失败 ({config_path.name}): {exc}"
        return out
    if not isinstance(data, dict):
        out["error"] = f"配置格式不是 JSON 对象 ({config_path.name})"
        return out

    # LDPlayer stores keys either nested ("statusSettings": {"playerName": ...}) or flat ("statusSettings.playerName")
    status_node = data.get("statusSettings")
    if isinstance(status_node, dict) and isinstance(status_node.get("playerName"), str):
        out["display_name"] = status_node["playerName"].strip()
    elif isinstance(data.get("statusSettings.playerName"), str):
        out["display_name"] = data["statusSettings.playerName"].strip()

    basic_node = data.get("basicSettings")
    adb_raw = None
    if isinstance(basic_node, dict) and "adbDebug" in basic_node:
        adb_raw = basic_node.get("adbDebug")
    elif "basicSettings.adbDebug" in data:
        adb_raw = data.get("basicSettings.adbDebug")

    if adb_raw is not None:
        if adb_raw in (1, True, "1", "true", "True"):
            out["adb_debug"] = True
        elif adb_raw in (0, False, "0", "false", "False"):
            out["adb_debug"] = False

    return out


_BS_KV_RE = re.compile(r'^\s*([A-Za-z0-9_.-]+)\s*=\s*"?(.*?)"?\s*$')


def parse_bluestacks_conf(conf_path: Path) -> dict[str, Any]:
    """Parse BlueStacks 5 `bluestacks.conf` key-value configuration file.

    Extracts global `bst.enable_adb_access` and per-instance `status.adb_port`, `adb_port`,
    `enable_adb`, and `display_name`.
    """
    text, err = read_text_tolerant(conf_path)
    if text is None:
        return {"global_adb_enabled": None, "instances": {}, "error": err}
    if not text.strip():
        return {"global_adb_enabled": None, "instances": {}, "error": f"配置文件为空: {conf_path.name}"}

    global_adb: bool | None = None
    instances: dict[str, dict[str, Any]] = {}
    valid_lines = 0

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = _BS_KV_RE.match(line)
        if not m:
            continue
        valid_lines += 1
        key, value = m.group(1), m.group(2)
        if key == "bst.enable_adb_access":
            global_adb = value in {"1", "true", "True"}
            continue
        if not key.startswith("bst.instance."):
            continue
        rest = key[len("bst.instance.") :]
        parts = rest.split(".", 1)
        if len(parts) != 2:
            continue
        inst_name, attr = parts[0].strip(), parts[1].strip()
        if not inst_name:
            continue
        bucket = instances.setdefault(
            inst_name,
            {
                "name": inst_name,
                "display_name": "",
                "status_adb_port": None,
                "static_adb_port": None,
                "enable_adb": None,
            },
        )
        if attr == "display_name":
            bucket["display_name"] = value.strip()
        elif attr == "status.adb_port":
            bucket["status_adb_port"] = _valid_port(value)
        elif attr == "adb_port":
            bucket["static_adb_port"] = _valid_port(value)
        elif attr in {"enable_adb", "enable_adb_access"}:
            bucket["enable_adb"] = value in {"1", "true", "True"}

    error_msg = "" if valid_lines > 0 else f"未在 {conf_path.name} 中识别到有效的键值配置项"
    return {
        "global_adb_enabled": global_adb,
        "instances": instances,
        "error": error_msg,
    }
