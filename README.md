<h1 align="center">
  <img src="docs/assets/xian-skills.svg" width="100%" alt="xian-skills · Agent Skills + Python CLI">
</h1>

<p align="center"><strong>《一念逍遥》客户端研究工具箱</strong> · 查配置、追 Lua、对比热更、复算养成收益</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="开发阶段：Alpha" src="https://img.shields.io/badge/status-alpha-C68A37?style=flat-square"></a>
  <a href="pyproject.toml"><img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square"></a>
  <a href="docs/first-run.md"><img alt="Windows 10 / 11" src="https://img.shields.io/badge/Windows-10%20%2F%2011-246B89?style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT 许可证" src="https://img.shields.io/badge/license-MIT-16796F?style=flat-square"></a>
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> · <a href="#研究示例">研究示例</a> · <a href="docs/cli.md">CLI 参考</a> · <a href="docs/architecture.md">项目架构</a> · <a href="CONTRIBUTING.md">参与贡献</a> · <a href="README.en.md">English</a>
</p>

**xian-skills** 把游戏机制研究拆成两部分：[Agent Skills](skills/) 指导 AI 从玩家的问题出发，找到真正生效的代码；[Python CLI](src/xian_skills/) 在本机处理快照、检索引用、复算结果。可以在 AI 客户端里直接提问，也可以单独运行 `xian`，用 `--json` 把结果交给自己的脚本。

| 研究方向 | 可以核对什么 | 源码入口 |
| --- | --- | --- |
| 客户端与版本 | 区分正式服、证道服和历史快照，比较配置分片与 Lua 判断条件 | [client](src/xian_skills/client/) · [updates](src/xian_skills/updates/) |
| 配置与逻辑 | 从中文名查到记录 ID、跨表引用和读取函数，区分界面提示与实际条件 | [lua](src/xian_skills/lua/) · [query](src/xian_skills/query/) |
| 神通与功法 | 复算研习节点、等级门槛和材料消耗，追查属性加成作用于哪个小计 | [research](src/xian_skills/research/) |
| 活动与奖励 | 展开奖励组，区分必得、随机和自选，核对当期奖池与重置条件 | [events](src/xian_skills/events/) |

## 快速开始

Windows 10/11 · Python 3.10+ · Git。以下以 Cursor 为例，使用 Claude Code、Codex 等客户端时替换[平台 ID](docs/platforms.md)。

```powershell
git clone https://github.com/nysalll/xian-skills.git
cd xian-skills
powershell -NoProfile -ExecutionPolicy Bypass -File .\installers\windows\install.ps1 -Platform cursor
.\.venv\Scripts\xian.exe status --no-device
```

安装器默认只在项目里安装技能。用 AI 客户端打开仓库，新开对话，指明已有快照或导表的位置。仓库不附带游戏安装包或导表；没有数据时按[首次使用](docs/first-run.md)准备。

<details>
<summary>也可以把这段话发给能执行本地命令的 AI</summary>

> 帮我安装 https://github.com/nysalll/xian-skills 。已有仓库就直接使用。按 docs/first-run.md 给当前 AI 客户端安装项目级技能，先检查本地已有的快照、导表和索引。告诉我哪些问题现在能查，还缺什么。需要额外下载工具或复制设备文件时先问我。

</details>

## 研究示例

### 灵画亮了红点，为什么还点不了睛？

![灵画点睛：提示标记 common_bodydraw_new，点睛函数 switch_bodydraw_common，消耗琳琅仙玉 1 枚](docs/assets/bodydraw-checks.webp)

证道服 `1.0.26120301` 中，**没仙玉也会亮红点**。有永久、非默认灵画且没看过提示，红点就会亮。确认点睛时才检查那 1 枚琳琅仙玉，数量不够就打开道具来源。

<details>
<summary>对照红点和点睛的两条判断路径</summary>

```mermaid
flowchart LR
    A["红点提示"] --> B["持有永久、非默认灵画"] --> C["未看过提示"] --> D["亮红点"]
    E["确认点睛"] --> F["选中符合条件且未点睛的灵画"] --> G{"仙玉够吗？"}
    G -->|够| H["提交点睛"]
    G -->|不够| I["打开道具来源"]
```

`calc` 只写了材料和数量。换个版本，即使消耗没改，也要重新核对提示标记 `common_bodydraw_new` 和点睛函数 `switch_bodydraw_common`。见[机制核对方法](skills/xian/references/workflow.md)。

</details>

### 大日沉渊研习到 10，要不要顺手点到 11？

![大日沉渊研习：9 升 10 用 12 本心得，倍率加成增加 1.12；10 升 11 用 24 本，只增加 0.12](docs/assets/training-gains.webp)

正式服 `1.0.26090901` 中，第 10 级把节点加成从 1 换成 2，第 11 级沿用这个节点。手上有 36 本心得，可以先花 12 本点到 10，留 24 本看看另一门常用神通能否跨节点。

<details>
<summary>用本地导表复算，查看等级门槛和逐级明细</summary>

将 `.\tables` 换成自己的导表目录。下表使用上述历史版本，角色的神通等级为 55。

```powershell
.\.venv\Scripts\xian.exe research training --tables .\tables --skill-id 5134 --from-level 9 --to-level 11
```

| 研习 | 神通等级要求 | 本级消耗 | 研习倍率加成 | 本级增量 |
| --- | ---: | ---: | ---: | ---: |
| 9 → 10 | 50 | 12 本 | 2.08 → 3.20 | **+1.12** |
| 10 → 11 | 55 | 24 本 | 3.20 → 3.32 | **+0.12** |

这里算的是倍率增量；能否少出一手，还要看目标气血和实际伤害。

</details>

[计算实现](src/xian_skills/research/training.py) · [反例测试](tests/test_research_evidence.py) · [图标定位](docs/cli.md#从配置定位图标) · [更多研究示例](examples/questions.md)

## 开发与贡献

欢迎带着一个能复现的问题来改进项目。比如，某条规则在哪个版本、哪种条件下出现了反例？

- **改研究方法**：从 [核心 Skill](skills/xian/SKILL.md) 进入，修改对应的 `skills/` 源文件。平台安装副本由安装器生成。
- **加计算或查询**：在 [Python 包](src/xian_skills/) 中实现，通过 [CLI](src/xian_skills/cli/main.py) 暴露命令，用[合成样本](tests/)覆盖正常情况和反例。
- **提交前**：阅读[贡献指南](CONTRIBUTING.md)，运行[测试](docs/testing.md)。反馈请附渠道、版本和最小复现，勿上传账号、原始记录或游戏文件。

> [!NOTE]
> 客户端证据不能单独证明服务端结算。工具在本机处理数据，但 AI 客户端可能把对话和命令输出发送给模型服务商。请只使用有权访问的数据。详见[隐私说明](docs/privacy.md)。

[提交反馈](https://github.com/nysalll/xian-skills/issues/new/choose) · [试用清单](docs/alpha-test.md) · [模拟器](docs/emulators.md) · [排障](docs/troubleshooting.md) · [更新记录](CHANGELOG.md) · [代码许可 MIT](LICENSE) · [游戏美术与第三方组件](docs/licenses.md)
