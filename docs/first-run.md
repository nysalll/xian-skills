# 第一次使用

## 安装

在 Windows 10/11 安装 [Python 3.10+](https://www.python.org/downloads/windows/)，勾选 **Add python.exe to PATH**。有 Git 可直接运行下面两行；也可以下载仓库 ZIP，解压后在含 `pyproject.toml` 的目录打开 PowerShell。

```powershell
git clone https://github.com/nysalll/xian-skills.git
cd xian-skills
```

以下以 Cursor 为例。其他客户端把 `cursor` 换成[平台 ID](platforms.md)。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform cursor
```

安装器会联网安装 Python 依赖，创建项目虚拟环境、配置和启动器。默认不修改 PATH，技能只装到项目目录。`-User` 额外安装用户级副本；`-DryRun` 只预览目标；已有导表、只做本地查询时可加 `-Lite` 跳过可选解析依赖。

检查安装结果，尤其是“部分技能未更新”的提示。用 AI 客户端打开仓库并新开对话。ZIP 平台按平台说明导入。纯云端聊天无法直接查询本机数据。

## 游戏数据

先问：“本地有哪些可用的版本、导表和索引？它们来自哪个渠道？” 运行 `.\.venv\Scripts\xian.exe status --no-device` 看数据目录和快照。已单独导出文件时，请直接告诉 AI 路径与版本，不必重新准备客户端。

- **已有导表**：可以直接按表查询。比如核对神通 ID 后，用 `research training` 比较研习，见[命令参考](cli.md#神通研习)。需要确认公式时再找同版本源码。
- **已有完整快照**：检查版本和现有索引，缺索引再构建。完整数据可能占用数 GB，迁移前先读[数据目录说明](privacy.md)。
- **尚无数据**：按下面步骤准备。轻量安装用户需要解析依赖时，去掉 `-Lite` 重跑安装命令。

1. 选择自己有权使用的本地游戏文件。已有快照就先检查；只有 `files` 热更目录时还可能缺 APK 底包。以下以正式服 `official` 为例，证道服改为 `zhengdao`。
2. 需要外部工具时先看来源和校验值。让 AI 说明影响，确认后再按[命令参考](cli.md)配置。已有本地文件可直接导入；要从设备读取，先检查[模拟器](emulators.md)，确认目标和复制范围。

```powershell
$xian = ".\.venv\Scripts\xian.exe"
& $xian tools decompiler
& $xian client snapshots --channel official
```

没有快照时，按自己的实际路径修改后执行：

```powershell
& $xian client import-dir --channel official --src "D:\game\files" --apk "D:\game\base.apk"
```

用上一步返回的 ID 核对快照。以下 `latest` 优先选最近一份完整快照，可能不是刚导入的那份；不一致就改为具体 ID。确认 `complete: true`、版本正确且工具已就绪后再构建：

```powershell
& $xian client inspect --channel official --snapshot latest
& $xian lua build --channel official --snapshot latest
```

完成后问 AI：“我的神通研习快到下一个节点了，帮我查每一级的要求和实际加成，告诉我依据。” 没有命中不等于道具不存在。遇到问题见[排障](troubleshooting.md)。

## 更新与检查

先更新仓库代码，再按原来的安装范围与模式重跑安装命令。安装器默认跳过有差异的副本。只检查项目目录：

```powershell
.\.venv\Scripts\xian.exe install --platform cursor --project . --check
```

只检查用户目录就将 `--project .` 换成 `--user`；两个范围都安装过才同时写。退出码 3 表示目标缺失或内容不同，可能包含你自己的改动。确认要更新后，将同一命令的 `--check` 换成 `--force`，旧版备份位置见[排障](troubleshooting.md)。完成后再检查一次并新开对话。ZIP 需重新导入，不能用目录检查确认。

从早期单源快照升级时，请保留旧快照，补齐数据后再构建新索引。
