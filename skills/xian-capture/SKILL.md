---
name: xian-capture
description: >-
  在用户明确授权后录制本机模拟器流量，解析《一念逍遥》ZM/msgpack 协议帧、统计消息并解码对时后的上行。
  当用户明确要求抓包录制、解析已有 pcap 或统计 cap.jsonl 战斗记录时使用。
---

# xian-capture

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（下文 `xian` 均指该启动器，可用 `xian capture --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

若启动器未初始化，提示用户在仓库目录执行 `installers\windows\install.ps1`。

## 授权与抓包命令

检查环境或验证功能不是抓包授权。开始录制前必须向用户说明：可能执行 `adb root`，在模拟器启动 `tcpdump`，结果仅保存在本地数据目录的 `captures/`，不上传外部服务。用户明确同意后再加 `--yes`，账号登录由用户自行完成。

```text
xian capture start --session <名字> --minutes 10 --profile full --yes
xian capture stop --json
xian capture status --json
xian capture parse --pcap <文件.pcap> --output <out.jsonl> --profile full
xian capture stats --jsonl <out.jsonl> --json
```

- 没有 `--yes` 时 `capture start` 返回退出码 `4`，严禁通过其他方式绕过确认；多设备同时在线时需用 `--device <序列号>` 明确指定。
- 部分安卓模拟器（如 BlueStacks 5、腾讯手游助手 GameLoop、应用宝电脑版或未在设置中开启 Root 的雷电/夜神实例）不支持 `adb root` 或缺少 `tcpdump`，此时在线抓包不可用，但离线解析已有 `pcap` / `jsonl`（`capture parse`、`capture stats`）及配置表分析完全不受影响。
- 同一时间只录一场，不要按端口过滤。
- 口令、token、cookie、session 字段会自动脱敏为 `[redacted]`；上行解不出时保留加密计数，不要编造消息内容。
- 原始 `pcap` 与 `jsonl` 留在本地数据目录，不要提交进 Git 或外发。
