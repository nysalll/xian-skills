---
name: xian-setup
description: >-
  安装与配置 xian-skills，适配 AI Agent 平台技能目录，检查 Windows、Python 虚拟环境、ADB 和主流安卓模拟器（MuMu、雷电、夜神、蓝叠、逍遥等）状态。
  当用户要求安装、初始化、修复环境、适配客户端或询问当前电脑能研究什么时使用。
---

# xian-setup

## CLI 调用入口

若已初始化过启动器，不要假设当前目录是仓库或 `PATH` 已配置，按当前 Shell 调用：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 安装与平台分发

在用户克隆下来的 `xian-skills` 仓库目录执行（支持 `-Platform` 选择当前 AI 客户端，如 `qoder`、`trae-cn`、`zcode`、`gemini-cli`、`cursor` 等，默认 `auto`）：

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
.\.venv\Scripts\xian.exe platforms --detect
```

- `install.ps1` 只创建项目虚拟环境、写入跨 Shell 启动器并按默认非侵入策略部署技能；系统 Python、ADB 和模拟器不会静默安装，也不会默认修改系统/用户 `PATH`（除非用户显式加 `-AddToPath`）。
- 需要安装到用户级目录时加 `-User`；指定平台用 `-Platform "qoder,lingma,qwen-code"`；预览不写文件用 `xian install --dry-run`。

## 判断

- `xian doctor --json` 看 Python、包、adb、已发现模拟器安装/实例和在线设备；`xian emulators --json` 查看本机模拟器静态发现矩阵；`xian devices --no-connect --json` 查看已连接设备关联详情。
- 如需绑定特定模拟器品牌、自定义安装路径或固定端口，可用 `xian init --emulator-type <ID> [--emulator-path <目录>] [--emulator-instance <实例名>] [--device 127.0.0.1:<端口>]`。
- 有多台在线设备时必须停下（退出码 `4`，不偏袒任何模拟器品牌自动挑第一台），让用户通过 `--device <序列号>` 明确指定。
- 未安装的渠道保持可用，不要因为没有证道服而中止正式服流程；无 Root 或不支持抓包的模拟器不影响版本识别、快照提取与离线导表查询。
- `ready` 只表示依赖在；`basic_tested` 是合成测试；`verified` 才是这台机器上的实际检查。MuMu 12 的 `real_device_verified: true` 只保留改造前的历史记录，本次重构后的发现和多实例路径没有重新实机验证。其余新增模拟器在未实机验证前均标记 `real_device_verified: false`。
- 反编译器没装时，反编译和导表不能报成已验证。
- 设备显示 `offline` 时停下来说明，绝不切换另一个 `adb.exe` 或执行 `adb kill-server`；显示 `unauthorized` 时提示用户在模拟器或手机弹窗中点击“允许 USB 调试”。

## 依赖与授权边界

用户明确同意后，在虚拟环境执行 `xian init --yes` 安装 `msgpack`、`pycryptodome` 和 `UnityPy`。
反编译器要单独同意后用 `xian tools decompiler --install --yes`。`vgmstream`、`ffmpeg`、`tcpdump` 和 `frida-server` 不随仓库提供。

检查环境、读取版本和运行单元测试都不等于同意整包同步、抓包、下载反编译器或进程探测（未经用户明确同意严禁加 `--yes`）。
