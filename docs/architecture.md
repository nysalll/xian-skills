# 项目结构

AI 阅读 `skills/<name>/SKILL.md`，按问题调用 `xian`。技能只负责确定问题、选择命令和解释结果。每份技能可以单独分发，所以保留独立启动器说明；详细知识按需读 `references/`。

## 从玩家问题到证据

- `device/` 与 `client/` 管理来源，`storage/` 用内容哈希保存快照。`lua/` 构建配置表和索引，`query/` 按名称、字段和引用定位候选记录。
- `research/plan.py` 给出查找方向，`research/run.py` 汇集候选记录与业务代码位置。复算逻辑独立放在专题模块，例如 `research/training.py` 只算研习增量。`events/` 和 `updates/` 分别处理活动和版本差异。
- `assets/`、`capture/` 与 `protocol/` 是独立的可选路径。`player.py` 可按角色和资源记录每日收支，使用本地 SQLite，试算只读。

## 项目边界

- `config/model.py` 区分平台用户目录、工具配置目录与数据目录。位置和迁移见[隐私说明](privacy.md)。
- `install/registry.py` 定义平台路径，`install/apply.py` 处理去重、冲突备份与打包，`install/launcher.py` 生成启动器。跨平台只维护一套技能源码。
- `diagnostics/` 记录环境状态、合成测试和实际验证。`mcp/` 暴露有限的只读查询；写账、设备与采集操作留在本机 CLI。
- 研究结果应保留输入来源、版本和限制。重复初始化研究目录时保留原有输入、脚本和结论。
