# ZM 协议帧结构、核心战斗消息字典与抓包安全脱敏指南

## 1. 抓包采集与轮转机制

- **授权红线**：仅在用户明确同意后才可附加 `--yes` 启动 `xian capture start`；流量仅保存在本地 `%USERPROFILE%\.xian-skills\data\captures\<session>\`（或 `$XIAN_DATA`），绝不上传外部服务。
- **双模式自动轮转**：
  - 全量采集（不按端口过滤，同一时刻只录一场），流式重组 TCP 载荷中的 `ZM` 帧并解包 `msgpack`；
  - 客户端与服务端完成对时密钥交换后，自动使用会话密钥解密上行帧（未完成对时前的帧保留 `_encrypted: true` 计数，绝不伪造内容）；
  - 若模拟器内 `tcpdump` 支持 `-C`，按 `--rotate-mb` 自动分片拉回解析；若不支持 `-C`，`Session.rotate_single` 自动启用定时单文件无缝切块回退，防止 `/data/local/tmp/` 空间占满。

## 2. `cap.jsonl` 顶层帧字段结构

每行 JSON 记录代表一帧已解析的协议消息：
- `ts`（`float`）：抓包帧高精度 Unix 时间戳（秒）；
- `dir`（`"s2c"` / `"c2s"`）：下行（服务器推客户端）或上行（客户端发服务器）；
- `enc`（`bool`）：该帧原始载荷是否经过加密并已成功解密；
- `msg`（`list` | `dict`）：解码后的 msgpack 消息体，标准业务帧格式为 **`[op_name, payload, ...]`**。

## 3. 核心战斗与实体消息字典（客观协议结构）

当使用 `xian research init-script` 自定义分析用户授权的 `cap.jsonl` 时，核心战斗帧下标定义如下：

### 3.1 `appear`（实体入场 / 刷新）
- 结构：`["appear", entity_dict]`（或单元素字典列表）
- 关键字段：
  - `rid`：实体唯一运行标识（玩家通常为 `U` 开头十六进制串，切磋镜像带 `_player_pk*` / `_oppo*` 后缀，秘境怪物为短槽位标识）；
  - `type`：`"user"`（玩家）、`"monster"`（秘境野怪或战斗召唤物）、`"pet"`（灵兽）等；
  - `name`：实体显示名（秘境怪物含名称，玩家昵称需注意隐私保护）；
  - `class_id` / `level` / `hp` / `hp_max` / `mp` / `mp_max`：模板 ID、等级与初始气血真元上限（**秘境怪物真实气血档位直接取自 `appear.hp_max`**）。

### 3.2 `attrib_update`（实体属性实时同步）
- 结构：`["attrib_update", [rid, [[flag, attr_key, value, channel], ...]]]`
- **通道铁律（极其重要）**：
  - 第 4 列 `channel` 标识属性所属汇总层：对于玩家自身面板，**必须取 `channel == "combat_user"`**（代表进入战斗结算的角色总面板），切勿误取 `"equip"`、`"gubao"` 等局部子模块增量值！
  - 结合帧时间戳 `ts` 可构建 `attr_key` 的时间序列（例如挂机途中触发状态增益前后的实时会心值）。

### 3.3 `skill_hit`（技能命中与伤害结算帧）
- 常见结构：`["skill_hit", [caster_rid, skill_id, hit_seq, target_rid, hp_damage, mp_damage, absorb_or_shield, flags_list, ...]]`
- 关键下标：
  - `[0]` `caster_rid`：施法者 RID；
  - `[1]` `skill_id`：技能配置 ID（关联 `skill.lua.json` 的主键 / `skill_id`，其中 `3000` 常为怪物普攻，`4700`/`5900` 为特殊机制技能）；
  - `[3]` `target_rid`：受击目标 RID；
  - `[4]` `hp_damage`：气血扣减量；`[5]` `mp_damage`：真元盾扣减量（总有效受击伤害为 `hp_damage + mp_damage`）；
  - `[7]` `flags_list`：布尔/状态标记数组，其中 **`flags_list[0]` 为是否暴击（`bool`）**。

### 3.4 切磋拆场与面板提取（`xian capture battles`）
- 对包含多场切磋或秘境遭遇的 `cap.jsonl`，可直接运行：
  ```text
  xian capture battles --jsonl <cap.jsonl> --json
  ```
  自动按 `show_battle_start` / `show_battle_end` 切分独立场次，提取各方实体的 `combat_user` 面板快照、总伤害、暴击率与技能释放频次，并默认将全部玩家与镜像 RID 脱敏为 `<REDACTED_RID#xxxx>`。

## 4. 脱敏与隐私边界
- 写入 `cap.jsonl` 时，`protocol/redact.py` 自动将 `password`、`token`、`cookie`、`session_key`、`auth_ticket`、`login_ticket` 等凭据字段替换为 `[redacted]`，同时**完整保留游戏内活动门票业务字段 `ticket`**。
- 严禁将任何原始 `.pcap`、`cap.jsonl`、未脱敏玩家 RID 或角色昵称写入公开仓库、测试夹具或技能参考文档。
