# 字幕高频查询评测集

本目录的三个主 TSV 仅用于开发评测，不打包到 Android。每行第一列为独立语料中的查询，第二列为本项目用模型编写的目标义提示，竖线表示可用的匹配词。中文输入核对英文释义，日语、英语输入核对中文释义。提示词未通过双人审校，仅供自动筛查。

## 来源与许可证

词频表来自 [Hermit Dave 和 FrequencyWords 贡献者](https://github.com/hermitdave/FrequencyWords)，基于 OPUS OpenSubtitles 语料。[来源许可说明](https://github.com/hermitdave/FrequencyWords/blob/master/README.md)将数据置于 CC BY-SA 4.0。三个主 TSV 经筛选、规范化去重、选取前 1,000 项和添加提示词，按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 提供，保留原作者署名，不提供担保。此目录的数据不适用代码的 MIT 许可证。

| 输入语种 | 上游与本地文件名 | SHA-256 |
| --- | --- | --- |
| 中文 | [2018 · zh_cn.freq](https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/zh_cn/zh_cn_50k.txt) | 25599e00347b893e55c3058a748819b3fe19403291cd12f7c03af128e7f3fe45 |
| 英语 | [2018 · en.freq](https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2018/en/en_50k.txt) | 5351ff405b1126ef555791dd4d9798a48e3e9a501a9fc481a9da957752cfb458 |
| 日语 | [2016 · ja16.freq](https://raw.githubusercontent.com/hermitdave/FrequencyWords/master/content/2016/ja/ja_50k.txt) | 6f734851c4881295d66947e09987ccb17010bb71cd9df7b6e326870c847508d6 |

使用上表文件名把原表放入 build/sources 后，运行 `python3 tools/eval_queries.py` 即可重新抽样、比对词序并打印源摘要。中文保留汉字，排除三条异常字符。英文保留字母和内部撇号，排除一批字幕切词碎片。日文保留汉字与假名组合，排除单字符和两字符纯平假名。筛选规则写在脚本中。人名、外来语和部分截断词干仍然保留。

## 评测边界

本集从外部频率表取词，不从 App 词库反向采样。开发中也曾使用词频排序候选，并根据漏查补充词干处理和口语词条。因此它适合作为固定回归集。正式验收须另取新样本，覆盖新闻、会话、科技和成语等其他场景。自动提示可能漏记同义释义，也可能命中无关片段，不能直接套用作翻译准确率。


## 中译日专项

zh-ja.tsv 从 zh.tsv 的第 5 行起每隔 10 行取 1 行，共 100 条，保留简繁重复项。其日语提示由模型单独编写，按相同来源及许可提供。检查前三条中带有中日两个字段的卡片，排除维基词典中反方向释义，匹配日语提示。日译中检查使用 ja.tsv 的全部 1,000 条中文提示。此项不依靠英文对译，仍可能受短字符串碰巧相同、同形词、词形和同义词影响。
