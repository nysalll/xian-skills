# 参与 xian-skills

不写代码也可以帮忙：按[试用清单](docs/alpha-test.md)验证一次真实提问，说明哪一步和预期不同。用虚构数字复现账本问题，不要贴出数据库、账号信息、设备记录或游戏文件。

## 提交改动

1. 一个改动解决一个玩家问题。说明如何复现、改动前后的行为和验证方法。
2. 计算、读写和验证放在 `src/xian_skills/`。只改 `skills/` 下的技能源文件，别提交平台安装副本。平台路径在 `install/registry.py` 维护。见[架构](docs/architecture.md)。
3. 使用临时目录与合成样本补测试。保留授权确认、只读接口和历史数据。结论必须区分玩家输入、配置、观测和推算。
4. 修改现有说明：安装写在[首次使用](docs/first-run.md)，参数写在[命令参考](docs/cli.md)，提问写在[示例](examples/questions.md)。避免在多个页面复制同一套步骤。
5. 运行[测试](docs/testing.md)，检查 `git diff --check` 和待提交文件。对用户可见的变化写进 [CHANGELOG.md](CHANGELOG.md) 的未发布部分。
