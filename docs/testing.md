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

## 验证状态分级说明

`xian verify` 会运行合成测试，并将通过的基础能力标记为 `basic_tested`（仅代表合成测试通过，不冒充当前机器已完成真实游戏客户端提取）。

`xian verify --device-check` 会在当前连接的 ADB 设备上读取包名和 `version.txt`，读到真实版本后才将 `client_version` 标为 `verified`。

以下项目需用户自行准备外部工具或显式授权，不会在自动化测试中越权执行：
- 开启 `adb root` 后的真实模拟器抓包录制与实时会话上行解码
- 18 个第三方 AI Agent 客户端 UI 界面内的手工对话触发点测（`invocation_verified` 默认保持 `false`）
- 安装 `ffmpeg` 后的 `.ivf` → `.mp4` 视频转码与安装 `vgmstream` 后的 `.acb` → `.wav` 音频解码
