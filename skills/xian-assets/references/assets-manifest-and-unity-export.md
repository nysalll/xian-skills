# Unity 资源清单反查定位、防覆盖导出与多媒体解包指南

## 1. 三步精准定位目标资源所在的 `.unity3d` 包

《一念逍遥》完整客户端（`apk_base + hotfix`）包含超过 23,000 个 `.unity3d` Bundle，切勿盲目遍历解包整个 `Bundle/` 目录。按以下三步秒级精准定位：

1. **从业务配置表查图标/模型编号**：
   - 在 `item.lua.json`、`skill.lua.json`、`dress_new_part*.lua.json` 或活动表中读取目标实体的 `icon`、`model` 或 `bg` 字段（如 `757000`）。
2. **在路径映射表中查逻辑资源路径**：
   - 在 `icon_path.lua.json`（或 `fullscreen_ui.lua.json`）中查询该编号对应的客户端逻辑路径（如 `Assets/UI/Icons/ItemNew/N757000.png`），或直接以编号关键词检索清单。
3. **运行 `xian assets locate` 反查 `assets_manifest.json` 并一键导出**：
   ```text
   xian assets locate --q N757000 --channel official --snapshot latest --export <导出目录> --kind texture --json
   ```
   - `locate` 会解析客户端的 `assets_manifest.json`（支持 `assets -> bundle index -> bundles` 映射），直接定位物理 `.unity3d` 文件（无论该包来自仓库快照 `blobs/` 还是本地 `Bundle/` 目录）并按需调用导出器。

## 2. 同名资源防覆盖机制与 `dedup_manifest.json`

多个不同 UI 图集或公共 Bundle（如 `*common*.unity3d`）常包含同名的 `Texture2D` 或 `Sprite`（例如多个包内都有 `common_bg`），但图像内容并不相同：
- `xian assets export` 内置无损防重名碰撞机制：首个资源保存为 `<name>.png`；若遇到同名且内容 SHA256 不同的新资源，自动追加后缀保存为 **`<name>__<bundle>__<path_id>__<sha256_8>.png`**，确保 **0 静默覆盖**。
- 每次导出均在输出根目录生成 `dedup_manifest.json`，完整记录每个导出文件的来源 Bundle、`path_id`、对象类型与内容 `sha256`。若希望合并完全同字节的重复贴图，可附加 `--dedupe-identical`。

## 3. 支持导出的 6 类资产与外部工具要求

| `--kind` 取值 | 输出子目录与格式 | 依赖条件 | 典型研究用途 |
| --- | --- | --- | --- |
| `texture` | `textures/*.png`、`sprites/*.png` | 虚拟环境已装 `UnityPy` | 导出道具图标、活动横幅、立绘贴图 |
| `mesh` | `meshes/*.obj` | 虚拟环境已装 `UnityPy` | 导出 3D 模型网格 |
| `hierarchy` | `hierarchies/*.hierarchy.json` | 虚拟环境已装 `UnityPy` | 导出 UI/角色 Prefab 节点树（核查界面挂载节点与组件结构） |
| `typetree` | `typetrees/*.typetree.json` | 虚拟环境已装 `UnityPy` | 导出 `MonoBehaviour` 序列化参数树（核查动画/特效挂点参数） |
| `audio` | `audio/*.wav`（或按魔数识别 `.ogg`/`.fsb`/`.mp3`） | Unity 内嵌 `AudioClip` 用 `UnityPy`；CRI `.acb` 需配置 `vgmstream` | 导出技能音效、角色语音与背景音乐 |
| `video` | `video/*.ivf` / `*.mp4` | USM 拆帧纯 Python 内置；转 `.mp4` 需配置 `ffmpeg` | 导出登录 CG、过场动画与大招演示视频 |

配置外部解码工具路径（仓库不附带第三方二进制）：
```text
xian init --vgmstream <vgmstream-cli路径> --ffmpeg <ffmpeg路径>
```
导出后的所有游戏美术、音视频文件仅限用户本机研究查阅，严禁提交至公开代码仓库。
