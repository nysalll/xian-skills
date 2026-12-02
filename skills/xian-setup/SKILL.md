---
name: xian-setup
description: >-
  安装与配置 xian-skills，适配 AI Agent 平台技能目录，检查 Windows、Python 虚拟环境、ADB 和 MuMu 状态。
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
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
.\.venv\Scripts\xian.exe platforms --detect
```

- `install.ps1` 只创建项目虚拟环境、写入跨 Shell 启动器并按默认非侵入策略部署技能；系统 Python、ADB 和模拟器不会静默安装，也不会默认修改系统/用户 `PATH`（除非用户显式加 `-AddToPath`）。
- 需要安装到用户级目录时加 `-User`；指定平台用 `-Platform "qoder,lingma,qwen-code"`；预览不写文件用 `xian install --dry-run`。

## 判断

- `xian doctor --json` 看 Python、包、adb 和在线设备。
- 有多台设备时停下（退出码 `4`），用用户指定的 `--device`。
- 未安装的渠道保持可用，不要因为没有证道服而中止正式服流程。
- `ready` 只表示依赖在；`basic_tested` 是合成测试；`verified` 才是这台机器上的实际检查。
- 反编译器没装时，反编译和导表不能报成已验证。
- 设备显示 `offline` 时停下来说明，不要换一个 `adb.exe` 再试。

## 依赖与授权边界

用户明确同意后，在虚拟环境执行 `xian init --yes` 安装 `msgpack`、`pycryptodome` 和 `UnityPy`。
反编译器要单独同意后用 `xian tools decompiler --install --yes`。`vgmstream`、`ffmpeg`、`tcpdump` 和 `frida-server` 不随仓库提供。

检查环境、读取版本和运行单元测试都不等于同意整包同步、抓包、下载反编译器或进程探测（未经用户明确同意严禁加 `--yes`）。
