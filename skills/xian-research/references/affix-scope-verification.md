# 词条与属性生效范围四步证明规程及通用价值折算方法

当用户询问“某系统词条/古宝被动/铸宝词条/状态 Buff 对小世界、仙术、灵兽或法宝生不生效？”或“两个养成方向性价比怎么比？”时，严禁凭字面中文描述猜测，必须执行以下客观证据链核证。

## 1. 词条与状态生效范围四步严格证明链

### 第一步：定位载体配置并提取词条/状态 ID
- 根据系统名称查对应主表（如本命铸宝查 `talisman_mold*.lua.json`，器纹查 `weapon_pattern*.lua.json`，技能状态查 `status*.lua.json`）。
- 用 `xian query --catalog <索引>` 或 `xian query --table <表.json>` 读取目标条目的 `affix_id`、`status_id` 或内联属性数组。

### 第二步：查 `affix.lua` / `status.lua` 提取底层英文属性键（`attrib`）
- 用 `xian query --link <affix_id> --tables-dir <导表目录> --link-mode semantic` 或直接查 `affix.lua.json`，获取其绑定的底层属性英文键（例如 `monster_damage_add`、`fabao_damage_add`、`hp_attack_rate` 等）。

### 第三步：查 `attrib.lua` 与 `skill.lua` 核对作用域限定字段
- 在 `attrib.lua.json`（及 `attrib_compatible.lua.json`）中检索该英文属性键，重点核对：
  1. **`entity_group` / 生效实体组**：该属性仅挂载于角色本体（`user`），还是同步继承给灵兽（`pet`）、召唤物或投影？
  2. **技能分类绑定**：若属性对应专属技能增伤，核对目标玩法技能在 `skill.lua.json` 中的 `skill_classify_type`（例如小世界技能为 `"benyuan"`、仙术为 `"xianshu"`、法宝为 `"fabao"`、神通为 `"shentong"`——绑定 `"fabao"` 的增伤不会跨分类作用于 `"benyuan"` 或 `"xianshu"`）。
  3. **目标种族/类型限定**：如“对妖兽增伤”需核对目标实体是否属于怪物（`monster`）而非玩家或切磋镜像。

### 第四步：交叉核对 `helper_tip.lua` 规则文本与反编译 Lua 源码
1. 运行 `xian search --root <导表目录> --q "<词条名或系统名>"` 检索 `helper_tip.lua.json` 中的官方内嵌规则说明（注意客户端常在问号弹窗 `helper_tip` 中写明不生效例外）。
2. 运行 `xian search --root <源码目录> --q "<英文属性键>" --context 3` 及 `xian lua extract-fn` 阅读 `managers/desc_mgr.lua`、`managers/combat_capacity_mgr.lua` 或对应管理器源码，确认客户端属性汇总函数对该属性键的过滤条件。
3. **给出分层结论**：若上述四步在客户端表与 Lua 中完全闭合，列为“客户端已确认配置逻辑”；若最终伤害倍率在服务端黑盒结算且无抓包对照，补充说明如何通过两次控制变量切磋抓包（`xian capture battles`）做 100% 实锤验证。

---

## 2. 从游戏界面文案反推客户端代码逻辑的通用方法

当未知某机制在哪个模块实现，只知道游戏界面上的一句提示词或属性展示格式时：
1. 用 `xian search --root <源码或导表> --q "<界面固定中文片段>"` 或 `xian lua bc-grep --root <字节码目录> --q "<中文片段>"` 找到引用该文案的 UI 窗口脚本（通常位于 `window/*.lua`）；
2. 用 `xian lua extract-fn --file <窗口脚本>` 找到拼接该文本的函数，提取其中调用的 `mgr:get_xxx()` 方法名；
3. 用 `xian query --index <索引目录> --kind func --q "<方法名>"` 跳转到 `managers/*.lua` 中的核心数值计算函数。

---

## 3. 跨系统养成性价比的通用客观计算方法（零主观排序）

不要输出脱离面板前提的“某系统永远优先”定性口号，按以下三步在当前版本导表上客观定量：
1. **统计单位培养成本**：从对应养成升级表（如 `gubao_levels_part*` vs `gubao_upgrade_part*`）汇总从当前阶升至下一阶所需的材料数量，结合商店/活动兑换表折算为统一基准货币（如机缘或活动代币）。
2. **计算实战边际收益**：将该阶新增的面板属性代入用户目标场景面板，运行 `xian research pvp --attack <A> --defense <D> ...` 分别计算升级前后的 `expected_damage_per_cast`，得到客观的**期望伤害边际提升百分比 $\Delta\%$**。
3. **比较单位成本边际收益（$\Delta\% / \text{Cost}$）**：输出完整计算表、前提面板假设与投入产出比，让数据本身回答在特定阶段哪个选项边际效率更高。
