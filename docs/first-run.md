# 首次使用与版本升级指南

本指南适用于在 Windows 10/11 上首次安装 `xian-skills`（`v0.2.0-alpha.1` / `0.2.0a1`）或从 `v0.1.x-alpha` 升级的玩家。

## 1. 新用户首次安装

1. 安装 Python 3.10 或更新版本（官方下载：`https://www.python.org/downloads/windows/`，勾选 `Add python.exe to PATH`）。
2. 准备游戏客户端：在安卓模拟器中从官方渠道安装《一念逍遥》正式服（`com.leiting.xian`）或证道服（`com.leiting.m71`），登录并完成热更（只装其中一个渠道完全正常；各模拟器开启 ADB 方法见 [emulators.md](emulators.md)）；或准备本机已有的 APK 与外部 `files` 热更目录。
3. 克隆仓库并执行初始化脚本（可先加 `-DryRun` 预览，或用 `-Platform <平台ID>` 指定你常用的 AI 客户端，如 `qoder-cn`、`trae-cn`、`codebuddy`、`cursor`、`claude-code` 等）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1
   ```
4. 检查本机识别到的 AI Agent 平台与模拟器状态：
   ```powershell
   .\.venv\Scripts\xian.exe platforms --detect
   .\.venv\Scripts\xian.exe emulators
   .\.venv\Scripts\xian.exe doctor
   ```
   > `doctor` 与 `devices` 会优先复用已运行的 ADB 服务，不会强杀其他程序正在使用的 ADB。若同时开启了多个模拟器实例，命令会返回退出码 `4` 并列出序列号与实例名，选定后可通过 `xian init --device 127.0.0.1:<端口>` 保存。
5. 配置数据目录与外部 LuaJIT 反编译器（仓库不内置 `.exe`，查看固定来源与 SHA256 校验值并确认后加 `--yes`）：
   ```powershell
   .\.venv\Scripts\xian.exe init --data-dir D:\xian-data
   .\.venv\Scripts\xian.exe tools decompiler
   .\.venv\Scripts\xian.exe tools decompiler --install --yes
   ```
6. 提取双源客户端快照并构建研究数据集：
   ```powershell
   .\.venv\Scripts\xian.exe client discover
   .\.venv\Scripts\xian.exe client sync --channel official --yes
   .\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest
   .\.venv\Scripts\xian.exe lua build --channel official --snapshot latest
   ```
   > 若已有本地 `files` 热更目录和 `base.apk`，可直接用 `xian client import-dir --channel official --src <files目录> --apk <base.apk>` 离线导入，无需连接模拟器。
7. 运行 `.\.venv\Scripts\xian.exe status` 查看当前就绪的研究功能，随后即可在你的 AI 客户端中开始提问（试用题目与反馈模板见 [alpha-test.md](alpha-test.md)）。

## 2. 从 `v0.1.x-alpha` 升级与数据兼容性

1. **保留全部已有配置与快照**：升级不会删除 `%USERPROFILE%\.xian-skills\config.json`（`SCHEMA_VERSION = 1` 不变）、已有客户端快照、`blobs/`、抓包或研究目录。
2. **更新代码、虚拟环境、启动器与技能文件（含新增 `references/` 手册）**：
   ```powershell
   git fetch --tags origin
   git checkout v0.2.0-alpha.1
   powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Force
   ```
   - 如果你之前使用 `-User` 安装过用户级全局技能，请补跑 `.\.venv\Scripts\xian.exe install --user --platform auto --force`（旧版技能会自动备份至 `%USERPROFILE%\.xian-skills\backup\`）。
   - 如果你使用 WorkBuddy、豆包工作或 Claude Desktop 原生上传技能，请前往 `%USERPROFILE%\.xian-skills\dist\` 重新导入新生成的 `.zip` 包并新开对话会话。
3. **补充双源快照与重建索引**：
   - 旧版若仅拉取了外部 `files/` 目录而未合并 APK 底包，`client inspect` 会标记 `complete: false`。建议连接模拟器重新运行一次 `xian client sync --channel official --yes` 生成完整双源新快照（历史快照保留不动）。
   - 请对最新快照重新执行一次 `xian lua build --channel official --snapshot latest`，以生成隔离非配置脚本后的干净导表、全行字段并集索引与带行号的函数索引。
   - 如需释放可再生临时缓存，可执行 `.\.venv\Scripts\xian.exe cache clean --yes`。

## 3. 跨 Shell 固定启动器

安装完成后，可在任意目录直接调用 `%USERPROFILE%\.xian-skills\bin\` 下的启动器（完整支持中文用户名与空格路径）：
- PowerShell：`& "$env:USERPROFILE\.xian-skills\bin\xian.ps1" status`
- Windows CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" status`
- Git Bash：`"$HOME/.xian-skills/bin/xian" status`
