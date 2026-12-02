# 架构

`xian` 是唯一的本地分析与执行入口。`skills/` 下的 9 个标准技能只负责引导不同宿主的 AI Agent 何时调用哪条 `xian` 子命令，18 个目标平台共享同一套解析与研究内核，不在各平台目录下重复编写业务逻辑。

```text
skills/                     9 个遵循 Agent Skills 开放标准的技能与内部 references/
installers/windows/         Windows 虚拟环境引导与初始化脚本 (install.ps1)
src/xian_skills/cli         命令行参数解析、--yes 确认护栏、退出码约定
config/                     作用域分离：user_profile_dir() / home_dir() / data_dir
install/
  registry.py               18 平台单一权威注册表 (PlatformSpec) 与轻量客户端探测
  launcher.py               UTF-8 / 中文空格路径安全的跨 Shell 启动器生成器 (.ps1/.cmd/sh)
  apply.py                  7 步安装管道、共享物理路径去重、备份清单与多布局安全 ZIP 打包
mcp/
  server.py                 纯标准库 stdio 安全只读 MCP 服务（6 个只读工具 + 路径/脱敏护栏）
  config_helper.py          Claude Desktop 配置预览、MSIX 重定向探测与备份幂等合并
device/                     多模拟器兼容与非侵入式 ADB 选择
  emulators/                统一模拟器注册表 (18 类)、Windows 注册表/目录只读发现、多开配置解析与设备关联
  adb.py / discover.py      ADB 包装、回环安全护栏与已确认本地配置端点收集
  select.py                 复用已运行 ADB Server 防冲突选择与离线/未授权诊断
client/                     版本发现、文件清单与增量快照
storage/                    内容寻址不可变本地数据仓库
lua/                        XOR 解密、反编译调度、静态安全导表与索引
query/                      目录索引、跨表递归关联、字段与全文搜索
protocol/                   pcap 与 ZM/msgpack 帧解析
capture/                    tcpdump 会话轮转与敏感字段脱敏
assets/                     Unity 贴图/模型、USM 视频、外部音频解码器
research/                   秘境反推、PVP 客户端系数估算与独立研究脚本工作区
events/                     活动表识别与确定/概率奖励消耗拆解
updates/                    快照或导表记录级差异与更新报告
runtime/                    进程列表与经确认的只读 Frida 模块检查
diagnostics/                doctor、verify、status 诚实能力门控
```

## 核心架构不变量

1. **三层目录作用域严格解耦**：
   - `user_profile_dir()`：真实操作系统用户主目录（如 `%USERPROFILE%`），用于定位 `~/.qoder-cn/skills`、`~/.trae-cn/skills` 等各 AI 客户端的用户级技能目录。
   - `home_dir()`（默认 `%USERPROFILE%\.xian-skills`，可由 `XIAN_HOME` 覆盖）：存放 `config.json`、`bin/`、`launcher.json`、`install.json`、`backup/` 与 `dist/`。
   - `cfg.data_dir`（默认 `<XIAN_HOME>/data`，可由 `XIAN_DATA` 移至其他大容量盘）：存放不可变快照、`blobs/`、索引、抓包与研究笔记。
2. **不可变快照与内容寻址**：快照一旦提交就不再改写。文件正文存储在 `data/blobs/`，快照只保存相对路径、`sha256`、`md5` 和来源元数据。研究脚本放在 `data/research/<题目>/`，绝不修改原始 blob。
3. **共享物理目标去重与安全备份**：多平台安装（如项目级同时选 `qoder` 与 `qoder-cn`，或 `codex` 与 `antigravity`）在写入磁盘前统一经 `canonical_target_key()` 合并，确保同一物理目录只写一次、备份一次，并记录 `backup/manifest.jsonl`。
4. **本地 MCP 最小只读暴露面**：`xian mcp-serve` 通过 `redirect_stdout(stderr)` 保证 JSON-RPC 帧零污染，仅开放已落盘快照、索引、JSON 配置表和纯数学 PVP 换算，物理隔离 ADB、进程探测与 `captures/` 流量目录。
5. **非侵入式多模拟器与 ADB 防冲突**：`device/emulators/` 通过按需导入的只读注册表接口与专用配置解析器识别各模拟器及多开实例，严格区分已确认端口（`confirmed`）与候选端口（`candidate`）；`select_adb()` 始终优先复用正在运行的 ADB Server，绝不执行 `adb kill-server`、绝不替换模拟器自带 `adb.exe`、绝不扫描端口或自动连接非本机回环 IP；多台在线设备时统一返回退出码 `4` 交由用户指定。
