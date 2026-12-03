# 秘境怪物科学反推规程与离散刷怪模拟指南

## 1. 秘境挂机抓包反推（`xian research mijing`）科学口径

从用户本人授权采集的秘境 `cap.jsonl` 反推怪物真实数值时，混算全场受击或漏筛技能类型会导致严重失真。`xian research mijing` 内置并严格执行以下客观统计规程：

### 1.1 场景校验与隐私保护
- 工具会拒绝：没有怪物的对打、玩家互打多于打怪、以及 rid 带有切磋镜像标记（player_pk / oppo）的实体。仅凭 `type == "monster"` 不能判断是秘境野怪还是切磋召唤物。
- 输出默认将所有玩家十六进制 RID（如 `U0696...`）掩码脱敏，绝不明文落盘账号标识。

### 1.2 玩家面板通道与实时会心对齐
- 已观察的 `attrib_update` 是 `[rid, key, old, new, channel]`。玩家总面板取 **`channel == "combat_user"`**。不要把 `equip` 等子通道当成总面板。若 `body[1]` 是列表，那是另一种批量包法，先判断类型再取通道。
- 玩家在挂机途中可能触发增益 Buff 改变会心值 $C(t)$。每记神通受击均按帧时间戳 `ts` 对齐受击时刻的最新实时会心 `C_at(ts)`。

### 1.3 严格神通命中过滤与例外技能排除
- **仅统计神通受击**：自动加载本地导表 `skill.lua.json`，仅保留 `skill_classify_type == "shentong"` 的主动神通命中（剔除法宝 `fabao`、普攻 `1000`、持续流血/灼烧跳字 `hp_d + mp_d <= 0` 等非神通受击）。
- **默认排除 `4700` 与 `5900`**：在已验证客户端版本中，技能 `4700`（飞剑类特殊追击）与 `5900` 不遵循常规神通暴击结算，混入会显著拉低实测暴击率。可通过 `--skip-skills` 按需覆盖，并在报告中说明版本验证边界。

### 1.4 怪物气血分档、50% 暴击封顶与 Wilson 95% 置信上界
1. **严格分组**：按 `(秘境名, 怪物名, class_id, level_hp)` 独立分组，自动拆分普通小怪、精英怪与诱妖烛刷出的妖蛾等不同气血档位。
2. **反解公式与 50% 硬上限**：
   - 工具内置会心系数是 $p=0.8,\; q=0.26$，对应 `calc.lua` 里见过的默认值，区间上限 50%。`xian research mijing` 不会自动改读本场客户端的 `calc.lua`；版本若改了系数，反解会偏。
   - 当实测神通暴击率 $\hat{r} \ge 50\%$（或样本显著贴顶）时，点估计不再具有唯一解，此时怪物会抗满足刚触顶上界：
     $$R \le R_{\text{cap}} = \frac{q \cdot C}{2 - p} = \frac{0.26}{1.2}\,C \approx 0.2167\,C$$
   - 同时对二项分布 $(k, n)$ 计算 **Wilson 95% 置信区间下限 $r_{\text{low}}$**：只要 $r_{\text{low}} < 50\%$，代入反函数求得统计保守的**会抗 95% 安全上界 $R_{\text{upper}}$**，并给出打满 50% 暴击所需的安全会心推荐值 $C_{\text{cap}} = \frac{2 - p}{q}\,R_{\text{upper}} \approx 4.6154\,R_{\text{upper}}$。

### 1.5 怪物普攻反解真实物攻
- 提取怪物对玩家施放普攻（如技能 `3000`）的非暴击伤害中位数 $d$ 与玩家 `combat_user` 物防 $D$，由二次曲线 $d = \frac{A^2}{A + D}$ 正根反解怪物物攻：
  $$A_{\text{quad}} = \frac{d + \sqrt{d^2 + 4 d D}}{2}$$
  同时输出若触发 30% 保底时的上界 $A_{\text{floor}} = d / 0.30$ 供核验。

---

## 2. 秘境刷怪配置溯源与离散时间模拟（`xian research sim-farm`）

当用户询问“某境界秘境刷怪上限、引魔香衰减规则或挂机合格攻击线”时：
1. **先查配置表获取真实参数**：
   - 秘境基础配置：`temple.lua.json`、`monster.lua.json`、`std_base_level_attribs*.json`；
   - 秘境刷怪点与波次分片表：`temple_refresh_new_part1..N.lua.json`（注意该表族常属于 `Lua32` 独有分片，须通过 `xian lua build` 构建）；
   - 引魔香 / 挂机规则说明：在 `calc.lua.json` 与 `helper_tip.lua.json` 中用 `xian search --root <导表目录> --q "引魔香"` 查明当前版本的每小时触发阈值与衰减规则。
2. **代入通用模拟器定量测算**：
   ```text
   xian research sim-farm --monster-hp <怪物气血> --dps <对单等效秒伤> --aoe-targets <群攻目标数> --spawn-capacity <刷新点容量> --respawn-interval <刷新间隔秒> --json
   ```
   `kills_per_hour` 和 `idle_ratio` 只对这次传入的参数成立。`qualified_dps_per_target_90pct` 是粗略阈值，不是游戏里的合格攻击线。真实刷怪规则仍以配置表和抓包为准。
