# 贡献指南

1. 保持代码、测试与文档自包含，严禁将个人客户端导出文件、抓包记录（`.pcap` / `cap.jsonl`）、账号信息或本机绝对路径提交进仓库。
2. 新功能、平台适配或解析规则变更必须附带隔离的合成单元测试（`tests/`），测试必须通过 `tempfile.TemporaryDirectory()` 隔离 `USERPROFILE`、`HOME`、`XIAN_HOME` 与 `XIAN_DATA`，不得读取或修改开发者本机真实配置与游戏数据。
3. 涉及提取客户端、下载外部反编译器、开启抓包、附加进程、清理缓存等操作必须保留 `--yes` 确认机制与退出码 `4`；本地 MCP 服务（`src/xian_skills/mcp/`）只允许暴露安全只读查询工具。
4. 技能唯一真源位于 `skills/<name>/SKILL.md`（遵循 Agent Skills 开放标准，不添加非标 YAML 字段，内部参考文档置于对应技能目录的 `references/` 下）。平台目录映射与检测规则统一在 `src/xian_skills/install/registry.py` 维护，不在各平台目录维护重复脚本。
5. 提交前请在本地虚拟环境运行全量回归测试：
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   ```

配置表字段或结构变化时，优先扩展 `query` 或 `events` 的通用识别规则并补充最小合成样本测试，不将单次活动的结论硬编码进代码。
