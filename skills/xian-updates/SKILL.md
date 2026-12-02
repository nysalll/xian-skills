---
name: xian-updates
description: >-
  对比《一念逍遥》前后版本或正式服与证道服差异，支持导出后缀漂移配对、*_partN 分片合表对比、非配置 Lua 逻辑代码 diff 与新资源追溯。
  当用户提到游戏周更、热更拆包审计、版本配置/代码改动对比或双服差异时使用。
---

# xian-updates

动手前必读 [references/update-audit-workflow.md](references/update-audit-workflow.md)，避免后缀漂移、分片顺延平移与单源缺失导致的假删增误判。

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian updates --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 全量版本审计三步曲（配置 + 代码 + 资源）

1. **检查两侧快照完整性**：先运行 `xian client inspect`，确保两侧均为完整快照（切勿拿缺失 `apk_base` 的局部快照与完整快照对比）。
2. **运行分片合表配置对比与非配置 Lua 逻辑代码对比**：
   ```text
   xian updates records --left <旧导表目录> --right <新导表目录> --relation same-channel --left-version <旧版> --right-version <新版> --output <配置差异.md> --json
   xian updates logic-diff --left <旧源码目录> --right <新源码目录> --output <逻辑差异.md> --json
   xian updates report --left <旧导表目录> --right <新导表目录> --left-lua <旧源码目录> --right-lua <新源码目录> --relation same-channel --output <更新总报告.md> --json
   ```
   - `updates records` 自动按归一化逻辑名配对字节码尾缀变化的文件（`suffix_renamed_pairs`），并将 `reward_part1..40`、`dress_new_part1..6` 等同组分片合并为主键字典后再对比，彻底消除分卷边界顺延造成的数千条假删增。
   - `updates logic-diff` 专门审计 `managers/`、`window/`、`messages/` 等非配置业务代码，捕获公式修改、晋级线调整与新增界面逻辑。
3. **联动定位新增图标与多媒体资产**：从新增道具或外观记录提取图标路径后，配合 `xian-assets` 的 `xian assets locate --q <关键词> --export <目录>` 精准抽出新增贴图。

## 边界约束

- 明确区分同渠道版本演进（`--relation same-channel`）与正式服 vs 证道服横向对比（`--relation cross-channel`），完整读取输出中的 `warning` 与 `completeness_warnings`。
- 客户端预置配置（如提前数周塞入的节日 `*_no_public` 奖励键）仅代表资源已随包下发，实际开启时间以排期表及服务器状态为准。
