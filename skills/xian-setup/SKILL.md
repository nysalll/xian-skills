---
name: xian-setup
description: 安装、升级或诊断 xian-skills，检查《一念逍遥》本机工具、AI 客户端技能副本与模拟器。
---

# xian-setup

1. 在源码根目录确认 Python ≥ 3.10，按当前客户端选择平台 ID。准备客户端研究用 `powershell -NoProfile -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform cursor`，其他客户端替换 `cursor`。只查询已有导表可加 `-Lite`。预览加 `-DryRun`，默认不改 PATH、不装到用户目录。
2. 安装后用 `.\.venv\Scripts\xian.exe status --no-device --json` 核对已有数据，区分安装就绪、已有索引和当前版本已验证。新开对话验证技能能否实际触发；安装成功不能证明宿主已加载。
3. 怀疑旧技能时用 `.\.venv\Scripts\xian.exe install --platform cursor --project . --check`。只查全局时把 `--project .` 换为 `--user`；两者都装过才同时传。返回 3 时核对不同或缺失的副本。用户同意后将 `--check` 改为 `--force`，备份后更新。ZIP 需重新导入。
4. 只有需要研究客户端时才检查 `xian status --no-device --json`。按需运行 `xian devices --no-connect`；多设备先问要用哪台，不重启 ADB。数据盘用 `xian init --data-dir <目录>` 指定，切换路径不会自动迁移旧账本和快照。
5. 先用 `xian tools decompiler` 说明来源与校验值；安装依赖、下载外部工具或任何带 `--yes` 的操作都需另行确认。不要自行覆盖全局技能。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
