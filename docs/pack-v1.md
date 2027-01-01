# v1.0 词包压缩与差分构建

同一份 [v0.9](v0.9.md) 中间库换用新版[打包器](../tools/pack.py)后，词包从 51.96 MiB 缩至 50.34 MiB，节省 **1,698,905 字节（3.12%）**。这里固定了 898,464 条义项和 3,225,991 条检索关联，便于单独衡量压缩效果。v1.0 的新增词条和索引会另外占用空间。

## 相同内容的体积对照

| 写入方式 | 索引 / B | 释义 / B | 目录 / B | 总计（含 24 B 文件头）/ B |
| --- | ---: | ---: | ---: | ---: |
| v0.9 原包 | 17,003,280 | 37,399,542 | 79,741 | 54,482,587 |
| 新索引，关闭预置字典 | 15,912,358 | 39,660,032 | 65,702 | 55,638,116 |
| 新索引，新预置字典 | 15,912,358 | 36,789,148 | 82,152 | 52,783,682 |

测试使用 Python 3.12.14、zlib 1.3.2，压缩级别 9。沿用 [SYD1 格式](storage.md)，索引每块目标 1,024 行，同一检索词的所有编号放在一起。每个释义块最多 128 条。全库 3,141 个索引块和 7,020 个释义块解压后与原包逐字节相同，另用 `verify_pack.py` 逐项核对了 SQLite 中的检索关系、八个字段和元数据。

**索引节省了 1,090,922 字节。** 编号高位常重复，低位更分散，词形后缀又有不同的字节分布。打包时在编号的第 2、3、4 列末尾用 `Z_BLOCK` 结束当前 DEFLATE 块，使下一段可以换一张编码表。每个可寻址的索引块仍是一条完整 zlib 流，保留压缩历史。少于 128 行的小索引块沿用原策略。

**释义节省了 610,394 字节。** 达到 4,096 条义项后，按编号等距抽取最多 16,384 条，每个字段最多取前 256 个字符。统计提示标签、英文词段和中日文相邻字符对，分别保留高频片段。标签最多 2 KiB，英文片段最多 12 KiB，字符对使用剩余空间。总计不超过 32 KiB。每类最高频片段放在该段末尾，延长它在滑动窗口里的保留时间。目录多占 2,411 字节，已计入总量。

## 原版读取器对照

用 v0.9 Kotlin 读取器在同一个 JDK 17 进程内打开两包，堆上限 64 MiB，每包独立使用 1 MiB 解压缓存。逐条运行 v0.9 固定查询集，交替安排新旧包的先后次序。预热一轮后计三轮，每种语言各 3,000 次，两包每次返回的结果一致。

| 输入语言 | 原包中位数 / μs | 新包中位数 / μs | 原包 P95 / μs | 新包 P95 / μs |
| --- | ---: | ---: | ---: | ---: |
| 中文 | 226.4 | 218.0 | 1,423.2 | 1,401.5 |
| 英语 | 453.5 | 446.5 | 4,609.2 | 4,433.9 |
| 日语 | 252.3 | 248.1 | 1,084.8 | 1,091.6 |

用 `ThreadMXBean.getCurrentThreadCpuTime()` 统计查询线程执行规范化、查词、合并和分组的 CPU 时间。三种语言的中位数略低，日语 P95 略高。结果仅供同机比较，未计入线程等待、手机冷启动或界面显示时间。

## 为原包制作增量更新

在仓库根目录执行以下命令。`installed.syd` 应取自目标用户安装的原始 APK，`updated.db` 是已审核的目标中间库。若原包使用非默认块行数，打包时传入相同的 `--index-rows` 和 `--sense-rows`。

```sh
python3 tools/pack.py updated.db target.syd --reuse-preset installed.syd
python3 tools/verify_pack.py updated.db target.syd
python3 tools/lexicon_delta.py installed.syd target.syd update.payload
```

`update.payload` 尚未签名。发布者须用与 APK 匹配的签名密钥，通过 [SignDelta.java](../tools/SignDelta.java) 生成供应用导入的 `.sydp` 文件。

`--reuse-preset` 读取原包目录里的压缩字典，即使字典为空也原样沿用。工具还会检查首个索引块，识别旧版单段压缩方式。在相同 zlib 环境中，用原库和 v0.9 原包重打的文件与原包逐字节相同。基准包只用于构建，手机读取目标词库时无需再加载旧字典。`--no-preset` 用来关闭预置字典，不能同时指定两个选项。

复用字典可避免重新训练导致全部释义块变化。新增义项宜追加到末尾，保留既有编号。若重新排列编号、在前面插入大量索引词、改变块大小或更换 zlib 版本，差分可能增大。在新版基准包对应的中间库副本中，末尾追加一条测试义项和一条靠近末尾的检索词后，目标包为 52,783,724 字节，未签名差分为 90,179 字节。这个样例只反映局部改动的成本。

## 复测

```sh
python3 -m unittest discover -s tools -p 'test_preset.py'
python3 -m unittest discover -s tools -p 'test_delta.py'
python3 tools/pack.py trilingual.db new.syd
python3 tools/verify_pack.py trilingual.db new.syd
python3 tools/pack.py trilingual.db plain.syd --no-preset
python3 tools/pack.py trilingual.db replay.syd --reuse-preset original.syd
cmp original.syd replay.syd
```

复测表格数据时，用 v0.9 的 `trilingual.db` 及对应的词包 `original.syd`。复现旧包用的中间库必须和旧包内容一致，包含全部元数据。
