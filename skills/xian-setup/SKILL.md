---
name: xian-setup
description: >-
  安装与配置 xian-skills，适配 AI Agent 平台技能目录，配置反编译器/音视频解码器与数据目录，检查 Python 虚拟环境、ADB 和主流安卓模拟器状态。
  当用户要求安装、初始化、配置工具路径、迁移数据盘或询问当前电脑能研究什么时使用。
---

# xian-setup

## CLI 调用入口

若已初始化过启动器，不要假设当前目录是仓库或 `PATH` 已配置，按当前 Shell 调用：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 安装与平台分发

在克隆的 `xian-skills` 仓库目录执行（支持 `-Platform` 选择目标 AI 客户端，默认 `auto`）：

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe verify
.\.venv\Scripts\xian.exe status
.\.venv\Scripts\xian.exe platforms --detect
```

- `install.ps1` 创建项目虚拟环境、写入跨 Shell 启动器并按非侵入策略部署技能（包含各技能下的 `references/` 领域手册）；不会静默安装系统 Python/ADB/模拟器，也不会默认改写系统 `PATH`。
- 用户级安装加 `-User`；预览安装计划用 `xian install --dry-run`。

## 数据目录规划与外部工具配置

1. **磁盘空间规划（重要）**：完整客户端双源快照与双位宽反编译导表约占用数 GB 空间。若系统盘（C 盘）剩余空间紧张，建议引导用户将 `data_dir` 指向空间充裕的数据盘：
   ```text
   xian init --data-dir D:\xian-data
   ```
2. **外部工具路径一键配置**（仓库不附带第三方 `.exe`）：
   ```text
   xian init [--adb <adb.exe>] [--decompiler <luajit-decompiler-v2.exe>] [--vgmstream <vgmstream-cli.exe>] [--ffmpeg <ffmpeg.exe>]
   ```
3. **LuaJIT 反编译器准备**：先运行 `xian tools decompiler` 展示开源仓库地址、MIT 许可证与固定 SHA256；获用户明确同意后执行 `xian tools decompiler --install --yes`（若网络受限，可提示用户手动校验 SHA256 后放入 `%USERPROFILE%\.xian-skills\tools\luajit-decompiler-v2\Mar_24_2024\luajit-decompiler-v2.exe` 或用 `xian init --decompiler` 指定）。

## 环境诊断与安全准则

- `xian doctor --json` 查看 Python、依赖、外部工具、ADB 与模拟器连接状态；`xian devices --no-connect --json` 查看当前在线设备关联。
- 多台设备同时在线时返回退出码 `4`（绝不偏袒任何模拟器品牌自动盲选），请用户用 `--device <序列号>` 显式指定。
- 已有 ADB 服务运行时严禁擅自切换另一套 `adb.exe` 或执行 `adb kill-server`；无 Root 模拟器不影响客户端快照同步、离线反编译导表、活动与版本分析。
- 用户明确同意后，方可执行 `xian init --yes` 安装 `msgpack`、`pycryptodome`、`UnityPy`；环境体检与读取版本均不得附带 `--yes`。
