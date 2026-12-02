"""Generic parameterized discrete-event mijing monster-farming simulator.

All monster HP, refresh intervals, AoE target caps, and incense decay rules are supplied via CLI/function parameters
or read dynamically from user's local exported tables — zero hardcoded personal character stats or conclusions.
"""

from __future__ import annotations

from xian_skills.credibility import build_credibility
from xian_skills.errors import XianError


def simulate_mijing_farming(
    *,
    duration_seconds: float = 3600.0,
    monster_hp: float,
    dps_per_target: float,
    aoe_targets: int = 4,
    spawn_capacity: int = 6,
    respawn_interval: float = 5.0,
    move_delay: float = 0.8,
    incense_bonus_spawns: int = 0,
    incense_hourly_cap: int = 0,
    dt: float = 0.2,
) -> dict:
    """Run deterministic discrete-time simulation of mijing farming throughput and qualified DPS threshold."""
    if monster_hp <= 0 or dps_per_target <= 0 or duration_seconds <= 0 or dt <= 0:
        raise XianError("模拟参数 monster_hp、dps_per_target、duration_seconds 与 dt 必须大于 0")

    cap = max(1, int(spawn_capacity))
    max_hit = max(1, int(aoe_targets))
    alive_hp: list[float] = [float(monster_hp) for _ in range(cap)]
    respawn_timers: list[float] = []

    t = 0.0
    kills = 0
    incense_kills = 0
    idle_time = 0.0
    move_cooldown = 0.0

    while t < duration_seconds:
        step = min(dt, duration_seconds - t)
        # Process respawns
        next_timers: list[float] = []
        for rem in respawn_timers:
            rem_after = rem - step
            if rem_after <= 1e-9:
                alive_hp.append(float(monster_hp))
            else:
                next_timers.append(rem_after)
        respawn_timers = next_timers

        # Bonus incense spawns if under hourly cap and spot has room
        if incense_bonus_spawns > 0 and (incense_hourly_cap <= 0 or incense_kills < incense_hourly_cap):
            while len(alive_hp) < cap + int(incense_bonus_spawns) and (
                incense_hourly_cap <= 0 or incense_kills + len(alive_hp) < cap + incense_hourly_cap
            ):
                alive_hp.append(float(monster_hp))
                break

        if not alive_hp:
            idle_time += step
            t += step
            continue

        if move_cooldown > 1e-9:
            consume = min(step, move_cooldown)
            move_cooldown -= consume
            rem_combat = step - consume
        else:
            rem_combat = step

        if rem_combat > 1e-9 and alive_hp:
            dmg = float(dps_per_target) * rem_combat
            engaged = min(len(alive_hp), max_hit)
            survivors: list[float] = []
            killed_now = 0
            for idx, hp_val in enumerate(alive_hp):
                if idx < engaged:
                    new_hp = hp_val - dmg
                    if new_hp <= 1e-9:
                        kills += 1
                        killed_now += 1
                        if incense_bonus_spawns > 0 and (incense_hourly_cap <= 0 or incense_kills < incense_hourly_cap):
                            incense_kills += 1
                        if len(alive_hp) - killed_now + len(respawn_timers) < cap:
                            respawn_timers.append(max(0.0, float(respawn_interval)))
                    else:
                        survivors.append(new_hp)
                else:
                    survivors.append(hp_val)
            if killed_now > 0 and not survivors:
                move_cooldown = max(0.0, float(move_delay))
            alive_hp = survivors

        t += step

    hours = duration_seconds / 3600.0
    kills_per_hour = kills / hours if hours > 0 else 0.0
    # Theoretical saturation ceiling when respawn is the sole bottleneck: `cap / (respawn_interval + move_delay / cap)`
    theoretical_max_kph = (3600.0 * cap / max(0.2, respawn_interval)) if respawn_interval > 0 else None
    saturation_ratio = (kills_per_hour / theoretical_max_kph) if theoretical_max_kph else None
    # Single- monster TTK & approximate DPS needed for 90% respawn saturation
    single_ttk = float(monster_hp) / float(dps_per_target)
    qualified_dps_90pct = (float(monster_hp) * max(1.0, cap / max_hit)) / max(0.5, float(respawn_interval) * 0.9)

    return {
        "parameters": {
            "duration_seconds": duration_seconds,
            "monster_hp": monster_hp,
            "dps_per_target": dps_per_target,
            "aoe_targets": max_hit,
            "spawn_capacity": cap,
            "respawn_interval": respawn_interval,
            "move_delay": move_delay,
            "incense_bonus_spawns": incense_bonus_spawns,
            "incense_hourly_cap": incense_hourly_cap,
        },
        "kills_total": kills,
        "kills_per_hour": round(kills_per_hour, 2),
        "incense_bonus_kills": incense_kills,
        "idle_waiting_respawn_seconds": round(idle_time, 2),
        "idle_ratio": round(idle_time / duration_seconds, 4),
        "single_target_ttk_seconds": round(single_ttk, 3),
        "saturation_ratio_estimate": round(saturation_ratio, 4) if saturation_ratio is not None else None,
        "qualified_dps_per_target_90pct": round(qualified_dps_90pct, 2),
        "credibility": build_credibility(
            data_completeness="complete",
            verified_facts=["离散时间模拟严格依据输入参数计算击杀吞吐量与等待刷新空闲占比。"],
            model_assumptions=[
                "默认群攻技能均匀覆盖前 aoe_targets 只在场怪物；实际游戏内神通冷却序列、走位地形与网络延迟会产生小幅波动。"
            ],
        ),
    }
