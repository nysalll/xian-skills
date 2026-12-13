# 核对技能倍率与战斗模型

> **证据边界**：`calc.lua` 里能直接读到命中、会心、破防、格挡的系数名和默认数值。`skill.lua` 里能直接读到 `attack_scale`、`level_attack_scale`、`skill_classify_type`。下面的整段相乘流水线是研究模型：客户端 `receive_damage` 收到的是已经算好的伤害，本页不能把模型输出写成服务端结算。未从当前版本 `calc.lua` 加载系数时，小数默认值只代表工具内置值。

## 1. 客户端基础比率换算公式（系数表 `calc.lua`）

在未发生服务端特殊覆盖时，客户端通用比率换算遵循以下形式（可通过 `xian research pvp --coefs <calc.lua.json>` 动态加载当前版本系数）：

1. **命中率**：
   $$\text{HitRate}(\%) = \operatorname{clamp}\!\left(\frac{H}{m \cdot H + n \cdot E} \times 100,\; R_{\min},\; R_{\max}\right)$$
   常见客户端默认系数：$m=0.9,\; n=0.15$，区间 $[25\%, 99\%]$。
2. **会心率（暴击率）**：
   $$\text{CritRate}(\%) = \operatorname{clamp}\!\left(100 - \frac{R}{p \cdot R + q \cdot C} \times 100,\; C_{\min},\; C_{\max}\right)$$
   常见客户端默认系数：$p=0.8,\; q=0.26$，区间 **$[1\%, 50\%]$（存在 50% 硬上限！）**。当 $C \ge \frac{2-p}{q} R = \frac{1.2}{0.26} R \approx 4.6154\,R$ 时触及 50% 封顶。
3. **破防（穿甲）与格挡**：
   - 破防率：$\operatorname{clamp}(\max(0, \text{my\_dim} - \text{op\_dim}) \times \text{dim\_rate},\; 0,\; \text{dim\_limit})$（常见上限 $50\%$），作用于对手有效防御 $D_{\text{eff}} = D \times (1 - \text{Pierce}\%)$。
   - 格挡减免：触发格挡时减免 $\operatorname{clamp}(\max(0, \text{my\_ex} - \text{op\_ex}) \times \text{ex\_rate},\; 0,\; \text{ex\_limit})$，期望减免乘以触发概率 `ex_prob`（常见 $30\%$）。
4. **有效会心倍率**：
   $$\text{CritMult} = \max\!\left(100\%,\; \text{CritDamage}\% - \text{OpCritDefense}\%\right)$$

## 2. 攻防二次曲线与 30% 保底主干

研究模型里的基础攻防主干写成**带 30% 保底下限的二次分式**。这是模型假设，不是本页已经在客户端 Lua 里逐行闭合的结算函数：
$$D_{\text{base}}(A, D_{\text{eff}}) = \max\!\left(0.30 \cdot A,\; \frac{A^2}{A + D_{\text{eff}}}\right)$$
- **边际推论（客观数学性质）**：
  - 当 $D_{\text{eff}} > \frac{7}{3} A \approx 2.333\,A$ 时，$\frac{A^2}{A + D_{\text{eff}}} < 0.30\,A$，伤害掉入 **30% 保底区**——此时小幅增加破防若未能使有效防御跨出保底阈值，对基础伤害的边际提升为 `0`！
  - 在非保底区（$D_{\text{eff}} < \frac{7}{3} A$），攻击 $A$ 的弹性为 $\frac{2A + D_{\text{eff}}}{A + D_{\text{eff}}} \in (1, 1.7)$，破防对伤害的弹性随 $\frac{D_{\text{eff}}}{A + D_{\text{eff}}}$ 增大而显著上升。

## 3. 技能分类与乘区假设（`skill_classify_type`）

在已检查的 `skill.lua` 中，非空 `skill_classify_type` 出现过下面 12 个值。空字符串更常见，遇到空分类时不要默认当成神通：
- `shentong`（神通）、`fabao`（法宝）、`gvg_beast`（异兽）、`pet`（灵兽）、`benyuan`（本源/小世界）、`xianling`（仙灵）、`talisman`（本命铸宝）、`xianshu`（仙术）、`gubao`（古宝技）、`mishu`（秘术）、`lingyu`（领域）、`ghost`（鬼族召唤）。

以下是工具用于对照的连乘假设。需要先检查具体技能与状态是否存在额外计算分支：
$$D_{\text{expected}} = D_{\text{base}} \times M_{\text{skill}} \times Z_{\text{general}} \times Z_{\text{classify}} \times Z_{\text{final}} \times E_{\text{hit}} \times E_{\text{crit}} \times E_{\text{block}}$$
- $Z_{\text{general}}$：通用物理增减伤（`hp` 技能）或法术增减伤（`mp` 技能）；
- $Z_{\text{classify}}$：对应 `skill_classify_type` 的专属增伤减对手专属减伤（模型按主要分类计算，不能据此排除特殊追击或多种加成同时生效）；
- $Z_{\text{final}}$：最终增伤与最终减伤乘区。

## 4. 神通等级、研习和仙界进阶

用同版本 `skill_mgr` 的计算函数验证下面几条线是否参与当前技能的展示。尤其要查调用方，确认界面在看当前值、预览值还是战力评分。

- 等级：`attack_scale` 可能是 `[base, grow]`、常量或曲线列名。核对 `base + (L-1) × grow` 或 `curve` 第 L 级对应的列。`level_attack_scale` 单列检查，不能因字段存在就认定它参与当前展示。
- 研习：`skill_training` 按 `skill_id` 和 `level` 定位。检查 `get_trainable_skill_attack_scale` 是否只取对应类型的当级值，再加最近一个已达节点的 `attack_scale`。核对 `is_node` 替换、`apply_status` 和门槛。用 `research training` 复算，不将物法两列相加或累加所有历史节点。
- 仙界进阶：`skill_addition_config` 与 `skill_addition_material`。`research pvp --addition-rank` 只处理前者的进阶倍率。工具中的里程碑累加与跨境界衰减是待核对的模型，未包含研习。

## 5. 面板战力与实战

`capacity_calc` 用于客户端战力评分。比较养成方案先确认玩家目标和可达档位。只有双方必要面板和模型适用条件都具备时才算期望差异，并用同条件样本核对。增伤百分比、技能倍率、每次扣血和每小时击杀数不能互相替代。
