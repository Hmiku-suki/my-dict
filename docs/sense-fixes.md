# v1.0 释义复核记录

本轮由模型对照原义项和公开资料完成，尚未经过独立人工审校。改动条数不能换算为释义准确率。独立抽样按[评审说明](sense-review.md)另行计分。

## 复核范围

[修订表](../data/sense-fixes-v1.tsv)覆盖 v0.9 的 242 条暂译和 18 条存疑记录。另从日文写法相同、旧中文相同的记录中，按英文、词性、领域和用法区分了 382 组中的 611 个义项。两批 ID 无交集。共改写 871 条中文，其中 20 条同时校正英文。

| 方法 | 条数 | 依据与限制 |
| --- | ---: | --- |
| official | 3 | 官方资料能确认相应机构、队伍或勋章的英文名称。中文由项目整理 |
| wikidata | 184 | 182 条电影名和 2 条术语采用同一实体的中文标签或别名，保留修订号。地区译名可能不同 |
| article | 2 | 按中日英页面共用的实体号确认鱼种和佛典部名 |
| context | 9 | 依日文词形、同条其他义项或领域信息改译 |
| description | 7 | 只描述可确定的类别、原文名或用途，不推定中文商品名或标准名 |
| literal | 36 | 未确认通行译名，给出片名意译并在释义中标明 |
| pending | 19 | 11 个片名的具体作品或版本、8 个术语或专名仍有疑点，保留「存疑」 |
| contrast | 611 | 依锁定版 JMdict 的独立义项与用法标签细分 |

片名共 229 条。例见 [My Cousin Vinny 的实体修订版](https://www.wikidata.org/wiki/Special:PermanentLink/2587964540)，可查到「我的表兄维尼」这一别名。电影名只在日英片名、作品信息可相互印证时采用相关标签或别名，必要时转为简体。片名相似仍可能是不同作品，《罗密欧与朱丽叶》的两个记录都保留了版本疑问。

复核发现，有些错误来自英文原释。例如「国緊隊」指国际紧急援助队，JICA 是派遣机构。「小児恐怖症」是对儿童的恐惧，原英译 pediophobia 易与人偶恐惧症混淆。另有些错误源自匹配时漏看领域标签。「バンク」在航空语境中指倾斜转弯，「バッター」在烹饪语境中指面糊。旧反查中的「银行」「击球手」只从对应的错误义项上移除。

## 查证路径与使用范围

- `JICA` 对照国际协力机构的[日文页](https://www.jica.go.jp/activities/schemes/jdr/index.html)和[英文页](https://www.jica.go.jp/english/activities/schemes/jdr/index.html)。
- `CAO` 对照日本内阁府[旭日章日英对照](https://www8.cao.go.jp/shokun/shurui-juyotaisho-kunsho/kyokujitsusho.html)和[英文勋章名录](https://www8.cao.go.jp/shokun/en/orders-of-the-rising-sun.html)。
- `OHCHR` 核对[联合国人权事务委员会](https://www.ohchr.org/en/treaty-bodies/ccpr)的职能和英文名。上述官网只用于核实事实和名称，未打包网页正文。
- `Q编号@修订号` 指 [Wikidata](https://www.wikidata.org/) 实体，按修订号访问 `https://www.wikidata.org/wiki/Special:PermanentLink/修订号`。结构化标签、别名和实体关系采用 [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing)。在描述类记录中，实体可用来核对矿物类别、药物或人名，不能据此认定相关商品有正式中文名。
- 不带修订号的 `Q编号` 对应 2026-12-01 [日文](https://dumps.wikimedia.org/jawiki/20261201/)与[中文](https://dumps.wikimedia.org/zhwiki/20261201/)维基百科快照中的实体关联。页面标题归各语言维基百科贡献者所有。部分编号指向被排除的旧释，例如 Q11384 对应广域网。
- `jm:词条号:义项号` 对应本项目锁定的 JMdict 数据，版权归 James William BREEN 和 EDRDG 所有。参见[来源与许可](v0.9.md)。本次修订的词库内容继续按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 分发。项目对原释的修订不代表来源方认可。

## 构建与复查

[构建模块](../tools/sense_fixes.py)在 v0.9 补译结束后运行一次，构建和查词均无需联网访问上述证据。每一行保留义项 ID、旧字段指纹、新中文、可选新英文、方法、证据、理由和退役的中文反查词。英文列的 `-` 表示沿用原文。指纹按 `label, zh, pinyin, en, ipa, ja, kana` 顺序用零字节连接 UTF-8 字段，取 SHA-256 的前 24 个十六进制字符。任何 ID 缺失、字段变化或旧待核清单不匹配均会在写入前报错。

更新时只移除该条明确记录的旧中文反查和更正前独有的英文反查，保留日文写法、读音和其他义项。新增反查只使用尚未命中的词头，片名意译、存疑项和描述性释义不生成中文反查。在 v0.9 基线上单独应用本表，移除 97 个错误关联，增加 268 个反查关联。

运行 `python3 -m unittest discover -s tools -p 'test_sense_fixes.py'` 检查覆盖范围、指纹漂移、专业词回归、别名隔离和回滚。后续应优先查证表中 `pending` 项，再按发行版本复核 `literal` 片名。获得可靠证据后更新理由和方法，重新核对反查与旧版差异。
