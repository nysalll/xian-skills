"""Unified research credibility, provenance, and boundary metadata helper."""

from __future__ import annotations

from typing import Iterable


def build_credibility(
    *,
    data_completeness: str = "complete",
    evidence_sources: Iterable[dict | str] = (),
    verified_facts: Iterable[str] = (),
    model_assumptions: Iterable[str] = (),
    unverified_boundaries: Iterable[str] = (),
) -> dict:
    """Construct standardized research credibility metadata attached to analytical outputs.

    `data_completeness`:
      - `"complete"`: backed by complete dual-source client tables and/or validated capture samples.
      - `"partial"`: backed by partial snapshot, single table, or small-sample capture (`n < 30`).
      - `"defaults_only"`: computed from built-in default client coefficients without local table load.
    """
    norm_sources: list[dict] = []
    for item in evidence_sources:
        if isinstance(item, dict):
            norm_sources.append(item)
        elif item:
            norm_sources.append({"kind": "reference", "ref": str(item)})

    default_boundaries = list(unverified_boundaries)
    if not default_boundaries:
        default_boundaries = [
            "客户端配置表与 Lua 展示逻辑不等同于服务端最终权威结算；涉及隐藏服务端修正时需结合实战抓包样本交叉验证。"
        ]

    return {
        "data_completeness": data_completeness,
        "evidence_sources": norm_sources,
        "verified_facts": [str(x) for x in verified_facts if x],
        "model_assumptions": [str(x) for x in model_assumptions if x],
        "unverified_boundaries": default_boundaries,
    }
