---
name: xian-updates
description: >-
  对比《一念逍遥》两个客户端历史快照或正式服与证道服两套导表，生成结构化版本更新报告或跨渠道配置差异报告。
  当用户提到游戏更新、热更对比、版本差异或正式服证道服对比时使用。
---

# xian-updates

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian updates --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 版本与跨渠道对比命令

```text
xian client diff --channel official --left <旧快照> --right <新快照> --json
xian updates compare --left <旧目录> --right <新目录> --json
xian updates report --left <旧导表目录> --right <新导表目录> --output <更新.md>
xian updates history --channel official --json
xian updates records --left <正式服表> --right <证道服表> --relation cross-channel --left-version <版本> --right-version <版本> --output <差异.md>
```

## 边界约束

- 报告必须写明左右两侧的渠道、版本号与快照编号，并完整读取 `warning`（区分同一渠道的前后版本历史差异 `same-channel` 与正式服 vs 证道服横向差异 `cross-channel`）。
- 客户端文件哈希或配置表变化仅代表客户端本地资源差异，不等于服务器已经启用同一结算规则。
- 同一版本号若内容不同会保存为独立新快照，绝不覆盖旧快照；正式服和证道服分开管理，缺一侧时只报告已存在的一侧。
