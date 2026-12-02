# 故障排查

| 现象 | 处理方法 |
| --- | --- |
| 找不到 `python` | 安装 Python 3.10+ 并勾选 `Add python.exe to PATH`，重新打开终端 |
| 在仓库外运行 `xian` 提示找不到命令 | 使用固定启动器 `& "$env:USERPROFILE\.xian-skills\bin\xian.ps1"`（PowerShell）或 `"%USERPROFILE%\.xian-skills\bin\xian.cmd"`（CMD），或重新运行 `installers\windows\install.ps1 -AddToPath` |
| Windows 中文用户名或含空格路径下启动器报错 | 运行新版 `installers\windows\install.ps1` 或 `.\.venv\Scripts\xian.exe init` 重建 UTF-8 安全启动器（检查 `%USERPROFILE%\.xian-skills\launcher.json` 指向的虚拟环境是否存在） |
| 国内版 Qoder / TRAE 未识别到用户级技能 | 国内版使用独立的 `~/.qoder-cn/skills` 与 `~/.trae-cn/skills` 目录，请指定 `--platform qoder-cn` 或 `--platform trae-cn` 加 `--user` 安装 |
| 客户端里出现两份同名 `xian` 技能 | 同一项目或用户目录同时存在专用目录（如 `.cursor/skills`、`.gemini/skills`）和早期生成的 `.agents/skills`；根据 `xian install` 的重复副本提醒保留一份并手动清理旧目录 |
| Claude Desktop 上传技能包报错 | Claude Desktop 原生上传要求每个 ZIP 仅含单个技能，请逐个上传 `%USERPROFILE%\.xian-skills\dist\claude-desktop\<skill>.zip`，不要上传多技能集合包 |
| Claude Desktop 配置了 MCP 但对话里没出现工具 | 运行 `.\.venv\Scripts\xian.exe mcp-config` 检查是否存在 MSIX 商店版 `LocalCache` 重定向路径；确认写入正确配置文件后，从系统托盘完全退出并重启 Claude Desktop |
| `init --yes` 拒绝安装依赖 | 当前未处于虚拟环境；请先运行 `installers\windows\install.ps1` |
| 没有 `adb` | 安装 Android SDK Platform-Tools，或把 MuMu 自带的 `nx_main\adb.exe` / `shell\adb.exe` 写入配置 `adb_path` |
| 多台在线设备返回退出码 `4` | 按列出的设备序列号加 `--device 127.0.0.1:<端口>`，或运行 `xian init --device 127.0.0.1:<端口>` |
| 游戏已安装但外部数据目录不可读 | 先在模拟器里打开游戏、登录并完成热更新；未经用户明确同意不要改动模拟器系统安全策略 |
| 只装了正式服、没装证道服 | 正常现象；未安装渠道仅标记为未安装，不会影响已安装渠道的操作 |
| 反编译失败 | 执行 `xian tools decompiler --install --yes` 或在 `config.json` 中设置 `decompiler_path` |
| 部分 `.lua` 导表被跳过或 `entries=0` | 逻辑脚本会被安全跳过；分片动态表会标记为 `runtime_generated`（不执行不受信任的 Lua 代码），可查询对应的 `*_partN` 分片表 |
| 抓包启动失败 | 确认模拟器已开启 root、设备内存在 `/system/bin/tcpdump`，且命令带有 `--yes` |
| WorkBuddy / 豆包工作里技能未生效 | 需在客户端手动导入 `%USERPROFILE%\.xian-skills\dist\` 下的 ZIP 包并新开会话；豆包工作必须选择**本地电脑**模式 |
| `--force` 覆盖技能后想恢复旧版 | 查看 `%USERPROFILE%\.xian-skills\backup\manifest.jsonl` 找到备份目录并拷回原路径 |

磁盘读写占用高时，避免对整个客户端快照目录做并发全盘文本扫描，优先查询已建立的 `catalog` 或字段索引。
