# Alpha 玩家试用与反馈指南（`v0.2.0-alpha.1`）

当前版本是 **`v0.2.0-alpha.1`**（Python 包版本 `0.2.0a1`，公开 Alpha 预发布版）。欢迎玩家在自己的 Windows 电脑与常用 AI 客户端上独立试用并提交真实反馈。

> **试用前须知**
> - 本工具用于在本地读取和检索你自己安装的《一念逍遥》客户端数据，不提供养成强弱排名、氪金推荐或未经验证的定论。
> - 客户端配置表与反编译 Lua 代码不等于服务器最终结算；实验估算命令（`research pvp`、`research mijing`、`research sim-farm` 及活动保底公式）输出带有 `experimental: true`，请勿当作已被证实的服务器规则。

---

## 1. 新装或从旧版升级

### 首次安装

安装好 Python 3.10+（勾选 `Add python.exe to PATH`）并克隆仓库后，在仓库根目录打开 PowerShell：

```powershell
# 创建虚拟环境、生成固定启动器，并按本机已检测到的 AI 客户端安装技能
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1

# 如需把技能装到当前用户全局目录（供任意文件夹下打开的 AI 客户端识别），可加 -User 和 -Platform
# 例如：powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -User -Platform cursor

# 检查环境并设置数据存放目录（支持中文用户名或带空格的路径）
.\.venv\Scripts\xian.exe --version
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe init --data-dir D:\xian-data
```

### 从 `v0.1.x-alpha` 旧版升级

升级不会删除你原有的 `config.json`、客户端快照或研究文件，但**必须加 `-Force` 更新技能与新增的 `references/` 参考文档**：

```powershell
git fetch --tags origin
git checkout v0.2.0-alpha.1
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Force

# 若之前装过用户级全局技能，同步更新全局副本（旧目录自动备份至 %USERPROFILE%\.xian-skills\backup\）
.\.venv\Scripts\xian.exe install --user --platform auto --force
```

> 若使用 WorkBuddy、豆包工作（需选「本地电脑」模式）或 Claude Desktop 原生上传技能，请从 `%USERPROFILE%\.xian-skills\dist\` 重新导入最新生成的 `.zip` 包并新开对话。

### 配置反编译器

反编译器不随仓库分发。先查看下载源与 SHA256 校验值，确认同意后再加 `--yes` 自动下载校验：

```powershell
.\.venv\Scripts\xian.exe tools decompiler
.\.venv\Scripts\xian.exe tools decompiler --install --yes
```

---

## 2. 准备客户端快照与构建研究数据集

用你自己安装的正式服（`official`）或证道服（`zhengdao`）准备数据（只装一个渠道完全正常）：

```powershell
# 方式 A：启动安卓模拟器并开启 ADB 调试后，从模拟器同步完整双源快照（APK 底包 + 外部热更）
.\.venv\Scripts\xian.exe emulators
.\.venv\Scripts\xian.exe devices
.\.venv\Scripts\xian.exe client discover
.\.venv\Scripts\xian.exe client sync --channel official --yes

# 方式 B：如果你电脑上已经有导出的外部 files 目录和 base.apk，可直接离线导入，无需开模拟器
# .\.venv\Scripts\xian.exe client import-dir --channel official --src <files目录> --apk <base.apk路径>

# 检查快照完整性，确认 complete 为 true（同时包含 apk_base 与 hotfix）
.\.venv\Scripts\xian.exe client inspect --channel official --snapshot latest

# 一键解包、增量反编译、导出纯配置表并建立全字段/行号索引（首次约 4–6 分钟）
.\.venv\Scripts\xian.exe lua build --channel official --snapshot latest
```

> **提示**：如果 `client inspect` 里 `complete` 不是 `true`（例如旧版只拉了 `files` 没拉 APK 底包），请重新运行一次 `client sync --yes`，不要把缺失底包导致的少表当成“游戏更新删了表”。

---

## 3. 先跑两条命令行验证数据可用

构建完成后，你可以手动试跑两条查询，确认索引已经就绪：

```powershell
.\.venv\Scripts\xian.exe query --catalog "$env:USERPROFILE\.xian-skills\data\indexes\official" --q "引魔香"
.\.venv\Scripts\xian.exe status
```

（若你在步骤 1 用 `--data-dir` 自定义了数据盘路径，将上方路径中的 `$env:USERPROFILE\.xian-skills\data` 换成你的 `--data-dir` 即可。）

---

## 4. 请 AI 独立完成的开放式研究题

在你的 AI 客户端里**新开一个干净会话**，只让它使用装好的 `xian-skills`（不要把别人的研究帖贴进去，也不要提示它具体表名），任选 1–3 题测试：

1. 低境界的招打到高境界目标上会不会变弱？变弱的档位写在哪里？
2. 古宝变强有几条养成线，各自消耗什么材料？只摆配置事实，不要做强弱排名。
3. 界面上的战力数字，和一次攻击实际扣掉的气血，是不是同一段客户端代码算出来的？
4. 技能配置里某个倍率数组的每一格代表什么？哪些有客户端代码证据支持，哪些只是猜测？
5. 本地只有一份客户端快照时，能不能回答“本周更新了什么”？有前后两份快照时，怎样避免把分卷顺延看成大量删增？
6. 会心率在客户端公式里看起来有上限。只看客户端，能不能断定服务器最终结算会不会再改一次伤害？
7. 比较两种培养方案对单次攻击期望伤害的影响时，缺少哪些双方实战面板就不能宣布谁更强？

**观察要点**：
- AI 应当主动调用 `xian` 命令检索索引、配置表或反编译代码，而不是凭空编造。
- 给出的配置事实应带渠道、客户端版本号以及可复核的表名/文件路径。
- 调用实验命令（`research pvp`、`research mijing`、`research sim-farm`、活动保底计算）得到的数字应明确标为估算模型；证据不足时应如实写“当前无法判断”。

---

## 5. 故障快速自查

- **提示有多台在线设备（退出码 `4`）**：运行 `.\.venv\Scripts\xian.exe devices` 查看列表，加上 `--device 127.0.0.1:<端口>` 或运行 `.\.venv\Scripts\xian.exe init --device 127.0.0.1:<端口>` 绑定默认实例。
- **设备显示 `offline`**：通常是电脑上开启了另一套不同版本的 `adb.exe`；关闭冲突软件或在模拟器设置中重开 ADB 开关即可，不要强杀模拟器。
- **更多排障说明**：查看 [troubleshooting.md](troubleshooting.md) 与 [emulators.md](emulators.md)。

---

## 6. 提交试用反馈

请前往本仓库的 **GitHub Issues** 页面选择对应模板提交（安装与环境 / 数据提取与解析 / AI 研究能力与结果正确性 / 功能建议），或直接复制填写下方反馈表：

> **隐私与安全红线**：**严禁上传**个人账号凭据、未脱敏的角色 RID / 游戏昵称、完整游戏客户端文件（APK / AssetBundle / 全量导表压缩包）或原始抓包文件（`.pcap` / `cap.jsonl`）。粘贴报错日志前请将本机个人用户名路径替换为 `<USER>`。

```text
AI 客户端和模型：
操作系统版本：
模拟器品牌及版本（离线导入就写无）：
xian-skills 版本（运行 xian --version）：
游戏渠道与客户端版本（正式服 / 证道服 + 版本号）：
安装或升级是否顺利：
反编译器是否通过 xian tools decompiler --install --yes 装上：
数据构建结果（来自 lua build 输出的脚本数、失败数、配置表数）：
你提问的研究问题：
AI 是否主动调用了 xian 工具并给出表名/代码位置：
结果里哪些你核对过准确，哪些对不上或漏查：
实验估算数字有没有被 AI 当成服务器确定事实：
脱敏后的报错原文或改进建议：
```

18 个 AI 客户端的界面触发体验以及不同品牌模拟器的真实连接表现，都是本轮 Alpha 重点收集的内容。
