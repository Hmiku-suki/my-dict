# 固定原库的熟语、搭配和专业术语复核

**601,740 / 913,879 个原义项中英日齐全，覆盖率 65.84%。** 相对[前一次快照](priority-review.md)增加 7,955 个义项，填入 8,014 个空栏。另有 313 处原释校订，不重复计数。旧版另收的 842,918 组专名和 16 条表达继续可查，本轮没有新增义项、专名、索引或联网权限。

| 队列 | 原待补 | 本轮补齐 | 仍待补 |
|---|---:|---:|---:|
| P0 日常口语标签 | 0 | 0 | 0 |
| P1 成语、熟语和歇后语 | 13 | 8 | 5 |
| P2 固定搭配和英文多词表达 | 7,809 | 7,649 | 160 |
| P3 其余义项 | 312,272 | 298 | 311,974 |
| 合计 | 320,094 | 7,955 | 312,139 |

## 原文、异文和校订

[校订表](../data/evidence/core-corrections.tsv)保存原编号、原文指纹、原值、新值、引用和依据。依旧从未改写的原库重建。[补译表](../data/core-completions.tsv.gz)只填空栏，[依据表](../data/evidence/core-sources.tsv.gz)仍保存修改前的释义。仅在两表均匹配且校订证据一致时，才允许校正相应的原释栏。维基词典中文、日文单语条目的解释借用了 pinyin、kana 栏，分别校正 7 和 1 条。双语记录校正 302 条中文、3 条日文。未修改读音、词头、编号、顺序或索引。旧词头里的拼写问题仍可能影响搜索。

- “老海瑞上金殿”按同前句的异文校为“为民请命”。“灰堆烧山药”采用[近似异文](https://github.com/gpsbird/maya/blob/495cdb582114534faf3416cdf58e4c0a6e890b65/data/manually/骂人歇后语.txt#L23)的骂人义，证据弱于其余六条同前句异文，不能断言“混书蛋”的本字。日语“用行舎蔵”对照[《论语·述而》](https://zh.wikisource.org/w/index.php?oldid=12969980)改为受任则出仕、不受任则退隐。
- [仍有冲突的熟语](../data/evidence/core-conflicts.tsv)包括“掉毛的磁鳞”“颈项上插薄扇”“灵前酒壶”“山里红包棕子”和“面目を失う”的第二义。最后一条仅有“罰する”，常用的“丢脸”义已有独立编号。
- P2 补齐 97.95%。例如 live off 的经济义为依靠他人生活，square away 的航海义为调整帆桁顺风航行，stop up 的摄影义为开大光圈。inner ear 的比喻义与解剖义分开，rub out 的“勉强度日”标明旧用法。另核对了医学、地质、航海、工程等词组，部分依据限于构词成分，不能视为完整词组的规范译名。
- [160 条固定搭配待核](phrase-review.tsv)列出未采用的理由，空链接表示未取得可定位的补充资料。after deep 与 homopolar lead 也在构建冲突清单中，已按编号去重。原文有转录错字、人名拼写不明、跨专业错配等情况。没有把占位译文、单纯复述英语词头或机器翻译直接计入覆盖。

## P3 术语库与批量对照

术语库只在开发机上查阅。按同一概念编号连接不同语言的标签，再以原词头匹配，逐个核对原释、词性和领域。一个词头可以产生多条候选，候选不会自动写入词库。

| 对照资料 | 词头与概念候选对 | 采用的义项 |
|---|---:|---:|
| [Human Phenotype Ontology](https://github.com/obophenotype/human-phenotype-ontology/tree/da7af18025241d81952975fb9e465e0aa999eeef/src/translations) | 595 | 261 |
| [JOGMEC 石油・天然ガス用語辞典](https://journal.jogmec.go.jp/oilgas/termsearch/) | 776 | 32 |
| [Unicode CLDR 47 计量单位](https://github.com/unicode-org/cldr/tree/release-47/common/main) | 62 | 5 |

合计 1,433 对，涉及原库 1,418 个待补编号。HPO 要求中日记录均为 OFFICIAL 英文标签翻译、概念编号和英文名一致。JOGMEC 使用条目网址。CLDR 使用单位标识符。shock 的毛发义、cataract 的瀑布义、coma 的彗发义和重量单位 dram 均未套用同名医学或容量术语。HPO 的翻译本身也可能出错，专业词按原义编写，例如 palilalia 译为“同語反復”。

[逐条比对表](term-check.tsv)给出 298 个义项的概念定位、词库与术语表整栏相同的语种及批译一致方向。179 条至少有两种语言与术语表整栏一致，119 条只有一栏一致。其余依据包含对原始词典定义的释读，不能当成多源一致的译文。HPO 和 JOGMEC 用于查证，未把原始术语库放进应用。参见 [HPO 使用说明](https://hpo.jax.org/app/license)和 [Unicode 许可](../data/evidence/Unicode-3.0.txt)。

另查了英文维基百科的跨语种标题。66 条的中文或日文对应页标题与词库栏相同，已在表内标出语种和英文页修订链接。中文先转为简体，语言链接可能随时间更新。标题相同只是一项旁证，例如 family history 在医学病历中指家族病史，不能套用百科默认的谱系学义。

Argos 模型在本地跑英译中、英译日、中译英、日译英，按目标栏全文比较，规范空白和句末句号，保留大小写、符号和数字。P3 有 19 条至少一个方向一致，279 条没有整栏一致的方向。P2 有 815 条至少一个方向一致。翻译引擎对罕见术语、夹有词性或例句的释义常出现误译，原词典和专业资料优先。模型与词库不一致可能是错译，也可能是同义改写。**这些计数不能证明释义准确率。** 另抽出 720 条盲审样本，尚无独立评分。

## 搜索与离线验证

以 Android 应用使用的 Kotlin 检索代码读取打包文件。7,862 个本轮词头中，前三条有完整三语结果的从 616 增至 7,862。7,802 个查询显示了至少一个本轮目标编号，按编号计算有 7,860 / 7,955 进入前三。其余 95 个义项未进入前三，不能用同形词的其他结果替代。另测固定 42,083 次查询，17 次从不完整变为完整，原完整命中没有回退。

离线词包 106,013,645 字节，比上轮多 102,332 字节。固定索引仍为 4,295,875 个键和 5,832,079 条引用。对原库快照重放补译，从 v0.9 独立重建，比对全部字段、元数据和索引。词包不包含模型和开发用比对表。测试在开发机运行，未做真机性能或独立译文准确率测量。

## 复现

常规离线构建只读仓库内的校订、补译、依据和授权文件。以下命令用于开发复核，先用已构建的完整词包和数据库复测本轮查询，输出路径须未被占用。

```sh
git show cc160f0cb011f19f493041465d59c019ae1447ba:data/core-completions.tsv.gz > build/before-terms.tsv.gz
python3 tools/fixed_core.py --since build/before-terms.tsv.gz --queries build/heads.tsv --queue build/remaining.tsv
kotlinc app/src/main/java/cn/sanyu/dictionary/{Lookup,Inflection,PackedLexicon,SearchForms,SenseGroups}.kt tools/SearchCoverage.kt -jvm-target 17 -include-runtime -d build/probe.jar
java -Xmx192m -cp build/probe.jar cn.sanyu.dictionary.SearchCoverage build/lexicon/assets/trilingual.syd build/heads.tsv build/results.tsv
python3 tools/fixed_core.py --since build/before-terms.tsv.gz --report build/results.tsv
python3 -m unittest discover -s tools
```

若需重跑专业术语比对，可在开发机下载以下资料，使用 Bash 执行。JOGMEC 目录实时更新，页面或词条变化时需复核链接，不能据最新页面反推当时的全部候选数。候选扫描基于哪个版本的缺口表就只反映该版本，重现本轮初筛需使用 cc160f0 的缺口表。

```bash
set -e
catalogue=build/catalogue
mkdir -p "$catalogue"
hp=https://raw.githubusercontent.com/obophenotype/human-phenotype-ontology/da7af18025241d81952975fb9e465e0aa999eeef/src/translations
for lang in ja zh; do
  curl -fsSL "$hp/hp-$lang.babelon.tsv" -o "$catalogue/hp-$lang"
done
for lang in ja zh en; do
  curl -fsSL "https://raw.githubusercontent.com/unicode-org/cldr/release-47/common/main/$lang.xml" -o "$catalogue/$lang"
done
for i in {1..19}; do
  curl -fsSL "https://journal.jogmec.go.jp/oilgas/termsearch/index.php?disp_count=100&pageID=$i&order_by=2" -o "$catalogue/jog-g$i"
  sleep 2
done
python3 tools/term_review.py --catalogue "$catalogue" --queue build/remaining.tsv --out build/candidates.tsv
```

另用 CTranslate2 4.9.5 与 SentencePiece 0.2.3 复核已选术语。取 [Argos Translate 模型目录](https://github.com/argosopentech/argospm-index)的中英双向 1.9 和英日双向 1.1 包，解压并将包含 model 及 sentencepiece.model 的目录放在 build/models 下，分别命名为 translate-zh_en-1_9、translate-en_zh-1_9、en_ja、ja_en。执行下列命令。输出后四栏是机器生成的未审建议，只保存在开发机。比对工具以只读方式打开词库，不写入补译。

```sh
python3 tools/term_review.py --catalogue build/catalogue --models build/models --out build/term-review.tsv
```
