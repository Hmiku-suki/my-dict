# 三语词典 v0.4 · 词库来源、授权与优化流程

> 本页记录 v0.4 的构建与数据口径。当前总库、在线补全和授权请参阅 [v0.9](v0.9.md)。v0.5 的新来源、评测结果和构建方法见[审校报告](quality.md)与[项目首页](../README.md)。

## 先看能查到什么

五个公开来源编译为三个独立词包。真实词库版首次启动即可离线使用，设备不用下载数据、建索引或解压整库。查「海豚」「dolphin」「ドルフィン」都能找到同一动物概念。英语 dolphin 也可指鲯鳅，两种含义分卡显示。查「大丈夫」时，自编的中文和日文释义优先显示。

**最需要补的是可靠的中日直接对译。** 两套双语词典以英语释义为主。有些查询只提供英文释义，个别词网词条只有一种语言。词网三语候选仍需人工审核。反查取整条简短英文释义，遇到带注释的长句不按单词拆分。

| 真实词包 | 本次输入 | 可检索记录 | 含索引体积 |
| --- | --- | ---: | ---: |
| cedict.syd | CC-CEDICT 的 125,686 条中英记录 | 125,686 | 7,967,718 B |
| jmdict.syd | JMdict_e 的 219,592 个日英条目，按义项拆分 | 255,483 | 15,920,537 B |
| wordnet.syd | 英文词网 117,659 个概念及 3,049 个中日单语概念 | 120,708 | 11,890,165 B |
| **合计** | **三个独立文件** | **501,877** | **35,778,420 B** |

另有 50 个自编三语义项和 424 条索引关系。下列数据仅统计上表的第三方部分。

- 逐语言、逐字符串去重后，中文 252,098 种写法（含简繁），英语 148,730 种词头写法，日语 493,540 种写法及读音（含检索别名）。这些口径不同，不能相加当作独立单词数。
- 三个包合计 2,170,963 条检索关系，按规范化查询字符串跨包去重有 **1,301,312 个检索键**。同一词可有多种写法，一个键也可对应多个含义。项目尚未证明覆盖百万个独立词。
- 英文词网概念中，44,131 个有中文词头，56,849 个有日文词头，交集为 **22,800 个三语概念候选**。39,479 个只含英文词头。双语包与词网独立检索，同一意思可能出现多张卡。
- 本次排除 JMdict 的创建日期记录。另有一条义项（1339160 的第二义）同时要求「出し」「ダシ」，但相应读音带有禁止搭配汉字的标记，保留其他义项并将这一义列入复核。中文词网另有 3 个无可用释义且未对齐的本地概念未展示。

## 许可和发布边界

项目里的 MIT 许可适用于本项目代码。第三方内容各自保留权利和条款。下表记录本次选用文件的公开许可和执行方法，不代表权利人对产品作了个别审批。源文件 URL、版本和 SHA-256 见 [来源清单](https://github.com/Hmiku-suki/my-dict/blob/04b7d76bb4a7e37f306a1d2620a6a65fb6553f7a/data/sources.lock.json)。两个滚动词库的版本号来自文件内部标记。

| 来源 | 本次范围 | 离线分发条件和已采取的措施 |
| --- | --- | --- |
| [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) | 2026-12-31 快照，MDBG 发布，社区贡献 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。保留原文件头、CEDICT 原作者、来源链接、许可证与修改说明。改编中英词包沿用相同许可 |
| [JMdict 项目文档](https://www.edrdg.org/wiki/JMdict-EDICT_Dictionary_Project.html) | 2026-12-31 的 JMdict_e，仅日文及英文部分 | 按 [EDRDG 许可声明](https://www.edrdg.org/edrdg/licence.html)及 CC BY-SA 4.0。标明 James William BREEN 和 Electronic Dictionary Research and Development Group，随包附项目文档、许可原文、链接及改动说明。其他语言译文不在本次许可范围内 |
| [英文 WordNet 3.0](https://wordnet.princeton.edu/license-and-commercial-use) | 词头、词性、英语释义及不规则词形 | 按发行包内 WordNet-3.0/LICENSE 保留原版权、全部条款和免责声明。不得借许可方名称宣传发行产品 |
| [Chinese Open Wordnet 1.1](https://bond-lab.github.io/cow/) | 按概念关联中文词头和可用定义 | 按 [COW 许可](https://bond-lab.github.io/cow/LICENSE)保留全部版权和免责条款。原包附 Wang 与 Bond 等作者信息 |
| [Japanese WordNet 2.1](https://bond-lab.github.io/wnja/) | 日文词头、部分假名及定义 | 保留发行包内 [许可原文](https://bond-lab.github.io/wnja/license.txt)及免责声明。不得用许可方机构名称为发行作宣传 |

**完整离线使用允许的前提是履行上述条件。** 两份 CC BY-SA 改编数据可复制、修改和再分发。分发时保留署名、修改记录、许可证和原有声明，不得附加妨碍再利用的限制或技术措施。三个词网各自允许在保留声明的条件下复制、修改和分发，随词网包保留全部三份声明。不要用项目的 MIT 文件代替数据许可。

- 在首页右上角打开「来源与许可」，可反复查阅署名、改动说明、完整许可和 JMdict 文档。未加密的 APK 可当作 ZIP 打开，词包、清单及文本都在 assets 下。另提供独立词库 ZIP。完整再分发时一并提供 licenses 目录。应用不向第三方上报查词记录。
- 正式上架前，发行方应复核 [EDRDG 声明](https://www.edrdg.org/edrdg/licence.html)第 3 至 6 节，包括在产品文档、网站及商店介绍中署名，建立定期更新流程，承担使用责任、不向权利方索赔、处理第三方索赔赔偿以及发现潜在侵权后及时通知。条款允许满足条件后的商业使用。本文是工程记录，正式发行仍需发行方确认适用条款。
- 页面及商店说明可采用以下文字并保留链接。

> 本应用使用由 CC-CEDICT 社区维护、MDBG 发布的中英词典，以及 James William BREEN 与 Electronic Dictionary Research and Development Group 享有版权的 JMdict 日英数据。两份数据经过整理、索引和压缩，改编词包依 CC BY-SA 4.0 提供。完整来源和许可见应用内「来源与许可」。[CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) · [JMdict](https://www.edrdg.org/wiki/JMdict-EDICT_Dictionary_Project.html) · [EDRDG](https://www.edrdg.org/edrdg/licence.html) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

## 怎样防止词义错配

1. CC-CEDICT 保留同条目的英文释义及注释，索引简繁、数字拼音、无调拼音和部分英文短语。JMdict 逐义保留英文释义和词性等标记，按 stagk、stagr、re_restr、re_nokanji 过滤写法与读音。仅供检索的写法不作为推荐写法展示。
2. 词网仅在英文 WordNet 3.0 的概念偏移量和词性匹配时建立跨语种关联。中日两侧存在时，还要求两者的国际词义索引编号（ILI）相同且有效。只有一侧时也要求其 ILI 有效。未对齐的本地词义有原始定义才单独保留。不会仅凭英文拼写相同自动建立中日对译。
3. 词卡注明来源，候选词按共同概念展示，缺失语言留空。自编对照优先，任一词库精确命中时抑制其他库的前缀建议。可通过清单快照和记录 ID 回溯来源。中英 ID 对应原文件行号，日英 ID 对应 ent_seq 和义项序号，词网 ID 对应数据集、概念偏移量及词性。行号和义项序号只在同一快照内有效。
4. 音频、图片、外部网站内容、其他语言翻译及商业平台的在线 API 结果均未抓取或打包。候选新来源须先明确具体数据文件的权利归属、离线复制、改编及再分发权限。仓库代码许可证无法单独证明第三方释义可以使用。

## 复现和更新

首次开发需要 Python 3.9+、JDK 17、Android SDK 35 和 Gradle 依赖。真实数据放在构建目录，Git 仅跟踪代码、来源锁文件和说明。原始数据每日可能更新。遇到摘要变化，构建会停止，保留现有的可用词包。

### 使用已有离线包

将独立词库 ZIP 解到项目的 build/lexicon/，使清单位于 build/lexicon/assets/manifest.json。带数据的源码归档已包含此目录和 offline-inputs/ 原文件。执行 Gradle clean 可能清除 build 内的产物。需要重新制作时可使用原始文件运行下方命令。

```sh
python3 tools/build_lexicons.py --source offline-inputs
```

### 从官方数据构建

```sh
python3 tools/build_lexicons.py --fetch
```

已有锁定快照放在 build/sources/ 时可省略 --fetch。工具先校验所有输入，然后导入临时 SQLite，逐条比对每个压缩块解出的字段、检索关系和元数据，最后输出 build/lexicon/assets/ 和 build/lexicon/lexicon.zip。默认生成的 SQLite 仅供审查和压测，不进入 APK。正式词库构建显式启用 fullLexicon，防止意外打成示例版。

```sh
python3 tools/test_dictionary.py
python3 tools/test_imports.py
./gradlew -PfullLexicon=true :app:assembleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py --full
```

### 后续每月流程

1. **检查授权和更新。** 每月及每次发布前运行下方命令。新数据只进候选目录。检查 JMdict 与 CC-CEDICT 文件头、EDRDG 条款和项目文档变化，另查两个词网的上游发行页有无新版本。每月是本项目的维护周期，EDRDG 对手机应用要求定期更新。用户端不设联网检查或离线失效日期。
2. **确认变更后入库。** 比较两份锁文件。核对新版发布者、许可、改编条件、数据格式、概念编号体系和内容差异。候选命令不会替换已审核清单。确认通过后在更新分支替换 data/sources.lock.json，执行 `python3 tools/build_lexicons.py --source build/candidate`。词网大版本变更须同步调整解析器和说明。条款无法确认时暂缓该来源的发行。
3. **校验语义与覆盖。** 保留修正记录，复核冲突、漏词和重点语种。按下方验收表运行回归，并检查释义、索引数量和三语交集的变化。回归失败时保留上一版 APK、清单和快照，定位并修复后再发布。
4. **离线发布。** 给发行方核对条款及文案，检查词包、许可文件和摘要，使用正式密钥签名。一起归档 APK、独立词包、同版本输入及许可、回归报告。用户可通过新版 APK 离线升级。现阶段未实现应用内独立词包热更新。

```sh
python3 tools/build_lexicons.py --candidate
git diff --no-index data/sources.lock.json build/candidate/sources.lock.json
```

## 下一轮优化优先级

| 顺序 | 工作 | 验收依据 |
| --- | --- | --- |
| 1 | 独立建立中英日各 1,000 条高频查询集，覆盖日常、专业词、多义词、中日同形词及词形。两名审校者分别标注目标义，分歧复核 | 分语种统计前三条含目标义的比例、漏查率、错误对译率及有效三语覆盖率。首轮目标为各语种前三条命中率至少 95%，当前尚未完成这项测评 |
| 2 | 优先核对高频中日对译，先处理「手紙」「勉強」「大丈夫」及 bank、light 等多义词。为纠错记录保留来源版本、原义项、修改依据和审校人 | 首批复核 500 个高频概念。只有逐义通过的词条才可列为已确认对译。其余继续标候选 |
| 3 | 依据漏查原因补日语活用、英语规则变形、中文带调拼音、实际使用中的词组，单独评估人名地名和专业术语 | 逐项对比新增正确命中、错误还原及每增加 1 MB 带来的有效覆盖，防止专名淹没常用义 |
| 4 | 在低端及主流 Android 真机全新安装后开启飞行模式，测试首查、连续输入、高歧义短词和升级 | 建议目标为冷启动首查至首屏小于 300 ms，连续查询至首屏 P95 小于 50 ms。记录 APK 大小、实际安装占用和内存峰值，确认无网络也可查看许可 |
| 5 | 根据真机与审校结果调排序和索引，按月复跑，必要时增加可选专业包 | 相同测试集逐版对比。高频义不退化、离线功能齐全、来源可追溯才发布 |

## 已完成的技术验证

三份词包的全部记录、索引及元数据已与构建中间表逐条比对。另从三套数据各抽 1,000 个可检索词头，打乱后由 Kotlin 读四份词包，所有精确命中 ID 集合与 SQLite 预期一致。桌面 JVM 17、64 MiB 最大堆，预热一轮后测三轮，两次运行的 P95 范围如下。

| 样本来源 | 查词耗时 P95 |
| --- | ---: |
| 中文 | 1.78–2.90 ms |
| 英语 | 6.20–8.64 ms |
| 日语 | 2.00–3.14 ms |

这组测试衡量规范化、索引定位、解压和合并。未计入页面渲染，未使用最近查询缓存。样本取自词库自身，只能发现存储和检索回归，不能衡量自然查询覆盖率或翻译准确率。

```sh
python3 tools/sample_lexicons.py
kotlinc app/src/main/java/cn/sanyu/dictionary/Lookup.kt \
  app/src/main/java/cn/sanyu/dictionary/SenseGroups.kt \
  app/src/main/java/cn/sanyu/dictionary/Inflection.kt app/src/main/java/cn/sanyu/dictionary/SearchForms.kt app/src/main/java/cn/sanyu/dictionary/PackedLexicon.kt \
  tools/Benchmark.kt -jvm-target 17 -include-runtime -d build/benchmark.jar
java -Xms32m -Xmx64m -jar build/benchmark.jar build/lexicon/queries.tsv --combined \
  build/lexicon/assets/trilingual.syd
```
