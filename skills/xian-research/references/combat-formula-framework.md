# 客户端战斗公式架构、12 独立技能分类乘区与神通倍率组装框架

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

## 3. 12 类独立技能分类乘区（`skill_classify_type`）

在已检查的 `skill.lua` 中，非空 `skill_classify_type` 出现过下面 12 个值。空字符串更常见，遇到空分类时不要默认当成神通：
- `shentong`（神通）、`fabao`（法宝）、`gvg_beast`（异兽）、`pet`（灵兽）、`benyuan`（本源/小世界）、`xianling`（仙灵）、`talisman`（本命铸宝）、`xianshu`（仙术）、`gubao`（古宝技）、`mishu`（秘术）、`lingyu`（领域）、`ghost`（鬼族召唤）。

客户端伤害乘区按以下**独立相乘**层级组织（切勿将不同乘区的百分比直接相加）：
$$D_{\text{expected}} = D_{\text{base}} \times M_{\text{skill}} \times Z_{\text{general}} \times Z_{\text{classify}} \times Z_{\text{final}} \times E_{\text{hit}} \times E_{\text{crit}} \times E_{\text{block}}$$
- $Z_{\text{general}}$：通用物理增减伤（`hp` 技能）或法术增减伤（`mp` 技能）；
- $Z_{\text{classify}}$：对应 `skill_classify_type` 的专属增伤减对手专属减伤（例如“神通增伤”仅作用于 `skill_classify_type == "shentong"`，对 `fabao`、`benyuan`、`xianshu` 不生效）；
- $Z_{\text{final}}$：最终增伤与最终减伤乘区。

## 4. 神通技能倍率完整组装链（`M_skill`）

从导出的配置表动态组装某神通在等级 $L$、研习阶数 $R_{\text{add}}$、人物境界 $U$ 下的最终客户端倍率（可直接调用 `xian research pvp --tables <导表目录> --skill-id <ID> --skill-level <L> --addition-rank <R> --user-rank <U>`）：
1. **线性成长**：`skill.lua` 中 `attack_scale = [base, grow]` $\Rightarrow \text{base} + (L - 1) \times \text{grow}$；
2. **等级里程碑阶跃**：遍历 `skill.lua` 中 `level_attack_scale` 数组，累加所有满足 `L >= item.level` 的 `item.val`（如 40/60/80 级阶跃）；
3. **研习/修习加成**：在 `skill_addition_config.lua` 中匹配 `id == skill_id` 且 `rank == R_add` 的记录（注意该表每个 `rank` 存储的是当前阶**累计值**，不是逐阶差值！）；
4. **跨大境界衰减**：计算境界差 $\Delta = \max(0, U - \text{skill.rank})$，查 `skill_attenuation.lua` 的 `atten_coef`（$\Delta \le 2$ 为 $1.0$，$\Delta=3,4,5$ 依次为 $0.95, 0.90, 0.85$，$\Delta \ge 6$ 为 $0.80$；若技能配置含免衰减标记则保持 $1.0$）。
   $$M_{\text{skill}} = \left(\text{Linear} + \text{Milestones} + \text{Addition}\right) \times \text{AttenCoef}$$

## 5. 客户端战力评分表（`capacity_calc`）的量纲陷阱

- `capacity_calc` 与 `combat_capacity_mgr.lua` 用于计算游戏面板顶部的**客户端虚战/战力数字**。
- 不同属性在战力表中采用截然不同的量纲（固定值属性、万分比属性、特殊战力系数），**严禁把“某培养项加更多面板战力”等同于“实战切磋期望伤害更高”**。比较两个养成选项（如“古宝升星 vs 注灵”、“穿甲 vs 增伤”）时，必须代入目标面板运行 `xian research pvp` 计算**期望伤害边际提升率（`marginal_gain_percent`）**及单位资源投入的边际收益比。
