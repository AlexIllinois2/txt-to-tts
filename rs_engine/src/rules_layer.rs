//! 增量规则层：frontend_rules.py 的 Rust 移植（merged_unified_rule.txt 解析与应用）。
//!
//! 与 Python 版逐语义对应：
//!   - TEXT 方言：[a|b] 备选 → (?:a|b)；空备选 → 永不匹配；[^x|y] 去掉 |
//!   - WORD_INSIDE(0/-1)：目标首字在其 jieba 词内的位置（用引擎内置分词，桌面无 jieba）
//!   - 读音：hua4 完整音节 / *n 只改声调 / none5 儿化占位 → er5 / pianr1 → pian1
//!   - 应用顺序：文件顺序逐条，后条覆盖前条（merged 先，外挂 LINES 后 → 外挂最高权重）
//!   - 结构对不上（标签字序列 ≠ 原文汉字投影）原样返回，绝不硬改
//!
//! Python 版的 override(raw, annotated) 外挂钩子不支持（需解释器），检测由
//! Kotlin 侧负责（RuleManager 抽取外挂 .py 的 LINES 文本后经 JNI 传入）。

use fancy_regex::Regex;
use std::sync::Arc;

use crate::data::Data;
use crate::jieba;

// ---- 常量正则（与 frontend_rules.py 逐字符一致）----

/// 与 PinyinInline.java 的 TAG 正则一致（两个捕获组：词 + 拼音列）。
pub static TAG_OK: &str = r"\[\[([^|\[\]]{1,24})\|([^\[\]]{1,80})\]\]";
static SYL: &str = r"^[a-züv]+[1-5]$";
/// er 是独立韵母：要求 r 前 base ≥2 字母，排除 e+er 结构。
static ERHUA: &str = r"^([a-züv]{2,})r([1-5])$";
static COND: &str = r"^(TEXT|WORD_INSIDE|PINYIN|POS)\((.*)\)$";
static IS_PRON: &str = r"^\*\d+$|^none\d+$|^[a-zA-ZüÜ]+[0-9]$";
/// 汉字 run（= annotate_tts.HAN）
static HAN_RUN: &str = "[\u{3400}-\u{4dbf}\u{4e00}-\u{9fff}\u{f900}-\u{faff}]+";
/// SSML 放行（frontend_adapter._SSML）
static SSML: &str = r"(?i)<\s*(speak|phoneme)\b";

static HEADERS: [&str; 7] = [
    "移除:", "新增:", "去重:", "分组:", "排序:", "表单定义:", "页面操作:",
];

pub struct Rule {
    word: String,
    pron: Vec<String>,
    text_res: Vec<Regex>,
    text_nots: Vec<Regex>,
    wi: Vec<(bool, i32)>,
}

// ---- 解析辅助（_balance/_strip_comment/_tokens/_is_pron/_dialect）----

fn balance(s: &str) -> i32 {
    let mut d = 0;
    for ch in s.chars() {
        if ch == '(' || ch == '[' {
            d += 1;
        } else if ch == ')' || ch == ']' {
            d -= 1;
        }
    }
    d
}

fn strip_comment(line: &str) -> &str {
    let mut depth = 0i32;
    let mut prev_space = true;
    for (i, ch) in line.char_indices() {
        match ch {
            '(' | '[' => depth += 1,
            ')' | ']' => depth = (depth - 1).max(0),
            '#' if depth == 0 && prev_space => return &line[..i],
            _ => {}
        }
        prev_space = ch.is_whitespace();
    }
    line
}

fn tokens(line: &str) -> Vec<String> {
    let body = strip_comment(line).trim();
    if body.is_empty() {
        return vec![];
    }
    let mut out = vec![];
    let mut pending = String::new();
    let mut depth = 0i32;
    for p in body.split_whitespace() {
        if !pending.is_empty() {
            pending.push(' ');
        }
        pending.push_str(p);
        depth += balance(p);
        if depth <= 0 {
            out.push(std::mem::take(&mut pending));
            depth = 0;
        }
    }
    if !pending.is_empty() {
        out.push(pending);
    }
    out
}

fn is_pron(t: &str) -> bool {
    static RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    RE.get_or_init(|| Regex::new(IS_PRON).unwrap())
        .is_match(t)
        .unwrap_or(false)
}

/// TEXT 方言 → Rust regex：[a|b] 备选转 (?:a|b)，其余原样。
/// 空备选编译成永不命中（用 [^\s\S] 等价替代 Python 的 (?!)）。
fn dialect(pat: &str) -> String {
    let chars: Vec<char> = pat.chars().collect();
    let mut out = String::new();
    let mut i = 0usize;
    let n = chars.len();
    while i < n {
        let c = chars[i];
        if c != '[' {
            out.push(c);
            i += 1;
            continue;
        }
        // 找 ']'（字节偏移用于回写时保持原样：直接从 chars 重建）
        let mut j = None;
        for k in i + 1..n {
            if chars[k] == ']' {
                j = Some(k);
                break;
            }
        }
        let Some(j) = j else {
            out.push(c);
            i += 1;
            continue;
        };
        let inner: String = chars[i + 1..j].iter().collect();
        let has_pipe = inner.contains('|');
        let negated = inner.starts_with('^');
        if has_pipe && !negated {
            let alts: Vec<&str> = inner.split('|').filter(|a| !a.is_empty()).collect();
            if alts.is_empty() {
                out.push_str("[^\\s\\S]"); // Python (?!)：永不命中
            } else {
                out.push_str("(?:");
                out.push_str(&alts.join("|"));
                out.push(')');
            }
        } else if has_pipe {
            // 否定字符集里的 | 无意义，去掉
            out.push('[');
            out.push_str(&inner.replace('|', ""));
            out.push(']');
        } else {
            for k in i..=j {
                out.push(chars[k]);
            }
        }
        i = j + 1;
    }
    out
}

// ---- 解析（parse）----

pub struct Parsed {
    pub rules: Vec<Rule>,
    pub skipped: usize,
}

pub fn parse(text: &str) -> Parsed {
    let mut rules = vec![];
    let mut skipped = 0usize;
    for line in text.lines() {
        let s = line.trim();
        if s.is_empty() || s.starts_with('#') {
            continue;
        }
        if HEADERS.iter().any(|h| s.starts_with(h))
            || s.starts_with('-')
            || s.starts_with("@删除")
        {
            continue; // 合并产物不应出现；防御性跳过
        }
        let tk = tokens(line);
        if tk.len() < 2 {
            continue;
        }
        let word = tk[0].clone();
        let mut pron: Vec<String> = vec![];
        let mut ci = 1usize;
        while ci < tk.len() && is_pron(&tk[ci]) {
            pron.push(tk[ci].to_lowercase());
            ci += 1;
        }
        let conds = &tk[ci..];
        if pron.is_empty() {
            skipped += 1;
            continue;
        }
        let mut text_res: Vec<Regex> = vec![];
        let mut text_nots: Vec<Regex> = vec![];
        let mut wi: Vec<(bool, i32)> = vec![];
        let mut bad = false;
        for c in conds {
            let neg = c.starts_with('!');
            let body = if neg { &c[1..] } else { c };
            if body == "NONE" {
                continue; // 无条件关键字
            }
            let m = match Regex::new(COND)
                .and_then(|re| re.captures(body))
                .ok()
                .flatten()
            {
                Some(m) => m,
                None => {
                    bad = true;
                    break;
                }
            };
            let kind = m.get(1).map(|g| g.as_str()).unwrap_or("");
            let arg = m.get(2).map(|g| g.as_str()).unwrap_or("");
            match kind {
                "TEXT" => match Regex::new(&dialect(arg)) {
                    Ok(re) => {
                        if neg {
                            text_nots.push(re)
                        } else {
                            text_res.push(re)
                        }
                    }
                    Err(_) => {
                        bad = true;
                        break;
                    }
                },
                "WORD_INSIDE" => {
                    if arg != "0" && arg != "-1" {
                        bad = true;
                        break;
                    }
                    wi.push((neg, arg.parse::<i32>().unwrap()));
                }
                _ => {
                    bad = true; // PINYIN / POS：不支持
                    break;
                }
            }
        }
        if bad {
            skipped += 1;
            continue;
        }
        rules.push(Rule {
            word,
            pron,
            text_res,
            text_nots,
            wi,
        });
    }
    Parsed { rules, skipped }
}

// ---- 应用（apply）----

/// 字节偏移 → 字符索引（raw 全部按字符索引运算，与 Python 语义一致）。
struct CharMap {
    /// 每个字符的字节起始偏移
    byte_ofs: Vec<usize>,
    /// 字符数
    n_chars: usize,
}

impl CharMap {
    fn new(s: &str) -> CharMap {
        let mut byte_ofs = vec![];
        for (b, _) in s.char_indices() {
            byte_ofs.push(b);
        }
        let n_chars = byte_ofs.len();
        CharMap { byte_ofs, n_chars }
    }
    fn b2c(&self, b: usize) -> usize {
        match self.byte_ofs.binary_search(&b) {
            Ok(i) => i,
            Err(i) => i, // 正则组 span 边界=字符边界，不会出现 Err 内部值
        }
    }
    fn span(&self, b_start: usize, b_end: usize) -> (usize, usize) {
        (self.b2c(b_start), self.b2c(b_end))
    }
}

fn is_han(c: char) -> bool {
    ('\u{3400}'..='\u{4dbf}').contains(&c)
        || ('\u{4e00}'..='\u{9fff}').contains(&c)
        || ('\u{f900}'..='\u{faff}').contains(&c)
}

static SYL_RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
fn syl_re() -> &'static Regex {
    SYL_RE.get_or_init(|| Regex::new(SYL).unwrap())
}
static ERHUA_RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
fn erhua_re() -> &'static Regex {
    ERHUA_RE.get_or_init(|| Regex::new(ERHUA).unwrap())
}
static HAN_RUN_RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
fn han_run_re() -> &'static Regex {
    HAN_RUN_RE.get_or_init(|| Regex::new(HAN_RUN).unwrap())
}

fn is_syl_str(s: &str) -> bool {
    syl_re().is_match(s).unwrap_or(false)
}

/// 读音 token → 覆写后的音节；None = 该 token 不可用（跳过）。
fn resolve(p: &str, cur: &str) -> Option<String> {
    if let Some(d) = p.strip_prefix('*') {
        // *n 只改声调（Python `d not in "12345"` 是子串判断，多 digit 忠实保留）
        if d.is_empty() || !"12345".contains(d) || cur.is_empty() {
            return None;
        }
        let mut s = cur.to_string();
        s.pop(); // 去掉原声调数字
        s.push_str(d);
        return Some(s);
    }
    if let Some(d) = p.strip_prefix("none") {
        // 儿化占位 → 儿改标 er+调（同样子串判断语义）
        if d.is_empty() || !"12345".contains(d) {
            return None;
        }
        return Some(format!("er{}", d));
    }
    let p = match erhua_re().captures(p).ok().flatten() {
        // pianr1 → pian1（去儿化 r）
        Some(m) => {
            let base = m.get(1).map(|g| g.as_str()).unwrap_or("");
            let tone = m.get(2).map(|g| g.as_str()).unwrap_or("");
            format!("{}{}", base, tone)
        }
        None => p.to_string(),
    };
    if is_syl_str(&p) {
        Some(p)
    } else {
        None
    }
}

/// idx（字符索引）所在连续汉字 run：(run 起始字符索引, run 字符)；非汉字返回 None。
fn han_run_at(raw: &[char], idx: usize) -> Option<(usize, Vec<char>)> {
    if idx >= raw.len() || !is_han(raw[idx]) {
        return None;
    }
    let mut s = idx;
    while s > 0 && is_han(raw[s - 1]) {
        s -= 1;
    }
    let mut e = idx;
    while e + 1 < raw.len() && is_han(raw[e + 1]) {
        e += 1;
    }
    Some((s, raw[s..=e].to_vec()))
}

/// WORD_INSIDE(n)：目标首字在其分词词内的位置标志（0=词首，-1=词尾）。
fn word_flag(data: &Data, raw: &[char], idx: usize, val: i32) -> bool {
    let Some((run_start, run)) = han_run_at(raw, idx) else {
        return false;
    };
    let off = idx - run_start;
    let mut p = 0usize;
    for w in jieba::cut(data, &run) {
        let n = w.chars().count();
        if p <= off && off < p + n {
            if val == 0 {
                return off == p;
            }
            if val == -1 {
                return off == p + n - 1;
            }
            return false;
        }
        p += n;
    }
    false
}

/// 目标组：优先取长度等于读音数的捕获组，否则第 1 组；无组 = 整个匹配。
/// 返回字符 span；选不出（组未参与且无整匹配）返回 None。
fn pick_group(
    caps: &fancy_regex::Captures,
    map: &CharMap,
    pron_len: usize,
) -> Option<(usize, usize)> {
    let n_groups = caps.len(); // 含 group 0
    if n_groups <= 1 {
        let m = caps.get(0)?;
        return Some(map.span(m.start(), m.end()));
    }
    for g in 1..n_groups {
        if let Some(m) = caps.get(g) {
            let (s, e) = map.span(m.start(), m.end());
            if e - s == pron_len {
                return Some((s, e));
            }
        }
    }
    let m = caps.get(1)?;
    Some(map.span(m.start(), m.end()))
}

/// 产出规则的目标 span（raw 字符坐标）。
fn targets<'a>(
    rule: &'a Rule,
    raw_str: &'a str,
    map: &'a CharMap,
) -> Vec<(usize, usize)> {
    let mut out = vec![];
    if let Some(pat) = rule.text_res.first() {
        // TEXT 用首个模式的捕获组定目标
        for item in pat.captures_iter(raw_str) {
            if let Ok(caps) = item {
                if let Some(span) = pick_group(&caps, map, rule.pron.len()) {
                    out.push(span);
                }
            }
        }
    } else {
        // 无 TEXT：目标 = 字词出现处（重叠搜索，start = i+1）
        let wchars: Vec<char> = rule.word.chars().collect();
        let n = raw_str.chars().count();
        if wchars.is_empty() || wchars.len() > n {
            return out;
        }
        let mut start = 0usize;
        while start + wchars.len() <= n {
            if raw_str.chars().skip(start).zip(wchars.iter()).all(|(a, b)| a == *b) {
                out.push((start, start + wchars.len()));
            }
            start += 1;
        }
    }
    out
}

fn context_ok(rule: &Rule, raw_str: &str) -> bool {
    // 其余 TEXT：须命中（作上下文）
    for pat in rule.text_res.iter().skip(1) {
        if !pat.is_match(raw_str).unwrap_or(false) {
            return false;
        }
    }
    // !TEXT：任一命中即整条失效
    for pat in rule.text_nots.iter() {
        if pat.is_match(raw_str).unwrap_or(false) {
            return false;
        }
    }
    true
}

/// 规则状态（frontend_rules._RULES + 计数）。
pub struct RulesState {
    pub rules: Vec<Rule>,
    pub skipped: usize,
    pub extra_n: usize,
    pub skipped_extra: usize,
    pub loaded: bool, // set_rules 至少成功过一次（Python _rules_fp 语义）
}

impl RulesState {
    pub fn empty() -> RulesState {
        RulesState {
            rules: vec![],
            skipped: 0,
            extra_n: 0,
            skipped_extra: 0,
            loaded: false,
        }
    }

    /// merged 规则文本 + 外挂 LINES 文本整体装载（外挂追加在后 → 最高权重）。
    pub fn load(merged: Option<&str>, extra: Option<&str>) -> RulesState {
        let mut st = RulesState::empty();
        if let Some(text) = merged {
            let p = parse(text);
            st.rules = p.rules;
            st.skipped = p.skipped;
            st.loaded = true;
        }
        if let Some(lines) = extra {
            let p = parse(lines);
            st.extra_n = p.rules.len();
            st.skipped_extra = p.skipped;
            st.rules.extend(p.rules);
        }
        st
    }

    pub fn describe(&self) -> String {
        let mut parts = vec![];
        if self.rules.is_empty() {
            parts.push("无规则".to_string());
        } else {
            parts.push(format!("规则 {} 条（跳过 {}）", self.rules.len(), self.skipped));
        }
        if self.extra_n > 0 {
            parts.push(format!("外挂 py +{} 条", self.extra_n));
        }
        parts.join(" · ")
    }
}

/// 把增量规则套到一段注音输出上（frontend_rules.apply 的 Rust 对应）。
/// 结构对不上时原样返回，绝不硬改。
pub fn apply(data: &Data, raw: &str, annotated: &str, st: &RulesState) -> String {
    if !st.loaded || st.rules.is_empty() {
        return annotated.to_string();
    }
    let tag_re = match Regex::new(TAG_OK) {
        Ok(re) => re,
        Err(_) => return annotated.to_string(),
    };
    let amap = CharMap::new(annotated);
    let mut tags: Vec<(usize, usize, Vec<char>, Vec<String>)> = vec![]; // (s,e,word chars,pys)
    for item in tag_re.captures_iter(annotated) {
        if let Ok(caps) = item {
            let whole = caps.get(0).unwrap();
            let word = caps.get(1).map(|g| g.as_str()).unwrap_or("");
            let pys_raw = caps.get(2).map(|g| g.as_str()).unwrap_or("");
            tags.push((
                whole.start(),
                whole.end(),
                word.chars().collect(),
                pys_raw.split_whitespace().map(|s| s.to_string()).collect(),
            ));
        }
    }
    if tags.is_empty() {
        return annotated.to_string();
    }
    let rmap = CharMap::new(raw);
    let raw_chars: Vec<char> = raw.chars().collect();

    // 标签字序列 vs 原文汉字投影必须一致
    let mut han_seq: Vec<char> = vec![];
    for (_, _, w, _) in &tags {
        han_seq.extend(w.iter().cloned());
    }
    let han_positions: Vec<usize> = (0..raw_chars.len()).filter(|&i| is_han(raw_chars[i])).collect();
    if han_seq.len() != han_positions.len()
        || han_seq.iter().zip(han_positions.iter()).any(|(a, &i)| *a != raw_chars[i])
    {
        return annotated.to_string();
    }
    // raw 字符索引 → (tag 序号, tag 内音节序号)
    let mut pos2tag: std::collections::HashMap<usize, (usize, usize)> =
        std::collections::HashMap::new();
    let mut k = 0usize;
    for (ti, (_, _, w, _)) in tags.iter().enumerate() {
        for si in 0..w.len() {
            pos2tag.insert(han_positions[k], (ti, si));
            k += 1;
        }
    }

    // 可变副本：[(word chars, pys)]
    let mut words_pys: Vec<(Vec<char>, Vec<String>)> =
        tags.iter().map(|(_, _, w, p)| (w.clone(), p.clone())).collect();
    let mut changed: std::collections::HashSet<usize> = std::collections::HashSet::new();

    for rule in &st.rules {
        if !context_ok(rule, raw) {
            continue;
        }
        for (s, e) in targets(rule, raw, &rmap) {
            // 目标首字必须都在标签里（未注出的字没法覆写）
            let mut tgt: Vec<(usize, usize)> = vec![];
            let mut all_in = true;
            for i in s..e {
                match pos2tag.get(&i) {
                    Some(&(ti, si)) => tgt.push((ti, si)),
                    None => {
                        all_in = false;
                        break;
                    }
                }
            }
            if !all_in || tgt.len() != rule.pron.len() {
                continue; // 逐字对应不上：跳过该处命中
            }
            let mut ok = true;
            for &(neg, val) in &rule.wi {
                let mut f = word_flag(data, &raw_chars, s, val);
                if neg {
                    f = !f;
                }
                if !f {
                    ok = false;
                    break;
                }
            }
            if !ok {
                continue;
            }
            let mut pron = rule.pron.clone();
            // 目标以「儿」结尾且读音数少 1（片儿 ← pianr1）：展开成 base + er5
            if e > s && pron.len() == e - s - 1 && raw_chars[e - 1] == '儿' {
                let last = pron[pron.len() - 1].clone();
                let resolved = match erhua_re().captures(&last).ok().flatten() {
                    Some(m) => format!(
                        "{}{}",
                        m.get(1).map(|g| g.as_str()).unwrap_or(""),
                        m.get(2).map(|g| g.as_str()).unwrap_or("")
                    ),
                    None => last,
                };
                pron.pop();
                pron.push(resolved);
                pron.push("er5".to_string());
            }
            if pron.len() != e - s {
                continue;
            }
            for ((ti, si), p) in tgt.iter().zip(pron.iter()) {
                let cur = words_pys[*ti].1[*si].clone();
                if let Some(new) = resolve(p, &cur) {
                    if new != cur {
                        words_pys[*ti].1[*si] = new;
                        changed.insert(*ti);
                    }
                }
            }
        }
    }

    if changed.is_empty() {
        return annotated.to_string();
    }
    let mut out = String::new();
    let mut last = 0usize;
    for (ti, (ts, te, w, _)) in tags.iter().enumerate() {
        out.push_str(&annotated[last..*ts]);
        if changed.contains(&ti) {
            let pys = words_pys[ti].1.join(" ");
            let wstr: String = w.iter().collect();
            out.push_str("[[");
            out.push_str(&wstr);
            out.push('|');
            out.push_str(&pys);
            out.push_str("]]");
        } else {
            out.push_str(&annotated[*ts..*te]);
        }
        last = *te;
    }
    out.push_str(&annotated[last..]);
    out
}

/// SSML 整段放行判断（frontend_adapter._SSML）。
pub fn is_ssml(text: &str) -> bool {
    static RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    RE.get_or_init(|| Regex::new(SSML).unwrap())
        .is_match(text)
        .unwrap_or(false)
}

/// 是否还有 [[...]] 标记之外的裸汉字需要注音（frontend_adapter._han_outside_tags）。
pub fn han_outside_tags(text: &str) -> bool {
    let tag_re = match Regex::new(TAG_OK) {
        Ok(re) => re,
        Err(_) => return text.chars().any(is_han),
    };
    let mut pos = 0usize; // 字节偏移
    for m in tag_re.find_iter(text).flatten() {
        if text[pos..m.start()].chars().any(is_han) {
            return true;
        }
        pos = m.end();
    }
    text[pos..].chars().any(is_han)
}

// ---------------------------------------------------------------------------
// 注音格式转换（2026-12：前端主用「显示格式」字词(pin1 yin2)，引擎格式恒为
// [[字词|pin1 yin2]]。转换只在边界发生：annotate_full 入口吃显示格式，
// .tts 写盘前由 Kotlin 经 tags_to_display 转出。两侧校验同一套语义。
// ---------------------------------------------------------------------------

/// 音节：小写字母/v/ü + 声调数字 1-5（none5 儿化占位、nv3 这类 v 写法都合法，
/// 与规则层 SYL 同语义）。
fn is_syl_tok(s: &str) -> bool {
    let ch: Vec<char> = s.chars().collect();
    ch.len() >= 2
        && ch[ch.len() - 1].is_ascii_digit()
        && ('1'..='5').contains(&ch[ch.len() - 1])
        && ch[..ch.len() - 1]
            .iter()
            .all(|c| c.is_ascii_lowercase() || *c == 'v' || *c == 'ü')
}

/// 词部分是否为 1~24 个纯汉字（与引擎 RE_HANS 同字域）。
fn is_han_word(w: &str) -> bool {
    let n = w.chars().count();
    (1..=24).contains(&n) && w.chars().all(is_han)
}

fn tag_re() -> &'static Regex {
    static RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    RE.get_or_init(|| Regex::new(TAG_OK).unwrap())
}

/// 显示格式 → 引擎格式：`福分(fu2 fen4)` → `[[福分|fu2 fen4]]`。
/// 只转换完全合法的注音（词为 `(` 前紧邻的连续汉字、个数=音节数 1~24、音节全合法）；
/// 已在 [[...]] 内部的内容不动；不合法的括号内容视作普通文本原样保留。
///
/// 词的圈定不用正则贪婪回溯：`(` 前的汉字 run 可能比词长（想起重逢(chong2 feng2)
/// 的词是 重逢），而音节数唯一确定字数 → 直接取 run 的最后 n 个字（n=音节数）。
pub fn display_to_tags(text: &str) -> String {
    let tag_re = tag_re();
    let mut out = String::with_capacity(text.len());
    let mut pos = 0usize; // 按 TAG 分段：段内做显示格式转换，TAG 本体原样保留
    for m in tag_re.find_iter(text).flatten() {
        out.push_str(&convert_display_seg(&text[pos..m.start()]));
        out.push_str(m.as_str());
        pos = m.end();
    }
    out.push_str(&convert_display_seg(&text[pos..]));
    out
}

fn convert_display_seg(seg: &str) -> String {
    let chars: Vec<char> = seg.chars().collect();
    let mut out: Vec<char> = Vec::with_capacity(chars.len());
    let mut i = 0usize;
    while i < chars.len() {
        let c = chars[i];
        if c == '(' && i > 0 && is_han(chars[i - 1]) {
            // 找配对的 ')'（取第一个；inner 里不允许再出现 '(' 会被音节校验拦下）
            if let Some(close_rel) = chars[i..].iter().position(|&cc| cc == ')') {
                let close = i + close_rel;
                let inner: String = chars[i + 1..close].iter().collect();
                let toks: Vec<&str> = inner.split_whitespace().collect();
                let n = toks.len();
                // 词 = ( 前紧邻 n 个汉字；先量出 run 长度
                let mut run = 0usize;
                while run < 24 && run < i && is_han(chars[i - 1 - run]) {
                    run += 1;
                }
                if n >= 1 && n <= 24 && n <= run && toks.iter().all(|t| is_syl_tok(t)) {
                    let word: String = chars[i - n..i].iter().collect();
                    out.truncate(out.len() - n); // 撤回已入缓冲的词字
                    out.extend("[[".chars());
                    out.extend(word.chars());
                    out.push('|');
                    out.extend(toks.join(" ").chars());
                    out.extend("]]".chars());
                    i = close + 1;
                    continue;
                }
            }
        }
        out.push(c);
        i += 1;
    }
    out.into_iter().collect()
}

/// 引擎格式 → 显示格式：`[[福分|fu2 fen4]]` → `福分(fu2 fen4)`。
/// 只转换合法 TAG（词纯汉字、音节全合法、个数相等）；不合法的原样保留
/// （引擎/PinyinInline 仍能消费），绝不丢内容。
pub fn tags_to_display(text: &str) -> String {
    let tag_re = tag_re();
    let mut out = String::with_capacity(text.len());
    let mut pos = 0usize;
    for caps in tag_re.captures_iter(text).flatten() {
        let whole = caps.get(0).unwrap();
        let word = caps.get(1).map(|g| g.as_str()).unwrap_or("");
        let pys_raw = caps.get(2).map(|g| g.as_str()).unwrap_or("");
        let toks: Vec<&str> = pys_raw.split_whitespace().collect();
        let ok = is_han_word(word)
            && !toks.is_empty()
            && toks.len() == word.chars().count()
            && toks.iter().all(|t| is_syl_tok(t));
        if ok {
            out.push_str(&text[pos..whole.start()]);
            out.push_str(word);
            out.push('(');
            out.push_str(&toks.join(" "));
            out.push(')');
        } else {
            out.push_str(&text[pos..whole.end()]);
        }
        pos = whole.end();
    }
    out.push_str(&text[pos..]);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn seg(raw: &str, annotated: &str, rules_text: &str) -> String {
        let data = crate::data::load(std::path::Path::new("data"));
        let st = RulesState::load(Some(rules_text), None);
        apply(&data, raw, annotated, &st)
    }

    #[test]
    fn test_simple_word_override() {
        let out = seg("雪中悍刀行", "[[雪中|xue3 zhong1]][[悍刀|han4 dao1]][[行|xing2]]",
            "行\thang2\tTEXT(雪中悍刀(行))");
        assert!(out.contains("hang2"), "{}", out);
    }

    #[test]
    fn test_tone_only() {
        let out = seg("明天", "[[明天|ming2 tian1]]", "天\t*tian1\tNONE");
        // *n 只改声调：tian1 → tian1 不变
        assert_eq!(out, "[[明天|ming2 tian1]]");
    }

    #[test]
    fn test_erhua_expand() {
        // 与 Python 实测一致：儿化展开分支被前面的长度检查拦截（死分支，保留仅为
        // 结构对应），两种情形都原样返回——锁定此真实语义防漂移。
        let data = crate::data::load(std::path::Path::new("data"));
        let st = RulesState::load(Some("片儿\tpianr1"), None);
        let out = apply(&data, "一片儿", "[[一片|yi2 pian4]][[儿|er2]]", &st);
        assert_eq!(out, "[[一片|yi2 pian4]][[儿|er2]]");
        let out2 = apply(&data, "一片儿", "[[一片|yi2 pian4]]", &st);
        assert_eq!(out2, "[[一片|yi2 pian4]]");
    }

    #[test]
    fn test_dialect_empty_alt() {
        // 空备选 [ | ]：整条规则永不命中，不误伤
        let out = seg("分", "[[分|fen1]]", "分\tfen4\tTEXT([天||情](分))");
        assert_eq!(out, "[[分|fen1]]");
    }

    #[test]
    fn test_struct_mismatch_passthrough() {
        // 标签字序列与原文汉字投影不一致 → 原样返回
        let out = seg("abc", "[[明|ming2]]", "明\tming2\tNONE");
        assert_eq!(out, "[[明|ming2]]");
    }

    #[test]
    fn test_word_inside() {
        // WORD_INSIDE(-1)：行的“行”须在词尾
        let data = crate::data::load(std::path::Path::new("data"));
        let st = RulesState::load(Some("行\thang2\tWORD_INSIDE(-1)"), None);
        // 雪中悍刀行：行 是分词词尾（近似）
        let raw = "雪中悍刀行";
        let ann = crate::engine::annotate_line(&data, raw);
        let out = apply(&data, raw, &ann, &st);
        assert!(out.contains("hang2"), "{}", out);
    }

    // ---- 显示格式（字词(pinyin)）↔ 引擎格式（[[字词|pinyin]]）转换 ----

    #[test]
    fn test_display_to_tags_basic() {
        assert_eq!(display_to_tags("福分(fu2 fen4)"), "[[福分|fu2 fen4]]");
        // 混排：普通文本与注音
        assert_eq!(
            display_to_tags("他很看重(kan4 zhong4)这份情谊。"),
            "他很[[看重|kan4 zhong4]]这份情谊。"
        );
        // 儿化 none5 占位 / v 写 ü
        assert_eq!(display_to_tags("老头儿(lao3 tour2 none5)"), "[[老头儿|lao3 tour2 none5]]");
        assert_eq!(display_to_tags("女儿(nv3 er2)"), "[[女儿|nv3 er2]]");
        // 词 = ( 前紧邻汉字 run 的最后 n 个字（n=音节数）
        assert_eq!(
            display_to_tags("想起重逢(chong2 feng2)"),
            "想起[[重逢|chong2 feng2]]"
        );
        // 单字注音紧跟多字 run
        assert_eq!(display_to_tags("看重(zhong4)"), "看[[重|zhong4]]");
    }

    #[test]
    fn test_display_to_tags_invalid_kept() {
        // 字数≠音节数 → 不是注音，原样保留（当作普通括号文本）
        assert_eq!(display_to_tags("北京(中国的首都)"), "北京(中国的首都)");
        assert_eq!(display_to_tags("福分(fu2 fen)"), "福分(fu2 fen)");
        // 音节非法（大写 / 无声调数字）
        assert_eq!(display_to_tags("测试(Beijing)"), "测试(Beijing)");
        assert_eq!(display_to_tags("了(le)"), "了(le)");
    }

    #[test]
    fn test_display_to_tags_skips_tag_spans() {
        // 已有 [[...]] 内部不做显示格式转换
        assert_eq!(
            display_to_tags("[[看重|zhong4]]福分(fu2 fen4)"),
            "[[看重|zhong4]][[福分|fu2 fen4]]"
        );
    }

    #[test]
    fn test_tags_to_display_roundtrip() {
        let tags = "他[[看重|kan4 zhong4]]这份[[情谊|qing2 yi4]]。";
        let disp = tags_to_display(tags);
        assert_eq!(disp, "他看重(kan4 zhong4)这份情谊(qing2 yi4)。");
        assert_eq!(display_to_tags(&disp), tags);
        // 儿化
        let t2 = "[[老头儿|lao3 tour2 none5]]";
        assert_eq!(display_to_tags(&tags_to_display(t2)), t2);
    }

    #[test]
    fn test_tags_to_display_invalid_kept() {
        // 词含非汉字 / 音节非法 → 保留引擎格式（下游仍能消费）
        assert_eq!(tags_to_display("[[ABC|abc]]"), "[[ABC|abc]]");
        assert_eq!(tags_to_display("[[福分|fu2 fen]]"), "[[福分|fu2 fen]]");
    }
}
