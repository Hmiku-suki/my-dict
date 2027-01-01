# 三语术语和地名对照

“术语对照”和“地名对照”提供同一实体的中、英、日文名称，适合从一个完整名称反查另外两个。比如用“隐函数定理”、`Implicit function theorem` 或“陰函数定理”查询，三条路径都指向 [Q848375](https://www.wikidata.org/wiki/Q848375)。不同语言的百科条目可能存在范围、译名和地区习惯差异。这里保留标题作为参考，未逐条人工审定，也不据此推断发音、例句或医学建议。

## 如何选词

1. [读取器](../tools/web_terms.py)从同一日文页面读取 Wikidata 实体编号、中文和英文跨语言链接。跳过消歧页和重定向页。补充层只取三个正式标题，不把别名当成译词或搜索入口。
2. [筛选器](../tools/terms_v1.py)要求中文标题为汉字，日文标题至少有一个汉字，英文标题包含拉丁字母。含括号、数字、列表标记等的候选直接跳过，保留原有的限定词，不截取标题片段。中文用项目现有的 CC-CEDICT 确定性简化表，并将“餘”转为“余”。如字形变化，原题也可检索。
3. 术语要求中、日文有相应类别的词尾，例如“定理”和“定理”、“炎”和“炎”、“系统”和“システム”。英文复合词要求首字符以外的字母为小写，单词须符合学科、医学等常见词尾。地名还需匹配英文类别词，例如 `International Airport` 对应“国际机场”和“国際空港”。对人名、作品、音译和其他低信息量标题采用保守筛选。抽查发现的同名作品、虚构地名或指代范围不符的实体另按编号排除。词尾规则只用于筛选，三个名称都来自原始链接。
4. 全部标题按应用的[检索规则](../tools/build_dictionary.py)归一化。同一编号多次出现、任一键对应多个实体、命中旧索引或与已有完整显示词相同，都会整组舍弃。原词库的精确检索结果与顺序保持不变。原题与简体、中文与日文有时共用同一个检索键，因此不能用键数推算条数。
5. 余下记录按实体数字编号升序追加，编号形如 `term:Q17704`。每条记录占一个义项，三种语言都能检索到该编号。无可靠来源的注音字段留空。统计按 `added` 和 `by_kind` 计条，`keys` 和 `postings` 分别记录新检索键数和对应关系数。

## 复建与核查

使用 [sources.lock.json](../data/sources.lock.json) 锁定的 2026-12-01 日文维基百科 `page`、`page_props`、`langlinks` 和 `redirect` 四个压缩快照。将 `folder` 指向快照目录。完成校订、检索关联和表达卡片插入后，由构建程序在同一数据库连接上执行以下代码。调用方负责事务。

```python
import terms_v1
import web_terms

with db:
    stats = terms_v1.apply(db, web_terms.entities(folder))
```

可从仓库根目录运行 `python3 tools/test_terms_v1.py`。测试涵盖三向检索、简繁共存、跨实体冲突、旧记录保护、重复运行和事务回滚。构建统计以完整流程为准，先加入的记录可能占用某些检索键。

## 来源和许可

- [日文](https://ja.wikipedia.org/)、[中文](https://zh.wikipedia.org/)和[英文](https://en.wikipedia.org/)维基百科贡献者。选取 [Wikimedia Dumps 20261201](https://dumps.wikimedia.org/jawiki/20261201/) 提供的页面标题与跨语言链接，经过筛选、去重、部分简化和三语编排。按实体编号访问 [Wikidata](https://www.wikidata.org/wiki/Q17704) 的各语言条目及编辑历史。新增对照按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 分发。
- [Wikidata 贡献者](https://www.wikidata.org/wiki/Wikidata:Licensing)的结构化实体编号按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 提供。
- 繁简对应取自项目已有的 [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) 词库，沿用其 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 许可和随包署名。代码的 MIT 许可不覆盖词库。
