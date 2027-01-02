# 三语词典 · Android v1.3.0

打开后直接查中文、英文或日文。支持 Android 8.0 及以上版本，不需要账号，界面提供中/英/日三语本地化。搜索栏左侧可选择输入语言（默认自动，支持中文 / 日语 / 英语）；每条译文支持调用系统离线语音朗读（TTS）；支持在其他应用中划词「三语查词」或分享纯文本查词；首页提供可随时清空的本地最近查询。右上角的月亮或太阳按钮可选择「跟随系统」「日间模式」「夜间模式」，切换外观时保留当前搜索词。

[下载 Android 安装包](https://github.com/Hmiku-suki/my-dict/releases/download/v1.3.0/SanYu-v1.3.0.apk) · [v1.3 更新说明](docs/v1.3.md) · [v1.2 更新与校验](docs/v1.2.md) · [查询示例](docs/search-v1.md) · [补译与抽样](docs/p3.md)

**完整词库版**只需一个离线索引。输入「焼き芋」「やきいも」「烤红薯」或「roasted sweet potato」，都能看到同一条中日英释义。查词页按含义展示，数据来源、改动说明与许可在右上角「关于」里。

**固定原库三语覆盖率已达 100.00%**。固定 913,879 个义项已全部补齐中英日三语（剩余待补 0 条）。在 v1.1.0（644,565 条，70.53%）基础上本轮净补齐剩余 269,314 条（含 5 条 P1、160 条 P2 及 269,149 条 P3），累计填补 304,018 个空栏；此前另收的 842,918 组名称和 16 条表达继续可查，均不计入原库分母。详见[统计口径](docs/fixed-core.md)和[逐批记录](docs/p3.md)。

在速览里试试 `mocker` 的「嘲弄者」和「嘲鸫」，或搜索 `LAN`、`electroencephalogram` 和「初夏」。点「全部」可以展开其他含义。补译包含模型辅助结果，个别释义可能不准确。

手机只需安装 APK，词库已内置。从 Git 克隆工程后默认使用自编示例库，完整构建可[下载同版词库或从源数据生成](#运行与修改)。

**v1.0** 增加 300 张三语用法卡，复核了此前的 260 条暂译和存疑记录，另校订 611 条多义记录。仍有 19 条存疑、36 条片名意译。补译包含模型辅助结果，个别词义和用法可能不准。试试「お互い様」「適当」「yomimashita」和「applle」。

完整安装包已带全部词库。整包升级直接安装新版 APK 即可。「关于 → 离线更新词库」可以导入针对当前内置词库签发的 `.sydp` 文件。发布页的词库 ZIP 供开发者使用，无需导入。

## 速览和全部

- 一般查询在「速览」里先看前三条义项，折叠已包含在三语释义里的重复翻译。相同词头和读音只写一次，自编释义附简短用法。中日文字形相同时保留两种语言的标签。带方向的短行只用于词头与输入明确匹配的来源。查不到精确词头和可验证的原形时，前缀建议单独展示。
- 完整词库版的 26 组容易混淆的词另有自编中日对照。试试「手紙」「丈夫」「先生」「勉強」。每种用法都有读音、中文说明、英语对译和中日短例句。对照内容维护在 [contrasts.xml](app/src/main/res/values/contrasts.xml)，只在命中对应写法时出现。
- 点「全部」按合并后的义项浏览。点「展开同义记录」查看同组的完整写法、读音、用法和原词条链接。页面下方可继续加载。点「速览」返回，换词时自动回到速览。两种视图使用同一次离线检索结果。

## 先试几次查询

| 输入 | 预期结果 | 验证什么 |
| --- | --- | --- |
| 辛苦了、お疲れ様でした、check please | 工作问候和餐厅结账 | 日常表达 |
| charge、free、pick up | 分别查看不同语境下的前三条意思 | 多义词和短语动词 |
| バー、リース | 酒吧和横杆，租赁和花环 | 同形外来语 |
| 猫の手も借りたい、井底之蛙 | 查看使用场景和对译 | 日语惯用语、中文成语 |
| break the ice、a piece of cake | 打破僵局、小菜一碟 | 英语习语 |
| 勉強、手紙 | 区分汉字相同的不同含义 | 语境辨义 |
| 泳ぎませんでした、recalculated、yǔ zhòu | 泳ぐ、recalculate、宇宙 | 真实词库的活用、词形、声调 |
| bank | 银行／銀行，河岸／川岸 | 把同一个英文词的不同意思分开 |
| 大丈夫 | 中文的有气节的男子，日语的没事 | 共享汉字保留两个方向的解释 |
| 苹果、蘋果、ping guo、りんご、apple | 同一个水果义项 | 简繁、拼音、假名和英文都能查 |
| 食べました、ate | 吃／eat／食べる | 已收录变形能找到原形 |
| libr | library | 没有精确匹配时提供前缀结果 |
| 未收录的词 | 提示未找到，保留在线入口 | 查不到也不自动联网 |

Android 应用没有申请 INTERNET 权限。首次启动就能离线查词。程序读取 APK 内的词库目录，查词时按需解压所需的几个数据块。手机无需另外存放完整词库副本。制作词库时已从公开数据源批量补译。若命中结果整体缺少某种语言，会显示「补查中文」等提示。点击补查或「在线查词」才会将当前输入交给外部浏览器。点击「原词条与贡献者」可打开对应的原始页面，查询出处和编辑历史。外部站点的可用性取决于当地网络，浏览器可能记录访问历史。返回后可继续离线查词。本版未接入应用内在线 API，也不会自动缓存外部内容。

## 从查词页到本地词库

| 模块 | 位置 | 职责 |
| --- | --- | --- |
| 单页界面 | `MainActivity.kt`、`res/layout/activity_main.xml` | 搜索框、速览、完整列表和外部跳转。完整列表每批 10 个义项 |
| 外观与辨义 | `Appearance.kt`、`QuickView.kt` | 深浅色选择、同形词的两种读法和语言方向 |
| 词形分析 | `Inflection.kt` | 无精确结果时尝试少量原形，再用原词条的词性验证 |
| 查询调度 | `SearchController.kt` | 输入后立即在单个后台线程处理，取消排队中的旧请求，在主线程仅展示最新结果 |
| 检索规则 | `Lookup.kt`、`SenseGroups.kt` | 统一全半角、大小写及部分假名，优先精确匹配，按义项去重 |
| 本地数据 | `LocalDictionary.kt`、`PackedLexicon.kt` | 二分定位索引块，完整保留精确命中。总库无精确结果时在前 64 个匹配编号中优先展示自编词头，至多 5 条 |
| 打开词库 | `DictionaryAsset.kt` | 用系统文件描述符读取 APK 中的指定区间。打开新目录后清理旧版生成的数据库副本 |
| 词库制作 | `data/senses.tsv`、`tools/build_dictionary.py` | 从三语义项和别名构建临时索引，再由 `tools/pack.py` 编译成只读词库 |
| 数据导入 | `tools/build_lexicons.py`、`tools/import_lexicons.py` | 核对快照，按来源导入、核对义项并补译，合并到同一个索引后打包和全量回读校验 |
| 交互说明 | `docs/guide.template.html`、`tools/build_guide.py` | 用同一份词表生成独立 HTML 原型，不需要后端 |

Kotlin 源码在 `app/src/main/java/cn/sanyu/dictionary/`，资源位于 `app/src/main/`。制作词库时，SQLite 用作临时排序和校验工具。以下三张中间表仅用于构建。

- `senses` 每行一个来源记录。自编数据使用义项 ID、中文提示、三种语言及读音。词网复用各语言的副文本字段展示定义。
- `lookup` 将规范化检索词映射到一个或多个义项，使用 `(term, sense)` 作为主键。既支持精确查找，也支持按开头查找。
- `metadata` 记录来源、版本和源文件摘要。总库保留来源快照与独立记录编号，来源与原许可可在首页右上角查阅。

真实词库版可查简繁、数字拼音、无调或带调拼音、假名、部分英语词形及日语活用。片假名统一为平假名。支持罗马音、部分异体字和英语拼写建议。暂不支持任意句子切分。

## 体积与响应速度

使用 Android 系统界面组件、内置 zlib 解压和外部浏览器跳转能力。发布构建开启 R8 和资源压缩。基础词库与索引都随 APK 交付，不需要后台服务、账号或首次联网。

当前 100% 完整离线包中的词库文件为 111,832,390 字节（v1.1.0 为 106,772,999 字节）。词库按 UTF-8 前缀编码，索引和释义分块压缩。内存中保留块目录，解压块缓存的内容预算为 1 MiB。同一次打开查词页期间，最多缓存 32 个查询的结果，其中最多 8 个位置留给重复查询。超过 10 个义项的结果不进入缓存。缓存使用规范化检索词作为键，离开页面销毁时释放，不保存到磁盘。

[百万级词库存储设计和实测结果](docs/storage.md) · [v0.2 的应用架构和历史测试](docs/architecture.md)

## 第三方来源

v1.1 的[检索复核](docs/search-coverage.md)、[名称对照](docs/whole-coverage.md)、[固定原库](docs/fixed-core.md)、[术语核对](docs/terms.md)和 [P3 记录](docs/p3.md)列出来源、核验方法和局限。

v1.0 新增同一义项翻译表、同一实体标题和跨词典短译的对照，依据、局限及再分发说明见 [v1.0 文档](docs/v1.0.md)。

v0.9 结合 JMdict 日英义项编写中文，参考中文维基百科贡献者提供的标题与语言链接，另从中日维基词典翻译表选取直接对译。见[证据及授权](docs/v0.9.md)。

已有部分日中释义来自 [Jitendex](https://jitendex.org/) 对应的[社区中文译本](https://github.com/greyindex/jitendex-yomitan-zh)，按 CC BY-SA 4.0 分发，含模型翻译和模型复核。部分专名取自 [Wikidata](https://www.wikidata.org/) 的 CC0 结构化标签，快照保留实体编号。语言字段齐全并不保证译文正确。参见[取舍规则](docs/v0.8.md)。

真实词库版使用 [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) 社区维护、MDBG 发布的中英数据，以及 James William BREEN 与 Electronic Dictionary Research and Development Group 享有版权的 [JMdict](https://www.edrdg.org/wiki/JMdict-EDICT_Dictionary_Project.html) 日英数据。两份词典经筛选、索引和压缩，分别按照 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 分发。另请参阅 [EDRDG 许可及更新要求](https://www.edrdg.org/edrdg/licence.html)。

[中文维基词典](https://zh.wiktionary.org/)和[日文维基词典](https://ja.wiktionary.org/)的文字由各自贡献者提供，使用 [Kaikki.org](https://kaikki.org/) 的原始 Wiktextract 导出。经过筛选、按义拆分、编索引和压缩，改编包按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 发布。评测语料来源和许可见 [data/eval](data/eval/README.md)。

英文维基词典贡献者的同义项翻译表和日文维基百科贡献者的多语标题链接用于离线交叉核对。相关新增对译按 CC BY-SA 4.0 分发，原始快照、许可和逐条核对办法见 [v0.8 补译记录](docs/v0.8.md)。

WordNet 3.0、Chinese Open Wordnet 1.1 和 Japanese WordNet 2.1 依各自原许可提供。第三方词库与代码许可分开。许可全文、来源链接、改动说明和项目文档在 APK 及独立词库包中均可离线读取。各词包边界和发行注意事项见[授权记录](docs/lexicons.md)。

## 运行与修改

使用 Android Studio 打开项目根目录，准备 JDK 17、Android SDK 36 和 Build Tools 35.0.0。工程包含 Gradle Wrapper。首次构建及 Robolectric 首次测试需要联网获取开发依赖。运行已安装的 APK 不依赖这些服务。上架 Google Play（签名 `.aab`、隐私政策与封闭测试）见 [Google Play 上架指南](docs/google-play.md)和[隐私政策](docs/privacy-policy.md)。

检出 v1.3.0 标签后，可下载同版的[独立词库 ZIP](https://github.com/Hmiku-suki/my-dict/releases/download/v1.3.0/SanYu-v1.3.0-lexicon.zip)，解到 `build/lexicon/` 后跳过第一行。清理根目录 build 后需重新解压。其他版本请执行下面的完整构建命令。若官方滚动版本发生变化，请按[更新流程](docs/lexicons.md)审查，或从同版本原始快照离线重建。

```sh
python3 tools/build_lexicons.py --fetch
./gradlew -PfullLexicon=true :app:assembleRelease :app:bundleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py --full
python3 tools/check_apk.py --full app/build/outputs/bundle/release/app-release.aab
```

只运行自编示例和基础回归测试时可用以下命令。

```sh
./gradlew -PfullLexicon=false :app:assembleDebug :app:assembleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py
```

调试包生成在 `app/build/outputs/apk/debug/app-debug.apk`。精简后的未签名安装包位于 `app/build/outputs/apk/release/app-release-unsigned.apk`（配置 `keystore.properties` 或 `SANYU_KEYSTORE_*` 环境变量后自动输出已签名的 `app-release.apk` 与 Google Play 所需的 `app-release.aab`）。Windows 使用 `gradlew.bat`。调试包仅用于试用。正式发布前请确认应用 ID 与正式发布签名，详见 [Google Play 上架指南](docs/google-play.md)。

修改词表时，使用 UTF-8 和制表符分隔，各行按表头填写。最后的 aliases 可省略，多个别名用竖线分隔。确保一种含义只占一行，保留已有义项的 ID。以下命令使用 Python 3.9 或更高版本，无第三方依赖。

```sh
python3 tools/build_dictionary.py
python3 tools/build_phrases.py
python3 -m unittest discover -s tools
python3 tools/build_guide.py
```

示例版的基础词库和专题词库分别写入 `app/src/main/assets/dictionary.syd`、`app/src/main/assets/phrases.syd`，与源词表一起提交并重新打包。完整构建直接读取两个 TSV 并合入 trilingual.syd，修改后还需重新运行 tools/build_lexicons.py。APK 以 ZIP 存储条目直接读取，文件内部已有按块压缩。交互说明生成在 `build/SanYu.html`，可直接用浏览器打开。更换演示数据规模时请同步更新界面和说明中的示例数量。

## 复现评测与审校包

最新原始词库全部导入后，可使用 JDK 17 和 Kotlin 命令行编译器执行评测。若只有成品词库，前三条自动评测仍可运行。生成含完整卡片和对译证据的审校包需要导入过程生成的 SQLite 中间表。

```sh
kotlinc app/src/main/java/cn/sanyu/dictionary/{Lookup,Inflection,PackedLexicon,SearchForms,SenseGroups}.kt tools/Evaluate.kt -jvm-target 17 -include-runtime -d build/evaluate.jar
java -Xmx128m -jar build/evaluate.jar
```

v0.5 的对照结果及 93 项历史回退保存在 data/eval。第二组查询与主回归集无重合，首轮结果和补词后结果单列统计。审校包输出到 `build/review.zip`，构建时核对历史回退的预期义项编号和原始提示词。

```sh
java -Xmx128m -jar build/evaluate.jar --extra
python3 tools/verify_concepts.py
python3 tools/review_kit.py
```

复测三语各 1,000 条词库内抽样检索的 ID 一致性与速度时，使用相同的 Kotlin 源码和完整词库。以下命令使用 Bash。

```sh
python3 tools/sample_lexicons.py
kotlinc app/src/main/java/cn/sanyu/dictionary/{Lookup,Inflection,PackedLexicon,SearchForms,SenseGroups}.kt tools/Benchmark.kt -jvm-target 17 -include-runtime -d build/benchmark.jar
java -Xmx128m -jar build/benchmark.jar build/lexicon/queries.tsv --combined build/lexicon/assets/trilingual.syd
java -Xmx128m -jar build/benchmark.jar build/lexicon/queries.tsv --pipeline build/lexicon/assets/trilingual.syd
```

## 飞行模式真机测试

测试探针只进入单独的 androidTest 包，主程序无额外测试依赖。用专用测试机，打开飞行模式并关闭 Wi-Fi，解锁屏幕，允许本机 USB 调试。若已安装不同签名的同包名应用，请另用测试机。下面的命令会安装本机编译的调试包和测试包。

```sh
./gradlew -PfullLexicon=true :app:assembleDebug :app:assembleDebugAndroidTest
adb install -r -t app/build/outputs/apk/debug/app-debug.apk
adb install -r -t app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell am instrument -w cn.sanyu.dictionary.test/cn.sanyu.dictionary.OfflineProbe
```

测试要求首次输入“海豚”得到 dolphin，再循环输入 12 个短词、熟语和多义词，共 100 次，逐次检查目标文本。记录 launch_first_us 和 repeated_p95_us，单位为微秒。前者从启动 Activity 测到首查结果即将绘制，不含启动测试进程耗时。后者包含主线程排队和结果视图布局，允许缓存命中。没有测量显示器实际呈现时间。保留设备型号、系统版本、实际安装占用和峰值内存，补做真实冷启动、不同输入序列及升级后首查。

## 更新

滚动数据源的上游版本可能在克隆后发生变化。先运行 `python3 tools/build_lexicons.py --candidate`，核对数据、许可和适用语言，再替换锁文件。两份维基词典的大文件须在各自 rawdata.html 页面核对快照和提取日期，修改候选版本中的 REVIEW 提示后方可入库。词网概念变化时也需复核 data/concepts.tsv。每月及发布前执行，更新通过发布新 APK 交付。用户端不设联网更新要求。
