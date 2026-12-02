---
name: xian-client
description: >-
  识别《一念逍遥》正式服与证道服客户端，执行 APK 底包与外部热更双源合并同步，检查快照完整性并物化导出历史快照。
  当用户提到查看游戏版本、热更新、从模拟器同步客户端、导入本地包或检查快照完整性时使用。
---

# xian-client

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian client --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 双源合并架构（APK 底包 + 外部热更）

《一念逍遥》客户端资源分布在两处：**APK 安装包 `assets/` 底包**（通过 `pm path <pkg>` 定位单 APK 或 Split APK，内含仙友 `celebrity*`、道宝 `daobao*`、部分基础曲线与数千基础美术包）与 **外部热更目录 `/sdcard/Android/data/<pkg>/files/`**。

- `xian client sync` 与 `xian client import-dir` 会自动合并双源，并严格执行 **`hotfix`（外部热更）覆盖 `apk_base`（安装包底包）**，同时自动剔除 `.pangle_d` 等广告 SDK 缓存、`assets/bin/` 引擎运行时与 `save_data_*` 本地存档。
- 若因 Android 11+ 未 Root 真机分区存储限制导致外部热更目录不可读，同步会如实报错退出（退出码 `3`）并将快照标记为 `incomplete: true`，绝不将残缺单源伪装为完整快照。

## 核心命令与下游衔接

```text
xian client discover --json
xian client version --json
xian client sync --channel official --yes --json
xian client import-dir --channel official --src <files或父目录> [--apk <base.apk或目录>] --json
xian client snapshots --channel official --json
xian client inspect --channel official --snapshot latest --json
xian client diff --channel official --left <旧快照> --right <新快照> --json
xian client materialize --channel official --snapshot <快照> --dest <导出目录> --json
```

- **下游衔接**：快照完成同步或导入后，无需手工物化整包即可直接运行 `xian lua build --channel official --snapshot latest`（直接从内容寻址仓库 `blobs/` 解包导表）或 `xian assets locate --channel official --q <关键词>`；仅在外部工具需要明文目录树时才需运行 `xian client materialize`。

## 授权与渠道隔离约束

- `discover`、`version`、`snapshots`、`inspect`、`diff` 是纯只读命令，不要加 `--yes`。
- `sync` 和 `pull` 会复制设备文件到本地数据目录：执行前必须说明目标渠道、复制范围及“历史快照内容寻址去重、绝不覆盖旧快照”，获得用户明确同意后再加 `--yes`（未加时退出码为 `4`）。
- 正式服（默认 `com.leiting.xian`）与证道服（默认 `com.leiting.m71`）严格分仓存放；`current_version` 取自 `version.txt` 末行，`version_txt_line_count` 不代表本地快照份数。
