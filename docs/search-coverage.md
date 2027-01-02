# 三语检索覆盖与补译复核

基线为 [v1.0.0](v1.0.md) 的内置词包。测试读取离线词包并调用 Android 的检索、义项合并和速览逻辑。一次查询的前三张速览卡中，只要有一张同时包含中文、英文、日文，就计作三语完整。中日对照卡已包含三种语言，单独计为完整。只返回建议仍算未命中。匹配到实际词条的词形还原计入结果。

## 用户能查到什么

| 查询组 | 总数 | 之前三语完整 | 现在三语完整 | 从缺译补齐 | 从未命中补齐 | 仍缺译 | 未命中 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 中文 | 10,000 | 8,152 | 9,062 | 790 | 120 | 2 | 936 |
| 英文 | 10,000 | 8,850 | 9,861 | 608 | 403 | 10 | 129 |
| 日文 | 10,000 | 8,755 | 9,414 | 143 | 516 | 24 | 562 |
| 三组高频合计 | 30,000 | 25,757 | 28,337 | 1,541 | 1,039 | 36 | 1,627 |
| 旧候选对应词头 | 12,083 | 8,541 | 11,647 | 3,106 | 0 | 436 | 0 |

高频组使用 [FrequencyWords](../data/eval/README.md) 相同版本和筛选规则的前一万项。统计保留专名、字幕片段和所有未命中项。中文和日文高频组分别有 17、22 个中日对照查询。旧候选组有 7 个中日对照查询，和高频组存在重叠，单独计算。两次运行间没有完整结果降为缺译或未命中。

这些查询用于找缺口，受本轮调优影响。**完整度不能说明目标词义正确**。例如一条人名卡能补全拼写，却不一定解答该拼写的普通名词义。1,039 个新增高频命中里有 120 个中文短句，其他大多来自人名。旧版每种语言的 1,000 条目标义提示回归仍为中 1,000、英 1,000、日 989。额外 100 条仍为中 98、英 100、日 97。93 个历史回退词均通过预设义项编号和提示核验。新增的 17,840 个补全义项单列抽样，未取得双人独立评分。

前三条均缺译时，速览保留前两条，再找同词头的完整义项。排除反查、存疑、旧语等项。此操作不改变全部结果的顺序。单独在旧库应用这条规则，高频中、英、日三组分别新增 10、148、0 个完整结果。表中统计为最终净变化，不重复叠加。

## 数据变化

| 指标 | v1.0.0 | 本轮 |
|---|---:|---:|
| 总义项 | 912,990 | 913,879 |
| 三语完整 | 478,810（52.44%） | 497,539（54.44%） |
| 仅缺中文 | 61,995 | 58,913 |
| 仅缺英文 | 126,401 | 120,569 |
| 仅缺日文 | 186,949 | 178,098 |
| 仅有一种语言 | 58,835 | 58,760 |
| 精确索引键 | 1,744,309 | 1,745,497 |
| 至少关联一个完整义项的索引键 | 1,156,422（66.30%） | 1,189,707（68.16%） |
| 内置词包字节数 | 54,739,824 | 54,920,378 |

补入日文 8,925 栏、英文 5,838 栏、中文 3,152 栏，涉及 17,840 个原义项，其中 75 个同时补齐两栏。新增 120 张日常表达卡和 769 张人名音译卡。前者如「别动」「跟我来」。人名只提取同一条跨语言标题中能对齐的名字，不把人名覆盖到普通义上。已有检索入口只允许在没有完整结果时追加独立姓名记录。补入旧义项的译文不自动创建反查。

## 旧候选复核

| 曾缺的语言 | 保留原译 | 修订后采用 | 暂缓 |
|---|---:|---:|---:|
| 日文 | 2,737 | 1,328 | 853 |
| 英文 | 3,257 | 2,199 | 387 |
| 中文 | 1,051 | 1,550 | 329 |
| 合计 | 7,045 | 5,077 | 1,569 |

复核对象为此前仅有词头或单侧释义相合的 13,691 条补译候选。修订包含措辞、范围、词性和义项调整。按词头去重后的查询能命中其他完整卡，故上表的暂缓数与仍缺译的查询数不同。

- `wje:217510:1` 的 kora 由西非弦乐器义及 `wze:1390826:1` 核定为「科拉琴」，排除「科拉层」。
- `wjz:449458:1` 的「豚儿」由日文谦称义及 `jm:1650950:1` 核对为 “my son (humble)”。
- `cc:68214` 的「汉斯」分列 Hans 与 Reims，日语为「ハンス（人名）、ランス（フランスの都市）」。
- 旧库「蟿」的英文为 Tryxalis masuta，[中文维基词典](https://zh.wiktionary.org/wiki/蟿) 指向中华剑角蝗 Acrida cinerea，[汉典](https://www.zdic.net/hans/蟿) 解释复词「蟿螽」。旧库「蠂」的英文为 Podisma mikado，[英文维基词典](https://en.wiktionary.org/wiki/蠂) 和[汉典](https://www.zdic.net/hans/蠂) 只支持泛称蝗虫。未能确定两组学名对应关系，均暂缓。仅列核查链接，未导入这些网页内容。
- 英文 nina 的填字游戏义、日文「ビンセント」的机械义等仍缺译。片段如「くださ」「見逃」未强行扩展成完整单词。

## 证据和授权

延续 [v1.0 的来源及许可](v1.0.md)。新增对照、译文、例词与数据表按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 提供。保留上游许可与免责声明。核对和改写含模型辅助，存在误配可能。

- [补译记录](../data/search-links.tsv.gz) 包括原义项编号、原文指纹、补入栏目、采用值、方法、证据和备注。每一行对应一栏。`review` 为模型辅助语义复核，证据可以是原有语义、近义词或组成成分，完整译文可能由项目重新表述。`table` 和 `title` 要求两栏原词和新译同时对上同一翻译组或实体。独立的新卡保存在[检索入口表](../data/search-entries.tsv)。
- [旧候选检索表](../data/evidence/recheck.tsv.gz) 保留原候选、原证据及两侧检索命中。以 `zh,en,ja` 循环，left、right 分别为待补语言之后的第一、第二种语言。两列是检索线索，未采纳值不入包。按 id 与 field 对照补译记录可区分保留、修订和暂缓。
- [外部证据](../data/evidence/search-sources.tsv.gz) 留存 25,849 个编号对应的词头和命中组，供构建和审查使用。安卓端不携带证据表。应用运行时不需要联网。`Q` 为跨语页面实体，`we` 为英文版翻译组，`kz`、`kj` 为英文版中文及日文词头的行号与义项，详见 [v1.0 来源说明](v1.0.md)。其他本地证据用原词库义项编号。
- `kt:语言:行号[:区段:首个翻译位置]` 指向维基词典翻译表，行和位置从 1 起，区段 0 是整页，其余为第几个义项。每组保留词头、词性、区段、原义项文字、义项编号和中英日词形列表。没有区段的编号只用于复核，自动补译不使用整页命中。原页面及编辑历史可按词头在相应版本的维基词典查询。
- [Kaikki.org](https://kaikki.org/) 通过 Wiktextract 提供数据。中、英、日版见 [sources.lock.json](../data/sources.lock.json)。本轮另搜索以下版本贡献者的同义项翻译表。提取时按区段、义项文字和编号分组，筛选三种目标语言，部分中文转简体。上游网址会滚动更新，七个额外文件的 SHA-256 见 [verify_search_sources.py](../tools/verify_search_sources.py)。

| 原始页面与贡献者 | 快照日期 | 导出文件 |
|---|---|---|
| [德语](https://de.wiktionary.org/) | 2026-12-01 | [de.gz](https://kaikki.org/dewiktionary/raw-wiktextract-data.jsonl.gz) |
| [西班牙语](https://es.wiktionary.org/) | 2026-12-01 | [es.gz](https://kaikki.org/eswiktionary/raw-wiktextract-data.jsonl.gz) |
| [法语](https://fr.wiktionary.org/) | 2026-12-01 | [fr.gz](https://kaikki.org/frwiktionary/raw-wiktextract-data.jsonl.gz) |
| [韩语](https://ko.wiktionary.org/) | 2026-12-01 | [ko.gz](https://kaikki.org/kowiktionary/raw-wiktextract-data.jsonl.gz) |
| [俄语](https://ru.wiktionary.org/) | 2026-12-02 | [ru.gz](https://kaikki.org/ruwiktionary/raw-wiktextract-data.jsonl.gz) |

## 检索耗时

使用 `Benchmark.kt --pipeline` 在同一台桌面 JVM 交替运行旧版与新版各三次，输入相同的三语各 1,000 个词，依据各自数据库校验全部返回编号。每轮预热后每语种测 3,000 次，表中为三轮中位数，单位为毫秒。包含检索与义项合并，不含界面绘制。没有在 Android 真机计时。

| 输入 | 原版 P50 | 新版 P50 | 原版 P95 | 新版 P95 |
|---|---:|---:|---:|---:|
| 中文 | 0.184 | 0.182 | 1.126 | 1.142 |
| 英文 | 0.377 | 0.382 | 3.750 | 3.789 |
| 日文 | 0.206 | 0.207 | 0.873 | 0.911 |

## 复现

仅需查阅旧候选结论时，在项目根目录执行 `python3 tools/search_coverage.py --report decisions.tsv`，用表格软件打开。文件包含未被采用的旧译，切勿将整列候选导入词库。

正常构建使用已冻结的三个数据输入，校验本地哈希、目标字段、指纹和证据。可选的外部证据复验需将上表五份快照及 v1.0 提到的 Chinese.gz 和 Japanese.gz 放在 `build/search-sources/`，其余原始数据放在 `build/sources/`。执行 `python3 tools/verify_search_sources.py` 可对比每个来源的原始命中。

复跑检索时，将 v1.0.0 原工程和内置词包置于 `build/baseline-v10`，从项目根目录执行以下命令。先按[评测数据说明](../data/eval/README.md)准备三个词频文件到 `build/sources/`。基线和当前版本使用各自的 Kotlin 实现。

```bash
python3 tools/search_coverage.py --queries build/probe.tsv
for version in before after; do
  root=.
  if [ "$version" = before ]; then root=build/baseline-v10; fi
  kotlinc "$root"/app/src/main/java/cn/sanyu/dictionary/{Lookup,Inflection,PackedLexicon,SearchForms,SenseGroups}.kt tools/SearchCoverage.kt -jvm-target 17 -include-runtime -d "build/$version.jar"
  java -Xmx192m -cp "build/$version.jar" cn.sanyu.dictionary.SearchCoverage "$root/build/lexicon/assets/trilingual.syd" build/probe.tsv "build/$version.tsv"
done
python3 tools/search_coverage.py --compare build/before.tsv build/after.tsv
```

统计精确检索键时，在完整构建的 trilingual.db 执行以下查询。该计数检查所有关联义项，不限制显示位置。

```sql
SELECT count(*), sum(ok) FROM (
  SELECT term, max(zh<>'' AND en<>'' AND ja<>'') AS ok
  FROM lookup JOIN senses ON sense=ordinal GROUP BY term
);
```
