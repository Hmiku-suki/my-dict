# 原库口语、熟语和固定搭配复核（首轮）

本页是提交 [cc160f0](https://github.com/Hmiku-suki/my-dict/tree/cc160f0cb011f19f493041465d59c019ae1447ba) 的历史快照。复现本页数值应使用该提交的代码和数据。最新统计、冲突清单和校正见[术语与校订记录](terms.md)。

**593,785 / 913,879 个义项已填齐中英日，覆盖率 64.97%。** 对比 [PR 13](fixed-core.md) 的 566,037 条，本轮填齐 27,748 条，剩余 320,094 条。100% 验收尚未通过。这里按三种语言的非空栏计数，译文的正确性还需要独立审阅。

## 进度

| 原库队列 | 上轮待补 | 本轮补齐 | 仍待补 |
|---|---:|---:|---:|
| P0 口语、俚语标签 | 1,161 | 1,161 | 0 |
| P1 成语、熟语、歇后语等 | 21,516 | 21,503 | 13 |
| P2 短语、英文多词表达 | 11,641 | 3,832 | 7,809 |
| P3 其余义项 | 313,524 | 1,252 | 312,272 |
| 合计 | 347,842 | 27,748 | 320,094 |

队列按原标签、来源类型和英文字面形式粗分，先匹配的优先。P0 清空仅表示满足这条规则的记录都已填齐。P2 中也有口语和大量地质、医学等专业词组。没有增加专名、义项、索引或网络权限。上轮已保留的 842,918 组名称和 16 条表达均排除在分母和分子之外。

本轮新增中文 3,974 栏、英文 15,522 栏、日文 21,922 栏。13,670 条同时补两种语言，每条仍只计一次。与上版数据库逐条比对，只有本批的空白栏和“参考补译”标签改变。重放构建还从 v0.9 快照复核了全部字段、索引与元数据。离线词包从 105,195,255 字节增长至 105,911,313 字节。

## 逐义处理

| 词条与原义 | 本轮处理 |
|---|---|
| 吐槽 | 日文写作「冗談交じりに不満を言う、ツッコミを入れる」，保留调侃意味 |
| [五体投地](https://zh.wiktionary.org/w/index.php?oldid=7983125) | 把佛教伏地礼和钦佩某人的才能品德分开译成英日文 |
| [百事可乐](https://zh.wiktionary.org/w/index.php?oldid=10556599) | 熟语义为“凡事皆有乐趣”，对应 find joy in everything 和「どんなことにも楽しみがある」 |
| [个头](https://zh.wiktionary.org/w/index.php?oldid=10366452) | 在强烈否定的义项用 no way 和「何がそうだ、まさか」 |
| [不了](https://zh.wiktionary.org/w/index.php?oldid=8674104) | 婉拒义用 no, thank you 和「いいえ、結構です」 |
| [长枪短炮](https://zh.wiktionary.org/w/index.php?oldid=9903630) | 按原摄影义译为大量摄影器材 |
| [担当](https://ja.wiktionary.org/w/index.php?oldid=2413052) | 铁路语境中承担列车运行任务的用法与一般的负责义分开 |

[补译表](../data/core-completions.tsv.gz)和[依据表](../data/evidence/core-sources.tsv.gz)是累计数据。构建时对 PR 12 的原库快照重放全部 31,125 条，包括 PR 13 的 3,377 条。原始编号与顺序、三语内容摘要、逐条指纹、语言列和来源均须通过检查。相同词形的多条记录仍各用原 ID。

本轮按现有义项编写或对照同词记录复核 20,404 条，按完整歇后语尾句校验 6,570 条，按鸟类名录核对 774 条。歇后语共填齐 6,574 条，另 4 条根据原文编写，归入第一组。使用本地翻译模型辅助筛选候选，未把模型一致或字形相同单独当作入库依据。网页检索、模型和依据表仅用于数据准备，运行时离线使用。

- 14,499 条保存了维基词典原文摘录、语言区段、修订号和原文摘要。摘录有时只能确认原词义或歇后语尾句，英日补译仍需审阅。
- 7,440 条只在 `context` 记录查阅过的页面、语言区段、修订号及摘要。页面可能有多个义项，不能代替原始释义，不能单独作为对译命中。两类记录共涉及 19,508 个不同的语种和修订号组合，可能包括沿用的缓存。另有 5,035 条以库内原文或其他同词记录为依据。
- 774 条既有鸟类词条补日文名。使用 [IOC World Bird List v15.2 多语名录](https://www.worldbirdnames.org/new/ioc-lists/master-list-2/) 的 List 工作表，Gill F, D Donsker & P Rasmussen (Eds)，[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)。名录 Sources 工作表列有各语种贡献者。仅选取唯一匹配的拉丁双名，另要求中文或英文常用名相符。其中 681 条中英文名均符合，65 条仅英文相符，28 条仅中文相符。另 50 条因缺少匹配或常用名分歧未采用。冻结依据保留行号、学名、英中日名。校验脚本核对[原工作簿](https://worldbirdnames.org/Multiling%20IOC%2015.2.xlsx)的 SHA-256 和全部摘录，应用及正常构建均无需下载工作簿。

## 未解决的问题

[冲突清单](../data/evidence/core-conflicts.tsv)记录 P1 的 11 条歇后语、2 条日语熟语，以及 P2 的 11 条短语。每条都有原始指纹、可定位的网页版本和原因。构建会拦截仍在清单内的补译。原文校订与解禁应一起评审。例如以下几项。

- [用行舎蔵](https://ja.wiktionary.org/w/index.php?oldid=2454884) 的释义与[用管窺天](https://ja.wiktionary.org/w/index.php?oldid=2494358)重复，和《论语·述而》典故不符。[面目を失う](https://ja.wiktionary.org/w/index.php?oldid=2213952) 的第二义仅写“罰する”，缺乏能证明此义的用例。
- “老海瑞上金殿”的原尾句是“为民猜命”。[另一版本](https://github.com/pwxcoo/chinese-xinhua/blob/fe6d6c2e8baa82187f4c96bbe042e43f96c05666/data/xiehouyu.json#L32479-L32480)作“为民请命”。这里只记录校订线索，未把该数据集收入应用。
- live off 的[英语页](https://en.wiktionary.org/w/index.php?oldid=79979798)指经济上依赖他人，[中文页](https://zh.wiktionary.org/w/index.php?oldid=8405793)写成“经济独立”。保留空白以免扩大错义。

[后续复核表](phrase-review.tsv)另列 14 条需要用例或术语佐证的 P2 记录，仅作审阅提示。两张清单都属于已统计的缺口。剩余记录中只缺日文 137,349 条、只缺英文 99,120 条、只缺中文 41,160 条，同时缺中日 39,409 条、缺中英 1,037 条、缺英日 2,019 条。P3 最集中的三类是中版维基词典日语词 74,506 条、英文 WordNet 63,482 条和 CC-CEDICT 59,799 条。

## 按实际搜索复测

使用同一版 Android 查询及速览代码，对比前后两份离线包。只取本轮原词头，按语言和词头去重。WordNet 取单个索引词，避免把逗号分隔的多个同义词拼成查询。

| 输入 | 查询数 | 之前有三语结果 | 现在有三语结果 | 至少一个本批目标 ID 进入前三 |
|---|---:|---:|---:|---:|
| 中文 | 18,985 | 2,166 | 18,985 | 18,768 |
| 英文 | 3,646 | 1,572 | 3,646 | 3,199 |
| 日文 | 1,916 | 954 | 1,916 | 1,780 |
| 合计 | 24,547 | 4,692 | 24,547 | 23,747 |

按查询计 800 个词头在速览中显示了其他义项或专门对照卡。按义项计，27,748 个目标编号中有 25,509 个出现在前三。可在“全部”中继续检查其余记录。样本来自本批补译，不能外推成全库的命中率或准确率。

另测 42,083 次固定查询，没有三语结果退回缺译。中英日各 10,000 次高频查询中，三语命中分别保持 9,122、9,879、9,497 次。另 12,083 次旧候选查询从 11,702 提升至 11,716 次。指定表达进入前三的写法仍为 10,122 / 10,124。单独在构建机 JVM 运行应用检索流程，各 3,000 次的 P95 为中文 1.27、英文 4.25、日文 1.11 毫秒。未实测 Android 设备。

## 复现

在当前版本完整构建后执行。导出使用未占用的文件路径。需要核对工作簿时，另在开发环境安装 openpyxl。

```sh
python3 -m unittest discover -s tools
git show 26f65919e3a34935988b0b5b5ffd467cc82ab1c6:data/core-completions.tsv.gz > build/pr13.tsv.gz
python3 tools/fixed_core.py --since build/pr13.tsv.gz --queries build/batch.tsv --queue build/remaining.tsv
kotlinc app/src/main/java/cn/sanyu/dictionary/{Lookup,Inflection,PackedLexicon,SearchForms,SenseGroups}.kt tools/SearchCoverage.kt -jvm-target 17 -include-runtime -d build/probe.jar
java -Xmx192m -cp build/probe.jar cn.sanyu.dictionary.SearchCoverage build/lexicon/assets/trilingual.syd build/batch.tsv build/results.tsv
python3 tools/fixed_core.py --since build/pr13.tsv.gz --report build/results.tsv
python3 tools/verify_ioc.py "Multiling IOC 15.2.xlsx"
python3 tools/sense_review.py --out build/priority-review
python3 tools/fixed_core.py --require-complete
```

最后一条是 100% 验收，仍有缺译时会返回非零状态。[独立盲审](sense-review.md)已抽出 720 条，其中固定原库补译组 60 条。尚未取得两位独立审阅者的评分，暂不报告释义准确率。
