# 安卓模拟器与标准 ADB 设备兼容手册

`xian-skills` 采用统一模拟器注册表与多品牌配置解析架构（`src/xian_skills/device/emulators/`），在保留 **网易 MuMu 模拟器 12** 作为历史真机验证基准的同时，支持国内外主流 Windows 安卓模拟器、多开实例解析以及通用标准 ADB 设备连接。

> **诚实性声明**：`mumu12` 的 `real_device_verified: true` 只表示改造前的 MuMu 12 基准环境有历史真机记录。本次多品牌重构后的安装发现、多实例解析和端口关联没有重新做真机验证。其余模拟器与通用 ADB 适配完成了代码实现和隔离合成测试（`synthetic_tested: true`，`real_device_verified: false`），尚未在对应品牌的真实运行实例上逐一人工点测。

---

## 1. 模拟器与设备支持矩阵（18 类注册项）

可通过 `xian emulators` 或 `xian emulators --json` 随时查看完整规格矩阵及本机静态发现结果：

| 品牌 / 生态 | 类型 ID（`--emulator-type`） | 常用别名 / 家族 | 支持级别 | 安装与自带 ADB 发现方式 | 多实例与端口发现机制 | 真机验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 网易 MuMu | `mumu12` | `mumu`, `mumunx` | `dedicated` | 注册表 `Uninstall`、`Netease\MuMuPlayer-12.0`；兼容 3.x/4.x `shell\adb.exe` 与 5.x `nx_main\adb.exe` | 解析 `vms/MuMuPlayer-*-<N>/configs/vm_config.json`、`extra_config.json`、`customer_config.json` 及 `.nemu` XML（`confirmed`）；缺失转发时按 `16384 + 32*N` 标为 `candidate` | 历史基准曾真机验证；本次重构未重新实机验证 |
| 网易 MuMu | `mumux` | `mumu-x`, `nemu9` | `dedicated` | 注册表 `Nemu9`、`emulator\nemu9\EmulatorShell` | 解析 `vms/<name>/*.nemu` XML `guestport=5555` 转发（`confirmed`） | 合成测试已通过（未实机验证） |
| 网易 MuMu | `mumu6` | `mumu-6`, `nemu` | `dedicated` | 注册表 `Nemu`、`emulator\nemu\EmulatorShell` | 优先解析 `.nemu` XML；单实例回退 `127.0.0.1:7555`（`candidate`） | 合成测试已通过（未实机验证） |
| 雷电模拟器 | `ldplayer9` | `ldplayer`, `leidian`, `ld9` | `dedicated` | 注册表 `SOFTWARE\leidian\ldplayer9`、`XuanZhi\LDPlayer9`、`Uninstall`；自带 `adb.exe` | 扫描 `vms/leidian<N>` 与 `vms/config/leidian<N>.config`（识别 UTF-8/UTF-16 `playerName` 与 `adbDebug`）。本机 `.vbox` 转发为 `confirmed`；否则 `127.0.0.1:(5555+2*N)` 只记为 `candidate`，不与 `emulator-(5554+2*N)` 合并 | 合成测试已通过（未实机验证） |
| 雷电模拟器 | `ldplayer14` | `leidian14`, `ld14` | `dedicated` | 注册表 `leidian\ldplayer14`、`Uninstall`；自带 `adb.exe` | 同 `ldplayer9` 多实例索引与 `.config` / `.vbox` 解析 | 合成测试已通过（未实机验证） |
| 雷电模拟器 | `ldplayer4` | `leidian4`, `ld4` | `dedicated` | 注册表 `leidian\ldplayer4`、`XuanZhi\LDPlayer4`、`Uninstall` | 同 `ldplayer9` 多实例索引与 `.config` / `.vbox` 解析 | 合成测试已通过（未实机验证） |
| 雷电模拟器 | `ldplayer3` | `leidian3`, `ld3`, `dnplayer2` | `dedicated` | 注册表 `ChangZhi\dnplayer2`、`leidian\ldplayer`、`Uninstall` | 同 `ldplayer9` 多实例索引与 `.config` / `.vbox` 解析 | 合成测试已通过（未实机验证） |
| 夜神模拟器 | `nox` | `noxplayer`, `yeshen`, `nox32` | `dedicated` | 注册表 `BigNox\VirtualBox`、`Uninstall (Nox)`；`bin\adb.exe` / `nox_adb.exe` | 解析 `BignoxVMS/<name>/<name>.vbox` 中 `guestport=5555` 真实 `hostport`（如 `62001`、`62025` 及动态偏移端口，`confirmed`） | 合成测试已通过（未实机验证） |
| 夜神模拟器 | `nox64` | `noxplayer64`, `yeshen64` | `dedicated` | 注册表 `Uninstall (Nox64)`、`Nox64\bin` | 同 `nox` VirtualBox XML 真实转发端口解析 | 合成测试已通过（未实机验证） |
| 蓝叠模拟器 | `bluestacks5` | `bluestacks`, `bs5`, `landie` | `dedicated` | 国际版 `BlueStacks_nxt` 与国内版 `BlueStacks_nxt_cn` 注册表 `InstallDir` / `UserDefinedDir`；自带 `HD-Adb.exe` | 专用键值解析器读取 `bluestacks.conf` 中每个实例的 `status.adb_port`（兼容 Hyper-V 动态端口）、`enable_adb` 与 `display_name` | 合成测试已通过（未实机验证） |
| 蓝叠模拟器 | `bluestacks4` | `bs4`, `bluestacks_cn` | `dedicated` | 国际版 `BlueStacks` 与国内版 `BlueStacks_cn` / `BluestacksCN` 注册表 | 扫描 `Engine/Android*` 目录；常规版动态递增端口，默认主实例 `127.0.0.1:5555` 标为 `candidate` | 合成测试已通过（未实机验证） |
| 蓝叠模拟器 | `bluestacks4-hyperv` | `bs4-hyperv`, `bluestacks_bgp64_hyperv` | `dedicated` | 注册表 `SOFTWARE\BlueStacks_bgp64_hyperv` | 从注册表 `Guests\<Instance>\Config[BstAdbPort]` 读取实时动态端口（`confirmed`） | 合成测试已通过（未实机验证） |
| 逍遥模拟器 | `memu` | `memuplayer`, `xiaoyao`, `microvirt` | `dedicated` | 注册表 `Microvirt\MEmu`、`Uninstall`；自带 `adb.exe` | 解析 `MemuHyperv VMs/<name>/<name>.memu` XML 中 `guestport=5555` 真实 `hostport`（如 `21503`、`21513` 等，`confirmed`） | 合成测试已通过（未实机验证） |
| 腾讯手游助手 | `gameloop` | `txgameassistant`, `syzs` | `install-and-adb` | 注册表 `Tencent\MobileGamePC\UI`、`Uninstall (TxGameAssistant)`；自带 `ui\adb.exe` | 无多开静态端口配置文件；提供 `127.0.0.1:5555`（AOW 傲引擎）与 `127.0.0.1:5655`（标准 VDI）作为 `candidate` 候选 | 合成测试已通过（未实机验证） |
| 腾讯应用宝电脑版 | `tencent-myapp` | `androws`, `myapp`, `yyb` | `install-and-adb` | 注册表 `Tencent\Androws[InstallPath]` 与版本目录 `Application\<Ver>\adb.exe` | 5.10.56+ 开启开发者模式后提供固定候选 `127.0.0.1:5555`（`candidate`） | 合成测试已通过（未实机验证） |
| Android SDK | `avd` | `android-avd`, `sdk-emulator` | `generic-adb` | `ANDROID_HOME` / `ANDROID_SDK_ROOT` / `%LOCALAPPDATA%\Android\Sdk` | 启动后自动注册 `emulator-5554` 等控制台序列号 | 合成测试已通过（未实机验证） |
| Android 实体机 | `usb-device` | `usb`, `android-phone` | `generic-adb` | 通过 `adb devices -l` 识别非回环硬件序列号 | 以用户在手机屏幕点击允许 USB 调试授权为准 | 合成测试已通过（未实机验证） |
| 通用标准 ADB | `generic-adb` | `generic`, `custom-adb` | `generic-adb` | 任意支持标准 ADB 的小众模拟器或手动指定本地端点 | 通过 `--device 127.0.0.1:<端口>` 或已在当前 ADB Server 连接的设备使用 | 合成测试已通过（兜底兼容） |

> **不支持的环境说明**：早期已停服的 Windows Subsystem for Android（WSA，微软已于 2025 年终止支持）或完全封闭 ADB 调试桥的云游戏客户端不提供默认自动扫描；若用户自行在本地环回端口开启了标准 ADB 调试，仍可通过 `--device 127.0.0.1:<端口>` 走 `generic-adb` 模式连接。

---

## 2. 各主流模拟器开启 ADB 调试方法

部分模拟器安装后默认关闭 ADB 调试，若 `xian devices` 或 `xian client discover` 未看到在线设备，请先在对应模拟器内开启：

1. **MuMu 模拟器 12**：默认开启本地 ADB（端口通常为 `16384`，多开按配置自动分配）。若开启了“网络桥接模式”，回环端口可能失效，建议切回 NAT 模式或查看模拟器右上角「问题诊断」中的 ADB 端口。
2. **雷电模拟器（LDPlayer 3 / 4 / 9 / 14）**：打开模拟器右上角「软件设置」→「其他设置」→ 将 **ADB 调试** 设为「开启本地连接」，保存并重启模拟器实例。
3. **蓝叠模拟器 5（BlueStacks 5 国际版 / 国内版 / Hyper-V）**：打开「设置」→「高级」→ 开启 **Android 调试桥 (ADB)** 开关，页面会显示当前实例监听的 `127.0.0.1:<端口>`（也会写入 `bluestacks.conf` 的 `status.adb_port`）。
4. **夜神模拟器（NoxPlayer）与逍遥模拟器（MEmu）**：通常默认在 `.vbox` / `.memu` 中配置好本地 NAT 端口转发（夜神主实例常见 `62001`、多开 `62025+`；逍遥主实例常见 `21503`、多开 `21513+`）。
5. **腾讯手游助手（GameLoop）**：打开右上角菜单「设置中心」→「引擎设置」→ 勾选开启 ADB 调试（若界面显示开发者选项，进入 Android 设置开启 USB 调试）。
6. **腾讯应用宝电脑版（5.10.56+）**：参考官方帮助说明，打开设置 → 连续点击「性能」页签 7 次激活隐藏项 → 勾选「开启开发者模式」，并启动游戏以拉起虚拟引擎。
7. **USB Android 真机**：在手机「设置 → 关于手机」连续点击版本号开启开发者选项，打开「USB 调试」，用数据线连接电脑并在手机弹窗勾选「允许 USB 调试」（未点击前状态为 `unauthorized`）。

---

## 3. ADB 防冲突原则与安全边界

不同模拟器自带的 `adb.exe` / `HD-Adb.exe` / `nox_adb.exe` 与 Android SDK `platform-tools\adb.exe` 若同时争抢本机 `5037` 端口，会导致模拟器反复变成 `offline`。为此，`xian-skills` 严格执行以下非侵入式策略：

- **优先复用运行中的 ADB Server**：只要检测到系统中已有正在运行的 `adb.exe`、`HD-Adb.exe`、`nox_adb.exe` 或 `adb_server.exe`，直接复用该可执行文件，绝不另起第二套服务。
- **绝不强杀或篡改模拟器文件**：严禁执行 `adb kill-server`，严禁覆盖、重命名或删除任何模拟器自带的 `adb.exe`。
- **多品牌并存时的中立选择**：当没有任何 ADB 服务在运行且未显式配置 `adb_path` 时，若本机同时安装了多个不同品牌的模拟器且存在标准 Android SDK `platform-tools\adb.exe`，优先选用中立的 SDK `adb.exe`；若仅安装了单一品牌模拟器，则使用该模拟器自带的 `adb`。
- **零端口盲扫与本地回环护栏**：自动 `adb connect` 只针对配置文件里已经确认、并且绑定在本机的回环端口（`port_status="confirmed"`）。公式推出来的 `candidate` 端口即使模拟器进程在运行也不会自动连接。用户显式给出的 `127.0.0.1:<端口>` 才会单独连接。绝不扫描端口段，绝不自动连接非本机地址，也不读取 Windows `UserAssist` / `MuiCache`。多套 ADB 进程同时在运行时，本次不调用 `adb`，避免另一套客户端把现有 ADB Server 重启。

---

## 4. 多开实例与多模拟器并存时的选择方式

当本机只有 **1 台明确可用的在线设备**时，`xian` 会自动使用该设备。雷电候选端口 `127.0.0.1:5555` 不会和 `emulator-5554` 自动并成同一台；两台同时在线时会要求指定目标。只有实例配置明确记录了已确认端口和配对序列号时，才会把这一对句柄视为同一实例。

当同时运行多个模拟器品牌或多个多开实例时，`xian` **不会偏袒 MuMu 或静默挑选第一台设备**，而是返回退出码 `4` 并列出所有在线候选设备的序列号、品牌和实例名。你可以通过以下任一方式指定目标：

```powershell
# 1. 查看本机静态发现的所有模拟器与多开实例端口
.\.venv\Scripts\xian.exe emulators

# 2. 查看当前在线设备及其关联的模拟器品牌与实例名
.\.venv\Scripts\xian.exe devices

# 3. 单次命令显式指定设备序列号
.\.venv\Scripts\xian.exe client discover --device 127.0.0.1:62025

# 4. 在配置中持久化绑定常用模拟器类型、实例名或固定序列号
.\.venv\Scripts\xian.exe init --emulator-type ldplayer9 --emulator-instance leidian0 --device 127.0.0.1:5555
```

对于未内置专用解析器的小众模拟器，只要在模拟器中开启了标准 ADB，即可直接通过：

```powershell
.\.venv\Scripts\xian.exe init --adb "D:\CustomEmulator\adb.exe" --device 127.0.0.1:5555
```

使用通用标准 ADB 模式（`generic-adb`）完成客户端识别与快照提取。

---

## 5. 一念逍遥研究功能的 12 层能力边界

不同模拟器与真机的系统权限差异较大，`xian doctor`、`xian status` 与 `xian client discover` 对能力进行分层判断，高级能力受限**绝不会阻断**基础研究功能：

| 能力层级 | 依赖条件 | 在各模拟器/设备上的表现差异 |
| --- | --- | --- |
| 1~3. 品牌、安装目录与多开实例发现 | Windows 注册表 / 安装目录配置可读 | `dedicated` 级别模拟器支持多开配置静态解析；未知品牌自动降级至通用 ADB，不报错 |
| 4~6. ADB 程序、设备连接与调试授权 | 开启 ADB 调试并点击允许授权 | 若显示 `unauthorized`，在模拟器/真机屏幕确认弹窗即可；显示 `offline` 时关闭外部冲突的 `adb` 调用方 |
| 7~8. 识别正式服 (`com.leiting.xian`) / 证道服 (`com.leiting.m71`) 与读取版本 | 标准 `pm path` 及 `version.txt` 可读 | 所有开启 ADB 的主流安卓模拟器均可正常使用；无需 Root |
| 9. 外部资源目录读取与不可覆盖快照同步 (`client sync --yes`) | `/sdcard/Android/data/<package>/files` 可读 | 主流安卓模拟器均可读；**Android 11+ 未 Root 的 USB 真机**受 Scoped Storage 分区存储限制，普通 shell 可能无法直读该目录 |
| 10~11. `adb root` 与本机 `tcpdump` 流量录制 (`capture start --yes`) | 模拟器开启 Root 权限且系统内含 `tcpdump` | MuMu 12、开启 Root 的雷电/夜神/逍遥通常支持；**BlueStacks 5、GameLoop、应用宝电脑版及未 Root 真机**通常不提供 `adb root` 或 `tcpdump`，此时仅在线抓包不可用，已有 `pcap`/`jsonl` 离线解析完全可用 |
| 12. Frida 动态模块只读探测 (`runtime probe --yes`) | Python `frida` 包 + 匹配架构的 `frida-server` + Root | 按需可选；缺失时不影响任何静态导表与协议分析 |

> **提示**：即便当前完全没有启动任何模拟器，本地已导入或已同步的客户端快照依然可以正常执行 Lua 解密、反编译、配置导表、跨表 ID 追踪、活动奖励拆解、资源导出与版本更新对比。

---

## 6. 开源设计参考与许可证合规说明

本模块的模拟器目录规律、注册表键位与多实例端口机制在设计调研阶段参考了开源项目 **[AzurLaneAutoScript (ALAS)](https://github.com/LmeSzinc/AzurLaneAutoScript)**（参考调研提交：`34f3e2310ee3f64995f517ecbb66e930c1ed7ca1`）及各模拟器官方公开文档。

- `xian-skills` 仅参考了公开的模拟器路径约定、配置文件格式与通用 ADB 奇偶端口配对规律，并明确排除了读取用户运行历史（`UserAssist`/`MuiCache`）、强杀或替换模拟器自带 `adb.exe`、并发盲连扫描端口等侵入式做法。
- `src/xian_skills/device/emulators/` 下的全部代码与测试均为面向 `xian-skills` 独立设计与编写的原创实现，核心包保持零新增第三方依赖，`xian-skills` 整体继续严格采用 **MIT License** 授权。
