# Lua 双位宽标准管线、分片表结构与代码探针指南

## 1. 为什么必须使用双源 + 双位宽标准管线（`xian lua build`）

《一念逍遥》客户端的 Lua 资产存在两层物理拆分：

1. **APK 底包（`apk_base`）与外部热更（`hotfix`）拆分**：
   - 未经热更的基础脚本仅存在于 `base.apk/assets/Lua64` 与 `Lua32`；
   - 热更脚本有时会被重新打包进不同名称的 `.unity3d` 包中。`xian lua build` 会在解包阶段按归一化逻辑路径（如 `config_lua/item.lua`）严格执行 **`hotfix` 覆盖 `apk_base`**。
2. **`Lua64` 与 `Lua32` 非对称打包**：
   - 主体业务与最新热更以 `Lua64` 为准；
   - 但约 190~220 张大型分片配置表（例如 `temple_refresh_new_part*`、`celebrity_levels_part*`）在客户端构建中仅存在于 `Lua32`。
   - **严禁**只解 `Lua64`（会永久丢失上述分片表），也**严禁**将 `Lua64` 与 `Lua32` 无去重混导进同一目录（会导致 3,000+ 张重名表产生双倍命中或旧版覆盖新版）。`xian lua build` 自动以 `Lua64` 全集为权威基准，仅补入 `Lua32` 中逻辑路径独有的脚本。

## 2. `config_lua` 作用域隔离与静态表语法特性

- 反编译根目录同时包含 `config_lua/`（纯配置表）与 `managers/`、`window/`、`controls/`、`messages/`（业务逻辑模块）。部分管理器模块顶层返回空表或常量字典，若对整个反编译树无差别导表，会混入约 20% 的假配置表。`xian lua tables` 与 `xian lua build` 默认启用 `config_lua` 隔离与模块特征检测（`module(...)`、`require`、函数定义拦截）。
- 客户端大型配置表常见三种压缩语法，静态解析器 `table_parser.py` 均已原生展开：
  1. **`__rt` 共享子表引用**：顶层定义 `local __rt_1 = {...}` 并在多行复用；
  2. **`__default_values` 元表默认值**：仅存储与默认值不同的稀疏字段，解析时自动合并默认值；
  3. **`key2idx` 数组列映射**：每条记录存为紧凑数组 `{v1, v2, ...}`，通过顶层 `key2idx = {fieldA = 1, ...}` 还原为键值字典。

## 3. 处理 `runtime_generated` 与 `*_partN` 分片合表

当某张表在客户端中由主加载器通过循环 `rerequire("config_lua/reward_part" .. i)` 动态拼接时：
- 主表（如 `reward.lua.json`）的 `data_status` 为 `"runtime_generated"`，`entries` 为 `0`，并附带 `part_pattern` 提示；
- 真实数据位于 `reward_part1.lua.json` ～ `reward_part40.lua.json`。
- 在编写自定义统计脚本（`xian research init-script`）时，应遍历全部匹配 `<stem>_part*.json` 的文件合并 `payload["data"]` 字典，绝不能只读主表或单个分片。

## 4. 三大敏捷代码探针选型

| 探针命令 | 适用场景 | 性能与精度特点 |
| --- | --- | --- |
| `xian lua bc-grep --root <bytecode> --q <英文标识符>` | 尚未全量反编译，想快速知道哪个脚本引用了某属性名/协议号/表名 | 直接扫描已解密字节码常量区，无需等待数千文件反编译 |
| `xian search --root <src或tables> --q <关键词> --context 2` | 在反编译源码或 JSON 中查精确行号，或检索 `helper_tip` 内嵌 `\n` 的长规则文本 | 自动按内嵌 `\n` 切分超长说明行，返回精确 `line` 与上下文 |
| `xian lua extract-fn --file <Lua文件> --func <函数名>` | 面对数千行的 `desc_mgr.lua`、`skill_mgr.lua`、`combat_capacity_mgr.lua` | 不传 `--func` 时列出全文件函数名与起止行号；传 `--func` 或 `--lines start:end` 时精准切片 |
