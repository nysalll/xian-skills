# 测试

仓库内全部自动化测试均使用合成数据与 `tempfile.TemporaryDirectory()` 环境隔离（自动隔离 `USERPROFILE`、`HOME`、`APPDATA`、`LOCALAPPDATA`、`XIAN_HOME`、`XIAN_DATA`），绝不包含私人抓包或专有游戏资源，也不会触碰本机真实客户端配置：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 测试套件覆盖范围

- `tests/test_toolchain.py`：内容寻址仓库、不可覆盖快照、Lua XOR 解密、静态表导出、目录索引、ZM/msgpack 协议解析与脱敏、PVP/秘境数学换算、活动与版本对比报告。
- `tests/test_queries_and_env.py`：递归跨表 ID 关联（`semantic_reference` vs `value_match`）、`runtime_generated` 分片表识别、ADB 在线服务保护、反编译器 SHA256 校验与 Windows 反斜杠路径容错。
- `tests/test_platforms.py`：18 个 AI Agent 平台注册表完整性、别名唯一性、国内外目录隔离（`qoder` vs `qoder-cn`、`trae` vs `trae-cn`、`codebuddy` vs `workbuddy`）、环境变量覆盖与客户端轻量检测（含 `residual-skills-only` 防误判）。
- `tests/test_install.py`：16 个目录型平台项目级/用户级安装幂等性、共享物理路径去重（单次写入与单次备份）、`backup/manifest.jsonl` 溯源、`--dry-run` 零副作用、`XIAN_HOME` 与 `XIAN_DATA` 隔离，以及 WorkBuddy / 豆包工作 / Claude Desktop 多布局安全 ZIP 打包。
- `tests/test_skill_format.py`：9 个 `skills/*/SKILL.md` 的开放标准 Frontmatter 校验（无 `whenToUse` 等非标字段）、描述长度、内部相对引用完整性与跨 Shell 调用说明检查。
- `tests/test_launchers.py`：Windows 中文路径、空格路径、括号特殊字符路径下 `cmd.exe`、`powershell.exe`、`pwsh`（若已安装）与 Git `bash`（若已安装）跨 Shell 启动器端到端调用、退出码传递、防递归保护及 `install.ps1 -DryRun` 烟雾测试。
- `tests/test_mcp.py`：Claude Desktop 本地只读 MCP stdio 握手协商、6 个只读工具调用、`--yes` / 未知工具 / 路径越界 / `captures/` 拦截、`stdout` 零污染、路径脱敏，以及 `claude_desktop_config.json` 备份幂等合并与 MSIX 路径探测。
- `tests/test_emulator_registry.py`：18 类安卓模拟器与通用标准 ADB 设备规格注册表、别名与品牌家族过滤唯一性、真机验证诚实标记（仅 `mumu12` 为 `true`）、序列号容错归一化及 `emulator-5554` / `127.0.0.1:5555` 奇偶端口配对检查。
- `tests/test_emulator_discovery.py`：完全隔离的合成注册表（`HKCU`/`HKLM`、32/64 位 `WOW6432Node`、注册表访问失败安全降级）与多盘符/中文/空格/括号路径下的 MuMu、雷电、夜神、蓝叠、逍遥、GameLoop、应用宝电脑版、Android SDK AVD 安装发现、重复目录去重与卸载残留过滤。
- `tests/test_emulator_instances.py`：各模拟器多开实例配置解析（MuMu 12 `vm_config.json`/`.nemu`/桥接模式、雷电 UTF-16 `leidian<N>.config`、夜神 `.vbox` 动态转发端口、蓝叠 5 GB18030 `bluestacks.conf` 与蓝叠 4 Hyper-V 注册表动态端口、逍遥 `.memu`、腾讯候选端口）及损坏 JSON/XML 容错。
- `tests/test_device_selection.py`：Mock 隔离下的 ADB 防冲突复用（含 `HD-Adb.exe`/`adb.exe`）、多品牌并存中立 SDK `adb` 选择、`offline` 不切换服务、多套 ADB 进程同时存在时不调用 `adb`、`unauthorized` 诊断、多设备在线退出码 `4`（无 MuMu 偏袒）、共享候选端口歧义标记、候选奇偶端口不合并、已确认配对才去重、拦截远程 IP 自动连接及无 Root 模拟器客户端发现兼容。

## 验证状态分级说明

`xian verify` 会运行合成测试，并将通过的基础能力标记为 `basic_tested`（仅代表合成测试通过，不冒充当前机器已完成真实游戏客户端提取）。

`xian verify --device-check` 会在当前连接的 ADB 设备上读取包名和 `version.txt`，读到真实版本后才将 `client_version` 标为 `verified`。

以下项目需用户自行准备外部工具或显式授权，不会在自动化测试中越权执行：
- 开启 `adb root` 后的真实模拟器抓包录制与实时会话上行解码
- 新增多品牌安卓模拟器（雷电、夜神、蓝叠、逍遥、GameLoop、应用宝电脑版、AVD、USB 真机）在真实运行实例上的实机连接点测（`real_device_verified` 保持 `false`）。MuMu 12 的历史真机记录也不覆盖本次重构后的发现与多实例路径。
- 18 个第三方 AI Agent 客户端 UI 界面内的手工对话触发点测（`invocation_verified` 默认保持 `false`）
- 安装 `ffmpeg` 后的 `.ivf` → `.mp4` 视频转码与安装 `vgmstream` 后的 `.acb` → `.wav` 音频解码
