# 《一念逍遥》系统术语、核心配置表与业务模块客观映射速查

本表汇总客户端客观存在的目录命名规律，帮助在用户使用中文游戏术语提问时快速定位 `config_lua/` 配置表与 `managers/`、`window/` 代码模块。不同客户端版本的具体表数量可能随更新增减，始终以本地快照的 `master_index.json` 与 `catalog.json` 实查为准。

## 1. 核心养成与战斗系统映射表

| 游戏中文术语 | 核心配置表前缀 / 表名（位于 `tables/`） | 分片 / 架构注意 | 关联客户端代码模块（位于 `src/`） |
| --- | --- | --- | --- |
| **神通 / 技能** | `skill.lua`、`skill_addition_config`（研习）、`skill_attenuation`（跨境界衰减）、`curve.lua` | `skill.lua` 含 50+ 稀疏字段；分类字段为 `skill_classify_type` | `managers/skill_mgr.lua`、`managers/desc_mgr.lua` |
| **功法 / 心法** | `inner_skill_new`、`inner_skill_levels_part1..N`、`inner_skill` | 底包常含 `inner_skill_new` 与 `curve.lua`；等级表按 `_partN` 分片 | `managers/inner_skill_mgr.lua` |
| **古宝（升星/注灵/套装）** | `gubao`、`gubao_levels_part1..N`、`gubao_upgrade_part1..N`、`gubao_suit` | 升星与注灵分属 `levels` 与 `upgrade` 分片组 | `managers/gubao_mgr.lua` |
| **本命法宝 / 铸宝 / 模具** | `talisman`、`talisman_mold`、`talisman_mold_stars`、`talisman_mold_levels`、`talisman_mold_enhance` | 模具词条通过 ID 关联至 `affix.lua` | `managers/talisman_mgr.lua` |
| **法宝 / 装备 / 器纹** | `equip`、`fabao`、`weapon_pattern`、`equip_refine` | 法宝主动技同时在 `skill.lua` 中标为 `skill_classify_type="fabao"` | `managers/equip_mgr.lua` |
| **词条 / 状态 / 属性定义** | `affix`、`affix_rank`、`status`、`attrib`、`attrib_compatible`、`helper_tip` | `affix_rank` 等常驻 APK 底包；`attrib` 定义属性键与生效实体组 | `managers/combat_capacity_mgr.lua`、`managers/desc_mgr.lua` |
| **小世界 / 本源 / 天道投影** | `benyuan`、`benyuan_levels`、`world`、`small_world` | 小世界技能分类为 `benyuan` | `managers/benyuan_mgr.lua` |
| **仙术 / 道法 / 法则 / 领域** | `xianshu`、`law`、`field`、`lingyu` | 仙术技能分类为 `xianshu`，领域分类为 `lingyu` | `managers/xianshu_mgr.lua` |
| **仙友 / 名人 / 好感度** | `celebrity`、`celebrity_levels_part1..N`、`celebrity_card*`、`celebrity_banquet*` | **`celebrity.lua` 常驻 APK 底包，部分 `celebrity_levels_part*` 仅存于 `Lua32`** | `managers/celebrity_mgr.lua` |
| **灵兽 / 仙灵 / 异兽** | `pet`、`pet_baby*`、`spirit`、`xianling`、`gvg_beast*` | 对应技能分类 `pet`、`xianling`、`gvg_beast` | `managers/pet_mgr.lua` |
| **仙蛊 / 炼蛊** | `gu`、`gu_recipe`、`gu_lottery` | 含炼制配方与保底权重配置 | `managers/gu_mgr.lua` |
| **道宝** | `daobao_basic`、`daobao_attribs`、`daobao_handbook` | 常驻 APK 底包，仅拉外部热更目录会缺失 | `managers/daobao_mgr.lua` |
| **秘境 / 挂机 / 引魔香 / 诱妖烛** | `temple`、`monster`、`temple_refresh_new_part1..N`、`std_base_level_attribs`、`calc.lua` | **`temple_refresh_new_part*` 常为 `Lua32` 独有分片表** | `managers/temple_mgr.lua`、`managers/ashram_mgr.lua` |
| **洞府 / 修炼 / 吐纳 / 炼丹** | `ashram*`、`alchemy`、`pill`、`plant` | 吐纳倍率与洞府加成逻辑常位于 `managers/ashram_mgr.lua` | `managers/ashram_mgr.lua` |
| **战斗公式系数 / 战力换算** | `calc.lua`、`capacity_calc`、`combat_const` | `capacity_calc` 为客户端战力评分权重，不可直接当作实战伤害收益 | `managers/combat_capacity_mgr.lua`、`managers/combat_const_mgr.lua` |
| **天道大会 / 跨服赛事 / 八荒** | `tiandao*`、`gvg*`、`conquer*` | 赛制晋级线与界面文案常写在 `window/tiandao_*.lua` 与 `messages/msg_tiandao.lua` | `window/tiandao_qualifier.lua` |
| **月活动 / 转盘 / 仙塔 / 礼包** | `common_activity*`、`activity_loop*`、`reward_part1..N`、`time_gift_pack`、`dynamic_gift_pack` | 证道服排期表带 `*_no_public` 后缀；奖励外键统一查 `reward_part1..N` | `window/common_activity_*.lua` |
| **道具 / 外观 / 图标路径** | `item.lua`、`dress_new_part1..N`、`icon_path.lua` | 图标物理包通过 `icon_path` + `assets_manifest.json` 定位 | `config/audio_sheets.lua` |

## 2. 四大高频客户端数据陷阱（必查清单）

1. **单热更源残缺陷阱**：安卓 `/sdcard/Android/data/<pkg>/files/` 只存放热更过的资源；未热更的数百个 `Lua64` 脚本（如 `celebrity.lua`、`daobao_*`）和数千个基础美术 Bundle 仅在 `base.apk/assets/` 中。
2. **`Lua32` 独有分片陷阱**：客户端 `Lua64` 与 `Lua32` 并非完全对称，约 190~220 张大型分片配置表仅打包在 `Lua32` 中，而同名常规表以 `Lua64` 为新。必须使用 `xian lua build` 执行“`Lua64` 优先 + `Lua32` 独有逻辑路径差集补全”。
3. **`runtime_generated` 空壳主表陷阱**：如 `reward.lua`、`dress_new.lua` 在静态导表时 `entries=0`，真实数万条记录分布在 `reward_part1..40.lua.json` 等分片中。
4. **字节码文件名尾缀漂移陷阱**：反编译或解包器可能保留原始 chunk 尾字节（如 `reward_part2.lua4.lua.json` -> `reward_part2.lua5.lua.json`）。`xian lua build` 与 `xian updates records` 已内置逻辑名归一化（剥离 `.lua` 后的尾缀）。
