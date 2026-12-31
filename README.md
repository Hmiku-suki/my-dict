# 三语词典 · Android v0.4

打开后直接查中文、英文或日文。支持 Android 8.0 及以上版本，不需要账号。查词结果按来源和含义分卡，已有读音以文字显示。缺少可靠对译时仅展示来源提供的语言。

**真实词库版**内置 501,877 条外部数据记录和 50 个自编三语义项。外部词包合计 35.78 MB，包含 22,800 个有中英日三种词头的词网概念候选。查「海豚」「dolphin」「ドルフィン」可以找到同一动物概念。候选仍需审校，部分释义仅有英语。

**从 Git 克隆的工程**不含第三方数据快照。仅构建源代码时使用 50 个自编义项。正式词库需要先制作或导入词包，再使用 `-PfullLexicon=true` 构建。详见[词库来源、许可、离线构建和后续优化流程](docs/lexicons.md)。

## 先试几次查询

| 输入 | 预期结果 | 验证什么 |
| --- | --- | --- |
| bank | 银行／銀行，河岸／川岸 | 把同一个英文词的不同意思分开 |
| 大丈夫 | 中文的有气节的男子，日语的没事 | 共享汉字保留两个方向的解释 |
| 苹果、蘋果、ping guo、りんご、apple | 同一个水果义项 | 简繁、拼音、假名和英文都能查 |
| 食べました、ate | 吃／eat／食べる | 已收录变形能找到原形 |
| libr | library | 没有精确匹配时提供前缀结果 |
| 未收录的词 | 提示未找到，保留在线入口 | 查不到也不自动联网 |

Android 应用没有申请 INTERNET 权限。首次启动就能离线查词。程序读取 APK 内的词库目录，查词时按需解压所需的几个数据块。手机无需另外存放完整词库副本。点「查维基词典」才会把当前查询交给外部浏览器，打开中文版维基词典搜索。外部站点的可用性取决于当地网络，浏览器可能记录访问历史。返回后可继续离线查词。本版未接入应用内在线 API，也不会自动缓存外部内容。

## 从查词页到本地词库

| 模块 | 位置 | 职责 |
| --- | --- | --- |
| 单页界面 | `MainActivity.kt`、`res/layout/activity_main.xml` | 搜索框、清空、示例和外部跳转。每批显示 10 个义项，长列表可继续展开 |
| 查询调度 | `SearchController.kt` | 输入后立即在单个后台线程处理，取消排队中的旧请求，在主线程仅展示最新结果 |
| 检索规则 | `Lookup.kt` | 统一全半角、大小写及部分假名，优先精确匹配，按义项去重 |
| 本地数据 | `LocalDictionary.kt`、`PackedLexicon.kt` | 二分定位索引块，完整保留精确命中。无精确结果时按顺序取前 5 个不同的前缀义项 |
| 打开词库 | `DictionaryAsset.kt` | 用系统文件描述符读取 APK 中的指定区间。打开新目录后清理旧版生成的数据库副本 |
| 词库制作 | `data/senses.tsv`、`tools/build_dictionary.py` | 从三语义项和别名构建临时索引，再由 `tools/pack.py` 编译成只读词库 |
| 数据导入 | `tools/build_lexicons.py`、`tools/import_lexicons.py` | 核对快照，按来源拆分、建索引、打包和全量回读校验 |
| 交互说明 | `docs/guide.template.html`、`tools/build_guide.py` | 用同一份词表生成独立 HTML 原型，不需要后端 |

Kotlin 源码在 `app/src/main/java/cn/sanyu/dictionary/`，资源位于 `app/src/main/`。制作词库时，SQLite 用作临时排序和校验工具。以下三张中间表仅用于构建。

- `senses` 每行一个来源记录。自编数据使用义项 ID、中文提示、三种语言及读音。词网复用各语言的副文本字段展示定义。
- `lookup` 将规范化检索词映射到一个或多个义项，使用 `(term, sense)` 作为主键。既支持精确查找，也支持按开头查找。
- `metadata` 记录来源、版本和源文件摘要。第三方包分别记录来源快照，来源与原许可可在首页右上角查阅。

真实词库版可查简繁、数字或无调拼音、假名、部分英语不规则词形以及部分英文释义。片假名统一为平假名。通用日语活用还原、完整模糊纠错及应用内词包管理尚未实现。

## 体积与响应速度

使用 Android 系统界面组件、内置 zlib 解压和外部浏览器跳转能力。发布构建开启 R8 和资源压缩。基础词库与索引都随 APK 交付，不需要后台服务、账号或首次联网。

词库按 UTF-8 前缀编码，索引和释义分块压缩。内存中保留块目录，解压块缓存的内容预算为 1 MiB。同一次打开查词页期间，最多缓存 32 个查询的结果。超过 10 个义项的结果不进入缓存。缓存使用规范化检索词作为键，离开页面销毁时释放，不保存到磁盘。

[百万级词库存储设计和实测结果](docs/storage.md) · [v0.2 的应用架构和历史测试](docs/architecture.md)

## 第三方来源

真实词库版使用 [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) 社区维护、MDBG 发布的中英数据，以及 James William BREEN 与 Electronic Dictionary Research and Development Group 享有版权的 [JMdict](https://www.edrdg.org/wiki/JMdict-EDICT_Dictionary_Project.html) 日英数据。两份词典经筛选、索引和压缩，分别按照 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 分发。另请参阅 [EDRDG 许可及更新要求](https://www.edrdg.org/edrdg/licence.html)。

WordNet 3.0、Chinese Open Wordnet 1.1 和 Japanese WordNet 2.1 依各自原许可提供。第三方词库与代码许可分开。许可全文、来源链接、改动说明和项目文档在 APK 及独立词库包中均可离线读取。各词包边界和发行注意事项见[授权记录](docs/lexicons.md)。

## 运行与修改

使用 Android Studio 打开项目根目录，准备 JDK 17、Android SDK 35 和 Build Tools 35.0.0。工程包含 Gradle Wrapper。首次构建及 Robolectric 首次测试需要联网获取开发依赖。运行已安装的 APK 不依赖这些服务。

如有独立词库 ZIP，解到 `build/lexicon/` 后跳过第一行。若官方滚动版本发生变化，请按[更新流程](docs/lexicons.md)审查，或从同版本原始快照离线重建。

```sh
python3 tools/build_lexicons.py --fetch
./gradlew -PfullLexicon=true :app:assembleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py --full
```

只运行自编示例和基础回归测试时可用以下命令。

```sh
./gradlew -PfullLexicon=false :app:assembleDebug :app:assembleRelease :app:testDebugUnitTest :app:testReleaseUnitTest
python3 tools/check_apk.py
```

调试包生成在 `app/build/outputs/apk/debug/app-debug.apk`。精简后的未签名安装包位于 `app/build/outputs/apk/release/app-release-unsigned.apk`。Windows 使用 `gradlew.bat`。调试包仅用于试用。正式发布前请更换应用 ID、使用自己的发布签名并按目标商店要求重新检查 SDK 版本。

修改词表时，使用 UTF-8 和制表符分隔，各行按表头填写。最后的 aliases 可省略，多个别名用竖线分隔。确保一种含义只占一行，保留已有义项的 ID。以下命令使用 Python 3.9 或更高版本，无第三方依赖。

```sh
python3 tools/build_dictionary.py
python3 tools/test_dictionary.py
python3 tools/test_imports.py
python3 tools/build_guide.py
```

新词库写入 `app/src/main/assets/dictionary.syd`，与源词表一起提交并重新打包。APK 将该文件作为 ZIP 的存储条目直接读取，文件内部已有按块压缩。交互说明生成在 `build/SanYu.html`，可直接用浏览器打开。更换演示数据规模时请同步更新界面和说明中的示例数量。
