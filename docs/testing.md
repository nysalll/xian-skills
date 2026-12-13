# 测试与发布检查

在仓库根目录，用已安装项目和可选依赖的 Windows 虚拟环境执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\xian.exe install --project . --platform cursor --check
```

测试用临时目录和合成样本。新增功能要覆盖正常路径、缺数据、错误输入和重复操作。操作安装目录或配置前，隔离用户目录、`XIAN_HOME`、`XIAN_CONFIG` 和 `XIAN_DATA`。不要使用玩家账本、游戏文件或原始会话作为仓库测试数据。

`xian verify` 运行仓库测试并记录关联检查。`basic_tested` 表示对应合成用例通过，`verified` 表示有实际验证记录。检查 `skipped`、`failures` 和 `errors`，不能从总数推断所有功能都测过。`verify --device-check` 另行读取所选设备上的客户端版本，不验证整条研究流程。

## 发布前

1. 在全新 Windows 环境验证轻量安装和完整安装。核对研习节点前后的增量、项目级安装、旧副本检查、备份更新与 ZIP 内容。
2. 在目标 AI 客户端新开会话，按[玩家试用](alpha-test.md)验证实际触发。记录平台、版本和未覆盖场景；不要将打包成功当作实机通过。
3. 检查 CI 结果、可选依赖跳过项、文档链接和发布文件。确认不含账本、私人路径、客户端资产或会话。
4. 更新 `src/xian_skills/version.py` 与 [更新记录](../CHANGELOG.md)，核对 `xian --version` 与构建元数据。需要预发布时标明 Alpha 与已知限制。
