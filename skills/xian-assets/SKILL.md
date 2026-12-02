---
name: xian-assets
description: >-
  从用户本地的《一念逍遥》AssetBundle、USM 视频和 CRI 音频 bank 中导出贴图、模型网格、音频与视频资源。
  当用户提到导出客户端贴图、立绘、模型、音频或视频时使用。
---

# xian-assets

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian assets export --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 导出命令与外部工具边界

```text
xian assets export --input <Bundle或目录> --output <导出目录> --kind all
xian assets export --input <目录> --output <导出目录> --kind texture
xian assets export --input <目录> --output <导出目录> --kind video
```

- Unity 贴图（`.png`）与网格（`.obj`）需要虚拟环境已安装 `UnityPy`。
- CRI 音频（`.acb` -> `.wav`）需要用户自备 `vgmstream-cli` 并将路径写入配置 `vgmstream_path`（仓库不附带二进制）。
- USM 视频先拆解为 `.ivf`；本机配置或安装有 `ffmpeg` 时再转码为 `.mp4`。
- 某类外部依赖缺失时停止该类导出并如实说明缺失项，已完成的文件保留；不要把导出的游戏资源提交进 Git 仓库。
