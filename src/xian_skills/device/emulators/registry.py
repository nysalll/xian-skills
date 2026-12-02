"""Authoritative registry, multi-brand discovery orchestrator, and ADB-to-instance correlation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from xian_skills.device.emulators.bluestacks import (
    BLUESTACKS_SPECS,
    discover_bluestacks_installs,
    discover_bluestacks_instances,
)
from xian_skills.device.emulators.generic import GENERIC_SPECS, discover_sdk_avd_installs
from xian_skills.device.emulators.ldplayer import (
    LDPLAYER_SPECS,
    discover_ldplayer_installs,
    discover_ldplayer_instances,
)
from xian_skills.device.emulators.memu import MEMU_SPECS, discover_memu_installs, discover_memu_instances
from xian_skills.device.emulators.models import (
    EmulatorInstall,
    EmulatorInstance,
    EmulatorSpec,
    adb_source_kind_from_path,
    classify_serial_kind,
    console_loopback_pair,
    is_local_loopback_serial,
    normalize_adb_serial,
)
from xian_skills.device.emulators.mumu import (
    MUMU_SPECS,
    discover_appdata_mumu_endpoints,
    discover_mumu_installs,
    discover_mumu_instances,
)
from xian_skills.device.emulators.nox import NOX_SPECS, discover_nox_installs, discover_nox_instances
from xian_skills.device.emulators.tencent import (
    TENCENT_SPECS,
    discover_tencent_installs,
    discover_tencent_instances,
)
from xian_skills.device.emulators.winreg_probe import ProbeContext, dedupe_paths
from xian_skills.errors import XianError

ALAS_REFERENCE_METADATA: dict[str, Any] = {
    "project": "AzurLaneAutoScript (ALAS)",
    "repository": "https://github.com/LmeSzinc/AzurLaneAutoScript",
    "reference_commit": "34f3e2310ee3f64995f517ecbb66e930c1ed7ca1",
    "reference_date": "2026-11-30",
    "license_note": (
        "xian-skills remains MIT-licensed. Only public emulator directory/registry/config conventions "
        "and general ADB correlation concepts were referenced; all code is independently written for xian-skills."
    ),
}

EMULATOR_SPECS: tuple[EmulatorSpec, ...] = (
    *MUMU_SPECS,
    *LDPLAYER_SPECS,
    *NOX_SPECS,
    *BLUESTACKS_SPECS,
    *MEMU_SPECS,
    *TENCENT_SPECS,
    *GENERIC_SPECS,
)

EMULATOR_REGISTRY: dict[str, EmulatorSpec] = {spec.id: spec for spec in EMULATOR_SPECS}

ALIAS_TO_EMULATOR_ID: dict[str, str] = {}
for _spec in EMULATOR_SPECS:
    ALIAS_TO_EMULATOR_ID[_spec.id.lower()] = _spec.id
    for _alias in _spec.aliases:
        _low = _alias.lower()
        if _low in ALIAS_TO_EMULATOR_ID and ALIAS_TO_EMULATOR_ID[_low] != _spec.id:
            raise RuntimeError(f"Duplicate emulator alias {_alias!r}: {ALIAS_TO_EMULATOR_ID[_low]} vs {_spec.id}")
        ALIAS_TO_EMULATOR_ID[_low] = _spec.id

FAMILY_GROUPS: dict[str, tuple[str, ...]] = {
    "mumu": ("mumu12", "mumux", "mumu6"),
    "netease": ("mumu12", "mumux", "mumu6"),
    "ldplayer": ("ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"),
    "leidian": ("ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"),
    "nox": ("nox", "nox64"),
    "noxplayer": ("nox", "nox64"),
    "yeshen": ("nox", "nox64"),
    "bluestacks": ("bluestacks5", "bluestacks4", "bluestacks4-hyperv"),
    "landie": ("bluestacks5", "bluestacks4", "bluestacks4-hyperv"),
    "memu": ("memu",),
    "xiaoyao": ("memu",),
    "tencent": ("gameloop", "tencent-myapp"),
}


def all_emulator_ids() -> list[str]:
    return [spec.id for spec in EMULATOR_SPECS]


def get_emulator_spec(name_or_alias: str) -> EmulatorSpec:
    cleaned = (name_or_alias or "").strip().lower()
    canonical = ALIAS_TO_EMULATOR_ID.get(cleaned)
    if not canonical:
        available = ", ".join(all_emulator_ids())
        raise XianError(f"未知模拟器类型：{name_or_alias}。可选类型（或 auto）：{available}")
    return EMULATOR_REGISTRY[canonical]


def resolve_emulator_filter(raw_type: str | None) -> set[str] | None:
    """Resolve user-supplied emulator filter (`auto`, family name, or comma-separated IDs/aliases).

    Returns `None` when all emulator types are allowed (`auto` or empty).
    """
    if not raw_type or not str(raw_type).strip():
        return None
    tokens = [t.strip().lower() for t in str(raw_type).split(",") if t.strip()]
    if not tokens or tokens == ["auto"] or "all" in tokens:
        return None
    allowed: set[str] = set()
    for tok in tokens:
        if tok == "auto":
            return None
        if tok in FAMILY_GROUPS:
            allowed.update(FAMILY_GROUPS[tok])
            continue
        spec = get_emulator_spec(tok)
        allowed.add(spec.id)
    return allowed


def discover_emulators(ctx: ProbeContext | None = None) -> list[EmulatorInstall]:
    """Discover installed Windows Android emulators without full-disk scanning or starting processes."""
    probe = ctx or ProbeContext()
    allowed = resolve_emulator_filter(probe.explicit_emulator_type)

    installs: list[EmulatorInstall] = []
    if allowed is None or allowed & {"mumu12", "mumux", "mumu6"}:
        installs.extend(discover_mumu_installs(probe))
    if allowed is None or allowed & {"ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"}:
        installs.extend(discover_ldplayer_installs(probe))
    if allowed is None or allowed & {"nox", "nox64"}:
        installs.extend(discover_nox_installs(probe))
    if allowed is None or allowed & {"bluestacks5", "bluestacks4", "bluestacks4-hyperv"}:
        installs.extend(discover_bluestacks_installs(probe))
    if allowed is None or "memu" in allowed:
        installs.extend(discover_memu_installs(probe))
    if allowed is None or allowed & {"gameloop", "tencent-myapp"}:
        installs.extend(discover_tencent_installs(probe))
    if allowed is None or "avd" in allowed:
        installs.extend(discover_sdk_avd_installs(probe))

    if allowed is not None:
        installs = [inst for inst in installs if inst.emulator_type in allowed]
    return installs


def discover_instances_for_install(install: EmulatorInstall, ctx: ProbeContext | None = None) -> list[EmulatorInstance]:
    probe = ctx or ProbeContext()
    etype = install.emulator_type
    if etype in {"mumu12", "mumux", "mumu6"}:
        return discover_mumu_instances(install, probe)
    if etype in {"ldplayer9", "ldplayer14", "ldplayer4", "ldplayer3"}:
        return discover_ldplayer_instances(install, probe)
    if etype in {"nox", "nox64"}:
        return discover_nox_instances(install, probe)
    if etype in {"bluestacks5", "bluestacks4", "bluestacks4-hyperv"}:
        return discover_bluestacks_instances(install, probe)
    if etype == "memu":
        return discover_memu_instances(install, probe)
    if etype in {"gameloop", "tencent-myapp"}:
        return discover_tencent_instances(install, probe)
    return []


def discover_all_instances(
    ctx: ProbeContext | None = None,
    installs: list[EmulatorInstall] | None = None,
) -> list[EmulatorInstance]:
    probe = ctx or ProbeContext()
    found_installs = installs if installs is not None else discover_emulators(probe)
    instances: list[EmulatorInstance] = []
    for inst in found_installs:
        instances.extend(discover_instances_for_install(inst, probe))

    if probe.explicit_emulator_instance:
        wanted = probe.explicit_emulator_instance.strip().lower()
        filtered = [
            item
            for item in instances
            if item.instance_name.lower() == wanted
            or item.display_name.lower() == wanted
            or str(item.instance_id).lower() == wanted
        ]
        if filtered:
            return filtered
    return instances


def collect_discovered_adb_binaries(
    ctx: ProbeContext | None = None,
    installs: list[EmulatorInstall] | None = None,
) -> list[dict[str, str]]:
    """Return deduplicated `(path, source)` ADB candidates from discovered emulators."""
    probe = ctx or ProbeContext()
    found_installs = installs if installs is not None else discover_emulators(probe)
    raw_paths: list[str] = []
    owner_map: dict[str, str] = {}
    for inst in found_installs:
        for adb_exe in inst.adb_candidates:
            raw_paths.append(adb_exe)
            owner_map.setdefault(adb_exe.lower(), inst.emulator_type)

    deduped = dedupe_paths(raw_paths)
    rows: list[dict[str, str]] = []
    for p in deduped:
        if p.is_file():
            src = owner_map.get(str(p).lower()) or adb_source_kind_from_path(str(p))
            rows.append({"path": str(p), "source": src})
    return rows


def discover_autoconnect_endpoints(
    ctx: ProbeContext | None = None,
    instances: list[EmulatorInstance] | None = None,
) -> list[dict[str, Any]]:
    """Return safe local loopback endpoints eligible for `adb connect`.

    Safety rules:
    - Never returns non-loopback or remote network endpoints.
    - Never returns formula `candidate` ports, even when the emulator process appears to be running.
    - Includes:
      1) Instances with `port_status == 'confirmed'` (explicitly present in a local emulator config),
         unless host process probing confirmed that specific emulator is NOT running (`running is False`).
      2) Legacy AppData MuMu config endpoints whose port was read from a local config file.
    """
    probe = ctx or ProbeContext()
    all_inst = instances if instances is not None else discover_all_instances(probe)
    endpoints: list[dict[str, Any]] = []
    seen: set[str] = set()

    for item in all_inst:
        serial = normalize_adb_serial(item.adb_serial)
        if not is_local_loopback_serial(serial):
            continue
        if item.running is False:
            continue
        if item.port_status != "confirmed":
            continue
        if serial in seen:
            continue
        seen.add(serial)
        endpoints.append(
            {
                "serial": serial,
                "port": item.adb_port,
                "port_status": item.port_status,
                "emulator_type": item.emulator_type,
                "brand": item.brand,
                "instance_name": item.instance_name,
                "display_name": item.display_name,
                "source": item.config_path or item.install_dir,
            }
        )

    # Supplement from %APPDATA%/Netease & %LOCALAPPDATA%/Netease when allowed
    allowed = resolve_emulator_filter(probe.explicit_emulator_type)
    if allowed is None or "mumu12" in allowed:
        for ep in discover_appdata_mumu_endpoints(probe):
            if ep["serial"] not in seen:
                seen.add(ep["serial"])
                endpoints.append(ep)

    return endpoints


def correlate_adb_devices(
    adb_rows: list[dict[str, Any]],
    instances: list[EmulatorInstance],
    ctx: ProbeContext | None = None,
) -> dict[str, Any]:
    """Correlate `adb devices -l` entries with discovered local emulator instances.

    Handles:
    - Confirmed config port matches vs candidate formula port matches.
    - Multi-brand port collisions (e.g. both LDPlayer and BlueStacks having 127.0.0.1:5555):
      disambiguates via explicit config or running host process; otherwise marks `ambiguous`
      instead of guessing a brand.
    - Console/loopback dedup (`emulator-5554` + `127.0.0.1:5555`) only when that instance's port is
      `confirmed` and `paired_serial` was explicitly recorded. Formula candidates never claim
      `emulator-NNNN`, so an AVD console serial is not merged into a different emulator.
    - Generic fallback for AVD, USB physical devices, and unknown standard ADB targets.
    """
    probe = ctx or ProbeContext()
    allowed_types = resolve_emulator_filter(probe.explicit_emulator_type)
    wanted_inst = (probe.explicit_emulator_instance or "").strip().lower()

    enriched_devices: list[dict[str, Any]] = []
    # Map instance object id -> matched state
    inst_by_key: dict[tuple[str, str, str], EmulatorInstance] = {}
    for inst in instances:
        inst_by_key[(inst.emulator_type, inst.install_dir, inst.instance_name)] = inst

    for row in adb_rows:
        raw_serial = row.get("serial") or ""
        norm_serial = normalize_adb_serial(raw_serial)
        state = row.get("state") or "unknown"
        model = row.get("model") or ""
        kind = classify_serial_kind(norm_serial)

        candidates: list[tuple[EmulatorInstance, str]] = []  # (inst, match_via)
        for inst in instances:
            if inst.adb_serial and normalize_adb_serial(inst.adb_serial) == norm_serial:
                candidates.append((inst, "direct_serial"))
            elif (
                inst.paired_serial
                and inst.port_status == "confirmed"
                and normalize_adb_serial(inst.paired_serial) == norm_serial
            ):
                candidates.append((inst, "paired_console_serial"))

        # Narrow candidates when user explicitly configured emulator_type or emulator_instance
        if len(candidates) > 1 and allowed_types is not None:
            typed = [(i, via) for i, via in candidates if i.emulator_type in allowed_types]
            if typed:
                candidates = typed
        if len(candidates) > 1 and wanted_inst:
            named = [
                (i, via)
                for i, via in candidates
                if i.instance_name.lower() == wanted_inst or i.display_name.lower() == wanted_inst
            ]
            if named:
                candidates = named

        # Disambiguate multi-emulator collisions using running process evidence if available
        if len(candidates) > 1:
            running_only = [(i, via) for i, via in candidates if i.running is True]
            if len(running_only) == 1:
                candidates = running_only

        # If still multiple candidates from DIFFERENT emulator installations/brands, mark ambiguous!
        distinct_installs = {(i.emulator_type, i.install_dir, i.instance_name) for i, _ in candidates}
        if len(distinct_installs) == 1 and candidates:
            chosen_inst, via = candidates[0]
            chosen_inst.adb_status = state
            match_conf = "confirmed" if chosen_inst.port_status == "confirmed" else "candidate_matched"
            enriched_devices.append(
                {
                    "serial": raw_serial,
                    "normalized_serial": norm_serial,
                    "state": state,
                    "model": model,
                    "serial_kind": kind,
                    "emulator_type": chosen_inst.emulator_type,
                    "brand": chosen_inst.brand,
                    "title": chosen_inst.title,
                    "instance_name": chosen_inst.instance_name,
                    "display_name": chosen_inst.display_name or chosen_inst.instance_name,
                    "install_dir": chosen_inst.install_dir,
                    "port_status": chosen_inst.port_status,
                    "match_status": match_conf,
                    "match_via": via,
                    "ambiguous_candidates": [],
                    "instance_key": f"{chosen_inst.emulator_type}:{chosen_inst.install_dir}:{chosen_inst.instance_name}",
                    "limitations": list(chosen_inst.limitations),
                }
            )
        elif len(distinct_installs) > 1:
            ambiguous_list = [
                {
                    "emulator_type": i.emulator_type,
                    "brand": i.brand,
                    "instance_name": i.instance_name,
                    "display_name": i.display_name,
                    "port_status": i.port_status,
                }
                for i, _ in candidates
            ]
            enriched_devices.append(
                {
                    "serial": raw_serial,
                    "normalized_serial": norm_serial,
                    "state": state,
                    "model": model,
                    "serial_kind": kind,
                    "emulator_type": "generic-adb",
                    "brand": "Unknown (Multiple Local Candidates)",
                    "title": "多个本地模拟器共享该候选端口（需进一步确认）",
                    "instance_name": "",
                    "display_name": "",
                    "install_dir": "",
                    "port_status": "candidate",
                    "match_status": "ambiguous",
                    "match_via": "shared_port_collision",
                    "ambiguous_candidates": ambiguous_list,
                    "instance_key": "",
                    "limitations": [
                        "本机检测到多个模拟器配置可能使用该端口，未在无运行证据时强行归属单一品牌；标准 ADB 功能仍可正常使用。"
                    ],
                }
            )
        else:
            # No brand-specific instance matched -> classify into standard generic ADB categories
            if kind == "emulator-console":
                spec = EMULATOR_REGISTRY["avd"]
                match_status = "generic_console"
            elif kind == "usb":
                spec = EMULATOR_REGISTRY["usb-device"]
                match_status = "generic_usb"
            else:
                spec = EMULATOR_REGISTRY["generic-adb"]
                match_status = "generic_adb"
            enriched_devices.append(
                {
                    "serial": raw_serial,
                    "normalized_serial": norm_serial,
                    "state": state,
                    "model": model,
                    "serial_kind": kind,
                    "emulator_type": spec.id,
                    "brand": spec.brand,
                    "title": spec.title,
                    "instance_name": "",
                    "display_name": model or raw_serial,
                    "install_dir": "",
                    "port_status": "confirmed" if state == "device" else "unknown",
                    "match_status": match_status,
                    "match_via": kind,
                    "ambiguous_candidates": [],
                    "instance_key": "",
                    "limitations": list(spec.limitations),
                }
            )

    # Deduplicate online devices ONLY when two serials (`127.0.0.1:5555` and `emulator-5554`)
    # are BOTH online and unambiguously point to the exact same `instance_key` via console_loopback_pair.
    online_raw = [d for d in enriched_devices if d["state"] == "device"]
    by_instance_key: dict[str, list[dict[str, Any]]] = {}
    for d in online_raw:
        ikey = d.get("instance_key") or ""
        if ikey:
            by_instance_key.setdefault(ikey, []).append(d)

    suppressed_paired_serials: set[str] = set()
    paired_map: dict[str, str] = {}
    for ikey, group in by_instance_key.items():
        if len(group) == 2:
            s0, s1 = group[0]["normalized_serial"], group[1]["normalized_serial"]
            loop0, con0 = console_loopback_pair(s0)
            statuses = {group[0].get("port_status"), group[1].get("port_status")}
            if loop0 and con0 and {s0, s1} == {loop0, con0} and statuses == {"confirmed"}:
                # Prefer loopback serial as primary, record console serial as alias of same instance
                primary = group[0] if group[0]["normalized_serial"] == loop0 else group[1]
                secondary = group[1] if primary is group[0] else group[0]
                suppressed_paired_serials.add(secondary["serial"])
                paired_map[primary["serial"]] = secondary["serial"]
                paired_map[secondary["serial"]] = primary["serial"]

    effective_online: list[str] = []
    effective_online_details: list[dict[str, Any]] = []
    for d in online_raw:
        if d["serial"] in suppressed_paired_serials:
            continue
        if d["serial"] in paired_map:
            d["paired_online_serial"] = paired_map[d["serial"]]
        effective_online.append(d["serial"])
        effective_online_details.append(d)

    offline = [d["serial"] for d in enriched_devices if d["state"] == "offline"]
    unauthorized = [d["serial"] for d in enriched_devices if d["state"] == "unauthorized"]

    return {
        "devices": enriched_devices,
        "online": effective_online,
        "online_details": effective_online_details,
        "raw_online": [d["serial"] for d in online_raw],
        "offline": offline,
        "unauthorized": unauthorized,
        "paired_aliases": paired_map,
    }


def format_emulators_report(payload: dict[str, Any]) -> str:
    lines = [
        f"已注册模拟器与设备类型：{len(payload.get('supported_specs') or [])} 类",
        f"本机已发现模拟器安装：{len(payload.get('installs') or [])} 个",
        f"本机已解析模拟器实例：{len(payload.get('instances') or [])} 个",
    ]
    installs = payload.get("installs") or []
    if installs:
        lines.append("")
        lines.append("【本机发现的模拟器安装】")
        for item in installs:
            run_tag = "运行中" if item.get("running") is True else ("未运行" if item.get("running") is False else "运行状态未探测")
            adbs = ", ".join(item.get("adb_candidates") or []) or "无自带 adb"
            lines.append(f"  - [{item['emulator_type']}] {item['title']} ({run_tag})")
            lines.append(f"    安装目录: {item['install_dir']} | 自带 ADB: {adbs}")
    else:
        lines.append("")
        lines.append("【本机发现的模拟器安装】未自动发现已知品牌模拟器目录（仍可通过通用 ADB 连接任意标准设备）")

    instances = payload.get("instances") or []
    if instances:
        lines.append("")
        lines.append("【本机模拟器实例与端口状态】")
        for inst in instances:
            serial_txt = inst.get("adb_serial") or "端口未知"
            p_status = inst.get("port_status") or "unknown"
            pair_txt = f" (配对 {inst['paired_serial']})" if inst.get("paired_serial") else ""
            lines.append(
                f"  - [{inst['emulator_type']}] 实例={inst['instance_name']} ({inst.get('display_name') or inst['instance_name']}) "
                f"| ADB={serial_txt}{pair_txt} [{p_status}, 可信度={inst.get('confidence')}]"
            )
    lines.append("")
    lines.append("提示：使用 `xian emulators --json` 查看完整机器可读信息与各模拟器已知限制。")
    return "\n".join(lines)
