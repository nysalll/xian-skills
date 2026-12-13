---
name: xian-updates
description: 比较《一念逍遥》同渠道前后版本或正式服与证道服的配置、活动和客户端逻辑变化。
---

# xian-updates

先核对两侧渠道、版本、快照完整性。只有一份快照就说明还缺哪份。先说与玩家目标有关的变化，附版本和记录依据。

- 配置差异：`xian updates records --left <旧表> --right <新表> --relation same-channel --json`。跨服比较改用 `cross-channel`，不能当作上线时间线。
- 关注 `warning`、`completeness_warnings`、分片冲突和改名配对；仅分卷位置变化不算新增或删除。
- 涉及“已上线、废弃、替换”时，两侧分别用 `xian research run --brief --catalog <该版索引> --question "<问题>" --term <内部键> --json` 核对入口。旧表仍在、新表更大、代码没搜到，都不能单独判定。查到旧入口被替换也只说明该入口变化；服务端是否停用另需证据。
- 涉及玩法、条件或全面更新时，同时用 `xian updates logic-diff --left <旧源码> --right <新源码> --json`。即使阈值没动，调用方可能新增条件。比较新旧函数的输入，给一个判断结果不同的例子。没有对应的源码就说明仅核对了表。跳过中间包时只报累计差异。要求完整报告或遇到分片冲突时读 [版本核对](references/update-audit-workflow.md)，再按需用 `xian updates report`。不自动导出资源或生成多篇文档。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
