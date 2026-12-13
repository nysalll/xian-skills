---
name: xian-assets
description: 按玩家指定的名称或图标编号定位《一念逍遥》本地资源；需要时导出到指定目录。
---

# xian-assets

先核对渠道和快照。用 `xian assets locate --q <图标编号或路径> --channel <渠道> --snapshot <ID> --json` 查询清单，返回候选位置。名称歧义先让玩家选择，不遍历整个资源库。

只在明确要求导出时指定目标目录和类型，检查同名冲突与输出清单。需要处理依赖、格式或多包时读 [资源定位](references/assets-manifest-and-unity-export.md)。不将游戏资源提交到仓库。

下文 `xian` 代表本地启动器。按所在 Shell 选一条，参数追加在末尾：

- PowerShell：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { "$HOME\.xian-skills" }) 'bin\xian.ps1')`
- CMD：`"%USERPROFILE%\.xian-skills\bin\xian.cmd"`，自定义目录用 `"%XIAN_HOME%\bin\xian.cmd"`
- Bash：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian"`
