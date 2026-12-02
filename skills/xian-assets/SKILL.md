---
name: xian-assets
description: >-
  通过 assets_manifest.json 精准定位《一念逍遥》.unity3d 资源包，无覆盖导出贴图、Sprite、网格、Prefab 层级树、Typetree、音频与视频。
  当用户提到查找道具/外观图标包、导出客户端贴图立绘、Prefab 结构、音效或过场视频时使用。
---

# xian-assets

动手前必读 [references/assets-manifest-and-unity-export.md](references/assets-manifest-and-unity-export.md)，使用三步清单反查法定位目标包，避免盲扫数万个 `.unity3d`。

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian assets --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 清单精准定位与无覆盖导出命令

1. **按逻辑路径或图标编号定位并直接导出（推荐）**：
   先从 `item.lua.json` -> `icon_path.lua.json` 查到图标名（如 `N757000`），再反查 `assets_manifest.json`：
   ```text
   xian assets locate --q N757000 --channel official --snapshot latest --export <导出目录> --kind texture --json
   ```
2. **对指定 Bundle 或目录执行无覆盖导出**：
   ```text
   xian assets export --input <Bundle文件或目录> --output <导出目录> --kind all|texture|mesh|hierarchy|typetree|audio|video [--dedupe-identical] --json
   ```

## 防覆盖与外部工具边界

- 多包导出遇到同名但内容哈希不同的资源时，自动追加 `__<bundle>__<pathid>__<hash8>` 后缀并写入 `dedup_manifest.json`，保证 **0 静默覆盖**。
- Unity 贴图、Sprite、网格、Prefab 层级树（`hierarchy`）与序列化树（`typetree`）依赖虚拟环境中的 `UnityPy`；内嵌 `AudioClip` 自动按字节魔数识别 `.wav`/`.ogg`/`.fsb`/`.mp3`。
- CRI `.acb` 音频转 `.wav` 需通过 `xian init --vgmstream <路径>` 配置用户自备的 `vgmstream-cli`；USM 视频转 `.mp4` 需配置 `ffmpeg`（无 `ffmpeg` 时仍可拆出无损 `.ivf` 视频流）。导出的游戏资产仅限本机查阅，禁止提交进 Git 仓库。
