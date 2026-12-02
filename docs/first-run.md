# 首次使用

1. 安装 Python 3.10 或更新版本（勾选 `Add python.exe to PATH`）。
2. 安装主流安卓模拟器（历史真机验证基准为 MuMu 模拟器 12，同时已在代码层兼容雷电、夜神、蓝叠、逍遥、腾讯手游助手、应用宝电脑版及通用标准 ADB 设备，各模拟器开启 ADB 说明见 [emulators.md](emulators.md)），从官方渠道安装《一念逍遥》（正式服或证道服），登录并完成热更新。
3. 克隆本仓库后运行 `installers\windows\install.ps1`（也可先加 `-DryRun` 预览，或加 `-Platform <平台ID>` 指定你正在使用的 AI 客户端，如 `qoder-cn`、`trae-cn`、`codebuddy`、`cursor`、`claude-code` 等）。
4. 运行 `.\.venv\Scripts\xian.exe platforms --detect` 查看本机识别到的 AI Agent 客户端，运行 `.\.venv\Scripts\xian.exe emulators` 查看本机识别到的安卓模拟器与多开实例。
5. 运行 `.\.venv\Scripts\xian.exe doctor`。它会优先复用已运行的 ADB 服务并读取各模拟器配置端口，不死绑 `7555`，也不会强杀其他程序正在使用的 ADB。
6. 只有一台明确在线设备时自动使用它；多台在线设备时命令返回退出码 `4` 并列出每台设备的序列号、模拟器品牌与实例名，选定后可通过 `xian init --device 127.0.0.1:<端口>` 保存或每次加 `--device`。
7. 运行 `.\.venv\Scripts\xian.exe client discover`。正式服默认包名 `com.leiting.xian`，证道服默认 `com.leiting.m71`。只安装其中一个渠道完全正常，不会导致另一边失败。
8. 运行 `.\.venv\Scripts\xian.exe verify` 做合成自检，再运行 `.\.venv\Scripts\xian.exe status` 查看通俗状态汇总和可直接提问的问题示例。
9. 需要提取整包或增量文件时，先看 `xian client sync --help`，确认影响后再加 `--yes`。

## 固定启动器与数据隔离

安装完成后，跨 Shell 固定启动器位于 `%USERPROFILE%\.xian-skills\bin\`（原生支持中文用户名与空格路径）：
- PowerShell：`& "$env:USERPROFILE\.xian-skills\bin\xian.ps1" status`
- Windows CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" status`
- Git Bash：`"$HOME/.xian-skills/bin/xian" status`

用户配置与数据目录（`%USERPROFILE%\.xian-skills\`）和代码仓库完全分离，重新克隆或升级仓库不会覆盖历史快照与研究数据。

重新检查环境：

```powershell
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe verify --device-check
.\.venv\Scripts\xian.exe status
```
