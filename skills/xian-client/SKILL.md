---
name: xian-client
description: >-
  识别《一念逍遥》正式服与证道服客户端，读取当前版本，提取或增量同步客户端文件并保留不可覆盖历史快照。
  当用户提到查看游戏版本、热更新、从 MuMu 提取文件或对比客户端历史快照时使用。
---

# xian-client

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian client --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 客户端命令

包名默认是正式服 `com.leiting.xian` 和证道服 `com.leiting.m71`，可在配置里修改。数据目录要实际读到，不能只假设 `/sdcard/Android/data/<package>/files`。

```text
xian client discover --json
xian client version --json
xian client snapshots --channel official --json
xian client diff --channel official --left <旧快照> --right <新快照> --json
xian client materialize --channel official --snapshot <快照> --dest <导出目录>
xian client import-dir --channel official --version <版本> --src <本地目录>
xian client pull --channel official --include version.txt --yes
xian client sync --channel official --yes
```

## 授权与数据隔离约束

- `discover`、`version`、`snapshots`、`diff` 是只读命令，不要加 `--yes`。
- `sync` 和 `pull` 会把模拟器里的游戏文件复制到本地数据目录（默认 `%USERPROFILE%\.xian-skills\data`）。用户只说检查环境或验证功能时，禁止执行它们。必须先说明要复制哪个渠道、大约哪些目录以及旧快照不会被覆盖，获得用户明确同意后再加 `--yes`（未加时退出码为 `4`）。
- 正式服与证道服分开存放；没有证道服时只处理正式服。`current_version` 是 `version.txt` 的最后一行；`version_txt_line_count` 是该文件内的历史行数，不是本机快照份数。
