//! 语境规则栈：fix_context + DECIDE 决策器 + 三声变调。
//! 全部从 annotate_tts.py / decide_pinyin.py 逐行移植。
//!
//! 语义说明（与 Python 逐位对齐）：
//! - Python `x in set("...")`：集合成员，x 为空串时 False → 用 cs('\0') == false
//! - Python `x in "字集"`：子串判断，x 为空串时恒 True → 用 sin('\0') == true
//! - Python `x in ("a","b")`：元组成员 → 用 == 比较


// ---------- set(...) 类（空串 -> False） ----------
pub const DE5_AFTER: &str = "慢淡悄静徐猛忽倏骤突轻缓";
pub const DE_NOUN_SUFFIX: &str = "下上里内外中间方";
pub const DE_VERB: &str = "觉打看说晓记使做变写跑走吃玩拿买修学听问找想哭笑爬飞驶懂认追甩跳站坐躺停讲喊叫骂念读算住干办赢输争抢夺换摸撑扛握托推拉提撞踢踩抓撕扯咬嚼吞咽喝饮吸喘呼熬忍挨收捡挑担搬抬举端捧扶抱搂拽塞扔丢接送寄递传翻晒晾洗刷擦扫拖蹲铺盖织缝绣补钉凿挖填铲刨锯撬撬敲砸锤折弯扭掰捏掐戳捅顶压按挤掂试尝闻嗅瞅瞄瞥瞧瞪盯望视观察阅审批驳答回应答许诺拒绝接受给送卖离倒腾折腾闹搞弄治调管教指导引带领押运转递交付赔赚花消省攒储蓄存取借贷租雇请聘招征调遣派指挥命令吩咐嘱咐叮嘱告通知答复解解释陈述吓气急愁忙乐美羞慌疼累饿渴冷热喜惊躁笨蠢嫩死活混杀少免值舍";
pub const DE_VERB_EXTRA: &str = "朝去摇出响用向帮靠到叹唱射待抖挂掉漏绕缩要起串仰冒别堵岔弓弱往放斗沉泡滑漫直被谈蹭醒";
pub const DE2_PREV_EXTRA: &str = "睡烫衬哑激烧低困大凉包叠轻迈醉颠堵夹守拐拦浸涨湿灌熏瘦白硬磕细脏蒸骑猜想慢冷热酸甜吹好快强远苦辣慌怕乐美羞疼累饿渴急忙傻笨蠢嫩死活显隐明暗深浅长短宽厚薄重动冻亮紧演聊病散操晒绷浪啃装晕";
pub const DE2_AFTER: &str = "到以知罪分手势利闲空度逞胜救奖名宠志偿当力法体宜计靠意手病";
pub const DE2_KEEP_PREV: &str = "值难自获取夺赢博购换赚缴评考应猎各心";
pub const DI4_NATURE_PREV: &str = "满遍大天福此原缘草雪泥沙土水冰火山林田城街屋室院墙门河海江湖山底内贴一";
pub const DI4_NOUN_END_PREV: &str = "扫抹擦拖耕种翻倒落坠着钻爬趴躺站坐营阵战场基产领驻当本耕荒湿旱盐菜花果园墓陆圣仙工空";
pub const DE5_CHU_PREV: &str = "猜看想说讲认料算测估判瞧瞅听读想推断摸数晓知觉评论”）’\"。！？，、：";
pub const SI_SI1_PRED: &str = "缜细急微活单不重深澄纯敏灵巧清透慎密致乱";
pub const XINSI_MODIFIER: &str = "少怀门花小贼歪闲坏有没起动费黑机私心幼赤";
pub const SI_VERB_NEXT: &str = "量考索";
pub const DE_YU: &str = "目确标矢";
pub const DEI3_PREV: &str = "就总非还都我你他她咱那这可定是候也只早晚要肯免须天俩桌次事便儿";
pub const ZANG_ORGAN_PREV: &str = "心五内肝脾肾肺胰";
pub const DU_ANIMAL_PREV: &str = "鱼羊牛猪毛";
pub const ZHUO2_KEEP: &str = "落装陆色重实";
pub const ZHONG_VERB_REDUPL_OBJ: &str = "地田花菜树苗禾谷麦稻粟瓜果";
pub const ZHONG_QUANT_PREV: &str = "一某这那几各两三四五六七八九十多每半数整同别该";
pub const DAO3_NEXT: &str = "下塌毙伏灶霉台闭运腾卖手";
pub const DAO3_PREV: &str = "摔跌倒扑推撞绊压撂难问迷栽歪倾拉拜";
pub const DAO4_NEXT: &str = "是也退车飞出入水酒茶满灌流竖掠滑转序影立";
pub const LIQ_CONTAINER: &str = "碗杯壶瓶盅勺盆桶坛罐缸";
pub const LIQ: &str = "茶酒水汤酿液";
pub const DAO3_ZAI: &str = "血地床雪草大片泥水椅怀街板沙发一";
pub const ZHI_QUANT_PREV: &str = "一两三四五六七八九十百千万几这那有着整剩某另数半全双";
pub const ZHI_ADV_NEXT: &str = "是要能说不会得好管需见觉剩因在可看知当差敢等留想讲提做给让叫用过去来回起只身言语";
pub const WEI2_PREV: &str = "呼称成认作长化升定赞可许谓选拜封";
pub const WEI2_CALL_PREV: &str = "称呼谓";
pub const ZHONG1_PREV: &str = "手盒罐坛瓮缸桶盆盘碟碗盏杯壶瓶箱柜匣橱袋囊包兜筐篮屉怀袖口心目眼耳脑腹胸掌指喉嗓屋房殿宫府院庭廊堂厅室厨厕库仓窖牢狱城村镇庄街巷路桥园圃林山岭谷洞穴岛滩洲港湾海湖河江池井泉潭沟云雾雨雪风烟霞月星空中水火冰沙尘泥土石田军营帐幕阵队群圈笼栏巢窝丛堆架家族门户国州郡县省话文诗词歌曲戏剧书画图信梦影镜卷暗朝途期此其当之从于内无车马轿舟船厩槽灯烛炉鼎灶窑砚墨席座案局场关年病醉笑泪苦忙乱急险意人塔楼阁亭台祠庙庵观寺墙网坑";
pub const ZHONG4_NEXT: &str = "了箭枪弹招奖签标毒暑风邪计意用靶个春";
pub const JIAO4_PREV: &str = "三两各儒道佛魔释立掌宗正回调身领请讨受赐";
pub const JIAO1_NEXT: &str = "我你他她别过给出得完书拳剑字画棋课唱做写读制手";
pub const JIAO1_REN_NEXT2: &str = "做习拳下向立安剑学识武艺技";
pub const JIAO1_HUI_NEXT2: &str = "了徒弟我你他她人";
pub const JIAO1_BU_NEXT2: &str = "了会动好出懂起";
pub const ZHE5_VERB_PREV: &str = "盯望笑看掰揉攥瞧瞪眨帮量带拧陪翻擦念睁摇晃耷掐捏抚摸举抬按压抓扯拽使唤吃喝穿戴跟随守呆立停靠坐躺睡醒漂浮悬挂";
pub const DU_PREV: &str = "玄酆京帝首大成江都旧";
pub const DU_NEXT: &str = "城督护观门尉";
pub const ZHI1_PREV: &str = "一两三四五六七八九十几这那数整有着剩某另半全双";
pub const ZHI1_NEXT: &str = "身言语眼脚手";
pub const GENG1_PREV: &str = "三变打";
pub const GENG1_NEXT: &str = "改新替换迭漏夫";
pub const ZENG1_NEXT: &str = "祖孙掖";
pub const ZENG1_SKIP_PREV: &str = "也可未何不曾";
pub const ZHAO2_NEXT: &str = "凉火急迷魔地";
pub const ZHUO2_KEEP_NEXT: &str = "落装陆色";
pub const LIAO_NEXT2: &str = "无解结断";
pub const LIAO_REFIX: &str = "受免";
pub const JUAN_VERB_NEXT: &str = "了起成着袖裤被铺饼刃好藏入回上到在出开拢紧曲缩";

// ---------- "字集" 字符串类（空串 -> True） ----------
pub const S_道声答允: &str = "道声答允了着";
pub const S_理该宜须: &str = "理该宜须允";
pub const S_钱债账贷: &str = "钱债账贷愿情人";
pub const S_强胜斗动: &str = "强胜斗动问逸";
pub const S_扣带鞋绳: &str = "扣带鞋绳腰紧在开好这上";
pub const S_得男: &str = "得男";
pub const S_是还: &str = "是还";
pub const S_停顿: &str = "，。吧！？ ";
pub const S_多几半: &str = "多几半两三四十数整上完了一剑问脑";
pub const S_就还都也: &str = "就还都也未曾从全乎根压";
pub const S_铲蹭1: &str = "铲蹭擦贴拖滑踩划抹擦拭";
pub const S_铲蹭2: &str = "铲蹭擦贴拖滑踩划抹拭";
pub const S_还没还: &str = "还没还喘缓顺";
pub const S_我你他她人: &str = "我你他她人";
pub const S_自所野: &str = "自所野是还相";
pub const S_世之得男: &str = "世之得男理分罚境刑决对来";
pub const S_气光焰苗: &str = "气光焰苗";
pub const S_离茫: &str = "离茫";
pub const S_因是为着: &str = "因是为着";

// ---------- 元组/集合字面量（空串 -> False，多字符精确匹配） ----------
pub const DAO_TIME: [&str; 9] = ["时辰", "一阵", "半天", "一会儿", "一炷香", "七八分", "两成", "少得", "最少"];
pub const DI4_ADV_EXCLUDE: [&str; 10] = ["见山", "正大", "汗水", "泪水", "口水", "鼻水", "恼火", "怒火", "上火", "狠命"];
pub const WEI2_PREV2: [&str; 7] = ["称呼", "号称", "自称", "堪称", "尊称", "简称", "称为"];
pub const SHANG5_WORDS: [&str; 6] = ["名义上", "实际上", "表面上", "原则上", "基本上", "总体上"];
pub const NO_CHAIN_FINAL: [(char, &str); 10] = [
    ('指', "手"),
    ('母', "父"),
    ('脸', ""),   // None = 不限前字
    ('许', ""),
    ('长', "增生成仙"), // 仙长zhang3：尊称"长"不与后词首字连读（白名单"仙"防误伤队长/学长等）
    ('眼', "利"), // 势利眼母子/势利眼母亲：词尾"眼"不与后词首字连读（前字白名单"利"防误伤眼影/眼底等）
    ('藕', "白"), // 白藕等等：词尾"藕"ou3 不与后词首字连读（白名单"白"防误伤莲藕/藕断丝连等）
    ('手', "左"), // 左手五指：词尾"手"shou3 不与后词首字连读（白名单"左"防误伤右手/一把手/手心等）
    ('子', "石"), // 石子捡起来：词尾"子"zi3 不与后词首字连读（白名单"石"防误伤其他 zi3 词尾）
    ('己', "自"), // 自己使眼色：词尾"己"ji3 不与后词首字连读（白名单"自"防误伤知己/利己等）
];

#[inline]
pub fn cs(set: &str, c: char) -> bool {
    c != '\0' && set.chars().any(|x| x == c)
}

/// Python `x in "字集"`（x 可为空串：空串恒 True）
#[inline]
pub fn sin(c: char, set: &str) -> bool {
    c == '\0' || set.chars().any(|x| x == c)
}

/// Python `x not in "字集"`
#[inline]
pub fn natin(c: char, set: &str) -> bool {
    !sin(c, set)
}

#[inline]
fn at(chars: &[char], i: isize) -> char {
    if i < 0 || i as usize >= chars.len() {
        '\0'
    } else {
        chars[i as usize]
    }
}

#[inline]
fn has(c: char) -> bool {
    c != '\0'
}

// ---------- _next_tone ----------
pub fn next_tone(out: &[String], i: usize) -> Option<char> {
    let end = (i + 4).min(out.len());
    for j in i + 1..end {
        let s = &out[j];
        if !s.is_empty() && s.len() >= 2 {
            let last = s.chars().last().unwrap();
            if ('1'..='5').contains(&last) {
                return Some(last);
            }
        }
    }
    None
}

// ---------- fix_context ----------
pub fn fix_context(chars: &[char], py: Vec<String>) -> Vec<String> {
    let n = chars.len();
    let mut out = py;
    let c = |i: isize| -> char { at(chars, i) };

    // ---- 第一轮：预修正 ----
    for i in 0..n {
        let ch = chars[i];
        let cur = out[i].clone();
        if ch == '什' && (cur == "shi2" || cur == "shen2") && i + 1 < n && chars[i + 1] == '么' {
            out[i] = "shen3".into();
        } else if ch == '么' && cur == "mo3" && i > 0 && chars[i - 1] == '什' {
            out[i] = "me5".into();
        } else if ch == '刚' && cur == "gang5" && i > 0 && chars[i - 1] == '刚' {
            out[i] = "gang1".into();
        } else if ch == '叨' && cur == "dao1" && i > 0 && cs("念唠絮", chars[i - 1]) {
            out[i] = "dao5".into();
        } else if ch == '栅' && cur == "shan1" {
            out[i] = "zha4".into();
        } else if ch == '白' && cur == "bai2" && i > 0 && chars[i - 1] == '明' {
            out[i] = "bai5".into();
        } else if ch == '生' && cur == "sheng1" && i > 0 && chars[i - 1] == '先' {
            out[i] = "sheng5".into();
        } else if ch == '思' && cur == "si1" && i > 0 && chars[i - 1] == '心' {
            let nxt_c = if i + 1 < n { chars[i + 1] } else { '\0' };
            let prev2 = c(i as isize - 2);
            let prev32: String =
                if i >= 3 { chars[i - 3..i - 1].iter().collect() } else { String::new() };
            if cs(SI_VERB_NEXT, nxt_c) {
                continue;
            }
            if cs(XINSI_MODIFIER, prev2)
                || prev32 == "少年"
                || prev32 == "老年"
                || !cs(SI_SI1_PRED, nxt_c)
            {
                out[i] = "si5".into();
            }
        } else if ch == '只' && (cur == "zhi3" || cur == "zhi2") {
            let prev = c(i as isize - 1);
            let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
            if cs(ZHI_QUANT_PREV, prev) && !cs(&ZHI_ADV_NEXT, nxt) {
                out[i] = "zhi1".into();
            }
        } else if ch == '为' && cur == "wei4" {
            let prev = c(i as isize - 1);
            let prev2: String = if i >= 2 { chars[i - 2..i].iter().collect() } else { String::new() };
            let prev5: String = chars[i.saturating_sub(5)..i].iter().collect();
            let has_call = prev5.chars().any(|x| cs(WEI2_CALL_PREV, x))
                && !last_n_chars(&prev5, 2).contains("因");
            if natin(prev, S_因是为着)
                && (cs(WEI2_PREV, prev) || WEI2_PREV2.contains(&prev2.as_str()) || has_call)
            {
                out[i] = "wei2".into();
            }
        } else if ch == '上' && cur == "shang4" && i >= 2 {
            let tri: String = chars[i - 2..i + 1].iter().collect();
            if SHANG5_WORDS.contains(&tri.as_str()) {
                out[i] = "shang5".into();
            }
        } else if ch == '脏' && cur == "zang4" {
            let prev = c(i as isize - 1);
            let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
            if !cs(ZANG_ORGAN_PREV, prev) && nxt != '腑' {
                out[i] = "zang1".into();
            }
        } else if ch == '肚' && cur == "du3" {
            let prev = c(i as isize - 1);
            let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
            if (nxt == '子' || nxt == '儿') && !cs(DU_ANIMAL_PREV, prev) {
                out[i] = "du4".into();
            }
        } else if ch == '肚' && cur == "du4" {
            if i >= 2 && chars[i - 1] == '毛' && cs("牛羊猪", chars[i - 2]) {
                out[i] = "du3".into();
            }
        } else if ch == '了' && cur == "liao3" && i >= 2 && chars[i - 1] == '好'
            && cs("说约讲谈定商", chars[i - 2])
        {
            out[i] = "le5".into();
        } else if ch == '没' && cur == "mo4" && i + 1 < n && chars[i + 1] == '过' {
            let prev_c = c(i as isize - 1);
            let nxt2 = if i + 2 < n { chars[i + 2] } else { '\0' };
            if (has(nxt2) && sin(nxt2, S_多几半)) || sin(prev_c, S_就还都也) {
                out[i] = "mei2".into();
            }
        } else if ch == '铺' && cur == "pu4" && i + 1 < n
            && sin(chars[i + 1], "以设垫盖展开满在着了下上床路被陈")
        {
            out[i] = "pu1".into();
        } else if ch == '蒙' && cur == "meng2" && i > 0 && chars[i - 1] == '坑'
            && i + 1 < n && chars[i + 1] == '拐'
        {
            out[i] = "meng1".into();
        } else if ch == '重'
            && (cur == "chong2" || cur == "zhong4")
            && i + 3 < n
            && chars[i + 1] == '重'
            && chars[i + 2] == '关'
            && sin(chars[i + 3], "上着了")
        {
            out[i] = "zhong4".into();
            out[i + 1] = "zhong4".into();
        } else if ch == '种' && cur == "zhong3" && i + 1 < n
            && cs("桃花李杏瓜菜田地稻麦谷苗木禾果粟", chars[i + 1])
            && (i == 0
                || (!cs(ZHONG_QUANT_PREV, chars[i - 1]) && chars[i - 1] != '种'))
        {
            out[i] = "zhong4".into();
        } else if ch == '种' && cur == "zhong3" && i + 1 < n && chars[i + 1] == '种' {
            let obj = if i + 2 < n { chars[i + 2] } else { '\0' };
            let obj2 = if i + 3 < n { chars[i + 3] } else { '\0' };
            if cs(ZHONG_VERB_REDUPL_OBJ, obj) && natin(obj, "因果") && obj2 != '里' {
                out[i] = "zhong4".into();
                out[i + 1] = "zhong5".into();
            }
        } else if ch == '中' && cur == "zhong4" && i > 0 && cs(ZHONG1_PREV, chars[i - 1]) {
            let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
            let cond_next = i + 1 >= n || !cs(&ZHONG4_NEXT, nxt);
            let cond_de = !(i + 1 < n && nxt == '的' && i + 2 < n && chars[i + 2] == '药');
            if cond_next && cond_de {
                out[i] = "zhong1".into();
            }
        }
    }

    // ---- 第二轮：主语境规则 ----
    for i in 0..n {
        if out[i].is_empty() {
            continue;
        }
        let ch = chars[i];
        let cur = out[i].clone();
        let prev = c(i as isize - 1);
        let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
        let nxt2 = if i + 2 < n { chars[i + 2] } else { '\0' };
        let prev_n = has(prev);
        let nxt_n = has(nxt);

        if ch == '地' && cur == "di4" {
            if !nxt_n {
                let prev2 = c(i as isize - 2);
                let pp: String = if i >= 2 { chars[i - 2..i].iter().collect() } else { String::new() };
                if cs(DI4_NATURE_PREV, prev) && !DI4_ADV_EXCLUDE.contains(&pp.as_str()) {
                    continue;
                }
                if cs(DI4_NOUN_END_PREV, prev) && pp != "执着" {
                    continue;
                }
                out[i] = "de5".into();
                continue;
            }
            if cs(DE_NOUN_SUFFIX, nxt) {
                continue;
            }
            let prev2 = c(i as isize - 2);
            let pp: String = if i >= 2 { chars[i - 2..i].iter().collect() } else { String::new() };
            if (cs(DI4_NATURE_PREV, prev) && !DI4_ADV_EXCLUDE.contains(&pp.as_str()))
                || (cs(DI4_NOUN_END_PREV, prev) && pp != "执着")
            {
                continue;
            }
            out[i] = "de5".into();
        } else if ch == '得' {
            // DEI3_KEEP_NEXT = DE2_AFTER | {"了","出"}
            if nxt == '起' {
                out[i] = "de5".into();
            } else if prev_n && cs(DEI3_PREV, prev)
                && !cs(DE2_AFTER, nxt) && nxt != '了' && nxt != '出'
            {
                out[i] = "dei3".into();
            } else if prev == '少' && nxt == '有' {
                out[i] = "dei3".into();
            } else if prev_n && cs(DEI3_PREV, prev) && sin(nxt, "，。！；？") {
                out[i] = "dei3".into();
            } else if cur == "de2" && nxt == '出' && cs(DE5_CHU_PREV, prev) {
                out[i] = "de5".into();
            } else if cur == "de2"
                && nxt != '了'
                && !cs(DE2_AFTER, nxt)
                && !cs(DE2_KEEP_PREV, prev)
                && !(prev == '不' && !(i >= 2 && cs("恨舍巴怪", chars[i - 2])))
                && !(prev == '过' && i >= 2 && chars[i - 2] == '功')
            {
                out[i] = "de5".into();
            } else if cur == "dei3" && !cs(DEI3_PREV, prev) && prev != '少' {
                out[i] = "de5".into();
            } else if ((cs(DE_VERB, prev) || cs(DE2_PREV_EXTRA, prev))
                || (prev == '不' && i >= 2 && cs("恨舍巴怪", chars[i - 2])))
                && !cs(DE2_AFTER, nxt)
            {
                out[i] = "de5".into();
            }
        } else if ch == '着' && (cur == "zhuo2" || cur == "zhao2" || cur == "zhao1") {
            let prev2 = c(i as isize - 2);
            if cs(ZHUO2_KEEP, nxt) || prev == '附' || prev == '执' || prev == '沉' {
                out[i] = "zhuo2".into();
            } else if nxt == '地' && prev_n && sin(prev, S_铲蹭1) {
                out[i] = "zhe5".into();
            } else if nxt == '凉'
                || (nxt == '火' && natin(nxt2, S_气光焰苗))
                || (nxt == '迷' && natin(nxt2, S_离茫))
                || nxt == '急'
                || (nxt == '地' && (!prev_n || natin(prev, S_铲蹭2)))
                || prev == '睡'
                || prev == '点'
                || prev == '找'
                || prev == '猜'
                || ((prev == '不' || prev == '没') && i >= 2 && cs("睡点找", chars[i - 2]))
            {
                out[i] = "zhao2".into();
            } else {
                out[i] = "zhe5".into();
            }
        } else if ch == '应' && cur == "ying1" {
            if sin(nxt, S_道声答允) {
                if !prev_n || natin(prev, S_理该宜须) {
                    out[i] = "ying4".into();
                }
            }
        } else if ch == '的' && (cur == "di4" || cur == "di2") && prev_n && !cs(DE_YU, prev) {
            out[i] = "de5".into();
        } else if ch == '观' && cur == "guan1" && nxt == '主' {
            out[i] = "guan4".into();
        } else if ch == '行' && cur == "xing2" && prev == '一' && (nxt == '人' || nxt == '字') {
            out[i] = "hang2".into();
        } else if ch == '还' && cur == "hai2" {
            if nxt == '回' {
                out[i] = "huan2".into();
            } else if nxt == '以' && nxt2 == '颜' {
                out[i] = "huan2".into();
            } else if prev == '偿' || prev == '归' || prev == '返' {
                out[i] = "huan2".into();
            } else if prev_n && sin(prev, "得去要") {
                out[i] = "huan2".into();
            } else if nxt == '了' && sin(nxt2, S_钱债账贷) {
                out[i] = "huan2".into();
            }
        } else if ch == '长' && cur == "chang2" {
            if (nxt_n && sin(nxt, "本事见识学问记性心眼出息脾气力气胆子个子个儿尾巴翅膀高高大"))
                || (nxt == '了' && has(nxt2) && sin(nxt2, "本事见识学问记性心眼出息脾气力气胆子个子个儿"))
                || (prev_n && sin(prev, "生增猛陡急忘没白才刚正在正"))
            {
                out[i] = "zhang3".into();
            }
        } else if ch == '还' && cur == "huan2" {
            if nxt_n && sin(nxt, "顾伤在得有是能会要想觉变又只情报")
                && prev != '偿' && prev != '归' && prev != '返' && prev != '交'
            {
                out[i] = "hai2".into();
            }
        } else if ch == '朝' && cur == "zhao1" {
            if nxt_n && sin(nxt, "会廷堂政臣野代贡聘仪班列议旨令纲贺参拜") {
                out[i] = "chao2".into();
            }
        } else if ch == '倒' && cur == "dao4" {
            if nxt == '春' && nxt2 == '寒' {
                // 倒春寒保持 dao4
            } else if cs(DAO4_NEXT, nxt) {
                // 保持 dao4
            } else if cs(DAO3_NEXT, nxt) {
                out[i] = "dao3".into();
            } else if cs(DAO3_PREV, prev) {
                out[i] = "dao3".into();
            } else if prev == '东' && nxt == '西' {
                out[i] = "dao3".into();
            } else if nxt == '在' && (cs(DAO3_ZAI, nxt2) || nxt2 == '了') {
                out[i] = "dao3".into();
            } else if nxt == '过' && nxt2 == '气' && prev_n && sin(prev, S_还没还) {
                out[i] = "dao3".into();
            } else if nxt == '去' && prev_n && sin(prev, "后仰斜栽歪跌坐池泳缸盆") {
                out[i] = "dao3".into();
            } else if nxt == '了' {
                let window: String = chars[(i + 2).min(n)..(i + 7).min(n)].iter().collect();
                let liq_hit = window.chars().any(|x| cs(LIQ_CONTAINER, x))
                    || window.chars().any(|x| cs(LIQ, x))
                    || DAO_TIME.iter().any(|t| window.contains(t))
                    || window.contains("手心")
                    || window.contains("身前")
                    || window.contains("掌心")
                    || window.starts_with('些');
                if !liq_hit {
                    out[i] = "dao3".into();
                }
            }
        } else if ch == '教' && cur == "jiao4" {
            if let Some(newpy) = decide_jiao(i, chars) {
                out[i] = newpy;
            }
        } else if ch == '一' && cur == "yi1" {
            let ordinal = ['第', '初', '十', '廿', '卅', '百', '千', '一', '万', '之', '同'];
            if !ordinal.contains(&prev) && nxt != '一' {
                match next_tone(&out, i) {
                    Some('4') | Some('5') => out[i] = "yi2".into(),
                    Some('1') | Some('2') | Some('3') => out[i] = "yi4".into(),
                    _ => {}
                }
            }
        } else if ch == '不' && (cur == "bu4" || cur == "bu1") {
            if next_tone(&out, i) == Some('4') {
                out[i] = "bu2".into();
            }
        } else if ch == '了' && cur == "liao3" {
            let keep = (nxt_n && sin(nxt, "解结却然断账得如"))
                || (nxt == '不' && nxt2 == '得')
                || prev == '截'
                || prev == '受'
                || (prev == '一' && nxt == '百');
            if !keep {
                out[i] = "le5".into();
            }
        } else if ch == '好' && cur == "hao4" {
            // "好事者"(好+事者 切坏时)也是 hào，豁免防误回
            let keep = (nxt == '奇' && nxt2 != '怪')
                || (nxt == '学' && nxt2 != '生')
                || sin(nxt, S_强胜斗动)
                || (nxt == '高' && nxt2 == '骛')
                || (nxt == '事' && nxt2 == '者')
                || (nxt == '面' && nxt2 == '子'); // 好面子/最好面子：hào，防被降回 hao3
            if !keep {
                out[i] = "hao3".into();
            }
        } else if ch == '系' && cur == "xi4" {
            if !nxt_n || sin(nxt, S_扣带鞋绳) {
                out[i] = "ji4".into();
            }
        } else if ch == '处' && cur == "chu4" {
            if (nxt_n && sin(nxt, S_得男))
                || (prev_n && sin(prev, S_是还) && (!nxt_n || sin(nxt, S_停顿)))
            {
                out[i] = "chu3".into();
            }
        } else if ch == '中' && cur == "zhong1"
            && ((nxt == '春' && nxt2 == '药') || (nxt == '的' && nxt2 == '药'))
        {
            out[i] = "zhong4".into();
        } else if ch == '操' && cur == "cao1" {
            if nxt == '得'
                || (prev_n && sin(prev, "白被让给把"))
                || (!prev_n && nxt != '起')
            {
                out[i] = "cao4".into();
            }
        } else if ch == '看' && cur == "kan1" && natin(nxt, "守护紧") {
            out[i] = "kan4".into();
        } else if ch == '调' && cur == "diao4" {
            if nxt == '酒' || (nxt == '半' && nxt2 == '天') || nxt == '和' {
                out[i] = "tiao2".into();
            }
        } else if ch == '当' && cur == "dang1" && nxt == '地' && nxt2 == '瓜' {
            out[i] = "dang4".into();
        }
    }
    out
}

/// 取字符串最后 n 个字符
fn last_n_chars(s: &str, n: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    let start = chars.len().saturating_sub(n);
    chars[start..].iter().collect()
}

// ---------- DECIDE 决策器（decide_pinyin.py 移植） ----------
pub fn decide_de(_i: usize, _chars: &[char], cur: &str) -> Option<String> {
    if cur == "di2" || cur == "di1" || cur == "di4" {
        Some("de5".into())
    } else {
        None
    }
}

pub fn decide_le(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "liao3" {
        return None;
    }
    let n = chars.len();
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
    let nxt2 = if i + 2 < n { chars[i + 2] } else { '\0' };
    if nxt == '无' && (nxt2 == '数' || nxt2 == '奈' || nxt2 == '非') {
        return Some("le5".into());
    }
    if nxt == '解' && cs("释忧馋闷渴恨嘲气颐", nxt2) {
        return Some("le5".into());
    }
    if cs(LIAO_NEXT2, nxt) || nxt == '事' || cs(LIAO_REFIX, prev) {
        return Some("liao3".into());
    }
    if nxt == '不' && nxt2 == '得' {
        return Some("liao3".into());
    }
    if prev == '一' && nxt == '了' {
        return Some("liao3".into());
    }
    Some("le5".into())
}

pub fn decide_geng(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "geng1" {
        return None;
    }
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if cs(GENG1_PREV, prev) || cs(GENG1_NEXT, nxt) {
        Some("geng1".into())
    } else {
        Some("geng4".into())
    }
}

pub fn decide_zeng(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "zeng1" {
        return None;
    }
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if cs(ZENG1_SKIP_PREV, prev) {
        Some("ceng2".into())
    } else if cs(ZENG1_NEXT, nxt) {
        Some("zeng1".into())
    } else {
        Some("ceng2".into())
    }
}

pub fn decide_he(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "huo2" && cur != "huo4" && cur != "hu2" {
        return None;
    }
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    let nxt2 = if i + 2 < chars.len() { chars[i + 2] } else { '\0' };
    if (nxt == '面' || nxt == '药') && !cs("瓶铺家丸方材剂房部点", nxt2) {
        return Some("huo2".into());
    }
    if nxt2 == '稀' && nxt == '稀' {
        return Some("huo4".into());
    }
    Some("he2".into())
}

pub fn decide_zhe(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "zhuo2" && cur != "zhao2" {
        return None;
    }
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if cs(ZHE5_VERB_PREV, prev) {
        return Some("zhe5".into());
    }
    if cur == "zhao2" {
        return Some("zhao2".into());
    }
    if cs(ZHAO2_NEXT, nxt) {
        return Some("zhao2".into());
    }
    if cs(ZHUO2_KEEP_NEXT, nxt) || prev == '附' {
        return Some("zhuo2".into());
    }
    Some("zhe5".into())
}

pub fn decide_dou(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "du1" {
        return None;
    }
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if cs(DU_PREV, prev) || cs(DU_NEXT, nxt) {
        Some("du1".into())
    } else {
        Some("dou1".into())
    }
}

pub fn decide_zhi(i: usize, chars: &[char], cur: &str) -> Option<String> {
    let n = chars.len();
    if cur == "zhi1" {
        let prev = if i > 0 { chars[i - 1] } else { '\0' };
        let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
        if cs(ZHI1_PREV, prev) || cs(ZHI1_NEXT, nxt) {
            return Some("zhi1".into());
        }
        return Some("zhi3".into());
    }
    if cur == "zhi3" || cur == "zhi2" {
        let prev = if i > 0 { chars[i - 1] } else { '\0' };
        let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
        if cs(ZHI1_PREV, prev) && !cs(&ZHI_ADV_NEXT, nxt) {
            return Some("zhi1".into());
        }
    }
    None
}

pub fn decide_yu(_i: usize, _chars: &[char], cur: &str) -> Option<String> {
    if cur == "yu2" {
        Some("yu3".into())
    } else {
        None
    }
}

pub fn decide_de_modal(
    i: usize,
    chars: &[char],
    cur: &str,
    extra: Option<(String, usize, usize)>,
) -> Option<String> {
    if cur != "de2" {
        return None;
    }
    let (flag, wlen, idx) = extra?;
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    if cs("就总非还都我你他她咱", prev) {
        return None;
    }
    if flag == "ud" && wlen == 1 && idx == 0 {
        Some("de5".into())
    } else {
        None
    }
}

pub fn decide_juan(i: usize, chars: &[char]) -> Option<String> {
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if cs(JUAN_VERB_NEXT, nxt) {
        return Some("juan3".into());
    }
    if i >= 2 && chars[i - 1] == '了' && chars[i - 2] == '卷' {
        return Some("juan3".into());
    }
    Some("juan4".into())
}

pub fn decide_chu(i: usize, chars: &[char], cur: &str) -> Option<String> {
    if cur != "chu3" {
        return None;
    }
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < chars.len() { chars[i + 1] } else { '\0' };
    if sin(prev, S_自所野) || sin(nxt, S_世之得男) {
        return None;
    }
    Some("chu4".into())
}

pub fn decide_jiao(i: usize, chars: &[char]) -> Option<String> {
    let n = chars.len();
    let prev = if i > 0 { chars[i - 1] } else { '\0' };
    let nxt = if i + 1 < n { chars[i + 1] } else { '\0' };
    let nxt2 = if i + 2 < n { chars[i + 2] } else { '\0' };
    let nxt3 = if i + 3 < n { chars[i + 3] } else { '\0' };
    if prev == '一' && i >= 2 && chars[i - 2] == '教' {
        return Some("jiao1".into());
    }
    if nxt == '一' && nxt2 == '教' {
        return Some("jiao1".into());
    }
    if cs(JIAO4_PREV, prev) {
        return None;
    }
    if nxt == '人' {
        if cs(JIAO1_REN_NEXT2, nxt2) || (nxt2 == '如' && nxt3 == '何') {
            return Some("jiao1".into());
        }
        return None;
    }
    if nxt == '教' {
        return if sin(nxt2, S_我你他她人) {
            Some("jiao1".into())
        } else {
            None
        };
    }
    if nxt == '会' {
        return if cs(JIAO1_HUI_NEXT2, nxt2) {
            Some("jiao1".into())
        } else {
            None
        };
    }
    if nxt == '不' {
        if nxt2 == '严' {
            return None;
        }
        return if cs(JIAO1_BU_NEXT2, nxt2) {
            Some("jiao1".into())
        } else {
            None
        };
    }
    if cs(JIAO1_NEXT, nxt) {
        return Some("jiao1".into());
    }
    None
}

// ---------- tone3_sandhi ----------
pub fn tone3_sandhi(chars: &[char], py: Vec<String>) -> Vec<String> {
    let mut out = py;
    let len = out.len();
    for i in 0..len.saturating_sub(1) {
        let a = out[i].clone();
        let b = out[i + 1].clone();
        if a.is_empty() || b.is_empty() {
            continue;
        }
        if a == "dei3" || b == "dei3" {
            continue;
        }
        if a == "zhong3" && i < chars.len() && chars[i] == '种' {
            if !(i + 1 < chars.len() && chars[i + 1] == '种') {
                continue;
            }
        }
        if a == "ni3"
            && i < chars.len()
            && chars[i] == '你'
            && i + 2 < chars.len()
            && chars[i + 1] == '死'
            && chars[i + 2] == '鬼'
        {
            continue;
        }
        if a.ends_with('3') {
            if let Some((_, pset)) = NO_CHAIN_FINAL
                .iter()
                .find(|(k, _)| *k == chars.get(i).copied().unwrap_or('\0'))
            {
                let pass = pset.is_empty() || (i > 0 && pset.contains(chars[i - 1]));
                if pass {
                    continue;
                }
            }
        }
        if a.ends_with('3') && b.ends_with('3') {
            let mut s = a;
            s.pop();
            s.push('2');
            out[i] = s;
        }
    }
    out
}
