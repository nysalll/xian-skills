---
name: xian
description: >-
  研究《一念逍遥》的总入口技能。当用户要安装或使用 xian-skills，或提到一念逍遥、正式服、证道服、
  安卓模拟器、配置表、Lua、抓包、秘境、神通、功法、活动或版本更新时使用，负责编排跨模块研究链路并按四级证据输出结论。
---

# xian

开展复杂机制或版本研究前，先读 [references/workflow.md](references/workflow.md) 与 [references/system-table-map.md](references/system-table-map.md)；完整命令参数见 [references/cli-reference.md](references/cli-reference.md)。

## CLI 调用入口

不要修改本文件，不要把某台电脑的绝对路径写进技能，也不要假设当前目录在仓库或 `xian` 已在 `PATH` 中，请按当前 Shell 选择启动器：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

下文示例中的 `xian <子命令>` 均代表通过上述对应 Shell 启动器调用。若提示未初始化，请按 `xian-setup` 在源码仓库运行 `installers\windows\install.ps1`。

## 授权

“检查环境”“看看能不能用”“验证功能”“查看模拟器”“识别客户端”“读取版本”“检查快照完整性”都不是授权。这些用 `doctor`、`emulators`、`devices`、`status`、`client discover`、`client version`、`client inspect`，不要加 `--yes`。

只有用户明确同意复制客户端文件、下载反编译器、抓包、开启 `adb root`、探测进程或清理缓存之后，才能加 `--yes`（未加时退出码为 `4`）。同意前须说明范围、影响和本地保存位置（默认 `%USERPROFILE%\.xian-skills\data` 或 `$XIAN_DATA`）。

## 标准研究闭环顺序

1. **看状态与完整性**：运行 `xian status --json`；对拟使用的快照运行 `xian client inspect --channel official|zhengdao --json`，确认同时包含 `apk_base` 与 `hotfix`（`complete: true`）。
2. **标准双位宽构建**：若尚未导表建索引，优先运行 `xian lua build --channel official --snapshot latest --json`（自动完成 `Lua64` 全量 + `Lua32` 独有分片差集补全、增量反编译、仅导 `config_lua` 与全字段索引，镜像至 `indexes/<channel>/`）。
3. **多维检索与代码确证**：结合表目录、跨表语义引用、行号搜索与函数切片采集完整证据链；遇到 `runtime_generated` 主表时必须继续读取同组 `*_part1..N.lua.json`。
4. **定量验算与边界声明**：客户端配置与展示逻辑不等于服务器最终结算；无抓包样本时严禁把客户端理论换算写成服务端实锤结论。

## 查询与探针选型

| 研究需求 | 推荐命令 |
| --- | --- |
| 按自然语言问题或中文名路由配置表 | `xian query --catalog <索引目录> --q "<问题或中文词>" --json` |
| 查某英文字段分布在哪些表（全行字段并集） | `xian query --index <索引目录> --kind field --q <字段名> --json` |
| 查函数定义位置（含行号）并精准切取函数体 | `xian query --index <索引目录> --kind func --q <函数名> --json` 后接 `xian lua extract-fn` |
| 在未反编译字节码中毫秒级搜字符串/属性键 | `xian lua bc-grep --root <字节码目录> --q <关键词> --json` |
| 查代码或 `helper_tip` 长说明（带行号与 `\n` 切分） | `xian search --root <导表或源码目录> --q <关键词> --context 2 --json` |
| 单表条件过滤 | `xian query --table <表.json> --field <字段> --op eq --value <值> --json` |
| 跨表追踪 ID 引用（区分 `semantic_reference` 与 `value_match`） | `xian query --link <ID> --tables-dir <导表目录> --link-mode semantic --json` |

## 专项技能编排路由

| 研究子任务 | 读取专项技能 |
| --- | --- |
| 环境安装、外部工具路径配置、磁盘空间与模拟器连接 | `xian-setup` |
| 客户端双源同步（APK底包+热更）、快照完整性检查与物化 | `xian-client` |
| 双位宽解包、增量反编译、`config_lua` 导表与代码探针 | `xian-lua` |
| 授权抓包、对时上行解密、切磋拆场与面板快照提取 | `xian-capture` |
| 按 `assets_manifest` 精准定位 `.unity3d` 并无覆盖导出资源 | `xian-assets` |
| 秘境科学反推、刷怪模拟、PVP 完整流水线、神通组装与词条证明 | `xian-research` |
| 外键奖励展开、证道 `no_public` 排期、保底期望与触发礼包拆解 | `xian-events` |
| 后缀漂移配对、`*_partN` 分片合表对比與非配置 Lua 逻辑 diff | `xian-updates` |

## 四级证据输出格式

- **已确认事实**：命令输出直接读取的配置记录、代码行号或抓包统计，附命令、渠道与版本号。
- **有证据支持的推断**：基于客户端公式或统计置信区间（如 Wilson 95% CI）推导的结果，注明前提假设。
- **待验证假设**：客户端存在配置但缺服务端实测样本确认的环节，写明所需验证样本。
- **当前无法判断**：服务端未下发、样本不足或快照不完整导致的未知边界。
