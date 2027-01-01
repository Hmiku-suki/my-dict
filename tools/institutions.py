"""Literal names from verified combinations of kanji names and English institution types."""
import re

# A name must have a known Japanese ending AND an English label of the same type.
TYPES = (
    ('本部|司令部|総本部', 'Headquarters|Staff|Command'),
    ('支局|局|監部|事務所|事務局|庁|室', 'Bureau|Office|Administration|Secretariat|Directorate|Agency'),
    ('航空', 'Airlines|Airways|Aviation'),
    ('測候所', 'Weather Station|Meteorological'),
    ('部会|士会|調査会|総会|懇談会', 'Committee|Council|Meeting|Conference|Society|Assembly|Association'),
    ('通信社', 'News|Press'),
    ('部隊', 'Force|Unit|Troops'),
    ('製薬', 'Pharmaceutical|Pharma'),
    ('辞典|辞書', 'Dictionary|Encyclopedia|Lexicon'),
    ('線', 'line|Railway'),
    ('学会|協会', 'Guild|Foundation|League|Academy|Organization|Research|Institute|Academia|Forum'),
    ('局|部', 'Ministry'),
    ('電機|電工', 'Electric|Electronics'),
    ('県警', 'Prefectural Police'),
    ('短大|大学|大学校|学院', 'University|College|Institute|Academy|School|universities|Polytechnic'),
    ('学校', 'School|College|Institute|Academy|University'),
    ('学会|協会|工業会|議会|連合会', 'Society|Association|Institute|Council|Congress|Federation|Union|Academy|Chamber|Committee|Alliance|Organization'),
    ('研究所|研究院|研修所', 'Institute|Research|Laboratory|Laboratories|Center|College|Academy'),
    ('美術館|博物館|資料館|記念館', 'Museum|Gallery|Art|Memorial'),
    ('図書館', 'Library|Libraries'),
    ('銀行', 'Bank|banking'),
    ('信用金庫|金庫|公庫', 'Bank|Finance|Credit|Corporation'),
    ('保険', 'Insurance'),
    ('連盟|連合|組合|同盟', 'Union|Federation|Alliance|Association|League|Confederation|Congress|Council|Society|Cooperativ'),
    ('機構|機関|公団|公社', 'Agency|Authority|Office|Corp|Board|Society|Organisation|Organization|Association|Institute|Group|Center'),
    ('基金|財団', 'Fund|Foundation|Trust|Endowment'),
    ('会議|委員会', 'Conference|Congress|Council|Commission|Committee|Board|Assembly'),
    ('病院', 'Hospital|Clinic'),
    ('新聞|新聞社', 'newspaper|shinbun|shimbun|News'),
    ('出版社|書店|書房', 'publisher|Publishing|Press|Books'),
    ('少年院', 'Reform School|Juvenile'),
    ('裁判所', 'Court'),
    ('証券', 'Securities'),
    ('電力', 'Electric|Power'),
    ('事業団', 'Corporation|Agency|Association|Organization'),
    ('学部', 'Faculty|Department|School|College'),
    ('株式会社|会社|工業|建設|製作所|商事|産業', 'Ltd|Inc\\.|Corp|Company|Industr|Manufactur|Construction|Co\\.'),
)

TYPE_MATCHES = [(re.compile(f"({ja})$"), re.compile(r"\b(" + en + ")", re.I)) for ja, en in TYPES]
REPLACE = {
    "測候所": "气象站", "総会": "大会", "本部": "总部", "支局": "分局", "辞書": "词典", "辞典": "辞典",
    "部会": "分会", "事務所": "办事处", "事務局": "事务局", "懇談会": "座谈会",
    "通信社": "通讯社", "監察": "监察", "発電": "发电", "検査": "检查",
    "韓国輸出入銀行": "韩国进出口银行", "国際連合": "联合国", "輸出入": "进出口",
    "輸出": "出口", "輸入": "进口", "映画": "电影", "自転車": "自行车", "自動車": "汽车", "自動販売機": "自动售货机",
    "輸送": "运输", "販売": "销售", "計画": "计划", "予防": "预防", "予備": "预备",
    "家族": "家庭", "健康被害": "健康损害", "生涯": "终身", "京大大学院": "京都大学研究生院",
    "連合会": "联合会", "連盟": "联盟", "連合": "联合", "進路": "升学就业", "支払": "支付",
    "細菌": "细菌", "国語": "国语", "文化財": "文物", "戦闘": "战斗", "甘粛": "甘肃",
    "醤油": "酱油", "枠組": "框架", "受給者": "领取者", "厚生年金": "厚生养老金",
    "気候変動": "气候变化", "健康保険組合": "健康保险组织", "看護師": "护士", "真珠": "珍珠",
    "工作機械": "机床", "生命保険": "人寿保险", "国立公園": "国家公园", "司法書士": "司法代书人",
    "亜細亜": "亚洲", "米国": "美国", "台湾": "台湾", "外務": "外交",
    "国際": "国际", "工業高等専門学校": "工业高等专科学校", "高等専門学校": "高等专科学校",
    "高等学校": "高级中学", "短大": "短期大学", "看護": "护理",
    "県警": "县警察本部", "社会福祉": "社会福利", "福祉": "福利", "歯科": "牙科",
    "歯学": "牙科学", "外語": "外国语", "情報": "信息",
    "図書館": "图书馆", "薬学": "药学", "獣医": "兽医",
    "労働": "劳动", "栄養": "营养", "損害保険": "损害保险", "保険": "保险",
    "生活協同組合": "消费者合作社", "協同組合": "合作社", "労働組合": "工会",
    "組合": "联合会", "弁護士": "律师", "児童": "儿童", "農産物": "农产品",
    "経営": "经营", "商工会議所": "工商会", "貿易": "贸易", "産業": "产业",
    "言語": "语言", "翻訳": "翻译", "地図": "地图", "統計": "统计",
    "放送": "广播", "会計": "会计", "財団": "基金会",
    "国連": "联合国", "陸上競技": "田径", "水泳": "游泳", "少年院": "少年管教所",
    "大蔵": "大藏", "裁判所": "法院", "電気": "电气", "窯業": "陶瓷工业",
    "皮膚": "皮肤", "循環器": "心血管", "経済": "经济",
}
CHARS = str.maketrans(dict(pair for pair in """
両两 乗乘 亀龟 亜亚 仏佛 仮假 伝传 価价 児儿 処处 剣剑 剤剂 労劳 勧劝 収收 呉吴 営营
団团 囲围 図图 圧压 塩盐 増增 壌壤 売卖 変变 姫姬 実实 寛宽 対对 専专 巌岩 巻卷 帯带 帰归
庁厅 広广 従从 徳德 徴征 応应 恵惠 悪恶 戦战 戸户 挙举 捜搜 斎斋 曽曾 栄荣 桜樱 検检 楽乐
権权 歩步 歯齿 歴历 毎每 気气 氷冰 沢泽 浄净 浜滨 済济 渉涉 渋涩 満满 瀬濑 焼烧 獣兽 発发
県县 稲稻 穂穗 竜龙 粋粹 糸丝 経经 絵绘 総总 縄绳 繊纤 脳脑 臓脏 舎舍 芸艺 荘庄 蔵藏
薬药 覇霸 覚觉 覧览 観观 訳译 読读 讃赞 豊丰 転转 軽轻 辺边 酔醉 釈释 鉄铁 鉱矿 関关
険险 隠隐 雑杂 霊灵 顕显 験验 黒黑 黙默 齢龄 査查 緑绿 諮咨 録录 準准 産产
""".split()))


def institution(word, english, simplify):
    writing = word.split("【")[0]
    if not re.fullmatch("[一-鿿々]{3,38}", writing):
        return
    if not any(ja.search(writing) and en.search(english) for ja, en in TYPE_MATCHES):
        return
    result = writing
    for ja, zh in REPLACE.items():
        result = result.replace(ja, zh)
    result = re.sub("(.)々", r"\1\1", result)
    return simplify(result.translate(CHARS)).replace("䌹", "絅")
