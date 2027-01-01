"""Conservative, title-only additions from the locked jawiki language links."""
from collections import Counter
import re

from bridge import Simplify
from build_dictionary import normalize


ZH = re.compile("[一-鿿]{2,16}")
JA = re.compile("[一-鿿々ぁ-ヺー]{2,26}")
EN = re.compile("[A-Za-z]+(?:[- '’][A-Za-z]+)*")
QID = re.compile("Q[1-9][0-9]*")
SKIP = re.compile("列表|清单|年表|一覧|年代|纪年|消歧|曖昧|作品|专辑|歌曲|动漫|漫画|电视剧|"
                  "系列|映画|テレビ|ゲーム|アニメ|ドラマ|アルバム|選手|代表队|车站|駅$|大学$|"
                  "同位素|同位体|事件|事故|风波|战役|戦い|家族|区域$|广场$|刑场$|射击场$|坟场$|危机$|[年月日]$|^第[一二三四五六七八九十]|古墓群$|大冒险|博士岛|自杀岛|海兽之岛")
SKIP_EN = re.compile(r"\b(list|lists|outline|history|chronology|timeline|disambiguation|"
                     r"episode|album|movie|film|song|game|series|season|fictional|anime|manga|"
                     r"award|election|championship|incident|disaster|accident|scandal|station|"
                     r"team|isotopes|people|submarine|battleship|destroyer|cruiser|and|or|in|regency|weapons?|warfare)\b", re.I)


# Reject romanized single names and permit single words only with an
# English technical suffix. For example, 子 alone can end a person's name.
TECHNICAL = re.compile(r"[A-Za-z][a-z]+(?:ology|ics|ism|isation|ization|graphy|metry|"
                       r"therapy|itis|osis|opathy|emia|phobia|philia|hedron|genesis|lysis)")


# Spot checks: fictional places, works named after places, a monument,
# and a general medical topic linked to a particular treatment.
EXCLUDED = {
    "Q1182685", "Q883661",
    "Q445800", "Q608761", "Q700949", "Q838798", "Q844977", "Q1215553", "Q2084374",
    "Q2440904", "Q7939615", "Q11612780", "Q15733151", "Q85979990", "Q99964768", "Q106093842",
}


def endings(pairs):
    """Match paired classifiers. Never generate translations from these rules."""
    return [(tuple(zh.split("|")), tuple(ja.split("|"))) for zh, ja in pairs]


# Only common-noun shaped English titles enter this group. Both CJK terms
# must also end in corresponding lexical classes.
TERMS = endings([
    ("学|学科|科学", "学|科学"), ("学说|假说|假设|说", "説|仮説"),
    ("理论|论|原理|公理|定理|推论|悖论", "論|原理|公理|定理|系|パラドックス"),
    ("定律|法则|规则|原则|律", "則|律|原理"), ("效应|效果", "効果|作用"),
    ("数|值|常量|常数", "数|値|定数"), ("方程|方程式|公式|式|等式", "式|公式"),
    ("图|图形|形|体", "図|形|体|グラフ"), ("空间|时间|区间|期间", "空間|時間|区間|期間"),
    ("矩阵|数列|序列|级数", "行列|列|級数"), ("集|集合", "集合"),
    ("群|环|域|场", "群|環|体|域|場"), ("向量|矢量", "ベクトル"),
    ("性|性质", "性|性質"), ("量|率|度|力|能量", "量|率|度|力|エネルギー"),
    ("分布|变换|变换式|转换", "分布|変換"), ("问题|猜想|命题", "問題|予想|命題"),
    ("方法|法|方式|算法", "法|方式|アルゴリズム"), ("模型|模式", "模型|モデル|型"),
    ("编码|代码|码|符号", "符号|コード|符号化|記号"), ("数据|资料", "データ|情報|資料"),
    ("系统|体系|系统架构|制度", "系|体系|システム|制度"), ("网络|网路|网", "ネットワーク|網"),
    ("协议|协定|条约", "協定|規約|条約|プロトコル"), ("程序|软件", "プログラム|ソフトウェア"),
    ("机|器|仪|仪器|装置|设备|机械", "機|器|計|装置|機器|設備|機械|センサー"),
    ("工程|技术|工艺|术", "工学|技術|術|工法"), ("电路|回路|线路", "回路|線路"),
    ("结构|构造|架构", "構造|組織|構成"), ("材料|物质|物", "材料|質|物"),
    ("作用|反应|过程|现象", "作用|反応|過程|現象"), ("分析|解析", "解析|分析"),
    ("实验|试验|检验|检查|测试", "実験|試験|検査|検定|テスト"),
    ("化|化学", "化|化学"), ("酸|酸盐|盐|碱", "酸|酸塩|塩|塩基"),
    ("化合物|化物|氧化物", "化合物|化物"), ("酶", "酵素|ゼ|ーゼ"),
    ("粒子|电子|分子|原子|因子|离子|量子", "粒子|電子|分子|原子|因子|イオン|量子"),
    ("波|射线|光线|放射", "波|線|放射"), ("星|星系|星团|星云", "星|銀河|星団|星雲"),
    ("气候|气候带|气候区", "気候|気候帯|気候区"), ("岩|矿物|岩石", "岩|鉱物|岩石"),
    ("病|症|症候群|综合征|综合症|疾病|症状|障碍|疾患", "病|症|症候群|疾患|症状|障害"),
    ("炎|癌|瘤|感染|出血|损伤|骨折", "炎|癌|がん|腫|感染|出血|損傷|骨折"),
    ("药|药物|剂|疫苗", "薬|薬物|剤|ワクチン"), ("治疗|疗法|手术", "治療|療法|手術"),
    ("细胞|组织|蛋白|蛋白质|抗体|基因", "細胞|組織|タンパク質|蛋白質|抗体|遺伝子"),
    ("神经|动脉|静脉|肌|韧带|关节|骨|腺|膜", "神経|動脈|静脈|筋|靭帯|関節|骨|腺|膜"),
    ("病毒|细菌|真菌|菌", "ウイルス|細菌|菌"), ("生物|动物|植物", "生物|動物|植物"),
    ("逻辑|逻辑学", "論理|論理学"), ("引理|公设", "補題|公準"),
    ("距离|极限|边界|曲线|曲面", "距離|極限|境界|曲線|曲面"),
    ("算子|运算符|操作符", "作用素|演算子"), ("映射|射影|投影", "写像|射影|投影"),
    ("循环|周期", "循環|周期|サイクル"), ("轨道|轨迹", "軌道|軌跡"),
    ("晶体|结晶|键|合成|重排", "結晶|結合|合成|転位"),
    ("电池|电容|电阻|电压|电流", "電池|容量|抵抗|電圧|電流"),
    ("设计|开发|规划|编程", "設計|開発|計画|プログラミング"),
    ("控制|调节|调控|调制|调整", "制御|調節|変調|調整"),
    ("接收|传输|通信|通讯", "受信|伝送|通信"),
    ("运算|计算|计算机", "演算|計算|コンピュータ"), ("存储器|内存|记忆体", "記憶装置|メモリ"),
    ("电力|能源|发电", "電力|エネルギー|発電"), ("元素|成分|成份", "元素|成分"),
    ("语音|发音|辅音|元音", "発音|子音|母音"), ("错觉|错视", "錯覚|錯視"),
    ("镜|显微镜|望远镜", "鏡|顕微鏡|望遠鏡"), ("医学|医疗|卫生", "医学|医療|衛生"),
    ("影像|成像|摄影", "撮影|画像|写真"), ("疾病|失调|缺乏症", "疾患|障害|欠乏症"),
    ("肌肉|肌群|脊髓|沟|皮层", "筋|筋群|脊髄|溝|皮質"),
    ("色素|激素|荷尔蒙|毒素|激素类", "色素|ホルモン|毒素"),
    ("主义|思想|思潮", "主義|思想|イズム"), ("宗教|教派|教", "宗教|教派|教"),
    ("权|权利|自由", "権|権利|自由"), ("政策|法规|法律|条例", "政策|規則|法律|条例|法"),
    ("经济|市场|贸易|经济学|金融", "経済|市場|貿易|経済学|金融"),
    ("保险|税|税收|税制", "保険|税|税制"), ("管理|经营|生产", "管理|経営|生産"),
    ("运动|活动|行动|革命|改革", "運動|活動|行動|革命|改革"),
    ("社会|文化|文明|时代|时期", "社会|文化|文明|時代|時期"),
    ("教育|学习|研究|课程", "教育|学習|研究|課程"), ("音乐|艺术|美术|绘画", "音楽|芸術|美術|絵画"),
    ("语言|方言|语|语系|语族|语支", "言語|方言|語|語族|語派|語群"),
    ("文字|字母|字母表", "文字|字母|アルファベット"), ("语法|文法|词|音", "文法|法|詞|語|音"),
    ("饮食|菜|菜系|料理", "料理|食|食文化"), ("饮料|食品|食物", "飲料|食品|食物"),
    ("神话|传说|信仰", "神話|伝説|信仰"), ("伦理|道德|价值观", "倫理|道徳|価値観"),
    ("民主|民主制|民主政体", "民主主義|民主制"), ("福利|保障|援助", "福祉|保障|援助"),
    ("发展|增长|成长", "開発|発展|成長"), ("建筑|建筑风格", "建築|建築様式"),
    ("历|历法", "暦|暦法"), ("文学|诗歌", "文学|詩"), ("心理|意识|认知", "心理|意識|認知"),
])

# Place names may have title-case English. Require a third, independent
# classifier in English. Omit minor administrative divisions and stops.
PLACES = [
    ("山|山峰|山脉|山地|峰", "山|岳|山脈|山地|峰", "mount|mountain|mountains|range|peak|volcano"),
    ("湖|水库", "湖|貯水池", "lake|reservoir"), ("河|江", "川|河|江", "river"),
    ("岛|岛屿|群岛", "島|諸島|群島|列島", "island|islands|archipelago"),
    ("半岛", "半島", "peninsula"), ("海峡", "海峡", "strait|straits|channel"),
    ("海|洋|湾", "海|洋|湾", "sea|ocean|bay|gulf"), ("冰川", "氷河", "glacier"),
    ("沙漠|高原|平原|盆地|峡谷|山谷", "砂漠|高原|平原|盆地|峡谷|渓谷", "desert|plateau|plain|basin|canyon|valley"),
    ("国家公园|国立公园", "国立公園", "national park"),
    ("国家图书馆|国立图书馆", "国立図書館", "national library"),
    ("植物园|动物园", "植物園|動物園", "botanical gardens?|zoo"),
    ("大桥|桥", "橋", "bridge"), ("瀑布", "滝", "falls|waterfall"),
    ("国际机场", "国際空港", "international airport"),
    ("博物馆|美术馆", "博物館|美術館", "museum|gallery"),
]
LANDMARKS = [(tuple(z.split("|")), tuple(j.split("|")), re.compile(r"\b(?:" + e + r")\b", re.I))
             for z, j, e in PLACES]


def classify(zh, en, ja):
    if (not ZH.fullmatch(zh) or not JA.fullmatch(ja) or not re.search("[一-鿿]", ja)
            or not 3 <= len(en) <= 56 or not EN.fullmatch(en)
            or SKIP.search(zh) or SKIP.search(ja) or SKIP_EN.search(en)):
        return
    for z, j, english in LANDMARKS:
        if (zh.endswith(z) and ja.endswith(j) and english.search(en)
                and not en.startswith(("The ", "A ", "An ")) and re.search("[A-Z]", en[1:])):
            return "地名对照"
    if (" " in en and en[1:].islower() or TECHNICAL.fullmatch(en)) and len(zh) >= 3 and len(ja) >= 3:
        if any(zh.endswith(z) and ja.endswith(j) for z, j in TERMS):
            return "术语对照"


def candidates(db, entities):
    """Reject the whole group on any collision, including across languages."""
    simplify = Simplify(db)
    counts, ids = Counter(), Counter()
    choices = []
    for qid, original, en, ja, _ in entities:
        if not QID.fullmatch(qid):
            continue
        zh = simplify(original).replace("餘", "余")
        ids[qid] += 1
        keys = sorted({normalize(s) for s in (original, zh, en, ja)})
        counts.update(keys)
        label = classify(zh, en, ja)
        if label and qid not in EXCLUDED and ZH.fullmatch(original):
            choices.append((qid, label, zh, en, ja, keys))
    # Some bilingual translations are display-only, e.g. a Chinese gloss
    # on a record whose sole lookup key is English. Reserve whole fields too.
    displayed = {s for _, _, zh, en, ja, keys in choices for s in (zh, en.lower(), ja, *keys)}
    for zh, en, ja in db.execute("SELECT zh, lower(en), ja FROM senses"):
        for field in (zh, en, ja):
            if field in displayed:
                counts[normalize(field)] += 1
    for qid, label, zh, en, ja, keys in sorted(choices, key=lambda r: int(r[0][1:])):
        if ids[qid] != 1 or any(counts[key] != 1 for key in keys):
            continue
        if db.execute("SELECT 1 FROM senses WHERE id=?", ("term:" + qid,)).fetchone():
            continue
        if any(db.execute("SELECT 1 FROM lookup WHERE term=?", (key,)).fetchone() for key in keys):
            continue
        yield ("term:" + qid, label, zh, "", en, "", ja, ""), keys


def apply(db, entities_iter):
    """Append whole three-way title sets. The caller owns the transaction."""
    counts = Counter()
    postings = []
    for row, keys in candidates(db, entities_iter):
        n = db.execute("INSERT INTO senses(id,label,zh,pinyin,en,ipa,ja,kana) VALUES(?,?,?,?,?,?,?,?)",
                       row).lastrowid
        counts[row[1]] += 1
        postings.extend((key, n) for key in keys)
    db.executemany("INSERT INTO lookup VALUES(?,?)", sorted(postings))
    return {"added": sum(counts.values()), "by_kind": dict(counts),
            "keys": len(postings), "postings": len(postings)}
