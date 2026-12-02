"""Unified data models and serial helpers for Android emulator and ADB device compatibility."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from typing import Any

VALID_SUPPORT_LEVELS = frozenset(
    {
        "dedicated",       # Brand-specific install + multi-instance/config discovery implemented
        "install-and-adb", # Brand-specific install + bundled ADB + candidate endpoint discovery
        "generic-adb",     # Compatible through standard ADB without brand-specific config parsing
        "unsupported",     # No open/standard ADB interface available
    }
)

VALID_PORT_STATUSES = frozenset(
    {
        "confirmed",  # Read directly from an instance config / registry runtime port entry or active adb list
        "candidate",  # Derived from documented default or instance-index convention, not yet confirmed active
        "unknown",    # Port could not be determined statically
    }
)

VALID_CONFIDENCE = frozenset({"high", "medium", "low", "unknown"})

_CONSOLE_RE = re.compile(r"^emulator-(\d{4,5})$", re.I)
_HOST_PORT_RE = re.compile(r"^([^:\s]+):(\d{1,5})$")
_EMBEDDED_LOOPBACK_RE = re.compile(r"((?:127\.0\.0\.1|localhost):\d{2,5})", re.I)


def adb_source_kind_from_path(path: str) -> str:
    """Classify which emulator or SDK distribution an adb binary belongs to."""
    text = str(path or "").lower().replace("/", "\\")
    if any(token in text for token in ("mumu", "nemu", "netease", "nx_main", "nx_device")):
        return "mumu"
    if any(token in text for token in ("ldplayer", "leidian", "dnplayer", "changzhi", "xuanzhi")):
        return "ldplayer"
    if any(token in text for token in ("bignox", "\\nox\\", "\\nox64\\", "nox_adb", "noxvm")):
        return "nox"
    if any(token in text for token in ("bluestacks", "hd-adb")):
        return "bluestacks"
    if any(token in text for token in ("microvirt", "\\memu\\", "memuhyperv")):
        return "memu"
    if any(token in text for token in ("txgameassistant", "mobilegamepc", "gameloop")):
        return "gameloop"
    if any(token in text for token in ("\\androws\\", "\\tencent\\myapp")):
        return "tencent-myapp"
    if "platform-tools" in text or "\\android\\sdk\\" in text:
        return "android-sdk"
    return "other"


def normalize_adb_serial(raw: str | None) -> str:
    """Normalize user-supplied or config-supplied ADB serial strings safely.

    Does not invent ports or rewrite distinct hardware serials.
    """
    if raw is None:
        return ""
    text = str(raw).strip()
    if not text:
        return ""
    # Strip accidental surrounding quotes and spaces
    while len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        text = text[1:-1].strip()
    text = text.replace(" ", "")
    # Normalize common full-width punctuation from Chinese input methods
    if any(ch in text for ch in ("。", "：", "，")):
        text = text.replace("。", ".").replace("：", ":").replace("，", ".")
    text = re.sub(r"^127\.0\.0\.+1(?=[:/.])", "127.0.0.1", text)
    m_slash = re.match(r"^(127\.0\.0\.1|localhost)/(\d{1,5})$", text, re.I)
    if m_slash:
        text = f"127.0.0.1:{m_slash.group(2)}"
    if text.lower().startswith("emulator_"):
        suffix_em = text[9:]
        if suffix_em.isdigit():
            text = f"emulator-{int(suffix_em)}"
    if text.lower().startswith("127.0.0.1."):
        suffix = text[10:]
        if suffix.isdigit():
            text = f"127.0.0.1:{suffix}"
    if text.lower().startswith("localhost:"):
        port_part = text.split(":", 1)[1]
        if port_part.isdigit():
            port_num = int(port_part)
            if 1 <= port_num <= 65535:
                return f"127.0.0.1:{port_num}"
    # Bare port number convenience (e.g. "16384" or "7555")
    if text.isdigit():
        port_num = int(text)
        if 1024 <= port_num <= 65535:
            return f"127.0.0.1:{port_num}"
    # Extract loopback serial if user pasted descriptive prefix like "MuMu12-127.0.0.1:16384"
    if not _HOST_PORT_RE.match(text) and ("127.0.0.1:" in text or "localhost:" in text.lower()):
        found = _EMBEDDED_LOOPBACK_RE.search(text)
        if found:
            matched = found.group(1)
            if matched.lower().startswith("localhost:"):
                return "127.0.0.1:" + matched.split(":", 1)[1]
            return matched
    if text.lower().startswith("emulator-"):
        m = _CONSOLE_RE.match(text)
        if m:
            return f"emulator-{int(m.group(1))}"
    return text


def extract_loopback_port(serial: str | None) -> int | None:
    """Return TCP port if serial is a valid local loopback endpoint (127.0.0.1:<port> or localhost:<port>)."""
    if not serial:
        return None
    text = str(serial).strip()
    m = _HOST_PORT_RE.match(text)
    if not m:
        return None
    host, port_str = m.group(1).lower(), m.group(2)
    if host not in {"127.0.0.1", "localhost"}:
        return None
    port = int(port_str)
    return port if 1 <= port <= 65535 else None


def is_local_loopback_serial(serial: str | None) -> bool:
    return extract_loopback_port(serial) is not None


def is_loopback_bind_host(host: str | None) -> bool:
    """True when a NAT forward is bound on this machine, including wildcard addresses."""
    text = (host or "").strip().lower()
    if text in {"", "0.0.0.0", "127.0.0.1", "localhost", "::", "::1", "[::]", "[::1]"}:
        return True
    bare = text.strip("[]")
    try:
        addr = ipaddress.ip_address(bare)
    except ValueError:
        return False
    return bool(addr.is_loopback or addr.is_unspecified)


def classify_serial_kind(serial: str | None) -> str:
    """Classify an ADB serial into loopback, emulator-console, usb, remote-network, or invalid."""
    if not serial or not str(serial).strip():
        return "invalid"
    text = str(serial).strip()
    if extract_loopback_port(text) is not None:
        return "loopback"
    if _CONSOLE_RE.match(text):
        return "emulator-console"
    m = _HOST_PORT_RE.match(text)
    if m:
        host, port_str = m.group(1), m.group(2)
        port = int(port_str)
        if not (1 <= port <= 65535):
            return "invalid"
        try:
            addr = ipaddress.ip_address(host)
            if addr.is_loopback:
                return "loopback"
            return "remote-network"
        except ValueError:
            return "remote-network"
    # Standard USB hardware serials or transport IDs (alphanumeric, hyphen, underscore, colon-free)
    if re.match(r"^[A-Za-z0-9._-]+$", text):
        return "usb"
    return "invalid"


def console_loopback_pair(serial: str | None) -> tuple[str | None, str | None]:
    """Return (loopback_serial, console_serial) for standard even/odd ADB console-daemon port pairs.

    Standard Android emulator / VirtualBox ADB convention pairs console port (even, 5554..5682)
    with ADB daemon port (odd, console + 1, 5555..5683):
      emulator-5554 <-> 127.0.0.1:5555
      emulator-5556 <-> 127.0.0.1:5557
    Returns (None, None) when serial does not follow this exact pair convention.
    """
    if not serial:
        return None, None
    text = normalize_adb_serial(serial)
    port = extract_loopback_port(text)
    if port is not None and 5555 <= port <= 5683 and port % 2 == 1:
        return f"127.0.0.1:{port}", f"emulator-{port - 1}"
    m = _CONSOLE_RE.match(text)
    if m:
        console_port = int(m.group(1))
        if 5554 <= console_port <= 5682 and console_port % 2 == 0:
            return f"127.0.0.1:{console_port + 1}", f"emulator-{console_port}"
    return None, None


@dataclass(frozen=True)
class EmulatorSpec:
    """Static registry metadata for a supported emulator product series or generic ADB class."""

    id: str
    brand: str
    series: str
    title: str
    aliases: tuple[str, ...] = ()
    support_level: str = "dedicated"  # dedicated | install-and-adb | generic-adb | unsupported
    install_discovery: tuple[str, ...] = ()
    main_executables: tuple[str, ...] = ()
    manager_executables: tuple[str, ...] = ()
    adb_executables: tuple[str, ...] = ()
    instance_discovery: str = ""
    config_parser: str = ""
    port_discovery: str = ""
    synthetic_tested: bool = True
    real_device_verified: bool = False
    verification_note: str = ""
    references: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "brand": self.brand,
            "series": self.series,
            "title": self.title,
            "aliases": list(self.aliases),
            "support_level": self.support_level,
            "install_discovery": list(self.install_discovery),
            "main_executables": list(self.main_executables),
            "manager_executables": list(self.manager_executables),
            "adb_executables": list(self.adb_executables),
            "instance_discovery": self.instance_discovery,
            "config_parser": self.config_parser,
            "port_discovery": self.port_discovery,
            "synthetic_tested": self.synthetic_tested,
            "real_device_verified": self.real_device_verified,
            "verification_note": self.verification_note,
            "references": list(self.references),
            "limitations": list(self.limitations),
        }


@dataclass
class EmulatorInstall:
    """A concrete emulator installation discovered on the local host."""

    emulator_type: str
    brand: str
    title: str
    version: str = ""
    install_dir: str = ""
    data_dir: str = ""
    main_executable: str = ""
    manager_executable: str = ""
    adb_candidates: list[str] = field(default_factory=list)
    installed: bool = True
    running: bool | None = None
    discovery_sources: list[str] = field(default_factory=list)
    confidence: str = "high"
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "emulator_type": self.emulator_type,
            "brand": self.brand,
            "title": self.title,
            "version": self.version or "unknown",
            "install_dir": self.install_dir,
            "data_dir": self.data_dir,
            "main_executable": self.main_executable,
            "manager_executable": self.manager_executable,
            "adb_candidates": list(self.adb_candidates),
            "installed": self.installed,
            "running": self.running,
            "discovery_sources": list(self.discovery_sources),
            "confidence": self.confidence,
            "limitations": list(self.limitations),
        }


@dataclass
class EmulatorInstance:
    """Unified representation of an emulator instance or generic ADB target."""

    emulator_type: str
    brand: str
    title: str = ""
    emulator_version: str = ""
    install_dir: str = ""
    instance_name: str = ""
    display_name: str = ""
    instance_id: int | str | None = None
    adb_serial: str = ""
    paired_serial: str = ""
    adb_port: int | None = None
    port_status: str = "unknown"  # confirmed | candidate | unknown
    adb_candidates: list[str] = field(default_factory=list)
    config_path: str = ""
    installed: bool = True
    running: bool | None = None
    adb_status: str = "unknown"  # device | offline | unauthorized | not_connected | unknown
    evidence: list[str] = field(default_factory=list)
    confidence: str = "unknown"  # high | medium | low | unknown
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "emulator_type": self.emulator_type,
            "brand": self.brand,
            "title": self.title,
            "emulator_version": self.emulator_version or "unknown",
            "install_dir": self.install_dir,
            "instance_name": self.instance_name,
            "display_name": self.display_name or self.instance_name,
            "instance_id": self.instance_id,
            "adb_serial": self.adb_serial,
            "paired_serial": self.paired_serial,
            "adb_port": self.adb_port,
            "port_status": self.port_status,
            "adb_candidates": list(self.adb_candidates),
            "config_path": self.config_path,
            "installed": self.installed,
            "running": self.running,
            "adb_status": self.adb_status,
            "evidence": list(self.evidence),
            "confidence": self.confidence,
            "limitations": list(self.limitations),
        }
