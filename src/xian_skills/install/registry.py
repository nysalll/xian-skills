"""Single authoritative registry for supported AI Agent Skills platforms."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from xian_skills.config.model import normalize_path, user_profile_dir
from xian_skills.errors import XianError

KNOWN_SKILL_NAMES = frozenset(
    {
        "xian",
        "xian-setup",
        "xian-client",
        "xian-lua",
        "xian-capture",
        "xian-assets",
        "xian-research",
        "xian-events",
        "xian-updates",
    }
)

VALID_INTEGRATION_MODES = frozenset(
    {
        "native-skills",
        "zip-skills",
        "local-mcp",
        "compatible-skills",
        "partial",
        "unsupported",
        "unverified",
    }
)

VALID_SCOPES = frozenset({"project", "user", "zip", "mcp"})

VALID_DEFAULT_POLICIES = frozenset(
    {
        "auto-detect",
        "shared-or-detected",
        "zip-on-explicit-or-detected",
    }
)

SURVEY_DATE = "2026-12-03"


@dataclass(frozen=True)
class ZipSpec:
    layout: str  # "bundle-top-dirs" | "per-skill-dir" | "per-skill-root" | "bundle-skills-prefix"
    filename: str = ""  # Used for bundle layouts, e.g. "xian-skills-workbuddy.zip"
    subdir: str = ""  # Used for per-skill layouts, e.g. "claude-desktop" -> dist/claude-desktop/<skill>.zip
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "layout": self.layout,
            "filename": self.filename,
            "subdir": self.subdir,
            "description": self.description,
        }


@dataclass(frozen=True)
class DetectionRule:
    env_vars: tuple[str, ...] = ()
    commands: tuple[str, ...] = ()
    user_config_dirs: tuple[str, ...] = ()
    user_marker_files: tuple[str, ...] = ()
    appdata_dirs: tuple[str, ...] = ()
    localappdata_dirs: tuple[str, ...] = ()
    project_markers: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "env_vars": list(self.env_vars),
            "commands": list(self.commands),
            "user_config_dirs": list(self.user_config_dirs),
            "user_marker_files": list(self.user_marker_files),
            "appdata_dirs": list(self.appdata_dirs),
            "localappdata_dirs": list(self.localappdata_dirs),
            "project_markers": list(self.project_markers),
        }


@dataclass(frozen=True)
class PlatformSpec:
    id: str
    title: str
    vendor: str
    region_group: str  # "domestic" | "international"
    aliases: tuple[str, ...] = ()
    integration_modes: tuple[str, ...] = ()
    supported_scopes: tuple[str, ...] = ()
    project_dirs: tuple[str, ...] = ()
    user_dirs: tuple[str, ...] = ()
    shared_dirs: tuple[str, ...] = ()
    legacy_dirs: tuple[str, ...] = ()
    preferred_project_dirs: tuple[str, ...] = ()
    preferred_user_dirs: tuple[str, ...] = ()
    env_home_var: str = ""
    env_skills_subpath: str = "skills"
    detection_rules: DetectionRule = field(default_factory=DetectionRule)
    zip_layouts: tuple[ZipSpec, ...] = ()
    mcp_supported: bool = False
    local_exec: str = "yes"
    docs: str = ""
    extra_docs: tuple[str, ...] = ()
    survey_date: str = SURVEY_DATE
    applicable_clients: str = ""
    priority_note: str = ""
    manual_import_note: str = ""
    note: str = ""
    default_install_policy: str = "auto-detect"
    verification: dict = field(default_factory=dict)

    def resolve_user_targets(self, user_home: Path, env: dict[str, str] | None = None) -> list[Path]:
        env_map = os.environ if env is None else env
        if self.env_home_var:
            override = (env_map.get(self.env_home_var) or "").strip()
            if override:
                base = normalize_path(override) or Path(override)
                return [base / self.env_skills_subpath]
        return [Path(user_home) / rel for rel in self.preferred_user_dirs]

    def resolve_project_targets(self, project_root: Path) -> list[Path]:
        return [Path(project_root) / rel for rel in self.preferred_project_dirs]

    def all_candidate_dirs_for_scope(
        self, scope: str, base_root: Path, env: dict[str, str] | None = None
    ) -> list[Path]:
        """Return all directories this client may scan in a scope (for duplicate-load diagnostics)."""
        paths: list[Path] = []
        if scope == "project":
            rels = list(self.project_dirs) + list(self.shared_dirs)
            paths.extend(Path(base_root) / rel for rel in rels)
        elif scope == "user":
            env_map = os.environ if env is None else env
            if self.env_home_var and (env_map.get(self.env_home_var) or "").strip():
                override = normalize_path(env_map[self.env_home_var]) or Path(env_map[self.env_home_var])
                paths.append(override / self.env_skills_subpath)
            rels = list(self.user_dirs) + list(self.legacy_dirs)
            # Only add shared_dirs at user scope if user_dirs or docs support ~/.agents/skills
            if ".agents/skills" in self.shared_dirs and self.id in {
                "qwen-code",
                "kimi-code",
                "gemini-cli",
                "codex",
                "cursor",
                "kiro",
            }:
                rels.append(".agents/skills")
            paths.extend(Path(base_root) / rel for rel in rels)
        deduped: list[Path] = []
        seen: set[str] = set()
        for item in paths:
            key = os.path.normcase(str(item))
            if key not in seen:
                seen.add(key)
                deduped.append(item)
        return deduped

    def to_legacy_dict(self) -> dict:
        """Return a dict compatible with legacy PLATFORMS consumers plus extended metadata."""
        payload = {
            "id": self.id,
            "aliases": list(self.aliases),
            "title": self.title,
            "vendor": self.vendor,
            "region_group": self.region_group,
            "integration_modes": list(self.integration_modes),
            "supported_scopes": list(self.supported_scopes),
            # Legacy keys preserved for backward compatibility
            "user": list(self.preferred_user_dirs),
            "project": list(self.preferred_project_dirs),
            "local_exec": self.local_exec,
            "docs": self.docs,
            "note": self.note,
            # Extended registry fields
            "extra_docs": list(self.extra_docs),
            "survey_date": self.survey_date,
            "applicable_clients": self.applicable_clients,
            "project_dirs": list(self.project_dirs),
            "user_dirs": list(self.user_dirs),
            "shared_dirs": list(self.shared_dirs),
            "legacy_dirs": list(self.legacy_dirs),
            "preferred_project_dirs": list(self.preferred_project_dirs),
            "preferred_user_dirs": list(self.preferred_user_dirs),
            "env_home_var": self.env_home_var,
            "zip": bool(self.zip_layouts),
            "zip_layouts": [z.to_dict() for z in self.zip_layouts],
            "mcp_supported": self.mcp_supported,
            "priority_note": self.priority_note,
            "manual_import_note": self.manual_import_note,
            "default_install_policy": self.default_install_policy,
            "detection_rules": self.detection_rules.to_dict(),
            "verification": dict(self.verification),
        }
        return payload


def _make_verification(
    *,
    dir_tested: bool = True,
    zip_tested: bool = False,
    mcp_tested: bool = False,
    historical_note: str = "",
) -> dict:
    return {
        "spec_verified": True,
        "adapter_implemented": True,
        "dir_install_tested": dir_tested,
        "zip_layout_tested": zip_tested,
        "mcp_protocol_tested": mcp_tested,
        "real_client_detected": False,
        "real_client_skill_recognized": False,
        "real_dialog_triggered": False,
        "real_cli_invoked": False,
        "real_workflow_completed": False,
        "historical_evidence": historical_note,
    }


PLATFORM_SPECS: tuple[PlatformSpec, ...] = (
    # --- 3.1 Alibaba ecosystem ---
    PlatformSpec(
        id="qoder",
        title="Qoder (International)",
        vendor="Alibaba / Qoder",
        region_group="international",
        aliases=("qoder-intl", "qoder-cli", "qoder-ide"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".qoder/skills",),
        user_dirs=(".qoder/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".qoder/skills",),
        preferred_user_dirs=(".qoder/skills",),
        detection_rules=DetectionRule(
            commands=("qoder",),
            user_config_dirs=(".qoder",),
            appdata_dirs=("Qoder",),
            localappdata_dirs=("Programs/Qoder", "Qoder"),
            project_markers=(".qoder/settings.local.json", ".qoder/settings.json"),
        ),
        local_exec="yes",
        docs="https://docs.qoder.com/cli/Skills",
        extra_docs=("https://docs.qoder.com/extensions/skills",),
        applicable_clients="Qoder IDE (International) & Qoder CLI on Windows",
        priority_note="Qoder IDE 下同名项目级技能优先于用户级；Qoder CLI 文档说明用户级同名覆盖项目级，可用 /skills reload 刷新。",
        note="国际版使用用户级 ~/.qoder/skills/ 与项目级 .qoder/skills/。支持自动触发与 /skill-name 手动调用，本地命令需按客户端权限策略批准。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="qoder-cn",
        title="Qoder 国内版 (Qoder CN)",
        vendor="Alibaba / Qoder CN",
        region_group="domestic",
        aliases=("qoder_cn", "qodercn"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".qoder/skills",),
        user_dirs=(".qoder-cn/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".qoder/skills",),
        preferred_user_dirs=(".qoder-cn/skills",),
        detection_rules=DetectionRule(
            user_config_dirs=(".qoder-cn",),
            appdata_dirs=("Qoder CN", "QoderCN"),
            localappdata_dirs=("Programs/Qoder CN", "Programs/QoderCN", "Qoder CN"),
        ),
        local_exec="yes",
        docs="https://docs.qoder.cn/user-guide/skills",
        applicable_clients="Qoder CN IDE 国内版 (Windows)",
        priority_note="同名技能项目级 .qoder/skills/ 优先于用户级 ~/.qoder-cn/skills/；同时兼容项目 .agents/skills/。",
        note="国内版用户级目录为 ~/.qoder-cn/skills/（与国际版 ~/.qoder/skills/ 严格区分），项目级目录为 .qoder/skills/（与国际版同时安装项目级时自动物理去重）。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="lingma",
        title="通义灵码 (Lingma)",
        vendor="Alibaba Cloud",
        region_group="domestic",
        aliases=("tongyi-lingma", "aliyun-lingma"),
        integration_modes=("native-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".lingma/skills",),
        user_dirs=(".lingma/skills",),
        preferred_project_dirs=(".lingma/skills",),
        preferred_user_dirs=(".lingma/skills",),
        detection_rules=DetectionRule(
            user_config_dirs=(".lingma",),
            appdata_dirs=("Lingma", "TongyiLingma"),
            localappdata_dirs=("Lingma", "Programs/Lingma"),
            project_markers=(".lingma",),
        ),
        local_exec="yes",
        docs="https://help.aliyun.com/zh/lingma/guide-for-using-skills",
        applicable_clients="VS Code / JetBrains 通义灵码插件及存量通义灵码 IDE",
        priority_note="同名时项目级 .lingma/skills/ 覆盖用户级 ~/.lingma/skills/；复制后需重启 IDE 加载。",
        note="保留通义灵码插件与旧版客户端 .lingma/skills/ 及 ~/.lingma/skills/ 兼容；若已升级至独立 Qoder CN IDE，请改用或同时指定 qoder-cn。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="qwen-code",
        title="Qwen Code",
        vendor="Alibaba Qwen",
        region_group="domestic",
        aliases=("qwen", "qwencode", "qwen-cli"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".qwen/skills",),
        user_dirs=(".qwen/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".qwen/skills",),
        preferred_user_dirs=(".qwen/skills",),
        detection_rules=DetectionRule(
            commands=("qwen",),
            user_config_dirs=(".qwen",),
            user_marker_files=(".qwen/settings.json", ".qwen/oauth_creds.json"),
            project_markers=(".qwen/settings.json",),
        ),
        local_exec="yes",
        docs="https://qwenlm.github.io/qwen-code-docs/zh/users/features/skills/",
        extra_docs=("https://github.com/QwenLM/qwen-code",),
        applicable_clients="Qwen Code CLI (Windows 本地终端)",
        priority_note="专用目录 .qwen/skills/ 与 ~/.qwen/skills/ 优先级高于共享目录 .agents/skills/ 与 ~/.agents/skills/。默认仅写专用目录避免重复。",
        note="支持自动调用或 /<skill-name> 显式调用，可通过 /skills 面板查看状态。Bare 模式下不会加载任何技能。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    # --- 3.2 ByteDance ecosystem ---
    PlatformSpec(
        id="trae",
        title="TRAE (International)",
        vendor="ByteDance / TRAE",
        region_group="international",
        aliases=("trae-intl", "trae-cli", "trae-solo", "traecode"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".trae/skills",),
        user_dirs=(".trae/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".trae/skills",),
        preferred_user_dirs=(".trae/skills",),
        detection_rules=DetectionRule(
            commands=("trae", "trae-cli"),
            user_config_dirs=(".trae",),
            appdata_dirs=("Trae",),
            localappdata_dirs=("Programs/Trae", "Trae"),
        ),
        local_exec="yes",
        docs="https://docs.trae.ai/ide/skills?_lang=en",
        extra_docs=("https://docs.trae.ai/solo/skills?_lang=en", "https://www.trae.ai/blog/trae_tutorial_0115"),
        applicable_clients="TRAE IDE International, TRAE SOLO & TRAE CLI (本地 Windows 工作区)",
        priority_note="项目级 .trae/skills/ 优先于共享 .agents/skills/；用户级位于 %USERPROFILE%\\.trae\\skills\\（不同于国内版 .trae-cn）。",
        manual_import_note="亦可在 Settings -> Rules & Skills -> Skills -> Create 上传 SKILL.md 或技能 ZIP。",
        note="覆盖 TRAE 国际版 IDE、SOLO 与 TRAE CLI。必须在本地可信工作区运行；Remote SSH / WSL 远端环境无法直接访问宿主机 Windows MuMu。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="trae-cn",
        title="TRAE 国内版 (TRAE CN)",
        vendor="ByteDance / TRAE CN",
        region_group="domestic",
        aliases=("trae_cn", "traecn"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".trae/skills",),
        user_dirs=(".trae-cn/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".trae/skills",),
        preferred_user_dirs=(".trae-cn/skills",),
        detection_rules=DetectionRule(
            user_config_dirs=(".trae-cn",),
            appdata_dirs=("Trae CN", "TraeCN"),
            localappdata_dirs=("Programs/Trae CN", "Programs/TraeCN", "Trae CN"),
        ),
        local_exec="yes",
        docs="https://docs.trae.cn/ide_skills",
        applicable_clients="TRAE 国内版桌面 IDE（本地可信目录模式）",
        priority_note="项目级 .trae/skills/ 优先于 .agents/skills/（.agents 目录需在“设置 > 技能与命令”开启）；Windows 全局目录为 %USERPROFILE%\\.trae-cn\\skills\\。",
        manual_import_note="可在“设置 > 技能与命令 > 技能 > 创建 > 导入本地技能”上传 SKILL.md 或技能 ZIP。",
        note="需要将工作区设为可信目录。SSH/WSL 远程开发模式下远端 Agent 与本机 Windows 隔离，无法直接调用宿主机 MuMu ADB。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="doubao-work",
        title="豆包工作 (Doubao Work)",
        vendor="ByteDance / 豆包",
        region_group="domestic",
        aliases=("doubao", "doubaowork", "doubao_work"),
        integration_modes=("zip-skills", "partial", "unverified"),
        supported_scopes=("zip",),
        project_dirs=(),
        user_dirs=(),
        detection_rules=DetectionRule(
            appdata_dirs=("Doubao", "DoubaoWork"),
            localappdata_dirs=("Doubao", "DoubaoWork", "Programs/Doubao"),
        ),
        zip_layouts=(
            ZipSpec(
                layout="bundle-top-dirs",
                filename="xian-skills-doubao-work.zip",
                description="向后兼容九技能集合包（顶层为各技能目录）",
            ),
            ZipSpec(
                layout="per-skill-dir",
                subdir="doubao-work",
                description="九个独立单技能上传包（dist/doubao-work/<skill>.zip，适配单技能上传入口）",
            ),
        ),
        local_exec="local-computer-mode",
        docs="https://www.doubao.com/work/docs/zh-cn/articles/081010973544-skills",
        applicable_clients="豆包桌面客户端「工作模式 -> 本地电脑」（不含普通对话、手机端与云电脑模式）",
        manual_import_note="打开豆包客户端 -> 左侧「插件·技能·伙伴」->「技能」->「+ 添加」->「上传技能」，导入 dist/doubao-work/<skill>.zip（或兼容集合包），并在新工作任务中选择「本地电脑」环境。",
        note="豆包工作支持上传含 SKILL.md 的技能并在“本地电脑”任务里经授权运行本机命令。普通豆包聊天、手机端及“云电脑”模式均无法访问本机 Windows CLI 与 MuMu。",
        default_install_policy="zip-on-explicit-or-detected",
        verification=_make_verification(dir_tested=False, zip_tested=True),
    ),
    # --- 3.3 Tencent ecosystem ---
    PlatformSpec(
        id="codebuddy",
        title="腾讯云代码助手 CodeBuddy",
        vendor="Tencent Cloud",
        region_group="domestic",
        aliases=("codebuddy-code", "codebuddy-cli", "codebuddy-ide"),
        integration_modes=("native-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".codebuddy/skills",),
        user_dirs=(".codebuddy/skills",),
        preferred_project_dirs=(".codebuddy/skills",),
        preferred_user_dirs=(".codebuddy/skills",),
        detection_rules=DetectionRule(
            commands=("codebuddy",),
            user_config_dirs=(".codebuddy",),
            user_marker_files=(".codebuddy/settings.json", ".codebuddy/mcp.json", ".codebuddy/CODEBUDDY.md"),
            appdata_dirs=("CodeBuddy", "CodeBuddy CN"),
            localappdata_dirs=("Programs/CodeBuddy", "CodeBuddy"),
            project_markers=(".codebuddy/settings.json", ".codebuddy/CODEBUDDY.md"),
        ),
        local_exec="yes",
        docs="https://www.codebuddy.cn/docs/ide/Features/Skills",
        extra_docs=("https://www.codebuddy.ai/docs/cli/skills", "https://www.codebuddy.ai/docs/cli/codebuddy-dir"),
        applicable_clients="CodeBuddy IDE（国内/国际版）及 CodeBuddy Code CLI（部分文档亦称 WorkBuddy Code IDE/CLI）",
        priority_note="项目级 .codebuddy/skills/ 优先于用户级 ~/.codebuddy/skills/，可通过 /skills 查看。",
        note="专用于编程产品线 CodeBuddy IDE / CLI（使用 .codebuddy/skills/），与桌面办公型腾讯 WorkBuddy（.workbuddy/skills/）完全独立分离。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="workbuddy",
        title="腾讯 WorkBuddy",
        vendor="Tencent",
        region_group="domestic",
        aliases=("tencent-workbuddy", "workbuddy-agent"),
        integration_modes=("native-skills", "zip-skills"),
        supported_scopes=("project", "user", "zip"),
        project_dirs=(".workbuddy/skills",),
        user_dirs=(".workbuddy/skills",),
        preferred_project_dirs=(".workbuddy/skills",),
        preferred_user_dirs=(".workbuddy/skills",),
        detection_rules=DetectionRule(
            user_config_dirs=(".workbuddy",),
            appdata_dirs=("WorkBuddy",),
            localappdata_dirs=("WorkBuddy", "Programs/WorkBuddy"),
        ),
        zip_layouts=(
            ZipSpec(
                layout="bundle-top-dirs",
                filename="xian-skills-workbuddy.zip",
                description="顶层直接为九个技能目录的集合上传包（不套外层 skills/）",
            ),
        ),
        local_exec="desktop-agent",
        docs="https://www.tencentcloud.com/zh/document/product/1316/84503",
        applicable_clients="腾讯 WorkBuddy 桌面端 Agent (Windows)",
        priority_note="用户级目录 ~/.workbuddy/skills/<技能名>/SKILL.md，项目级 .workbuddy/skills/，不使用 .codebuddy/。",
        manual_import_note="可直接读取 ~/.workbuddy/skills/，或在客户端上传 %USERPROFILE%\\.xian-skills\\dist\\xian-skills-workbuddy.zip。",
        note="用户级目录是 ~/.workbuddy/skills/<技能名>/SKILL.md。ZIP 内每个技能直接位于顶层，不要再套一层 skills/。不要把技能装进 .codebuddy，那是 CodeBuddy 的目录。调用 xian 用 %USERPROFILE%\\.xian-skills\\bin\\xian.cmd，不要改 SKILL.md 里的路径。",
        default_install_policy="auto-detect",
        verification=_make_verification(
            dir_tested=True,
            zip_tested=True,
            historical_note="v0.1.2-alpha 期间已在第二台 Windows + MuMu 12 电脑实测完成客户端同步、导表、查询与机制研究工作流；当前多平台升级版本仍需在新会话复核自动触发。",
        ),
    ),
    # --- 3.4 Zhipu AI / Z.ai ecosystem ---
    PlatformSpec(
        id="zcode",
        title="ZCode (智谱 Z.ai)",
        vendor="Zhipu AI / Z.ai",
        region_group="domestic",
        aliases=("z-code", "zai-zcode"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".zcode/skills",),
        user_dirs=(".zcode/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".zcode/skills",),
        preferred_user_dirs=(".zcode/skills",),
        detection_rules=DetectionRule(
            commands=("zcode",),
            user_config_dirs=(".zcode",),
            user_marker_files=(".zcode/cli/config.json", ".zcode/v2/provider_config.json", ".zcode/AGENTS.md"),
            appdata_dirs=("ZCode",),
            localappdata_dirs=("Programs/ZCode", "ZCode"),
            project_markers=(".zcode",),
        ),
        local_exec="yes",
        docs="https://zcode.z.ai/cn/docs/skill",
        extra_docs=("https://zcode.z.ai/cn/docs/welcome",),
        applicable_clients="ZCode 桌面端 Agentic Development Environment（Windows 本地工作区）",
        priority_note="支持 ~/.zcode/skills/、项目 .zcode/skills/ 并兼容 .agents/skills/；同名技能仅加载其一，安装后需在“设置 -> 技能”点击刷新并确认启用。",
        note="智谱官方独立 ADE 客户端。支持 $技能名 或 / 菜单调用。注：GLM Coding Plan / GLM API 属于模型服务，在 Claude Code、Cursor、Codex 中使用 GLM 模型时请直接安装对应客户端适配。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    # --- 3.5 Moonshot AI ---
    PlatformSpec(
        id="kimi-code",
        title="Kimi Code",
        vendor="Moonshot AI",
        region_group="domestic",
        aliases=("kimi", "kimi-cli", "kimi_code"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".kimi-code/skills",),
        user_dirs=(".kimi-code/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".kimi-code/skills",),
        preferred_user_dirs=(".kimi-code/skills",),
        env_home_var="KIMI_CODE_HOME",
        env_skills_subpath="skills",
        detection_rules=DetectionRule(
            env_vars=("KIMI_CODE_HOME",),
            commands=("kimi",),
            user_config_dirs=(".kimi-code",),
            user_marker_files=(".kimi-code/config.toml",),
            project_markers=(".kimi-code",),
        ),
        local_exec="yes",
        docs="https://www.kimi.com/code/docs/kimi-code-cli/customization/skills.html",
        applicable_clients="Kimi Code CLI（本地终端 Agent 模式，不含 Kimi 网页版与手机 App）",
        priority_note="作用域优先级 Project > User > Extra > Built-in；专属用户目录随 KIMI_CODE_HOME 移动（默认 ~/.kimi-code/skills/），同时扫描 ~/.agents/skills/ 与 .agents/skills/。默认仅写专用目录以免菜单出现同名重复变体。",
        note="目录型 SKILL.md 必须包含 name 和 description，支持 /skill:<name> 调用或自动触发。仅限本地 Kimi Code CLI，不含 Kimi 网页聊天。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    # --- 3.6 Google ecosystem ---
    PlatformSpec(
        id="gemini-cli",
        title="Gemini CLI",
        vendor="Google",
        region_group="international",
        aliases=("gemini", "gemini_cli"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".gemini/skills",),
        user_dirs=(".gemini/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".gemini/skills",),
        preferred_user_dirs=(".gemini/skills",),
        env_home_var="GEMINI_CLI_HOME",
        env_skills_subpath="skills",
        detection_rules=DetectionRule(
            env_vars=("GEMINI_CLI_HOME",),
            commands=("gemini",),
            user_config_dirs=(".gemini",),
            user_marker_files=(".gemini/settings.json", ".gemini/oauth_creds.json"),
            project_markers=(".gemini/settings.json", "GEMINI.md"),
        ),
        local_exec="yes",
        docs="https://geminicli.com/docs/cli/skills/",
        extra_docs=("https://github.com/google-gemini/gemini-cli",),
        applicable_clients="Google Gemini CLI (Windows 本地终端)",
        priority_note="Workspace 高于 User；在同一层级（workspace 或 user）内，共享别名 .agents/skills/ 优先级高于 .gemini/skills/！首次激活技能时 Gemini CLI 会弹出安全确认提示，工具绝不自动跳过确认。",
        note="支持 /skills list 与 /skills reload 查看刷新。若同级存在旧版 .agents/skills/ 同名技能，会遮蔽 .gemini/skills/。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="antigravity",
        title="Google Antigravity",
        vendor="Google",
        region_group="international",
        aliases=("google-antigravity", "agy"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".agents/skills",),
        user_dirs=(".gemini/config/skills",),
        shared_dirs=(".agents/skills",),
        legacy_dirs=(
            ".gemini/antigravity/skills",
            ".gemini/antigravity-cli/skills",
            ".gemini/skills",
            ".agent/skills",
        ),
        preferred_project_dirs=(".agents/skills",),
        preferred_user_dirs=(".gemini/config/skills",),
        detection_rules=DetectionRule(
            commands=("agy", "antigravity"),
            user_config_dirs=(".gemini/config", ".gemini/antigravity", ".gemini/antigravity-cli"),
            appdata_dirs=("Antigravity",),
            localappdata_dirs=("Programs/Antigravity", "Antigravity"),
        ),
        local_exec="yes",
        docs="https://antigravity.google/docs/skills",
        extra_docs=("https://codelabs.developers.google.com/getting-started-with-antigravity-skills",),
        applicable_clients="Google Antigravity App, Antigravity IDE & Antigravity CLI (Windows 本地工作区)",
        priority_note="项目级 .agents/skills/ 与全局 ~/.gemini/config/skills/ 被 Antigravity App、IDE、CLI 全部三个端共同支持；不写入过时的 .agent/skills/，也不重复写入全部历史目录。",
        note="覆盖 Antigravity App、IDE 与 CLI 本地执行模式，支持自动激活或 /<skill-name> 斜杠调用（CLI 可用 /skills reload 刷新）。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    # --- 3.7 OpenAI ---
    PlatformSpec(
        id="codex",
        title="OpenAI Codex",
        vendor="OpenAI",
        region_group="international",
        aliases=("openai-codex", "codex-cli"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".agents/skills",),
        user_dirs=(".agents/skills",),
        shared_dirs=(".agents/skills",),
        legacy_dirs=(".codex/skills",),
        preferred_project_dirs=(".agents/skills",),
        preferred_user_dirs=(".agents/skills",),
        detection_rules=DetectionRule(
            env_vars=("CODEX_HOME",),
            commands=("codex",),
            user_config_dirs=(".codex",),
            user_marker_files=(".codex/config.toml", ".codex/auth.json"),
            project_markers=(".codex/config.toml",),
        ),
        local_exec="yes",
        docs="https://developers.openai.com/codex/skills",
        applicable_clients="OpenAI Codex CLI、IDE 扩展及 ChatGPT Desktop 本地 Codex 工作区（不含云端沙箱任务）",
        priority_note="官方当前标准目录为项目 .agents/skills/ 与用户 ~/.agents/skills/（~/.codex/skills/ 作为历史兼容目录保留记录，默认不重复双写以免其他客户端加载重复副本）。",
        note="支持 $skill-name 显式调用或按 description 隐式激活；本地命令受 Codex 沙箱级别与人工审批约束。",
        default_install_policy="shared-or-detected",
        verification=_make_verification(dir_tested=True),
    ),
    # --- 3.8 Anthropic ecosystem ---
    PlatformSpec(
        id="claude-code",
        title="Claude Code",
        vendor="Anthropic",
        region_group="international",
        aliases=("claude", "claudecode", "claude_code"),
        integration_modes=("native-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".claude/skills",),
        user_dirs=(".claude/skills",),
        preferred_project_dirs=(".claude/skills",),
        preferred_user_dirs=(".claude/skills",),
        env_home_var="CLAUDE_CONFIG_DIR",
        env_skills_subpath="skills",
        detection_rules=DetectionRule(
            env_vars=("CLAUDE_CONFIG_DIR",),
            commands=("claude",),
            user_config_dirs=(".claude",),
            user_marker_files=(".claude.json", ".claude/settings.json"),
            project_markers=(".claude/settings.json", ".claude/settings.local.json", "CLAUDE.md"),
        ),
        local_exec="yes",
        docs="https://code.claude.com/docs/en/skills",
        extra_docs=("https://code.claude.com/docs/en/claude-directory",),
        applicable_clients="Claude Code CLI、IDE 扩展及 Claude Desktop 内置本地 Claude Code 标签页",
        priority_note="项目级 .claude/skills/，用户级默认 ~/.claude/skills/（若设置 CLAUDE_CONFIG_DIR 则映射至 $CLAUDE_CONFIG_DIR/skills/）。",
        note="个人技能在用户目录，项目技能在仓库的 .claude/skills。支持自动调用与 /skill-name 调用，本地命令受权限确认限制。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
    PlatformSpec(
        id="claude-desktop",
        title="Claude Desktop",
        vendor="Anthropic",
        region_group="international",
        aliases=("claude-app", "claude_desktop"),
        integration_modes=("zip-skills", "local-mcp", "compatible-skills", "partial", "unverified"),
        supported_scopes=("zip", "mcp"),
        project_dirs=(),
        user_dirs=(),
        detection_rules=DetectionRule(
            appdata_dirs=("Claude",),
            localappdata_dirs=("AnthropicClaude", "Claude", "Programs/claude-desktop"),
            user_marker_files=("AppData/Roaming/Claude/claude_desktop_config.json",),
        ),
        zip_layouts=(
            ZipSpec(
                layout="per-skill-dir",
                subdir="claude-desktop",
                description="九个独立单技能 ZIP（dist/claude-desktop/<skill>.zip，每个 ZIP 根为 <skill>/SKILL.md）",
            ),
        ),
        mcp_supported=True,
        local_exec="mcp-readonly-or-claude-code",
        docs="https://support.claude.com/en/articles/12512180-use-skills-in-claude",
        extra_docs=(
            "https://support.claude.com/en/articles/12512198-how-to-create-custom-skills",
            "https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop",
        ),
        applicable_clients="Claude Desktop (Windows)：严格区分 Chat 原生技能、Chat 本地 MCP、Cowork 虚拟机沙箱与本地 Claude Code 标签页",
        manual_import_note=(
            "1) 原生技能导入：在 Customize > Skills > + Create skill > Upload a skill 逐个按需上传 dist/claude-desktop/<skill>.zip（运行于云端代码执行容器，无法直连本机 MuMu）；"
            "2) 本机只读数据接入：运行 xian mcp-config 查看或 --write 配置本地 stdio MCP 服务（xian mcp-serve），供 Chat 模式安全查询已有快照与配置表；"
            "3) 完整本机 CLI 执行：请使用 Claude Desktop 内的本地 Claude Code 模式（安装 claude-code 平台）。"
        ),
        note=(
            "必须区分四种模式边界：① Chat 上传 ZIP 技能运行在云端容器，不能访问宿主机 CLI/MuMu；"
            "② 本地 MCP（xian mcp-serve）通过宿主机 stdio 提供受限安全只读查询，不允许同步/抓包等 --yes 操作；"
            "③ Cowork 运行在隔离 Linux VM 沙箱内，即使挂载文件夹也不能直接调用宿主机 MuMu ADB 或 Windows .venv 程序（且 MSIX 安装版存在 LocalCache 路径重定向与配置覆盖已知限制）；"
            "④ 桌面本地 Claude Code 标签页直接复用 claude-code 目录适配。"
        ),
        default_install_policy="zip-on-explicit-or-detected",
        verification=_make_verification(dir_tested=False, zip_tested=True, mcp_tested=True),
    ),
    # --- 3.9 Standalone AI IDE ---
    PlatformSpec(
        id="cursor",
        title="Cursor",
        vendor="Cursor / Anysphere",
        region_group="international",
        aliases=("cursor-ide", "cursor-agent"),
        integration_modes=("native-skills", "compatible-skills"),
        supported_scopes=("project", "user"),
        project_dirs=(".cursor/skills",),
        user_dirs=(".cursor/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".cursor/skills",),
        preferred_user_dirs=(".cursor/skills",),
        detection_rules=DetectionRule(
            commands=("cursor",),
            user_config_dirs=(".cursor",),
            appdata_dirs=("Cursor",),
            localappdata_dirs=("Programs/cursor", "cursor"),
            project_markers=(".cursor/rules", ".cursor/mcp.json"),
        ),
        local_exec="yes",
        docs="https://cursor.com/docs/skills",
        applicable_clients="Cursor Desktop IDE & Terminal UI (Windows 本地工作区，不含远端 Cloud Agents VM)",
        priority_note="默认仅写入 .cursor/skills/（与 ~/.cursor/skills/），不再同时双写 .agents/skills/，避免在同时安装 Claude Code / Codex / Cursor 时出现重复同名技能。",
        note="Cursor 同时兼容读取 .agents/skills/、.claude/skills/ 与 .codex/skills/。本地命令需在会话中由用户批准执行；Cloud Agents 云端虚拟机无法访问本机 MuMu。",
        default_install_policy="auto-detect",
        verification=_make_verification(
            dir_tested=True,
            historical_note="已在本机 Windows 环境完成文件安装与 CLI 全链路实测，待独立新会话复核自动触发。",
        ),
    ),
    # --- 3.10 Backward-compatible existing platform ---
    PlatformSpec(
        id="kiro",
        title="Kiro",
        vendor="AWS / Kiro",
        region_group="international",
        aliases=("kiro-cli", "kiro-ide"),
        integration_modes=("native-skills", "compatible-skills", "unverified"),
        supported_scopes=("project", "user"),
        project_dirs=(".kiro/skills",),
        user_dirs=(".kiro/skills",),
        shared_dirs=(".agents/skills",),
        preferred_project_dirs=(".kiro/skills",),
        preferred_user_dirs=(".kiro/skills",),
        detection_rules=DetectionRule(
            commands=("kiro", "kiro-cli"),
            user_config_dirs=(".kiro",),
            appdata_dirs=("Kiro",),
            localappdata_dirs=("Programs/Kiro", "Kiro"),
            project_markers=(".kiro/steering", ".kiro/settings"),
        ),
        local_exec="desktop-cli",
        docs="https://kiro.dev/docs/skills/",
        applicable_clients="Kiro Desktop IDE & Kiro CLI（不含 Kiro Web 与 Mobile）",
        priority_note="Workspace 优先于 Global；Kiro CLI 3.7.1+ 同时兼容 .agents/skills/ 与 ~/.agents/skills/，同作用域内 .kiro/skills/ 优先于 .agents/skills/。",
        note="IDE 和 CLI 可以加载技能并执行本地命令，受沙箱限制。Web 和手机端不能操作这台 Windows 上的 MuMu；自定义 Agent 需在 resources 显式配置 skill://。",
        default_install_policy="auto-detect",
        verification=_make_verification(dir_tested=True),
    ),
)

REGISTRY: dict[str, PlatformSpec] = {spec.id: spec for spec in PLATFORM_SPECS}

ALIAS_TO_ID: dict[str, str] = {}
for _spec in PLATFORM_SPECS:
    ALIAS_TO_ID[_spec.id.lower()] = _spec.id
    for _alias in _spec.aliases:
        _key = _alias.lower()
        if _key in ALIAS_TO_ID and ALIAS_TO_ID[_key] != _spec.id:
            raise RuntimeError(f"Duplicate platform alias {_alias!r}: {ALIAS_TO_ID[_key]} vs {_spec.id}")
        ALIAS_TO_ID[_key] = _spec.id

LEGACY_PLATFORM_IDS: tuple[str, ...] = (
    "claude-code",
    "codex",
    "cursor",
    "kimi-code",
    "kiro",
    "workbuddy",
    "doubao-work",
)


def build_legacy_platforms_view() -> dict[str, dict]:
    return {spec.id: spec.to_legacy_dict() for spec in PLATFORM_SPECS}


def all_platform_ids() -> list[str]:
    return [spec.id for spec in PLATFORM_SPECS]


def get_platform_spec(name_or_alias: str) -> PlatformSpec:
    cleaned = (name_or_alias or "").strip().lower()
    canonical = ALIAS_TO_ID.get(cleaned)
    if not canonical:
        available = ", ".join(all_platform_ids())
        raise XianError(f"未知平台：{name_or_alias}。可选平台（或使用 auto / all）：{available}")
    return REGISTRY[canonical]


def _inspect_config_dir_evidence(config_dir: Path) -> tuple[str, str]:
    """Distinguish genuine client config dirs from directories containing only xian-skills copies."""
    try:
        if not config_dir.exists():
            return "absent", ""
        if not config_dir.is_dir():
            return "absent", ""
        entries = list(config_dir.iterdir())
    except PermissionError:
        return "unknown", f"无权限读取目录 {config_dir}"
    except OSError as exc:
        return "unknown", f"读取目录异常 {config_dir}: {exc}"

    if not entries:
        return "empty", ""

    non_skills_entries = [item for item in entries if item.name.lower() != "skills"]
    if non_skills_entries:
        sample = non_skills_entries[0].name
        return "client-files", f"存在客户端配置项 {config_dir / sample}"

    skills_dir = config_dir / "skills"
    try:
        skill_entries = list(skills_dir.iterdir()) if skills_dir.is_dir() else []
    except PermissionError:
        return "unknown", f"无权限读取技能目录 {skills_dir}"
    except OSError:
        return "unknown", f"无法访问技能目录 {skills_dir}"

    if not skill_entries:
        return "empty", ""

    third_party = [item for item in skill_entries if item.name not in KNOWN_SKILL_NAMES]
    if third_party:
        return "third-party-skills", f"存在非本项目技能 {third_party[0].name}"

    return "residual-only", f"仅发现 xian-skills 历史技能目录 {skills_dir}，无其他客户端配置证据"


def detect_platform(
    spec: PlatformSpec | str,
    *,
    user_home: Path | None = None,
    project: Path | None = None,
    env: dict[str, str] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> dict:
    """Lightweight, zero-side-effect client presence check."""
    platform = get_platform_spec(spec) if isinstance(spec, str) else spec
    env_map = os.environ if env is None else env
    home = Path(user_home) if user_home is not None else user_profile_dir()
    which = which_fn or shutil.which
    rules = platform.detection_rules

    evidences: list[str] = []
    residual_notes: list[str] = []
    unknown_notes: list[str] = []

    appdata_raw = env_map.get("APPDATA") or ""
    appdata = Path(appdata_raw) if appdata_raw else (home / "AppData" / "Roaming")
    localappdata_raw = env_map.get("LOCALAPPDATA") or ""
    localappdata = Path(localappdata_raw) if localappdata_raw else (home / "AppData" / "Local")

    # 1. Official environment variables
    for var in rules.env_vars:
        val = (env_map.get(var) or "").strip()
        if val:
            target = normalize_path(val) or Path(val)
            if target.exists():
                state, msg = _inspect_config_dir_evidence(target)
                if state in {"client-files", "third-party-skills"}:
                    evidences.append(f"env:{var}={target} ({msg})")
                elif state == "residual-only":
                    residual_notes.append(f"env:{var} ({msg})")
                elif state == "unknown":
                    unknown_notes.append(msg)
                else:
                    # Explicit client env var set by user still counts as environment configuration
                    evidences.append(f"env:{var}={target}")
            else:
                unknown_notes.append(f"环境变量 {var}={val} 指向的路径尚不存在")

    # 2. Client executables on PATH
    for cmd in rules.commands:
        found = which(cmd)
        if found:
            evidences.append(f"command:{cmd}={found}")

    # 3. Specific user marker files
    for rel_file in rules.user_marker_files:
        candidate = home / rel_file
        try:
            if candidate.is_file():
                evidences.append(f"marker:{candidate}")
        except PermissionError:
            unknown_notes.append(f"无权限检查 {candidate}")

    # 4. AppData / LocalAppData application folders (Windows)
    for rel_app in rules.appdata_dirs:
        cand = appdata / rel_app
        try:
            if cand.is_dir():
                evidences.append(f"appdata:{cand}")
        except PermissionError:
            unknown_notes.append(f"无权限检查 {cand}")

    for rel_local in rules.localappdata_dirs:
        cand = localappdata / rel_local
        try:
            if cand.is_dir():
                evidences.append(f"localappdata:{cand}")
        except PermissionError:
            unknown_notes.append(f"无权限检查 {cand}")

    # Special MSIX check for Claude Desktop on Windows
    if platform.id == "claude-desktop":
        pkgs = localappdata / "Packages"
        try:
            if pkgs.is_dir():
                for pkg in pkgs.iterdir():
                    if pkg.name.startswith("Claude_"):
                        evidences.append(f"msix:{pkg}")
                        break
        except OSError:
            pass

    # 5. User config directories (excluding xian-only skill directories)
    for rel_dir in rules.user_config_dirs:
        cand = home / rel_dir
        state, msg = _inspect_config_dir_evidence(cand)
        if state in {"client-files", "third-party-skills"}:
            evidences.append(f"user-config:{cand} ({msg})")
        elif state == "residual-only":
            residual_notes.append(msg)
        elif state == "unknown":
            unknown_notes.append(msg)

    # 6. Workspace markers (if project root supplied)
    if project is not None:
        proj_root = Path(project)
        for marker in rules.project_markers:
            cand = proj_root / marker
            if cand.is_file():
                evidences.append(f"project-marker:{cand}")
            elif cand.is_dir():
                state, msg = _inspect_config_dir_evidence(cand)
                if state in {"client-files", "third-party-skills"}:
                    evidences.append(f"project-config:{cand} ({msg})")
                elif state == "residual-only":
                    residual_notes.append(msg)
                elif state == "unknown":
                    unknown_notes.append(msg)

    if evidences:
        status = "detected"
        detected = True
    elif unknown_notes:
        status = "detected-unknown"
        detected = False
    elif residual_notes:
        status = "residual-skills-only"
        detected = False
    else:
        status = "not-detected"
        detected = False

    return {
        "platform": platform.id,
        "detected": detected,
        "status": status,
        "evidence": evidences,
        "notes": residual_notes + unknown_notes,
    }


def detect_all_platforms(
    *,
    user_home: Path | None = None,
    project: Path | None = None,
    env: dict[str, str] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> dict[str, dict]:
    return {
        spec.id: detect_platform(spec, user_home=user_home, project=project, env=env, which_fn=which_fn)
        for spec in PLATFORM_SPECS
    }


def parse_platform_selection(
    raw: str | list[str] | None,
    *,
    user_home: Path | None = None,
    project: Path | None = None,
    install_user: bool = True,
    env: dict[str, str] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> dict:
    """Resolve explicit platform IDs/aliases, 'all', 'auto', or default smart selection."""
    tokens: list[str] = []
    if isinstance(raw, (list, tuple)):
        for item in raw:
            tokens.extend(part.strip() for part in str(item).split(",") if part.strip())
    elif isinstance(raw, str) and raw.strip():
        tokens.extend(part.strip() for part in raw.split(",") if part.strip())

    detections = detect_all_platforms(user_home=user_home, project=project, env=env, which_fn=which_fn)

    if not tokens:
        mode = "auto-default"
    elif len(tokens) == 1 and tokens[0].lower() == "auto":
        mode = "auto"
    elif any(tok.lower() == "all" for tok in tokens):
        if len(tokens) > 1:
            raise XianError("--platform all 不能与其他平台名称混用。")
        mode = "all"
    elif any(tok.lower() == "auto" for tok in tokens):
        raise XianError("--platform auto 不能与显式平台名称混用。")
    else:
        mode = "explicit"

    if mode == "all":
        selected = all_platform_ids()
        return {
            "mode": mode,
            "selected": selected,
            "detections": detections,
            "fallback_shared_only": False,
        }

    if mode == "explicit":
        selected = []
        seen: set[str] = set()
        for tok in tokens:
            spec = get_platform_spec(tok)
            if spec.id not in seen:
                seen.add(spec.id)
                selected.append(spec.id)
        return {
            "mode": mode,
            "selected": selected,
            "detections": detections,
            "fallback_shared_only": False,
        }

    # mode in {"auto", "auto-default"}: smart non-polluting selection
    detected_ids = [pid for pid, info in detections.items() if info["detected"]]
    selected_auto: list[str] = []

    if project is not None:
        # Always include codex (which maps cleanly to the universal .agents/skills shared directory)
        # plus any detected directory-capable or zip-detected platforms, without polluting 18 hidden folders.
        selected_auto.append("codex")
        for pid in detected_ids:
            if pid not in selected_auto:
                selected_auto.append(pid)
        return {
            "mode": mode,
            "selected": selected_auto,
            "detections": detections,
            "fallback_shared_only": len(detected_ids) == 0,
        }

    if install_user:
        if detected_ids:
            return {
                "mode": mode,
                "selected": detected_ids,
                "detections": detections,
                "fallback_shared_only": False,
            }
        # No specific client detected on user profile: install only into universal ~/.agents/skills via codex
        return {
            "mode": mode,
            "selected": ["codex"],
            "detections": detections,
            "fallback_shared_only": True,
        }

    return {
        "mode": mode,
        "selected": [],
        "detections": detections,
        "fallback_shared_only": False,
    }


def format_platforms_table(platforms_dict: dict[str, dict], show_detect: bool = False) -> str:
    lines = [
        f"支持的目标 AI Agent 平台（共 {len(platforms_dict)} 个，规范核实日期：{SURVEY_DATE}）：",
        "",
    ]
    groups = (
        ("domestic", "国内 AI Agent 平台"),
        ("international", "国际与跨生态 AI Agent 平台"),
    )
    for group_key, heading in groups:
        rows = [item for item in platforms_dict.values() if item.get("region_group") == group_key]
        if not rows:
            continue
        lines.append(f"【{heading}】")
        for item in rows:
            modes = ",".join(item.get("integration_modes") or [])
            proj = ", ".join(item.get("preferred_project_dirs") or []) or "（无目录）"
            usr = ", ".join(item.get("preferred_user_dirs") or []) or "（无目录）"
            extra_tag = ""
            if show_detect and item.get("detection"):
                det = item["detection"]
                extra_tag = f" | 检测: {det.get('status')}"
            zip_tag = " | 支持ZIP" if item.get("zip") else ""
            mcp_tag = " | 支持本地MCP(只读)" if item.get("mcp_supported") else ""
            lines.append(f"  - {item['id']} ({item['title']}) [{modes}]{zip_tag}{mcp_tag}{extra_tag}")
            lines.append(f"    项目级: {proj} | 用户级: {usr} | 本地执行: {item.get('local_exec')}")
            lines.append(f"    文档: {item.get('docs')}")
        lines.append("")
    lines.append("提示：使用 `xian platforms --json` 查看完整机器可读元数据，或加 `--detect` 检测当前机器已安装客户端。")
    return "\n".join(lines)
