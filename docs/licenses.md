# 许可证与外部组件说明

本仓库原创代码采用根目录的 [MIT License](../LICENSE) 授权。

| 组件 / 依赖 | 来源 | 本仓库策略 |
| --- | --- | --- |
| `msgpack`、`pycryptodome`、`UnityPy`、`frida` | PyPI（遵循各自开源许可证） | 不捆绑源码；按需在本地虚拟环境中安装 |
| Android SDK Platform-Tools (`adb`) | Google 官方发布包或各安卓模拟器自带 `adb.exe` / `HD-Adb.exe` / `nox_adb.exe` | 不捆绑二进制 |
| LuaJIT 反编译器 | 用户自备可执行文件 | 不捆绑；通过配置文件 `decompiler_path` 指定本地路径 |
| `vgmstream` | 用户自备 `vgmstream-cli` | 不捆绑；通过配置文件 `vgmstream_path` 指定本地路径 |
| `ffmpeg`、`tcpdump` | 用户本机或模拟器环境自备 | 不捆绑；`ffmpeg` 可通过 PATH 或 `ffmpeg_path` 调用 |
| 《一念逍遥》客户端与游戏资源 | 用户通过官方渠道自行安装 | 不分发游戏安装包、原始图集、导表或音视频；文档示意见下文 |

本地资源读取与协议解析模块仅用于分析用户自己设备上的本地文件与自录流量，并非游戏官方接口。

## 文档中的游戏美术

文档插图引用的《一念逍遥》图标、界面文字贴图和章节画面归各自权利人所有，**不在本项目的 MIT 许可范围内**。缩放和添加标注不改变原素材的权利归属。公开发布前需确认使用权限；无法确认时请移除相关配图或替换为原创素材。

- 正式服 `1.0.26081201`：大日沉渊 `Skill/5134`、研习心得 `Item/65021`、天罚 `Skill/20421`。图标用于识别对象，研习数值取自示例标注的 `1.0.26090901` 导表。
- 证道服 `1.0.26120301`：点睛 `ClothWnd/db_dj`、琳琅仙玉 `ItemNew/N708400`、第 34 章传记彩图 `zhuanji/color/34`、幻月鎏星盘 `ItemNew/n91886`。

## 设计参考致谢

多品牌安卓模拟器的公开目录规律、注册表安装键位与多实例端口机制在调研阶段参考了开源项目 [AzurLaneAutoScript (ALAS)](https://github.com/LmeSzinc/AzurLaneAutoScript)（GPL-3.0）及各模拟器官方文档。`xian-skills` 未复制任何 ALAS 源代码或衍生片段，所有模拟器发现、配置解析与设备关联代码均为面向 `xian-skills` 独立编写的原创实现，整体保持 MIT License 授权不变。
