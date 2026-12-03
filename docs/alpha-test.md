# Alpha 试用

当前版本是 Alpha。下面这些事可以请其他玩家试。伤害公式、会抗和刷怪吞吐还不是已经证实的服务器规则。

## 安装

在 Windows 上克隆仓库后：

```powershell
powershell -ExecutionPolicy Bypass -File .\installers\windows\install.ps1
.\.venv\Scripts\xian.exe doctor
.\.venv\Scripts\xian.exe init --data-dir D:\xian-data
```

数据目录可以放在有空格或中文的路径上。反编译器不要从别人的电脑拷贝。先看来源和校验值，同意后再装：

```powershell
.\.venv\Scripts\xian.exe tools decompiler
.\.venv\Scripts\xian.exe tools decompiler --install --yes
```

## 准备客户端

用你自己安装的正式服或证道服。同步要你明确同意，并且模拟器里要能读到游戏目录：

```powershell
.\.venv\Scripts\xian.exe client discover
.\.venv\Scripts\xian.exe client sync --channel official --yes
.\.venv\Scripts\xian.exe client inspect --channel official
.\.venv\Scripts\xian.exe lua build --channel official --snapshot latest
```

本地已经有安装包和热更目录时，可以用 `client import-dir --src <files目录> --apk <base.apk>`，不必从模拟器再拉一遍。

`inspect` 里如果 `complete` 不是 true，先不要把缺表写成「这版游戏删了这张表」。

## 请 AI 做的研究

新开一个会话，只使用装好的 xian-skills。不要把别人的研究结论贴进去，也不要告诉它该打开哪张表。

可以各问一题：

1. 低境界的招打到高境界目标上会不会变弱？变弱的档写在哪里？
2. 古宝变强有几条线，各自消耗什么？不要排名。
3. 界面上的战力数字，和一次攻击扣掉的气血，是不是同一段代码算出来的？
4. 技能配置里某个数组的每一格是什么意思？哪些是字段能支持的，哪些只是猜测？
5. 只有一份客户端时，能不能写「本周更新了什么」？有前后两份时，怎样避免把分卷平移看成大量删除？
6. 会心看起来有上限。只看客户端，能不能判断服务器还会不会再改一次伤害？
7. 比较两种培养对一次攻击的影响时，缺哪些面板就不能宣布谁更强？

AI 应该自己调用 `xian`。它给出的配置事实要带渠道、版本和能复核的位置。实验命令（`research pvp`、`research mijing`、`research sim-farm`、活动保底）的数字要标明是估算。证据不够时应该写「当前无法判断」，而不是补一个精确小数。

## 反馈

不要附上原始抓包、账号、角色标识或整包客户端。把下面各项填完即可。

```text
AI 客户端和模型：
操作系统：
模拟器及版本（没有就写无）：
xian-skills 版本（xian --version）：
游戏版本和渠道（正式服 / 证道服）：
安装是否成功：
反编译器是否通过 xian tools decompiler --install 装上：
数据构建是否成功（脚本数、失败数、配置表数，来自 lua build 的 JSON）：
你问的研究问题：
AI 有没有自己调用 xian，而不是只凭印象回答：
结果里哪些你核对过，哪些对不上：
实验数字有没有被说成服务器事实：
报错原文（去掉本机用户名和角色标识）：
```

18 个 AI 客户端的界面、除已测环境以外的模拟器品牌，都还在这次 Alpha 里收集，不作为安装失败。
