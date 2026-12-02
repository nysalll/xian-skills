---
name: xian-capture
description: >-
  在用户明确授权后录制本机模拟器流量，流式解析《一念逍遥》ZM/msgpack 协议与对时后上行，支持切磋拆场、combat_user 面板提取与脱敏。
  当用户明确要求抓包录制、解析已有 pcap、统计 cap.jsonl 或拆解切磋/秘境战斗帧时使用。
---

# xian-capture

解析协议帧、读取 `attrib_update`/`skill_hit` 下标或提取战斗面板前，必读 [references/zm-protocol-and-combat-messages.md](references/zm-protocol-and-combat-messages.md)。

## CLI 调用入口

不要假设当前工作目录在源码仓库或 `xian` 已加入 `PATH`，按当前 Shell 调用启动器（可用 `xian capture --help` 查参数）：

- **PowerShell**：`& (Join-Path $(if ($env:XIAN_HOME) { $env:XIAN_HOME } else { Join-Path $HOME ".xian-skills" }) "bin\xian.ps1") <子命令>`
- **Windows CMD**：`"%USERPROFILE%\.xian-skills\bin\xian.cmd" <子命令>`（自定义 `XIAN_HOME` 时用 `"%XIAN_HOME%\bin\xian.cmd"`）
- **Git Bash / POSIX sh**：`"${XIAN_HOME:-$HOME/.xian-skills}/bin/xian" <子命令>`

## 授权与抓包解析命令

检查环境或验证功能绝不等于抓包授权。开始录制前必须告知用户：将尝试执行 `adb root` 并在模拟器内启动 `tcpdump`，抓包产物仅保存在本机数据目录 `captures/<session>/`，不上传外部服务，账号登录由用户本人完成。获得明确同意后才可加 `--yes`：

```text
xian capture start --session <会话名> --minutes 10 --profile full --yes
xian capture stop --json
xian capture status --json
xian capture parse --pcap <文件.pcap> --output <out.jsonl> --profile full --json
xian capture stats --jsonl <out.jsonl> --json
xian capture battles --jsonl <out.jsonl> [--output <battles.json>] --json
```

## 协议与隐私安全准则

- 未传 `--yes` 时 `capture start` 返回退出码 `4`；同一时刻只录一场，全量采集不要按端口过滤。
- 当模拟器内 `tcpdump` 不支持 `-C` 按大小分卷时，采集器会自动切换至 `rotate_single` 定时单文件无缝轮转；若模拟器不支持 Root，在线录制不可用，但离线解析已有 `pcap`/`jsonl` 及配置研究不受影响。
- `capture battles` 会按战斗起止切分场次、优先提取 `combat_user` 总面板快照并统计伤害与暴击率，默认将全部玩家十六进制 RID 与切磋镜像标识掩码为 `<REDACTED_RID#xxxx>`。
- 认证凭据（`password`/`token`/`cookie`/`auth_ticket` 等）自动脱敏为 `[redacted]`，游戏内门票业务字段 `ticket` 原样保留；原始 `pcap` 与 `jsonl` 严禁提交进 Git 或外发。
