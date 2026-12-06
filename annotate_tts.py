#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""听书专用内联注音：[[字词|pin1 yin2 ...]]
   规则来源: prompt.md
   v4：v3 基础上叠加 mozillazg/phrase-pinyin-data 大词表(41.3万条)系统性覆盖，
      小说专属词典后加载保证优先级。
"""
import os
import re
import sys
import logging
import jieba
import jieba.posseg as pseg
import decide_pinyin
from pypinyin import pinyin, Style, load_phrases_dict, load_single_dict

jieba.setLogLevel(logging.ERROR)

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
SYL = re.compile(r"^[a-z]+[1-5]$")
MAX_WORD = 24
LARGE_DICT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "large_pinyin_digits.tsv")

# ---- 0. 轻声词表（外部规则库甄别吸收）----
# 来源 MeloTTS melo/text/tone_sandhi.py::must_neural_tone_words（约 500 词），
# 与普通话"必读轻声词"交叉甄别，只保留语义单一、小说朗读适用者，末字标 5。
# 排除：①义项随轻声改变(东西/地方/多少/过去/大意/大方/下水/上头/对头/实在/买卖/
# 精神)；②MeloTTS 误标末字本调才规范(道士/提防/鸳鸯/丈夫/计划/蜡烛/石榴/胡同/
# 码头/上司/费用/困难/幸福/报复/资格)；③前几轮已单独处理(先生/明白/念叨/小子/
# 心思/思量)。全书增量预览 63 词均由本调或三声变调残值收敛到轻声，无反向改动。
_NEUTRAL = {
    # 称谓/人物
    "师父": "shi1 fu5", "师傅": "shi1 fu5", "少爷": "shao4 ye5",
    "姑娘": "gu1 niang5", "媳妇": "xi2 fu5", "女婿": "nv3 xu5",
    "外甥": "wai4 sheng5", "亲戚": "qin1 qi5", "老婆": "lao3 po5",
    "老头": "lao3 tou5", "东家": "dong1 jia5", "和尚": "he2 shang5",
    "朋友": "peng2 you5", "兄弟": "xiong1 di5", "孩子": "hai2 zi5",
    # 身体部位
    "胳膊": "ge1 bo5", "脑袋": "nao3 dai5", "指头": "zhi3 tou5",
    "指甲": "zhi3 jia5", "嘴巴": "zui3 ba5", "眼睛": "yan3 jing5",
    "耳朵": "er3 duo5", "脊梁": "ji3 liang5", "喉咙": "hou2 long5",
    # 日常物品
    "枕头": "zhen3 tou5", "桌子": "zhuo1 zi5", "椅子": "yi3 zi5",
    "房子": "fang2 zi5", "院子": "yuan4 zi5", "盘子": "pan2 zi5",
    "碟子": "die2 zi5", "筷子": "kuai4 zi5", "盒子": "he2 zi5",
    "袋子": "dai4 zi5", "铃铛": "ling2 dang5", "灯笼": "deng1 long5",
    "玻璃": "bo1 li5", "葫芦": "hu2 lu5", "豆腐": "dou4 fu5",
    "馄饨": "hun2 tun5", "算盘": "suan4 pan5", "砚台": "yan4 tai5",
    "扫帚": "sao4 zhou5", "簸箕": "bo4 ji5",
    # 常用动词
    "打算": "da3 suan5", "打听": "da3 ting5", "打量": "da3 liang5",
    "打发": "da3 fa5", "打点": "da3 dian5", "收拾": "shou1 shi5",
    "认识": "ren4 shi5", "告诉": "gao4 su5", "商量": "shang1 liang5",
    "打扮": "da3 ban5", "耽误": "dan1 wu5", "折腾": "zhe1 teng5",
    "巴结": "ba1 jie5", "琢磨": "zhuo2 mo5", "拨弄": "bo1 nong5",
    "拾掇": "shi2 duo5",
    # 形容/名词
    "规矩": "gui1 ju5", "漂亮": "piao4 liang5", "清楚": "qing1 chu5",
    "模糊": "mo2 hu5", "糊涂": "hu2 tu5", "舒服": "shu1 fu5",
    "热闹": "re4 nao5", "喜欢": "xi3 huan5", "消息": "xiao1 xi5",
    "时候": "shi2 hou5", "见识": "jian4 shi5",
    "能耐": "neng2 nai5", "岁数": "sui4 shu5", "称呼": "cheng1 hu5",
    "咳嗽": "ke2 sou5", "结实": "jie1 shi5", "扎实": "zha1 shi5",
    "妥当": "tuo3 dang5", "稳当": "wen3 dang5", "利落": "li4 luo5",
    "爽快": "shuang3 kuai5", "凉快": "liang2 kuai5", "勤快": "qin2 kuai5",
    "出息": "chu1 xi5", "别扭": "bie4 niu5", "门道": "men2 dao5",
    "闺女": "gui1 nv5", "应酬": "ying4 chou5", "盘算": "pan2 suan5",
    "收成": "shou1 cheng5",
    # ---- v27 补漏：MeloTTS 轻声词表 186 候选逐词甄别后新增（称谓/物品/动词/形容名词）----
    # 甄别剔除：造化(天地造化/造化之功本调 hua4，义项敏感)、正经(一本正经/剑术正经本调 jing1)
    "姐夫": "jie3 fu5", "大爷": "da4 ye5", "财主": "cai2 zhu5",
    "娘家": "niang2 jia5", "婆家": "po2 jia5", "头发": "tou2 fa5",
    "胭脂": "yan1 zhi5", "扁担": "bian3 dan5", "衣服": "yi1 fu5",
    "口袋": "kou3 dai5", "行李": "xing2 li5", "月饼": "yue4 bing5",
    "高粱": "gao1 liang5", "风筝": "feng1 zheng5", "膏药": "gao1 yao5",
    "粮食": "liang2 shi5", "核桃": "he2 tao5", "扫把": "sao4 ba5",
    "首饰": "shou3 shi5", "泥鳅": "ni2 qiu5", "蚂蚱": "ma4 zha5",
    "刺猬": "ci4 wei5", "跳蚤": "tiao4 zao5", "答应": "da1 ying5",
    "休息": "xiu1 xi5", "介绍": "jie4 shao5", "耽搁": "dan1 ge5",
    "连累": "lian2 lei5", "得罪": "de2 zui5", "挖苦": "wa1 ku5",
    "吆喝": "yao1 he5", "动弹": "dong4 tan5", "盘缠": "pan2 chan5",
    "倒腾": "dao3 teng5", "糟蹋": "zao1 ta5", "惦记": "dian4 ji5",
    "溜达": "liu1 da5", "裁缝": "cai2 feng5", "翻腾": "fan1 teng5",
    "转悠": "zhuan4 you5", "冒失": "mao4 shi5", "挑剔": "tiao1 ti5",
    "迷糊": "mi2 hu5", "含糊": "han2 hu5", "邋遢": "la1 ta5",
    "窝囊": "wo1 nang5", "玄乎": "xuan2 hu5", "累赘": "lei2 zhui5",
    "牢骚": "lao2 sao5", "小气": "xiao3 qi5", "耷拉": "da1 la5",
    "痛快": "tong4 kuai5", "新鲜": "xin1 xian5", "寒碜": "han2 chen5",
    "拖沓": "tuo1 ta5", "滑溜": "hua2 liu5", "白净": "bai2 jing5",
    "红火": "hong2 huo5", "养活": "yang3 huo5", "生意": "sheng1 yi5",
    "故事": "gu4 shi5", "动静": "dong4 jing5", "队伍": "dui4 wu5",
    "祖宗": "zu3 zong5", "部分": "bu4 fen5", "字号": "zi4 hao5",
    "行当": "hang2 dang5", "差事": "chai1 shi5", "难为": "nan2 wei5",
    "世故": "shi4 gu5", "丧气": "sang4 qi5",
}

# ---- 0b. 校正统计定点修正（.tmp/err_recorder.csv，逐词整词锁定）----
# 说明：这些词条来自一次人工校正后的错音统计，均为"整个词"层面的确定性修正。
# 只列语义单一、不存在反义语境的词；单字/语境相关的高频错音（地/得/着/应/长）
# 改由后面的语境规则处理，避免把整词锁定成一种读音后误伤别的语境。
# 注意：这里的读音是"本调"，末尾三声字仍会被 tone3_sandhi 按相邻读音变调。
ERR_FIX = {
    # 高频词（统计 count >= 10）
    "反应": "fan3 ying4",            # 151（CSV 的 right=ying1 系校准笔误，按词典 fǎn yìng 锁 yìng）
    "东西": "dong1 xi5",             # 138（本书中一律是"物件"义）
    "东西南北": "dong1 xi1 nan2 bei3",  # 方位义保护：不受上条轻声化影响
    "半晌": "ban4 shang5",           # 39+5
    "应声": "ying4 sheng1",          # 22
    "睡不着": "shui4 bu4 zhao2",     # 13（zháo=入睡，非动态助词 zhe）
    "冲着": "chong4 zhe5",           # 12
    "汤君赫应": "tang1 jun1 he4 ying4",  # 11（应答义）
    "迷迷糊糊": "mi2 mi2 hu2 hu2",   # 10
    "额发": "e2 fa4",                # 10（头发义 fà）
    "乍一看": "zha1 yi2 kan4",       # 8
    "汤汤": "tang1 tang1",           # 8（人名/叠词，非古语 shāng shāng）
    "牵着手": "qian1 zhe5 shou3",    # 8+3
    "睡得": "shui4 de5",             # 8
    "应道": "ying4 dao4",            # 7
    "挑眉": "tiao3 mei2",            # 7
    "更深": "geng4 shen1",           # 7（副词"更加"，非三更 gēng）
    "着床": "zhe5 chuang2",          # 7
    # 中频词（count 3~7）
    "过得": "guo4 de5",
    "下载": "xia4 zai4",
    "哑得": "ya3 de5",
    "绊子": "ban4 zi5",
    "衬得": "chen4 de5",
    "褪去": "tui4 qu4",
    "上级": "shang4 ji1",
    "将门": "jiang1 men2",
    "开得足": "kai1 de5 zu2",
    "胳膊肘": "ge1 bo5 zhou2",
    "落子": "luo4 zi3",             # 棋类落子 luòzǐ，实义 zi3；大词表误标 lao4 zi5
    "竹筒倒豆子": "zhu2 tong3 dao4 dou4 zi5",  # 倒=pour dào；大词表误标 dao3
    "诱哄": "you4 hong3",
    "几米": "ji3 mi3",
    "几米远": "ji3 mi3 yuan3",
    "烫得": "tang4 de5",
    "落下来": "luo4 xia4 lai2",
    "那行": "na4 hang2",             # "那行(业)"，非"那行(xíng)"
    "长桌": "chang2 zhuo1",
    "沉着脸": "chen2 zhe5 lian3",    # 沉下脸，非"沉着 chén zhuó"
    "上划": "shang4 hua2",
    "低得": "di1 de5",
    "呼呼地": "hu1 hu1 de5",
    "困得": "kun4 de5",
    "大得": "da4 de5",
    "好得快": "hao3 de5 kuai4",
    "引着": "yin3 zhe5",
    "忍不住": "ren3 bu4 zhu4",
    "报道": "bao4 dao3",
    "挨过": "ai2 guo4",
    "支着": "zhi1 zhe5",
    "激得": "ji1 de5",
    "着想": "zhe5 xiang3",
    "着手": "zhe5 shou3",
    "碎发": "sui4 fa4",
    "缝得": "feng2 de5",             # 缝纫义 féng
    "落下": "luo4 xia4",
    "落了空": "luo4 le5 kong1",
    "轻得": "qing1 de5",
    "迈得": "mai4 de5",
    "那得": "na4 dei3",
    "醉得": "zui4 de5",
    "长时间": "chang2 shi2 jian1",
    "长评": "chang2 ping2",
    "颠得": "dian1 de5",
    "黑头发": "hei1 tou2 fa5",
    "不耐地": "bu2 nai4 de5",
    "从那以后": "cong2 na4 yi4 hou4",
    "冯博一": "feng2 bo2 yi4",       # 人名末字 yī 本调
    "凉得": "liang2 de5",
    "包得": "bao1 de5",
    "取篇": "qu3 pian4",
    "叠得": "die2 de5",
    "古朴": "gu3 pu3",
    "后弹": "hou4 tan2",
    "得乱成": "de5 luan4 cheng2",
    "得少": "de5 shao3",
    "得慢": "de5 man4",
    "得来": "dei3 lai2",
    "得烦": "de5 fan2",
    "拐得": "guai3 de5",
    "拦得": "lan2 de5",
    "拧上": "ning3 shang4",
    "拽起来": "zhuai4 qi3 lai5",
    "撇撇嘴": "pie3 pie2 zui3",
    "放得开": "fang4 de5 kai1",
    "数十个": "shu3 shi2 ge4",
    "数着": "shu3 zhe5",
    "查查": "cha2 cha2",
    "正中": "zheng4 zhong4",
    "浸得": "jin4 de5",
    "涨得": "zhang3 de5",
    "深地": "shen1 de5",
    "湿得": "shi1 de5",
    "灌得": "guan4 de5",
    "熏得": "xun1 de5",
    "琢磨": "zuo2 mo5",              # 思考义 zuó mo（非雕刻 zhuó mó）
    "留长评": "liu2 chang2 ping2",
    "瘦得": "shou4 de5",
    "白得": "bai2 de5",
    "相地": "xiang4 de5",
    "眨眼睛": "zha2 yan3 jing5",
    "硬得": "ying4 de5",
    "磕得": "ke1 de5",
    "磕得严": "ke1 de5 yan2",
    "空座": "kong4 zuo4",
    "第二只": "di4 er4 zhi1",
    "粘着": "nian2 zhe5",
    "红得": "hong2 de5",
    "练习薄": "lian4 xi2 bu4",       # 即"练习簿" bù
    "细得": "xi4 de5",
    "崽子": "zai3 zi5",
    "背回": "bei1 hui2",
    "脏得": "zang1 de5",
    "落下去": "luo4 xia4 qu4",
    "蒸得": "zheng1 de5",
    "解法": "jie3 fa3",
    "解酒": "jie2 jiu3",
    "诱哄道": "you4 hong3 dao4",
    "软得": "ruan3 de5",
    "还给": "hai2 gei3",
    "还长": "hai2 chang2",
    "这得": "zhe4 dei3",
    "长地": "chang2 de5",
    "长留": "chang2 liu2",
    "长腿": "chang2 tui3",
    "陡地": "dou3 de5",
    "面热地": "mian4 re4 de5",
    "骑得": "qi2 de5",
    # 名词性"地"：大词表误标 de5，必须读 di4
    "地毯": "di4 tan3",
    "地点": "di4 dian3",
    "地震": "di4 zhen4",
    "地面": "di4 mian4",
    "着地": "zhao2 di4",
    "挑水": "tiao1 shui3",
    # 第二批：统计中其余语义单一的整词
    "儿子": "er2 zi5",
    "宝贝儿子": "bao3 bei4 er2 zi5",
    "小崽子": "xiao2 zai3 zi5",
    "仙子": "xian1 zi3",
    "恶心": "e3 xin1",
    "事假": "shi4 jia4",
    "病假": "bing4 jia4",
    "请假": "qing3 jia4",
    "极度": "ji2 du4",
    "极差": "ji2 cha4",
    "击中": "ji1 zhong4",
    "投不中": "tou2 bu4 zhong4",
    # 动词"命中"义，大词表标成 zhong1（pypinyin 默认）或缺失的定点修正
    "中意": "zhong4 yi4",           # 词表 zhong1 yi4 误标
    "中用": "zhong4 yong4",         # 词表 zhong1 yong4 误标
    "言中": "yan2 zhong4",          # 词表 yan2 zhong1 误标
    "考中": "kao3 zhong4",          # 词表 kao3 zhong1 误标（考中进士）
    "点中": "dian3 zhong4",         # 词表 dian3 zhong1 误标（点中穴道）
    "砸中": "za2 zhong4",           # 词表无词条，防单字兜底错
    "撞中": "zhuang4 zhong4",       # 词表无词条
    # 棋类"子"是实义名词 zǐ（棋盒中掏出两子/下一子），非轻声后缀；
    # pypinyin 单字"子"默认 zi5，须整词锁定，三声连读由变调层处理成 liang2 zi3
    "两子": "liang3 zi3",
    "一子": "yi1 zi3",
    "查地": "cha2 de5",
    "应茴": "ying1 hui2",
    "他应": "ta1 ying4",
    "地应": "de5 ying4",
    "一月": "yi1 yue4",             # 月份 yī yuè（非"一个"的变调 yí）
    "行李箱": "xing2 li5 xiang1",
    "试卷": "shi4 juan4",
    "物体": "wu4 ti3",
    "日积月累": "ri4 ji1 yue4 lei3",
    "记者": "ji4 zhe3",
    "仔细": "zi3 xi4",
    "任泽凯": "ren2 ze2 kai3",
    "司机": "si1 ji1",
    "吴处": "wu2 chu4",
    "哥哥": "ge1 ge5",
    "音乐": "yin1 yue4",
    "重逢": "chong2 feng2",
    "路虎": "lu4 hu3",
    "通电话": "tong1 dian4 hua4",
    "可乐": "ke3 le4",
    "子弹": "zi3 dan4",
    "炮弹": "pao4 dan4",
    "炸弹": "zha4 dan4",
    "弹丸": "dan4 wan2",
    "弹药": "dan4 yao4",
    "导弹": "dao3 dan4",
    "手榴弹": "shou3 liu2 dan4",
    "目的": "mu4 di4",
    "的确": "di2 que4",
    # 引擎发音问题批次：差(chà=不好，非出差chāi)、福分(fèn，大词表错标fēn)、
    # 小姐(本调jiě，大词表部分词条错标轻声jie5；X小姐系列一并对齐本书规范)。
    "资质差": "zi1 zhi4 cha4",
    "福分": "fu2 fen4",
    "小姐": "xiao3 jie3",
    "三陪小姐": "san1 pei2 xiao3 jie3",
    "世界小姐选美": "shi4 jie4 xiao3 jie3 xuan3 mei3",
    "嘎嘎小姐": "ga1 ga1 xiao3 jie3",
    "援交小姐": "yuan2 jiao1 xiao3 jie3",
    "陪唱小姐": "pei2 chang4 xiao3 jie3",
}

# ---- 1. 单字覆盖（经查证确认 pypinyin 默认读音错误）----
load_single_dict({ord("嗯"): "en2"})    # pypinyin 给 n2，非法音节
load_single_dict({ord("挣"): "zheng4"})  # 小说语境=挣钱/挣命 zhèng（挣扎由词组覆盖回 zheng1）
load_single_dict({ord("喦"): "yan2"})    # 吕喦（吕洞宾本名）读 yán，pypinyin 误读 nie4
load_single_dict({ord("\uf979"): "liang2"})  # 兼容区异体"凉"(U+F979，风凉一词)
load_single_dict({ord("颇"): "po1"})    # pypinyin 单字默认 po3（非规范音）；颇只有 pō 一读，大词表词条均为 po1
# 校正统计中语义单一的单字（其余多音字仍交给词组/语境规则）
load_single_dict({
    ord("怔"): "zheng4",  # 发怔 zhèng（怔忡 zhēng 小说语境不出现）
    ord("拽"): "zhuai4",  # 拖拽 zhuài
    ord("查"): "cha2",    # 检查 chá（姓氏 zhā 不出现）
    ord("掺"): "chan1",   # 掺杂 chān
    ord("晃"): "huang4",  # 摇晃 huàng（晃眼 huǎng 由词组处理）
    ord("呢"): "ne5",     # 语气词 ne（呢喃 ní 由词组处理）
    # 下列单字在小说里以校正统计所指的读音为主；词组词典会覆盖
    # "长大/家长/子弹/背后/差别/计划/歌曲/中国"等本调或另一读音的复合词。
    ord("长"): "chang2",  # 长度 cháng（家长/生长/长辈等由词组保护 zhǎng）
    ord("弹"): "tan2",    # 弹琴/弹指 tán（子弹/炮弹/弹药等由词组保护 dàn）
    ord("背"): "bei1",    # 背着/背回 bēi（背后/背影/背叛等由词组保护 bèi）
    ord("挑"): "tiao3",   # 挑眉/挑衅 tiǎo（挑担/挑选/挑拣由词组保护 tiāo）
    ord("撇"): "pie3",    # 撇嘴 piě（撇开由词组保护 piē）
    ord("笼"): "long3",   # 笼罩 lǒng（笼子/灯笼/鸟笼由词组保护 lóng）
    ord("恶"): "e3",      # 恶心 ě（恶人/邪恶/厌恶由词组保护）
    ord("拧"): "ning3",   # 拧上/拧开 nǐng
    ord("差"): "chai1",   # 出差/差事 chāi（差别/差距/极差由词组保护）
    ord("划"): "hua2",    # 划船/划算 huá（计划/规划/划分由词组保护 huà）
    ord("喝"): "he4",     # 喝彩/吆喝 hè（喝水/喝茶由词组保护 hē）
    ord("奔"): "ben4",    # 投奔 bèn（奔跑/奔赴由词组保护 bēn）
    ord("曲"): "qu3",     # 歌曲/曲调 qǔ（弯曲/曲折由词组保护 qū）
    ord("中"): "zhong4",  # 击中/中奖 zhòng（中国/空中/中间由词组保护 zhōng）
})

# ---- 2. 大词组词典（41.3万条，系统性覆盖多音字词组读音）----
if os.path.exists(LARGE_DICT):
    big = {}
    with open(LARGE_DICT, encoding="utf-8") as f:
        for line in f:
            if "\t" not in line:
                continue
            w, p = line.rstrip("\n").split("\t", 1)
            big[w] = [[s] for s in p.split()]
    # 清除大词表中已确证的错误读音词条（"与"无 yu2 音，污染全书 748 处"与人"）
    for bad_word in ("与人", "鱼与熊掌", "鱼与熊掌不可兼得"):
        big.pop(bad_word, None)
    # 词典内同词多条时后条覆盖前条，导致下列词取到错误读音；按本书语境修正：
    big["朝阳"] = [["zhao1"], ["yang2"]]   # 书中全为"朝阳初升/一轮朝阳"(早晨太阳)，非地名义 cháo yáng
    big["朝会"] = [["chao2"], ["hui4"]]     # 朝廷会议，读 cháo huì，非 zhao1 hui4
    # 全量自检(g2pM)发现：大词表"那些"有 na4/nei4 两条，后条 nei4 覆盖正确读音；
    # "什么"长 run 贪心时被切坏成 shi2 mo3。二者显式锁定正确音。
    big["那些"] = [["na4"], ["xie1"]]
    big["什么"] = [["shen3"], ["me5"]]   # 本书规范：什标 shen3（与"还有什么→hai2 you2"三声连读自洽）
    # 大词表"刚刚 gang1 gang5"错标轻声；"刚刚"是叠词副词，两字均读 gāng
    big["刚刚"] = [["gang1"], ["gang1"]]
    # "念叨"大词表标 nian4 dao1；规范读轻声 dao5。唠叨/絮叨同。"倒春寒"大词表标 dao3，
    # 规范读 dao4（春寒倒转、反常之义）。"马马虎虎"大词表标 ma3 ma5（次字轻声），
    # 规范叠词读 ma3 ma3，由末尾三声变调层输出 ma2 ma3。
    big["念叨"] = [["nian4"], ["dao5"]]
    big["唠叨"] = [["lao2"], ["dao5"]]
    big["絮叨"] = [["xu4"], ["dao5"]]
    big["倒春寒"] = [["dao4"], ["chun1"], ["han2"]]
    big["马马虎虎"] = [["ma3"], ["ma3"], ["hu1"], ["hu1"]]
    # "木栅"大词表标 mu4 shan1（栅极义），小说里全是"木栅栏/栅栏"读 zhà，修正。
    big["木栅"] = [["mu4"], ["zha4"]]
    # "明白/先生"两类词大词表词条正确（ming2 bai5 / xian1 sheng5），但长 run 被切坏时
    # 走单字默认读成 bai2/sheng1；下面整词锁定 + 字符级兜底双保险。
    big["明白"] = [["ming2"], ["bai5"]]
    big["先生"] = [["xian1"], ["sheng5"]]
    big["说书先生"] = [["shuo1"], ["shu1"], ["xian1"], ["sheng5"]]
    big["教书先生"] = [["jiao1"], ["shu1"], ["xian1"], ["sheng5"]]
    # "思量"大词表错标 si1 liang4，规范是 sī liáng（si1 liang2）；"思考/思索"本调对。
    big["思量"] = [["si1"], ["liang2"]]
    big["思考"] = [["si1"], ["kao3"]]
    big["思索"] = [["si1"], ["suo3"]]
    # "地X"名词词根词，大词表少数错标 de5（地带/地界等），规范"地"读 di4。
    for _dx, _py in (("地带", "dai4"), ("地界", "jie4"), ("地盘", "pan2"),
                     ("地窖", "jiao4"), ("地仙", "xian1"), ("地下", "xia4")):
        big[_dx] = [["di4"], [_py]]
    # "处"名词义(地方/处所)应 chù，大词表错标 chu3；剔除后 pypinyin 默认给 chu4。
    # （下面词组 pypinyin 默认均为 chu4；PHRASES 已覆盖的无需在此列）
    for bad_word in ("一处", "那处", "这处", "有处", "多处", "几处", "两处",
                     "十余处", "十二处", "二十余处", "三十六处", "万余处",
                     "所处", "他处", "佳处", "归处", "下处", "安处", "隐处",
                     "静处", "穷处", "起处", "多处", "底处", "三处合"):
        big.pop(bad_word, None)
    # v25 用户报读错：大词表把"摩挲"标 ma1 sa1（书面语规范 mó suō）、
    # "结结实实"首字标 jie2（规范 jiē）、"好奇"标 hao3（喜好义 hào）、
    # "生发"标 fa4（生长义 fā，非头发 fà）、"万一"经变调层写成 yi4/yi2（词尾本调 yī）。
    big["摩挲"] = [["mo2"], ["suo1"]]
    big["坑蒙拐骗"] = [["keng1"], ["meng1"], ["guai3"], ["pian4"]]
    big["结结实实"] = [["jie1"], ["jie1"], ["shi2"], ["shi2"]]
    big["好奇"] = [["hao4"], ["qi2"]]
    big["生发"] = [["sheng1"], ["fa1"]]
    big["万一"] = [["wan4"], ["yi1"]]
    # 轻声词表（MeloTTS must_neural_tone_words 甄别后吸收）：
    # 取普通话"必读轻声、语义单一、小说朗读适用"的高置信词，末字标 5。
    # 甄别时排除了三类：义项随轻声改变者(东西/地方/多少/过去/大意/大方/下水/
    # 上头/对头/实在/买卖/精神)、MeloTTS 自身误标末字本调者(道士/提防/鸳鸯/
    # 丈夫/计划/蜡烛/石榴/胡同/码头/上司/费用/困难/幸福/报复)、已单独处理者
    # (先生/明白/念叨/小子/心思/思量)。全书增量预览：63 词均由本调或三声变调
    # 残值(dir2)收敛到规范轻声，无反向改动。
    for _w, _py in _NEUTRAL.items():
        big[_w] = [[s] for s in _py.split()]
    # 校正统计定点词条（最先生效，长 run 里被 jieba 切开时由 PHRASES/NOVEL_KEYS 兜底）
    for _w, _py in ERR_FIX.items():
        big[_w] = [[s] for s in _py.split()]
    load_phrases_dict(big)
    big = None  # 释放内存

# ---- 3. 小说专属词典（后加载，覆盖大词表）----
PHRASES = {
    # 多音词（语境义）
    # 倒 dǎo/dào：pypinyin 单字默认音在这两个高频搭配上恰好两头都错
    "倒是": [["dao4"], ["shi4"]],   # 副词"倒是"dào（1740处误标dǎo）
    "倒海": [["dao3"], ["hai3"]],   # 翻江倒海/搬山倒海，翻倒义dǎo（原文40处误标dào）
    "生角": [["sheng1"], ["jiao3"]],   # 剑来语境=头顶生角，非戏曲行当
    "降妖": [["xiang2"], ["yao1"]],
    "降魔": [["xiang2"], ["mo2"]],
    "降伏": [["xiang2"], ["fu2"]],
    "重来": [["chong2"], ["lai2"]],
    "挣扎": [["zheng1"], ["zha2"]],
    "种秋": [["chong2"], ["qiu1"]],   # 人名：武夫种秋（姓"种"chóng）
    "栝":   [["kuo4"]],
    # 观 guān(观看)/guàn(道观) 区分
    "观主":   [["guan4"], ["zhu3"]],
    "老观主": [["lao3"], ["guan4"], ["zhu3"]],
    "玄都观": [["xuan2"], ["du1"], ["guan4"]],
    "女冠":   [["nv3"], ["guan4"]],
    "道观":   [["dao4"], ["guan4"]],
    # 行 xíng/háng 区分
    "道行":   [["dao4"], ["hang2"]],
    "一行人": [["yi1"], ["hang2"], ["ren2"]],
    "一行字": [["yi1"], ["hang2"], ["zi4"]],
    # 还 huán(归还) 固定词组
    "还以颜色": [["huan2"], ["yi3"], ["yan2"], ["se4"]],
    "还施彼身": [["huan2"], ["shi1"], ["bi3"], ["shen1"]],
    # 大词表错条目修正（一块地=一块土地，dì）
    "一块地": [["yi1"], ["kuai4"], ["di4"]],
    # 剑来专名锁定
    "崔瀺": [["cui1"], ["chan2"]],
    "崔巉": [["cui1"], ["chan2"]],
    "魏檗": [["wei4"], ["bo4"]],
    "阮邛": [["ruan3"], ["qiong2"]],
    "阿良": [["a1"], ["liang2"]],
    "陈清都": [["chen2"], ["qing1"], ["dou1"]],
    "老秀才": [["lao3"], ["xiu4"], ["cai5"]],
    "吕喦": [["lv3"], ["yan2"]],
    # 卷 juàn(名词:卷册/画卷) vs juǎn(动词:卷起/卷袖)。大词表把"第一卷/画卷/万卷"等
    # 名词误标 juǎn，这里整词锁定为 juàn。
    "第一卷": [["di4"], ["yi1"], ["juan4"]],
    "第二卷": [["di4"], ["er4"], ["juan4"]],
    "第三卷": [["di4"], ["san1"], ["juan4"]],
    "画卷": [["hua4"], ["juan4"]],
    "万卷": [["wan4"], ["juan4"]],
    "千万卷": [["qian1"], ["wan4"], ["juan4"]],
    "密卷": [["mi4"], ["juan4"]],
    "书卷": [["shu1"], ["juan4"]],
    "卷轴": [["juan4"], ["zhou2"]],
    "朝阳": [["zhao1"], ["yang2"]],  # 书中全为"朝阳初升"(早晨太阳)，锁定整词避免"当朝"贪心
    # 全量自检(g2pM)发现的大面积错音（非用户逐个报的）
    "什么": [["shen3"], ["me5"]],   # 本书规范 shen3 me5；长 run 曾被切坏成 shi2 mo3（1885处）
    # X什么 系列：大词表错值（为什么/干什么等 shen2，做什么/说什么/可什么 shi2 mo3）统一锁定
    "为什么": [["wei4"], ["shen3"], ["me5"]],
    "凭什么": [["ping2"], ["shen3"], ["me5"]],
    "干什么": [["gan4"], ["shen3"], ["me5"]],
    "没什么": [["mei2"], ["shen3"], ["me5"]],
    "没有什么": [["mei2"], ["you3"], ["shen3"], ["me5"]],
    "做什么": [["zuo4"], ["shen3"], ["me5"]],
    "说什么": [["shuo1"], ["shen3"], ["me5"]],
    "可什么": [["ke3"], ["shen3"], ["me5"]],
    "那些": [["na4"], ["xie1"]],    # nà xiē；大词表 nei4 错误覆盖（5467处）
    "晃了晃": [["huang4"], ["le5"], ["huang4"]],  # 摇晃 huàng，非 huǎng（690处"晃了晃"）
    # 本轮用户报读错：念叨轻声 dao5 / 倒春寒 dao4 / 马马虎虎 ma3 ma3（变调后 ma2 ma3）
    "念叨": [["nian4"], ["dao5"]],
    "唠叨": [["lao2"], ["dao5"]],
    "絮叨": [["xu4"], ["dao5"]],
    "倒春寒": [["dao4"], ["chun1"], ["han2"]],
    "马马虎虎": [["ma3"], ["ma3"], ["hu1"], ["hu1"]],
    "栅栏": [["zha4"], ["lan2"]],
    "木栅栏": [["mu4"], ["zha4"], ["lan2"]],
    # 本轮：明白/先生轻声统一（切词切坏时兜底）
    "明白": [["ming2"], ["bai5"]],
    "先生": [["xian1"], ["sheng5"]],
    "说书先生": [["shuo1"], ["shu1"], ["xian1"], ["sheng5"]],
    "教书先生": [["jiao1"], ["shu1"], ["xian1"], ["sheng5"]],
    # err_recorder2.csv 批次：大词表错值统一覆盖（上下文评测 1796 条确认）
    "意思": [["yi4"], ["si5"]],           # yìsi 思轻声（大词表 si1）
    "不好意思": [["bu4"], ["hao3"], ["yi4"], ["si5"]],
    "这么": [["zhe4"], ["me5"]],          # zhème（大词表 mo3）
    "委屈": [["wei3"], ["qu1"]],          # wěiqu 屈一声（大词表 qu5）
    "高兴": [["gao1"], ["xing4"]],        # gāoxìng（大词表 xing1）
    "还有": [["hai2"], ["you3"]],         # hái yǒu（大词表 you2，后接三声再由变调层处理）
    "唯一": [["wei2"], ["yi1"]],          # wéiyī（大词表 yi4）
    "兴致": [["xing4"], ["zhi4"]],        # xìngzhì（大词表 xing1）
    "当然": [["dang1"], ["ran2"]],        # dāngrán（大词表 dang4）
    "咱们": [["zan2"], ["men5"]],         # zánmen（大词表 zan5）
    "得到": [["de2"], ["dao4"]],          # dédào（大词表 de5）
    "一个": [["yi2"], ["ge5"]],           # yí ge 一+轻声变阳平（大词表 yi1）
    "外地": [["wai4"], ["di4"]],          # wàidì（大词表 de5）
    "地上": [["di4"], ["shang4"]],        # dìshàng（大词表 de5）
    "眼睛": [["yan3"], ["jing5"]],        # yǎnjing 睛轻声（现汉；大词表 jing1）
    "拂过": [["fu2"], ["guo4"]],          # fú（大词表 bi4 形近误标）
    "白干": [["bai2"], ["gan4"]],         # 白干 bái gàn 徒劳（大词表 qian2 乱码错值）
    "脚趾甲": [["jiao3"], ["zhi3"], ["jia5"]],
    "志在必得": [["zhi4"], ["zai4"], ["bi4"], ["de2"]],
    "势在必得": [["shi4"], ["zai4"], ["bi4"], ["de2"]],
    "唾手可得": [["tuo4"], ["shou2"], ["ke3"], ["de2"]],
    "发现": [["fa1"], ["xian4"]],         # fāxiàn（大词表 fa4；进 PHRASES 使 NOVEL_KEYS 重查生效）
    "应该": [["ying1"], ["gai1"]],        # yīnggāi（大词表 ying4；同上走 NOVEL_KEYS 重查）
    "事情": [["shi4"], ["qing5"]],        # shìqing 轻声；长 run 中 pypinyin 短语切分回退 qing2，须 NOVEL_KEYS 重查
    # 下列词长 run 中会被 pypinyin 内部切分拆成单字回退默认音（妈妈 ma1 ma1/似的 si4/酒吧 ba5/茶几 ji3），
    # 进 PHRASES→NOVEL_KEYS 强制整词重查（读音与 pypinyin 内置短语/大词表一致，仅兜长 run）
    "妈妈": [["ma1"], ["ma5"]],
    "似的": [["shi4"], ["de5"]],
    "酒吧": [["jiu3"], ["ba1"]],
    "茶几": [["cha2"], ["ji1"]],
    "一种": [["yi4"], ["zhong3"]],        # "唯一一种"prev=一 挡住"一"变调，整词锁定 yi4
    "咽下去": [["yan4"], ["xia4"], ["qu4"]],
    # 本轮用户报读错（err_recorder3）：大词表值对但长 run 被 pypinyin 切坏退回单字默认音
    # （好事者→好|事者 hao3；天经地义→天经|地|义 且"地"被状语规则改 de5），
    # 进 PHRASES→NOVEL_KEYS 强制整词重查；大少/少主是大词表本身错值 shao3。
    "好事者": [["hao4"], ["shi4"], ["zhe3"]],   # 好事者＝多事之人 hào（"好事"hǎo 不受影响）
    "天经地义": [["tian1"], ["jing1"], ["di4"], ["yi4"]],
    "大少": [["da4"], ["shao4"]],               # 卢家大少＝大少爷 shào（大少爷整词本对）
    "少主": [["shao4"], ["zhu3"]],
    "咽下": [["yan4"], ["xia4"]],
    # err_recorder2 第二批：大词表错值/轻声补正
    "便宜": [["pian2"], ["yi5"]],         # piányi（大词表 bian4 yi2 乱值）
    "下巴": [["xia4"], ["ba5"]],          # xiàba 轻声
    "园子": [["yuan2"], ["zi5"]],         # yuánzi 轻声
    "桶子": [["tong3"], ["zi5"]],
    "管子": [["guan3"], ["zi5"]],
    "狐狸尾巴": [["hu2"], ["li2"], ["wei3"], ["ba5"]],
    "马扎": [["ma3"], ["zha2"]],
    "围挡": [["wei2"], ["dang3"]],
    "指导": [["zhi3"], ["dao3"]],
    "对称": [["dui4"], ["chen4"]],
    "坚定": [["jian1"], ["ding4"]],
    "发生": [["fa1"], ["sheng1"]],
    "音乐": [["yin1"], ["yue4"]],
    "了解": [["liao3"], ["jie3"]],
    "咱家": [["zan2"], ["jia1"]],
    "生还": [["sheng1"], ["huan2"]],      # shēnghuán 幸存义
    "当口": [["dang4"], ["kou3"]],        # 那(个)当口 dàngkou 关键时刻
    "得寸进尺": [["de2"], ["cun4"], ["jin4"], ["chi3"]],
    "罪有应得": [["zui4"], ["you3"], ["ying1"], ["de2"]],
    "出处": [["chu1"], ["chu4"]],
    "比比划划": [["bi2"], ["bi3"], ["hua4"], ["hua4"]],
    "转转": [["zhuan4"], ["zhuan4"]],     # 出去转转 zhuànzhuan
    "应尽": [["ying1"], ["jin4"]],
    # "小子"（年轻男子/儿子，名词后缀"子"轻声）整词锁定 xiao3 zi5。
    # 大词表 xiao3 zi3 会被末尾三声变调层连读成 xiao2 zi3（用户报"你小子"读成 xiao2 zi3）。
    # 锁定轻声 zi5 后变调层不触发，输出 xiao3 zi5。
    "小子": [["xiao3"], ["zi5"]],
    # "思量/思考/思索"动词（思考义）si1；"思量"大词表错标 liang4，规范 liang2。
    # 加 PHRASES 让 NOVEL_KEYS 块重查覆盖 fix_context 对"思"的 si5 误改。
    "思量": [["si1"], ["liang2"]],
    "思考": [["si1"], ["kao3"]],
    "思索": [["si1"], ["suo3"]],
    # "地X"名词词根词，长 run 里 pypinyin 内置词典给"地"错标 de5，规范 di4。
    "地带": [["di4"], ["dai4"]],
    "地界": [["di4"], ["jie4"]],
    "地盘": [["di4"], ["pan2"]],
    "地窖": [["di4"], ["jiao4"]],
    "地仙": [["di4"], ["xian1"]],
    "地下": [["di4"], ["xia4"]],
    # 处 chù(名词:地方/处所) vs chǔ(动词:处置/处于)。大词表把下列名词义误标 chu3。
    "无处": [["wu2"], ["chu4"]],
    "用处": [["yong4"], ["chu4"]],
    "难处": [["nan2"], ["chu4"]],
    "苦处": [["ku3"], ["chu4"]],
    "好处": [["hao3"], ["chu4"]],
    "他处": [["ta1"], ["chu4"]],
    "佳处": [["jia1"], ["chu4"]],
    "归处": [["gui1"], ["chu4"]],
    "僻静处": [["pi4"], ["jing4"], ["chu4"]],
    "空白处": [["kong4"], ["bai2"], ["chu4"]],
    "细微处": [["xi4"], ["wei1"], ["chu4"]],
    "水穷处": [["shui3"], ["qiong2"], ["chu4"]],
    "于无声处": [["yu2"], ["wu2"], ["sheng1"], ["chu4"]],
    # v25 本轮用户报读错：整词锁定，防止变调层/长 run 贪心切坏。
    "万一": [["wan4"], ["yi1"]],   # "一"在词尾读本调 yī，非 yí/yì
    "摩挲": [["mo2"], ["suo1"]],   # 书面语 mó suō（大词表 ma1 sa1 错）
    "坑蒙拐骗": [["keng1"], ["meng1"], ["guai3"], ["pian4"]],  # 蒙 mēng 欺骗义
    "生发": [["sheng1"], ["fa1"]], # 生长义 fā，非头发 fà
    "好奇": [["hao4"], ["qi2"]],   # 喜好义 hào
    "结结实实": [["jie1"], ["jie1"], ["shi2"], ["shi2"]],      # jiē jiē
    "重新": [["chong2"], ["xin1"]],   # chóng，非 zhòng
    "转身": [["zhuan3"], ["shen1"]],  # zhuǎn，非 zhuàn
    "转头": [["zhuan3"], ["tou2"]],   # zhuǎn，非 zhuàn
    "种桃花": [["zhong4"], ["tao2"], ["hua1"]],  # 种植义 zhòng
    "铺以": [["pu1"], ["yi3"]],       # 铺设义 pū
    "没过多久": [["mei2"], ["guo4"], ["duo1"], ["jiu3"]],
    "没过几天": [["mei2"], ["guo4"], ["ji3"], ["tian1"]],
    # v26 轻声词表：与 big 层同源，long run 切坏时兜底（NOVEL_KEYS 会重查整词）。
    **{_w: [[s] for s in _py.split()] for _w, _py in _NEUTRAL.items()},
    # 校正统计定点词条：整词重查兜底，防止长 run 贪心切坏后退回单字默认音。
    **{_w: [[s] for s in _py.split()] for _w, _py in ERR_FIX.items()},
}
load_phrases_dict(PHRASES)
# 多字块"处"名词义兜底：长 run 贪心匹配时这些块可能被取到 chu3，
# 输出时按末字"处"改 chu4（不动块内其它读音，保留"一"的变调）。
CHU_NOUN_BLOCKS = {
    "一处", "那处", "这处", "有处", "多处", "几处", "两处", "所处",
    "十余处", "十二处", "二十余处", "三十六处", "万余处", "三百余处",
}
# 需要强制按整词重查的专名/多音词（防止 run 级贪心匹配的词组跨界覆盖）
NOVEL_KEYS = {w for w in PHRASES if len(w) >= 2 and w not in ("栝",)}

# ---- 3b. 常见儿化词（合并式）----
# 消费端 [[词|拼音]] 逐字对应，儿化写成「前字韵母+r + 儿字 none5 占位」：
#   [[这儿|zher4 none5]]、[[老头儿|lao3 tour2 none5]]（与校对 prompt 一致）。
# 只收常见、无争议的儿化词；"儿"作实义（女儿/儿子/侄儿/婴儿/人名 X儿）不在此列，
# 一律走大词表默认 er2（本调）——大词表 1157 条词尾 er2 多是 pypinyin 默认值，
# 无法按规则区分儿化与实义，批量改 er5 会大面积读错，故冷僻儿化留待遇到再补。
# 读音以用户范例为准：老头儿 tour2（词表 tou5 轻声不用于儿化）。
ERHUA_WORDS = {
    "这儿": ("zher4", "none5"),
    "那儿": ("nar4", "none5"),
    "哪儿": ("nar3", "none5"),
    "一会儿": ("yi2", "huir4", "none5"),
    "一块儿": ("yi2", "kuair4", "none5"),
    "一点儿": ("yi4", "dianr3", "none5"),
    "一下儿": ("yi2", "xiar4", "none5"),
    "老头儿": ("lao3", "tour2", "none5"),
    "小孩儿": ("xiao3", "hair2", "none5"),
    "女孩儿": ("nv3", "hair2", "none5"),
    "男孩儿": ("nan2", "hair2", "none5"),
    "花儿": ("huar1", "none5"),
    "鸟儿": ("niaor3", "none5"),
    "猫儿": ("maor1", "none5"),
    "狗儿": ("gour3", "none5"),
    "猴儿": ("hour2", "none5"),
    "事儿": ("shir4", "none5"),
    "玩意儿": ("wan2", "yir4", "none5"),
    "冰棍儿": ("bing1", "gunr4", "none5"),
    "面条儿": ("mian4", "tiaor2", "none5"),
    "门儿": ("menr2", "none5"),
    "味儿": ("weir4", "none5"),
    "劲儿": ("jinr4", "none5"),
    "会儿": ("huir4", "none5"),
    "个儿": ("ger4", "none5"),
    "份儿": ("fenr4", "none5"),
    "刺儿": ("cir4", "none5"),
    "玩儿": ("wanr2", "none5"),
    "馅儿": ("xianr4", "none5"),
    "瓶儿": ("pingr2", "none5"),
}
# 按长度降序，保证长词优先匹配（"一会儿"先于"会儿"）
_ERHUA_SORTED = sorted(ERHUA_WORDS.items(), key=lambda kv: -len(kv[0]))

# ---- 4. 语境规则 ----
DE5_AFTER = set("慢淡悄静徐猛忽倏骤突轻缓")        # 叠词/副词后"地"→de5
# "地"后接这些字=处所名词短语（地里/地下/地上/地内/地中），保持 di4。
# 原 集 还含 大/点/人/道/面 等，导致 "地大笑/地点燃/地写" 被误判名词——这些
# 已由默认 de5 翻转处理，地点/地面/地下/地方 等由整词块保护，故大幅裁剪。
DE_NOUN_SUFFIX = set("下上里内外中间")

DE_VERB = set(
    "觉打看说晓记使做变写跑走吃玩拿买修学听问找想哭笑爬飞驶懂认追甩跳站坐躺停"
    "讲喊叫骂念读算住干办赢输争抢夺换摸撑扛握托推拉提撞踢踩抓撕扯咬嚼吞咽喝饮"
    "吸喘呼熬忍挨收捡挑担搬抬举端捧扶抱搂拽塞扔丢接送寄递传翻晒晾洗刷擦扫拖蹲"
    "铺盖织缝绣补钉凿挖填铲刨锯撬撬敲砸锤折弯扭掰捏掐戳捅顶压按挤掂试"
    "尝闻嗅瞅瞄瞥瞧瞪盯望视观察阅审批驳答回应答许诺拒绝接受给送卖离"
    "倒腾折腾闹搞弄治调管教指导引带领押运转递交付赔赚花消"
    "省攒储蓄存取借贷租雇请聘招征调遣派"
    "指挥命令吩咐嘱咐叮嘱告通知答复解解释陈述"
    # 补充：X得+补语 常见形容词/动词（吓得/气得/死得/活得/混得/少得可怜/免得/值得/舍得…）
    "吓气急愁忙乐美羞慌疼累饿渴冷热喜惊躁笨蠢嫩死活混杀少免值舍"
)
# 校正统计补集：与 DE_VERB 分开，避免"地大/地长"这类名词搭配被误改。
# 地X 中 X 是状语后接的动词；X得 中 X 是补语前的谓词（含大量形容词）。
DE_VERB_EXTRA = set(
    "朝去摇出响用向帮靠到叹唱射待抖挂掉漏绕缩要起串仰冒别堵岔弓弱往放斗沉泡滑漫直被谈蹭醒"
)
DE2_PREV_EXTRA = set(
    "睡烫衬哑激烧低困大凉包叠轻迈醉颠堵夹守拐拦浸涨湿灌熏瘦白硬磕细脏蒸骑猜想慢冷热酸甜"
    "吹好快强远"
    "苦辣慌怕乐美羞疼累饿渴急忙傻笨蠢嫩死活显隐明暗深浅长短宽厚薄重动"
    "冻亮紧演聊病散操晒绷浪啃装晕"   # err_recorder2 批次：冻得/亮得/紧得/演得/聊得/病得/散得/操得/晒得/绷得/浪得/啃得/装得
)
DE2_AFTER = set("到以知罪分手势利闲空度逞胜救奖名宠志偿当力法体宜计靠意手病")
# de2 默认翻转（补语 de5）时保留 dé 的前字：值得/难得/自得/获得/取得/赢得/夺得/
# 博得/购得/换得/赚得/缴得/评得/考得/应得/猎得/各得/心得（心得话？不，"心得"名词）
DE2_KEEP_PREV = set("值难自获取夺赢博购换赚缴评考应猎各心")
# "满地/遍地/大地..."的"地"是名词（地面/地上）读 di4，不因后接动词变 de5。
# "满地找牙/满地都是血"曾误变 de5。这些前缀后"地"=处所名词。
DI4_NATURE_PREV = set("满遍大天福此原缘草雪泥沙土水冰火山林田城街屋室院墙门河海江湖山底内贴一")
# run 末尾"X地"中 X 是动词/名词（扫地、阵地、落地、着地…），"地"读 di4 不变。
DI4_NOUN_END_PREV = set("扫抹擦拖耕种翻倒落坠着钻爬趴躺站坐营阵战场基产领驻当本耕荒湿旱盐菜花果园墓陆圣仙工空")
# 例外："X地"是副词短语时"地"仍读 de5（不因前字在白名单而保持 di4）。
# 按"前两字"判断：开门见山地/光明正大地/汗水地/泪水地/恼火地 等固定短语。
# 注意：天悬火地铺水（对偶"火地"）、最大地盘/强大地仙（名词词根 地盘/地仙）不受影响。
DI4_ADV_EXCLUDE = {"见山", "正大", "汗水", "泪水", "口水", "鼻水", "恼火", "怒火", "上火", "狠命"}
# "得出"两读：可能补语"猜得出/看得出来/拿得出手"de5（后接趋向/动量/语气），
# 实义动词"得出结论/得出答案/得出一个结果"dé2（后接受事宾语）。
DE_CHU_DE5_NEXT = set("来去手出口这那了，。？！个什深浅息身彩眼识")
DE_CHU_DE2_NEXT = set("结答果论一两句数项定案由")
# "猜得出/看得出/想得出/说得出/算得出"=可能补语 de5（前字是感知/思维/言说动词）。
# 与"得出结论/得出答案"(实义 dé chū，得在词首或前字非动词)区分。
DE5_CHU_PREV = set("猜看想说讲认料算测估判瞧瞅听读想推断摸数晓知觉评论”）’\"。！？，、：")
# "心思"两读：名词"念头/想法"（少年心思/各怀心思/一门心思/花花心思/起了心思）"思"读
# 轻声 si5；"心思+形容词谓语"（心思缜密/细腻/急转/微动/活络/单纯/不定/重）"思"读本调 si1。
# 后字是下列形容词/谓语首字时保持 si1，其余（句末/逗号/助词/数量）→ si5。
SI_SI1_PRED = set("缜细急微活单不重深澄纯敏灵巧清透慎密致乱")
# "X心思"名词短语（少年心思/各怀心思/一门心思/花花心思/小心思...）的"心"前有修饰语，
# "思"一律轻声 si5，不受后接形容词影响（区别于"心思缜密"这类"心思"独立作主语）。
XINSI_MODIFIER = set("少怀门花小贼歪闲坏有没起动费黑机私心幼赤")
# "思量/思考/思索"是独立动词（思考义），"思"读本调 si1，不属于"心思"名词短语。
SI_VERB_NEXT = set("量考索")
DE_YU = set("目确标矢")   # 目的/的确/标的/众矢之的 → dì
# "X+得"表"必须"读děi3 的前字（就得/总得/非得/还得/都得/我得/你得/他得…）
DEI3_PREV = set("就总非还都我你他她咱那这可定是候也只早晚要肯免须天俩桌次事便儿")
DEI3_KEEP_NEXT = DE2_AFTER | {"了", "出"}   # 得到/得以/得出/得逞/得了→保留dé2；得起→de5
# 脏 zàng 仅限器官词（心脏/五脏/内脏/脏腑）；脏活/脏东西/嫌脏等"不干净"义读 zāng
ZANG_ORGAN_PREV = set("心五内肝脾肾肺胰")
# 肚 dǔ 仅限动物胃（鱼肚/毛肚/肚片/肚丝）；"肚子/肚儿"指腹部读 dù
DU_ANIMAL_PREV = set("鱼羊牛猪毛")
# 得de5：V得+趋向补语（配上/顾上/拦住/耐得住），jieba 常把"V得"切整词使决策层够不到，
# 下沉到字符级。前字是模态/否定/形容词时跳过（不得/只得/难得/不好）。
# 校正统计：着zhuó 的保留词（着落/着装/着陆/着色/着重/着实/附着）
ZHUO2_KEEP = set("落装陆色重实")
DE5_COMPL_NEXT = set("上下住起")
DE5_COMPL_PREV_SKIP = set("不没只须得可难好很太最够能会要将才就还都我又被让叫给")
# "过得+程度/状态补语"读 de5（过得好/过得如何/过得悠哉）；排除"功过得失"(dé)
GUO_DE5_NEXT = set("好很更比不如何还太去那真可没挺怎舒咋越像半事手十悠其并让惨顺")
# "种种"两读：①形容词叠词"种种往事/种种因"(各种各样)→zhong2 zhong3（首字三声变调）
# ②动词"种X"重叠"没事种种地/种种花/种种田"(种一种地)→zhong4 zhong5（次字轻声）
# 靠后接受事判定，排除"因果"(佛语种种因/果)和"地里"(各种地方义)。
ZHONG_VERB_REDUPL_OBJ = set("地田花菜树苗禾谷麦稻粟瓜果")
# "一种花果/某种花卉/各种花草/种种因果"里的"种"是量词/种类 zhǒng，不是种植 zhòng。
# 前字是数量词、指示词或另一个"种"（叠词"种种"）时，保持 zhong3 交给后续规则处理。
ZHONG_QUANT_PREV = set("一某这那几各两三四五六七八九十多每半数整同别该")

# 倒 dǎo(倒下/倒塌/倒霉) vs dào(倒是/倒退/倾倒/反倒)。大词表与 pypinyin 默认把
# 大量"倒下义"标成 dao4（如"摇钱树都倒了/倒在血泊/后仰倒去/倒了八辈子霉"），这里
# 按语境补回 dao3。只做高置信度的 dao4->dao3 补正，不反向改已正确的 dao3。
DAO3_NEXT = set("下塌毙伏灶霉台闭运腾卖手")   # 倒塌/倒下/倒毙/倒伏/倒灶/倒霉/倒台/倒闭/倒运/倒腾/倒卖/倒手
DAO3_PREV = set("摔跌倒扑推撞绊压撂难问迷栽歪倾拉拜")  # 摔倒/跌倒/推倒/难倒/问倒/颠倒/拉倒...
DAO4_NEXT = set("是也退车飞出入水酒茶满灌流竖掠滑转序影立")  # 副词/倾倒/反向义 -> dao4 保留
LIQ_CONTAINER = set("碗杯壶瓶盅勺盆桶坛罐缸")   # 倾倒容器 -> dao4
LIQ = set("茶酒水汤酿液")
DAO_TIME = ("时辰", "一阵", "半天", "一会儿", "一炷香", "七八分", "两成", "少得", "最少")
DAO3_ZAI = set("血地床雪草大片泥水椅怀街板沙发一")   # 倒在X(倒下义)

# 只 zhī(量词:一只/那只/提着只/有只) vs zhǐ(副词:只是/只有/只要/只能)。
# pypinyin 默认单字给 zhi3，decide_zhi 只处理 cur==zhi1 的情况，量词"只"从未被改回 zhi1。
# 下沉到字符级：前字是数词/指示词/有/着 且后字非副词 -> zhi1。
ZHI_QUANT_PREV = set("一两三四五六七八九十百千万几这那有着整剩某另数半全双")
ZHI_ADV_NEXT = set("是要能说不会得好管需见觉剩因在可看知当差敢等留想讲提做给让叫用过去来回起只身言语")
# 为 wéi(作为/称为/成为/认为/称为) vs wèi(为了/因为/为何/为此)。
# "为"读 wei4 且前字是下列动词/动词性后缀 -> wei2；前字"因/是/为"等保持 wei4。
WEI2_PREV = set("呼称成认作长化升定赞可许谓选拜封")
WEI2_PREV2 = {"称呼", "号称", "自称", "堪称", "尊称", "简称", "称为"}
# "称X为Y/称呼X为Y"结构：X 是代词或短词，隔开了"称"与"为"（称这里为大学士坊/
# 称呼对方为刘先生/被陈平安称呼为阮师傅）。往前 5 字内出现"称/呼/谓"即判 wei2。
WEI2_CALL_PREV = set("称呼谓")
# 抽象方位词"名义上/实际上/表面上/原则上/基本上/总体上"的"上"读轻声 shang5
# （用户确认），具体名词方位词(路上/身上/桌上/山上)保持 shang4 不动。
SHANG5_WORDS = {"名义上", "实际上", "表面上", "原则上", "基本上", "总体上"}

# 方位义"X中"读 zhōng 的前置语素（手中/盒中/城中/暗中/营中/局中/意中人/三人中…）。
# 只收名词/方位语素：触发动词"命中"义的击打射命猜看相考点砸撞投切压测算正连言
# 语高等一律不收；"高中(状元)/连中(三元)"故不受影响。
ZHONG1_PREV = set(
    "手盒罐坛瓮缸桶盆盘碟碗盏杯壶瓶箱柜匣橱袋囊包兜筐篮屉"
    "怀袖口心目眼耳脑腹胸掌指喉嗓"
    "屋房殿宫府院庭廊堂厅室厨厕库仓窖牢狱"
    "城村镇庄街巷路桥园圃林山岭谷洞穴岛滩洲港湾海湖河江池井泉潭沟"
    "云雾雨雪风烟霞月星空中"
    "水火冰沙尘泥土石田"
    "军营帐幕阵队群圈笼栏巢窝丛堆架"
    "家族门户国州郡县省"
    "话文诗词歌曲戏剧书画图信梦影镜卷"
    "暗朝途期此其当之从于内无"
    "车马轿舟船厩槽"
    "灯烛炉鼎灶窑砚墨"
    "席座案局场关"
    "年病醉笑泪苦忙乱急险意"
    "人塔楼阁亭台祠庙庵观寺墙网坑"
)
# "中"后接这些字时不翻转 zhong1：名词+中+动词宾语（手掌中箭/信手中了一枪/
# 他暗中了招）；也覆盖动词义"中X"被 jieba 切开成单字块的情况（中/意 等）。
ZHONG4_NEXT = set("了箭枪弹招奖签标毒暑风邪计意用靶个春")
# "中"翻转的额外保护：后接"的"且再后接"药"时是动词 zhòng（中的药性），不翻转
ZHONG4_DE_NEXT = {"药"}

def fix_context(chars, py):
    """语境修正：地/得/的/观/行/还"""
    n = len(chars)
    out = list(py)
    # 预修正：脏/肚（须先于"一/不"变调，让变调读到修正后的音）
    for i, ch in enumerate(chars):
        if ch == "什" and out[i] in ("shi2", "shen2") and i+1 < n and chars[i+1] == "么":
            # "什么样的"长 run 贪心漏网：整词"什么"未命中时退回单字 shi2/shen2
            out[i] = "shen3"
        elif ch == "么" and out[i] == "mo3" and i > 0 and chars[i-1] == "什":
            out[i] = "me5"
        elif ch == "刚" and out[i] == "gang5" and i > 0 and chars[i-1] == "刚":
            # 大词表"刚刚 gang1 gang5"错标轻声；两字均 gāng（长 run 被切坏时兜底）
            out[i] = "gang1"
        elif ch == "叨" and out[i] == "dao1" and i > 0 and chars[i-1] in "念唠絮":
            # 念叨/唠叨/絮叨：词尾轻声 dao5（长 run 被切坏、整词未命中时兜底）
            out[i] = "dao5"
        elif ch == "栅" and out[i] == "shan1":
            # 小说里"栅"全是栅栏义 zhà，非栅极 shān（长 run 切坏时兜底）
            out[i] = "zha4"
        elif ch == "白" and out[i] == "bai2" and i > 0 and chars[i-1] == "明":
            # "明白"轻声 ming2 bai5（长 run 切坏成单字 bai2 时兜底）
            out[i] = "bai5"
        elif ch == "生" and out[i] == "sheng1" and i > 0 and chars[i-1] == "先":
            # "先生/说书先生/教书先生"轻声 xian1 sheng5（切坏成 sheng1 时兜底）
            out[i] = "sheng5"
        elif ch == "思" and out[i] == "si1" and i > 0 and chars[i-1] == "心":
            # "心思"名词(念头/想法)读轻声 si5（少年心思/各怀心思/一门心思/花花心思/
            # 起了心思）；"心思+形容词谓语"(缜密/细腻/急转/微动/活络/单纯/不定/重)
            # 的"思"读本调 si1，与用户确认的"心思缜密"区分。
            nxt_c = chars[i+1] if i+1 < n else ""
            prev2 = chars[i-2] if i >= 2 else ""
            prev32 = "".join(chars[i-3:i-1]) if i >= 3 else ""
            # "思量/思考/思索"动词的"思"读 si1，不当"心思"名词处理
            if nxt_c in SI_VERB_NEXT:
                continue
            if (prev2 in XINSI_MODIFIER or prev32 in ("少年", "老年")
                    or nxt_c not in SI_SI1_PRED):
                out[i] = "si5"
        elif ch == "只" and out[i] in ("zhi3", "zhi2"):
            # 量词"只"zhī：提着只鱼篓/有只俗称/那只碗/两只袋子。前字数词/指示词/有/着，
            # 后字非副词（排除"只是/只有/只要/只能"等副词读 zhi3）。
            prev = chars[i-1] if i > 0 else ""
            nxt = chars[i+1] if i+1 < n else ""
            if prev in ZHI_QUANT_PREV and nxt not in ZHI_ADV_NEXT:
                out[i] = "zhi1"
        elif ch == "为" and out[i] == "wei4":
            # "作为/称为/成为/认为/成长为/称呼为/炼化为"读 wéi2（切词切坏走单字时兜底）。
            # 排除"因为/为了/为何/为此/是为了"（前字 因/是/为 等保持 wèi4）。
            prev = chars[i-1] if i > 0 else ""
            prev2 = "".join(chars[i-2:i]) if i >= 2 else ""
            prev5 = "".join(chars[max(0, i-5):i])
            has_call = any(c in WEI2_CALL_PREV for c in prev5) and "因" not in prev5[-2:]
            if prev not in "因是为着" and (prev in WEI2_PREV or prev2 in WEI2_PREV2 or has_call):
                out[i] = "wei2"
        elif ch == "上" and out[i] == "shang4" and i >= 2:
            # 抽象方位词"名义上/实际上/表面上..."的"上"读轻声 shang5（用户确认）
            if "".join(chars[i-2:i+1]) in SHANG5_WORDS:
                out[i] = "shang5"
        elif ch == "脏" and out[i] == "zang4":
            prev = chars[i-1] if i > 0 else ""
            nxt = chars[i+1] if i+1 < n else ""
            if prev not in ZANG_ORGAN_PREV and nxt != "腑":
                out[i] = "zang1"
        elif ch == "肚" and out[i] == "du3":
            prev = chars[i-1] if i > 0 else ""
            nxt = chars[i+1] if i+1 < n else ""
            if nxt in ("子", "儿") and prev not in DU_ANIMAL_PREV:
                out[i] = "du4"
        elif ch == "肚" and out[i] == "du4":
            # "牛毛肚"等动物胃：毛肚前再有动物名时仍读 dǔ
            if i >= 2 and chars[i-1] == "毛" and chars[i-2] in "牛羊猪":
                out[i] = "du3"
        elif ch == "了" and out[i] == "liao3" and i >= 2 \
                and chars[i-1] == "好" and chars[i-2] in "说约讲谈定商":
            # "说好了/约好了/讲好了"的"了"是动态助词 le5。jieba 把"了解"切成
            # "了解"整词时单字决策层够不到，下沉到字符级（"说好了解签加写符一起"
            # 曾被标 shuo1 hao2 liao2 jie3...；改 le5 后三声变调链断开，"好"自动 hao3）。
            out[i] = "le5"
        elif ch == "没" and out[i] == "mo4" and i+1 < n and chars[i+1] == "过":
            # "没过X"两读：没过多久/没过上一天/还没过完/没过一年 = méi（没有过）；
            # 水位"逐渐没过陈平安"= mò（淹没）。按前字副词 + 后字量词/趋向判定，
            # 淹没义前字是"渐/水/潮"等，不在副词集且后字是人名，保持 mo4。
            prev_c = chars[i-1] if i > 0 else ""
            nxt2 = chars[i+2] if i+2 < n else ""
            if nxt2 and nxt2 in "多几半两三四十数整上完了一剑问脑" or prev_c in "就还都也未曾从全乎根压":
                out[i] = "mei2"
        elif ch == "铺" and out[i] == "pu4" and i+1 < n \
                and chars[i+1] in "以设垫盖展开满在着了下上床路被陈":
            # 铺设义 pū（多铺以青石板/铺床/铺垫/铺展）；店铺义 pù（药铺/铺子/铁匠铺）不动。
            out[i] = "pu1"
        elif ch == "蒙" and out[i] == "meng2" and i > 0 and chars[i-1] == "坑" \
                and i+1 < n and chars[i+1] == "拐":
            # "坑蒙拐骗"的"蒙"是欺骗义 mēng（非 méng 蒙昧）；
            # 该词被 jieba 切成单字块，整词词典够不到，下沉字符级。
            out[i] = "meng1"
        elif ch == "重" and out[i] in ("chong2", "zhong4") and i+3 < n \
                and chars[i+1] == "重" and chars[i+2] == "关" and chars[i+3] in "上着了":
            # "重重关上大门/啪一下重重关上门"= 用力地 zhòng zhòng（用户确认）；
            # "重重关隘"(一层层)仍读 chóng chóng，不受影响。
            out[i] = "zhong4"
            out[i+1] = "zhong4"
        elif ch == "种" and out[i] == "zhong3" and i+1 < n \
                and chars[i+1] in "桃花李杏瓜菜田地稻麦谷苗木禾果粟" \
                and (i == 0 or chars[i-1] not in ZHONG_QUANT_PREV and chars[i-1] != "种"):
            # 种植动词 zhòng（君家种桃花/种花/种田）；种子、种类等名词义 zhǒng 不动。
            # 排除"一种花果/某种花卉/各种花草"（前字数量/指示词）和"种种因果"（叠词）。
            out[i] = "zhong4"
        elif ch == "种" and out[i] == "zhong3" and i+1 < n and chars[i+1] == "种":
            # "种种"两读判定（须早于三声变调，让变调读到最终音）：
            # 动词"种X"重叠→zhong4 zhong5（没事种种地/种种花/种种田）；
            # 形容词叠词"各种各样"→保持 zhong3（交变调层处理成 zhong2）。
            obj = chars[i+2] if i+2 < n else ""
            obj2 = chars[i+3] if i+3 < n else ""
            if obj in ZHONG_VERB_REDUPL_OBJ and obj not in "因果" and obj2 != "里":
                out[i] = "zhong4"      # 第一个种：动词 zhòng
                out[i+1] = "zhong5"    # 第二个种：重叠轻声
        elif ch == "中" and out[i] == "zhong4" and i > 0 \
                and chars[i-1] in ZHONG1_PREV \
                and (i + 1 >= n or chars[i+1] not in ZHONG4_NEXT) \
                and not (i + 1 < n and chars[i+1] == "的"
                         and i + 2 < n and chars[i+2] in ZHONG4_DE_NEXT):
            # 方位义"X中"读本调 zhōng（棋盒中/手中/罐中/城中…）：大词表没有
            # "N+中"方位词条，漏到单字兜底 zhong4（击中/中奖义）造成误读。
            # 动词"命中"义仍走默认 zhong4：触发动词（击/打/射/命/猜/看/相/考/
            # 选/点/砸/撞/投/切/压/测/算…）都不在语素表内；且"中"后接
            # ZHONG4_NEXT 语素（了/箭/枪/弹/招/奖/签/标/毒/暑/风/邪/计/意/用/靶/个）
            # 时不翻转，防"手掌中箭/信手中了一枪"这类"名词+中+动词宾语"误伤。
            out[i] = "zhong1"
    for i, ch in enumerate(chars):
        if not out[i]:
            continue
        prev = chars[i-1] if i > 0 else ""
        nxt = chars[i+1] if i + 1 < n else ""
        nxt2 = chars[i+2] if i + 2 < n else ""
        if ch == "地" and out[i] == "di4":
            if not nxt:
                # run 末的"地"：多为状语标记（慢慢地/深地/倾地/查地/单字"地"）。
                # "大地/满地/扫地/阵地/落地"等处所/宾语名词保持 di4；
                # "开门见山地/汗水地"等副词短语仍由 DI4_ADV_EXCLUDE 翻回 de5。
                prev2 = chars[i-2] if i >= 2 else ""
                if (prev in DI4_NATURE_PREV
                        and prev2 + prev not in DI4_ADV_EXCLUDE):
                    continue
                if prev in DI4_NOUN_END_PREV and prev2 + prev != "执着":
                    continue
                out[i] = "de5"
                continue
            if nxt in DE_NOUN_SUFFIX:
                continue
            # "满地找牙/满地都是血"的"地"是处所名词 di4，不因后接动词变 de5
            # 但"开门见山地/光明正大地/汗水地/恼火地"是副词短语，前两字命中排除集时仍变 de5
            prev2 = chars[i-2] if i >= 2 else ""
            if ((prev in DI4_NATURE_PREV and prev2 + prev not in DI4_ADV_EXCLUDE)
                    or (prev in DI4_NOUN_END_PREV and prev2 + prev != "执着")):
                continue
            # 默认状语 de5（err_recorder2 评测 281 条误读确认：白名单枚举不可持续，
            # 状语"X地+V"占绝对多数）。处所义由大词表整词（地上/外地/满地/当地…）
            # 与 DI4_NATURE_PREV 保护；"一地/满地/贴地"等已入 NATURE_PREV。
            out[i] = "de5"
        elif ch == "得":
            # 不依赖原始值（大词表可能直接给 de5/dei3）
            if nxt == "起":
                out[i] = "de5"          # V得起 huán de qǐ / 买得起
            elif prev in DEI3_PREV and nxt not in DEI3_KEEP_NEXT:
                out[i] = "dei3"         # 就得/总得/还得/都得/我得(必须)
            elif prev == "少" and nxt == "有":
                out[i] = "dei3"         # 最少得有
            elif prev in DEI3_PREV and nxt in "，。！；？":
                out[i] = "dei3"         # 下次得，垫个东西 / 好多事儿得干呢→停顿处=必须 děi
            elif out[i] == "de2" and nxt == "出" and prev in DE5_CHU_PREV:
                out[i] = "de5"          # 猜得出/看得出/想得出/说得出口（可能补语）
            elif out[i] == "de2" and nxt != "了" and nxt not in DE2_AFTER \
                    and prev not in DE2_KEEP_PREV \
                    and not (prev == "不" and not (i >= 2 and chars[i-2] in "恨舍巴怪")) \
                    and not (prev == "过" and i >= 2 and chars[i-2] == "功"):
                # de2 默认翻转 de5（err_recorder2 长尾 V+得+补语 白名单不可持续）：
                # 绷得/染得/淋得/亲得/闷得/整得…一律补语 de5。"得X"实义词（得到/
                # 得以/得逞/得罪/得分/得手/得偿/得意…）由 DE2_AFTER 保护；值得/
                # 难得/自得/获得…由 DE2_KEEP_PREV 保护；不得(入内/而知)保留 dé2，
                # 恨不得/舍不得/巴不得/怪不得仍翻转；功过得失保留 dé。
                out[i] = "de5"
            elif out[i] == "dei3" and prev not in DEI3_PREV and prev != "少":
                # 大词表把部分"得"误标成 děi（必须义）；非 modal 前字一律回补语 de5
                out[i] = "de5"
            elif (prev in DE_VERB or prev in DE2_PREV_EXTRA
                  or (prev == "不" and i >= 2 and chars[i-2] in "恨舍巴怪")) \
                    and nxt not in DE2_AFTER:
                out[i] = "de5"
        elif ch == "着" and out[i] in ("zhuo2", "zhao2", "zhao1"):
            # 校正统计：着绝大多数是动态助词 zhe5；仅以下两类保留本调。
            # 该规则下沉到字符级，覆盖 jieba 把"牵着手/着眼/沉着脸"切成整词块的情况。
            prev2 = chars[i-2] if i >= 2 else ""
            if nxt in ZHUO2_KEEP or prev in ("附", "执", "沉"):
                out[i] = "zhuo2"          # 着落/着装/着陆/着色/着重/着实/附着/执着/沉着
            elif nxt == "地" and prev and prev in "铲蹭擦贴拖滑踩划抹擦拭":
                out[i] = "zhe5"           # 铲着地滑来滑去：V+着+地（处所宾语），非"着地"着陆
            elif nxt == "凉" \
                    or (nxt == "火" and nxt2 not in "气光焰苗") \
                    or (nxt == "迷" and nxt2 not in "离茫") \
                    or nxt == "急" \
                    or (nxt == "地" and (not prev or prev not in "铲蹭擦贴拖滑踩划抹拭")) \
                    or prev in ("睡", "点", "找", "猜") \
                    or (prev in ("不", "没") and prev2 in ("睡", "点", "找")):
                out[i] = "zhao2"          # 着凉/着火/着急/着迷/着地/睡不着/点着
            else:
                out[i] = "zhe5"           # 牵着/想着/拿着/看着/随着…
        elif ch == "应" and out[i] == "ying1":
            # 应答义 yìng：单独成词或后接"道/声/答/允"。
            # "理应/应当/应该/反应/应酬"等由词组词典锁定，不走这里。
            if nxt in "道声答允了着":
                if not prev or prev not in "理该宜须允":
                    out[i] = "ying4"
        elif ch == "的" and out[i] in ("di4", "di2") and prev and prev not in DE_YU:
            out[i] = "de5"          # "小小的/美的"大词表给 di2，一并回状语/定语 de5
        elif ch == "观" and out[i] == "guan1" and nxt == "主":
            out[i] = "guan4"
        elif ch == "行" and out[i] == "xing2" and prev == "一" and nxt in ("人", "字"):
            out[i] = "hang2"
        elif ch == "还" and out[i] == "hai2":
            if nxt == "回":              # 还回(huán)去/来
                out[i] = "huan2"
            elif nxt == "以" and nxt2 == "颜":   # 还以颜色
                out[i] = "huan2"
            elif prev in ("偿", "归", "返") :
                out[i] = "huan2"         # 偿还/归还/返还未成词时兜底
            elif prev and prev in "得去要":
                out[i] = "huan2"         # 我得还他/我去还/要还钱：偿还义 huán
            elif nxt == "了" and nxt2 in "钱债账贷愿情人":
                out[i] = "huan2"         # 还了钱/还了债/还了人情：偿还义 huán
        elif ch == "长" and out[i] == "chang2":
            # 单字块"长"被 jieba 切开后默认 cháng；增长/生长义 zhǎng 按语境补回。
            # "绳子长了(两寸)"= cháng 不动（"了"后接名词本事/见识等才翻 zhǎng）。
            if (nxt and nxt in "本事见识学问记性心眼出息脾气力气胆子个子个儿尾巴翅膀高高大") \
                or (nxt == "了" and nxt2 and nxt2 in "本事见识学问记性心眼出息脾气力气胆子个子个儿") \
                or (prev and prev in "生增猛陡急忘没白才刚正在正"):
                out[i] = "zhang3"
        elif ch == "还" and out[i] == "huan2":
            # 全量自检发现：部分副词"还"(hái)被 pypinyin 误标 huán。
            # 后字是这些副词搭配时改回 hái（还顾得上/还伤了/还在/还来得及）。
            if nxt and nxt in "顾伤在得有是能会要想觉变又只情报" and prev not in ("偿", "归", "返", "交"):
                out[i] = "hai2"
        elif ch == "朝" and out[i] == "zhao1":
            # 朝廷/朝会义读 cháo；早晨义(朝阳/朝霞/朝露/朝夕/今朝)保持 zhāo
            if nxt and nxt in "会廷堂政臣野代贡聘仪班列议旨令纲贺参拜":
                out[i] = "chao2"
        elif ch == "倒" and out[i] == "dao4":
            # 倒下/倒塌/倒霉义 dǎo：大词表与 pypinyin 默认多标 dao4，按语境补回 dao3。
            # 只补高置信度场景，倾倒/副词/反向义(倒是/倒退/倒入...)保持 dao4。
            nxt2 = chars[i+2] if i + 2 < n else ""
            if nxt == "春" and nxt2 == "寒":        # 倒春寒读 dao4（用户确认）
                pass
            elif nxt in DAO4_NEXT:                  # 倒是/倒退/倒出/倒灌/倒立...保持
                pass
            elif nxt in DAO3_NEXT:                  # 倒塌/倒下/倒毙/倒霉/倒腾...
                out[i] = "dao3"
            elif prev in DAO3_PREV:                 # 摔倒/推倒/难倒/颠倒/拉倒...
                out[i] = "dao3"
            elif prev == "东" and nxt == "西":       # 东倒西歪
                out[i] = "dao3"
            elif nxt == "在" and (nxt2 in DAO3_ZAI or nxt2 == "了"):  # 倒在血泊/沙发上/倒在了
                out[i] = "dao3"
            elif nxt == "过" and nxt2 == "气" and prev and prev in "还没还喘缓顺":  # 倒不过气来
                out[i] = "dao3"
            elif nxt == "去" and prev and prev in "后仰斜栽歪跌坐池泳缸盆":  # 向后/后仰倒去/朝泳池倒去
                out[i] = "dao3"
            elif nxt == "了":
                window = "".join(chars[i+2:i+7])
                # 倾倒义保持 dao4：倒了一碗酒/倒了些茶/倒水倒了一个时辰/倒了七八分满
                if (any(c in LIQ_CONTAINER for c in window) or any(c in LIQ for c in window)
                        or any(t in window for t in DAO_TIME) or "手心" in window
                        or "身前" in window or "掌心" in window or window.startswith("些")):
                    pass
                else:                                # 其余"倒了"=倒下义 dao3
                    out[i] = "dao3"
        elif ch == "教" and out[i] == "jiao4":
            # 传授知识技能 jiāo vs 教育/宗教/教训/使令 jiào。
            # pypinyin 与大词表(及 g2pM)都把传授义误标 jiào，这里按语境修正。
            newpy = decide_pinyin.decide_jiao(i, chars)
            if newpy:
                out[i] = newpy
        elif ch == "一" and out[i] == "yi1":
            # 连读变调：后字去声/轻声->yi2，非去声->yi4；序数/词尾->yi1。
            # "万"加入排除集："万一"的"一"是词尾，读本调 yī（曾被误变成 yi4/yi2）。
            if prev not in ("第", "初", "十", "廿", "卅", "百", "千", "一", "万", "之", "同") and nxt != "一":
                nt = _next_tone(out, i)
                if nt in ("4", "5"):
                    out[i] = "yi2"          # 一个 yí ge（一+轻声同去声变阳平）
                elif nt in ("1", "2", "3"):
                    out[i] = "yi4"
        elif ch == "不" and out[i] in ("bu4", "bu1"):
            # 连读变调：后字去声->bu2
            if _next_tone(out, i) == "4":
                out[i] = "bu2"
        elif ch == "了" and out[i] == "liao3":
            # 动态助词"了"读 le5（err_recorder2：下[了]结论/破摔[了]…单字块漏网）。
            # 仅这些"了"字词保留 liǎo：了解/了结/了却/了然/了断/了账/了得(如)/
            # 不得了/了不得/受不了/直截了当/一了百了。
            if nxt and nxt in "解结却然断账得如" or (nxt == "不" and nxt2 == "得") \
                    or prev in ("截", "受") or (prev == "一" and nxt == "百"):
                pass
            else:
                out[i] = "le5"
        elif ch == "好" and out[i] == "hao4":
            # "好"读 hào 仅限"喜好/爱好"类动词义（好奇/好学/好强…，多为整词块）。
            # "好奇怪(好+奇怪)/好学生(好+学生)/好高兴"是程度副词 hǎo，被
            # "好奇/好学"整词块误带成 hao4；非上述动词义一律回 hao3。
            # "好事者"(好+事者 切坏时)也是 hào，豁免防误回。
            if not ((nxt == "奇" and nxt2 != "怪") or (nxt == "学" and nxt2 != "生")
                    or nxt in "强胜斗动问逸" or (nxt == "高" and nxt2 == "骛")
                    or (nxt == "事" and nxt2 == "者")):
                out[i] = "hao3"
        elif ch == "系" and out[i] == "xi4":
            # 系鞋带/系扣子 jì（打结）；系统/联系/关系等由整词块保护。
            if not nxt or nxt in "扣带鞋绳腰紧在开好这上":
                out[i] = "ji4"
        elif ch == "处" and out[i] == "chu4":
            # 相处/处理/处男 chǔ；处所/到处/好处 chù（整词块保护）。
            # 单字块"处得(相当不错)/处男/还是处(吧)"是动词/处男义 chǔ。
            if (nxt and nxt in "得男") or (prev and prev in "是还" and (not nxt or nxt in "，。吧！？ ")):
                out[i] = "chu3"
        elif ch == "中" and out[i] == "zhong1" \
                and ((nxt == "春" and nxt2 == "药") or (nxt == "的" and nxt2 == "药")):
            out[i] = "zhong4"   # 中(zhòng)春药/中的药性：中毒义，大词表单字给 zhong1
        elif ch == "操" and out[i] == "cao1" \
                and (nxt == "得" or (prev and prev in "白被让给把")
                     or (not prev and nxt != "起")):
            # run 开头单字"操"默认粗口 cao4；但"操起(斧头)"=cāo1，排除之
            out[i] = "cao4"     # 操(cao4)得/白操/被操：粗口动词；操场/操作等整词块不受影响
        elif ch == "看" and out[i] == "kan1" and nxt not in "守护紧":
            out[i] = "kan4"     # 看(kàn)门禁屏幕/回头看：单字块"看"默认 kàn（看守/看护 kān 由整词块与排除集保护）
        elif ch == "调" and out[i] == "diao4" \
                and (nxt == "酒" or (nxt == "半" and nxt2 == "天") or nxt == "和"):
            out[i] = "tiao2"    # 调酒/调和/调(了)半天 = 调配搅拌 tiáo；调出/调动/调查 diào
        elif ch == "当" and out[i] == "dang1" and nxt == "地" and nxt2 == "瓜":
            out[i] = "dang4"    # "当地瓜卖"=当+地瓜 dàng，非当地 dāngdì
    return out

# 词尾三声字跨词连读锁定：双音节词尾字不与后一词首字连读变调（手指/父母先例）。
# 值 None = 不限前字；字符串 = 前字白名单。
NO_CHAIN_FINAL = {
    "指": "手",        # 用手指点了点（父母/手指逐案锁定推广至此表）
    "母": "父",        # 父母子女
    "脸": None,        # 满脸懵懂/一脸茫然
    "许": None,        # 不许反悔/谁许你
    "长": "增生成",    # 增长很快/成长路上（zhang3 词尾；chang2 不触发连读无需锁）
    "眼": "利",        # 势利眼母子/势利眼母亲：词尾"眼"不与后词首字连读（前字白名单"利"防误伤眼影/眼底等）
}

def tone3_sandhi(py, chars=None):
    """全书通用三声连读变调：连续两个三声字，前字变阳平(3→2)，从左到右链式。
    严格按数字调朗读时须写实际变调（如 找你 zhao3 ni3→zhao2 ni3、很好 hen3 hao3→hen2 hao3）。
    - 轻声(5)、非三声不触发；dei3（必须义"得"，总得/就得）是锁定读音，
      既不变它、也不让它触发前字变调，避免破坏前几轮修复。
    - "种"读 zhong3 时锁定不变调：zhong2 不是"种"的规范读音，作为注音标注会被
      当成错音（各种/一种/这种/种子/种种等），且 v19 基线里本就无 zhong2。
    - 须在所有读音决策（语境修正/决策层/整词重查/块兜底）之后调用，基于最终读音。
    """
    out = list(py)
    for i in range(len(out) - 1):
        a, b = out[i], out[i + 1]
        if not a or not b:
            continue
        if a == "dei3" or b == "dei3":
            continue
        if a == "zhong3" and chars is not None and i < len(chars) and chars[i] == "种":
            # 例外：叠词"种种"——第一个"种"后接的也是"种"(zhong3)，属同类三声连读，
            # 应正常变 zhong2（用户明确要求"种种"首字 zhong2）。其余"各种/一种/
            # 这种/种子"的"种"锁定 zhong3（zhong2 非其规范音，会被当错音）。
            if not (i + 1 < len(chars) and chars[i + 1] == "种"):
                continue
        if a == "ni3" and chars is not None and i < len(chars) and chars[i] == "你" \
                and i + 2 < len(chars) and chars[i+1] == "死" and chars[i+2] == "鬼":
            # "你死鬼爹娘"是骂人话，"你"读本调 nǐ，不与后面的"死"跨词连读变 ni2。
            # 全书其余"你"+三声字(你可/你也/你有...)的 ni2 是正确三声变调，保持不动。
            continue
        if a.endswith("3") and chars is not None and i < len(chars) and chars[i] in NO_CHAIN_FINAL:
            # 双音节词尾字不与后一词首字跨词连读（与"手指/父母"同类）：
            # 满脸懵懂 lian2、不许反悔 xu2、增长很快 zhang2 等均为误伤。
            # 值为 None 表示不限前字；为字符串则前字必须在其中。
            pset = NO_CHAIN_FINAL[chars[i]]
            if pset is None or (i > 0 and chars[i-1] in pset):
                continue
        if a.endswith("3") and b.endswith("3"):
            out[i] = a[:-1] + "2"
    return out

def _next_tone(out, i):
    """取 i 之后第一个有效音节声调（1-5），无则 None。"""
    for j in range(i+1, min(i+4, len(out))):
        s = out[j]
        if s and len(s) >= 2 and s[-1] in "12345":
            return s[-1]
    return None

def annotate_run(run):
    chars = list(run)
    py = [item[0] for item in pinyin(
        run, style=Style.TONE3, heteronym=False,
        neutral_tone_with_five=True, v_to_u=False, errors=lambda x: [""],
    )]
    if len(py) != len(run):
        return run
    py = fix_context(chars, py)

    # 先记录 jieba 分块的 (起始, 长度, 词)
    words = []
    p = 0
    for word in jieba.lcut(run):
        words.append((p, len(word), word))
        p += len(word)

    # 高频虚词决策层：只对"单字成块"的位置覆盖（多字块是词典词，读音已可靠）
    single_pos = {start for start, k, _ in words if k == 1}
    # "得"需要 jieba 词性判据（结构助词 ud + 单独成词 = 补语 de5）。
    # 只对含"得"且有单字块"得"的 run 计算词性，避免全书无谓开销。
    de_pos_info = {}
    if "得" in chars and any(chars[s] == "得" for s in single_pos):
        p = 0
        for w, flag in pseg.cut(run):
            for j in range(len(w)):
                de_pos_info[p + j] = (flag, len(w), j)
            p += len(w)
    for start in single_pos:
        ch = chars[start]
        decider = decide_pinyin.DECIDE.get(ch)
        if decider:
            newpy = decider(start, chars, py[start])
            if newpy:
                py[start] = newpy
        extra_decider = decide_pinyin.DECIDE_EXTRA.get(ch)
        if extra_decider:
            newpy = extra_decider(start, chars, py[start], de_pos_info.get(start))
            if newpy:
                py[start] = newpy

    # 先把块级覆盖（专名整词重查 / X处兜底）应用回 py，让三声变调读到最终读音。
    # 变调是语音层规则，必须基于相邻字的实际读音，故放在所有词典/决策之后。
    for start, k, word in words:
        part = py[start:start + k]
        if len(part) != k:
            continue
        if word in NOVEL_KEYS:
            wp = [item[0] for item in pinyin(
                word, style=Style.TONE3, heteronym=False,
                neutral_tone_with_five=True, v_to_u=False, errors=lambda x: [""],
            )]
            if len(wp) == k and all(SYL.match(s) for s in wp):
                py[start:start + k] = wp
        if word in CHU_NOUN_BLOCKS and py[start + k - 1] == "chu3":
            py[start + k - 1] = "chu4"
        if word == "长长" and (start + k < len(chars) and chars[start + k] != "的"):
            # 叠词动词"长长见识/长长记性"= zhǎngzhǎng；"长长的"形容词由整词块保护
            py[start:start + k] = ["zhang3", "zhang3"]

    # 单字成块虚词兜底：长 run 中 jieba 切词粒度造成的漏网，只处理单字块，
    # 名词性"大地/扫地/地带/地点"等因是整词块而不会受影响。
    for start, k, word in words:
        if k != 1:
            continue
        if word == "操" and py[start] == "cao1" \
                and not (start + 1 < len(chars) and chars[start+1] == "起"):
            py[start] = "cao4"   # 感叹词"操！"/操你（"操起(斧头)"=cāo1 排除）
        elif word == "儿" and py[start] == "er2":
            # 单字块"儿"=儿化后缀读轻声 er5（这块儿/鼻音儿/一段儿时间/合伙儿）；
            # "女儿/儿子/婴儿"等实义由整词块保护，不会进这里。err_recorder2 39 条。
            py[start] = "er5"
        elif word == "倒" and py[start] == "dao4" and start + 1 >= len(chars):
            py[start] = "dao3"   # run 末尾单字"倒"=倒下；"倒是/倒退"等由语境规则保持 dao4
        elif word == "得" and py[start] == "de2":
            prev = chars[start-1] if start > 0 else ""
            nxt = chars[start+1] if start + 1 < len(chars) else ""
            if (prev not in DEI3_PREV and prev != "少"
                    and nxt not in DE2_AFTER and nxt != "了"):
                py[start] = "de5"
        elif word == "量" and py[start] == "liang4":
            py[start] = "liang2"  # 单字块"量"=动词 liáng（量体温/量长度）；产量/分量等整词块不受影响
        elif word == "露" and py[start] == "lu4" and start + 1 < len(chars) \
                and chars[start+1] in "不了出面脸马脚富怯头":
            py[start] = "lou4"    # 露脸/露马脚/露不出来 lòu；露出(书面)/暴露/披露等保持 lù
        elif word == "睛" and py[start] == "jing1" and start > 0 and chars[start-1] == "眼":
            py[start] = "jing5"   # 眼睛 yǎnjing 轻声（现汉）；覆盖"红着眼睛"等整词块
        elif word == "数" and py[start] == "shu4":
            py[start] = "shu3"    # 单字块"数"=动词 shǔ（数一数/数落）；数量/数字等整词块不受影响
        elif word == "假" and py[start] == "jia3" and start > 0 and chars[start-1] in "请薪放":
            py[start] = "jia4"    # 请(个)假/放假/带薪假 jià；真假/假话由词组保护 jiǎ
        elif word == "干" and py[start] == "gan1" and start + 1 < len(chars) \
                and chars[start+1] in "事正活点了起":
            py[start] = "gan4"    # 干正事/干点别的/干了 gàn；干净/干杯/干妈等整词或后接不受影响

    # 全书通用三声连读变调（基于最终读音，跨块边界自然处理：块间无标点的相邻字也变）
    py = tone3_sandhi(py, chars)

    # 常见儿化词合并式覆写：按字符位置写回，音节数==字数（末字 none5 占位），
    # 故不改变块对齐；jieba 把词切开（如"一 会儿"）也能命中。
    # 放在变调之后：zher4/none5 不参与三声变调，避免被误改。
    n = len(chars)
    i = 0
    while i < n:
        hit = None
        for w, syl in _ERHUA_SORTED:
            L = len(w)
            if i + L <= n and chars[i] == w[0] and "".join(chars[i:i + L]) == w:
                hit = (w, syl, L)
                break
        if hit is not None:
            _w, syl, L = hit
            py[i:i + L] = syl
            i += L
        else:
            i += 1

    # 组装：儿化词按整词边界输出，忽略 jieba 块（"一下儿"常被切成"一下"+"儿"，
    # 若按 jieba 块组装会变成 [[一下|yi2 xiar4]][[儿|none5]]，儿化音节落错字）。
    out = []
    p = 0
    while p < n:
        hit = None
        for w, syl in _ERHUA_SORTED:
            L = len(w)
            if p + L <= n and "".join(chars[p:p + L]) == w:
                hit = (w, syl, L)
                break
        if hit is not None:
            w, syl, L = hit
            out.append("[[" + w + "|" + " ".join(syl) + "]]")
            p += L
            continue
        # 非儿化：沿用原 jieba 块（找到覆盖 p 的块）
        for start, k, word in words:
            if start == p:
                part = py[start:start + k]
                if len(part) == k and all(SYL.match(s) for s in part):
                    out.append("[[" + word + "|" + " ".join(part) + "]]")
                else:
                    out.append(word)
                p += k
                break
        else:
            # jieba 块边界未对齐（理论上不会），逐字兜底
            out.append(chars[p])
            p += 1
    return "".join(out)

def annotate_line(line):
    return HAN.sub(lambda m: annotate_run(m.group(0)), line)

def main(src, dst, report_every=20000):
    n = 0
    with open(src, "r", encoding="utf-8", newline="") as fin, \
         open(dst, "w", encoding="utf-8", newline="") as fout:
        for line in fin:
            fout.write(annotate_line(line))
            n += 1
            if n % report_every == 0:
                print(f"processed {n} lines", flush=True)
    print(f"DONE {n} lines -> {dst}", flush=True)

if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        print("usage: annotate_tts.py SRC DST [REPORT_EVERY]", file=sys.stderr)
        sys.exit(2)
    main(sys.argv[1], sys.argv[2],
         int(sys.argv[3]) if len(sys.argv) == 4 else 20000)
