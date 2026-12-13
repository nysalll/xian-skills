# 在安装目录之外使用 xian

各技能末尾有对应 Shell 的调用方式。参数以本机 `xian <子命令> --help` 为准。加 `--json` 读取结构化结果；包含空格的目录作为单个参数传入。只提取需要的字段，不把完整输出粘贴到聊天中。

## 按问题选入口

- 机制问题用 `xian research run --brief --catalog <索引> --question "<原问题>" --json`。有确切键时重复传 `--term <键>` 替代猜词，区分大小写。无索引时 `research analyze` 只给检索建议，不代表已读数据。
- 查看现有数据：`xian status --no-device --json`，以 `warehouse.data_dir` 为准，不拼接默认用户目录。索引一般在数据目录下的 `indexes/<渠道>`。
- 核对单份快照：`xian client inspect --channel <渠道> --snapshot <ID>`。不要用另一份快照的索引回答当前问题。
- 技能未更新：在仓库根目录运行 `xian install --project . --platform <平台> --check`。检查用户范围改用 `--user`。

## 遇到错误

退出码 0 表示命令完成，仍需检查警告。1 先核对输入；2 检查参数用法、解释器或依赖；3 说明失败环节，副本检查时表示缺失或不同；4 先确认操作授权或目标设备。不要自动补 `--yes`。启动器不存在时转 `xian-setup`，不要猜其他工作区的位置。
