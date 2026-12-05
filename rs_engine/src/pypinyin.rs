//! pypinyin 等价实现：simple_seg → mmseg 正向最大匹配 → 短语/单字查表。
//! 输入输出均为 TONE3 数字调（数据文件已由 Python 侧按相同参数转换，
//! 因此 Rust 侧无需任何声调符号转换）。

use crate::data::Data;

/// pypinyin RE_HANS（SUPPORT_UCS4 分支）：汉字类字符
fn is_hans(c: char) -> bool {
    matches!(c,
        '\u{3007}'
        | '\u{E815}'..='\u{E864}'
        | '\u{FA18}'
        | '\u{3400}'..='\u{4DBF}'
        | '\u{4E00}'..='\u{9FFF}'
        | '\u{F900}'..='\u{FAFF}'
        | '\u{20000}'..='\u{2A6DF}'
        | '\u{2A703}'..='\u{2B73F}'
        | '\u{2B740}'..='\u{2B81D}'
        | '\u{2B825}'..='\u{2BF6E}'
        | '\u{2C029}'..='\u{2CE93}'
        | '\u{2D016}'
        | '\u{2D11B}'..='\u{2EBD9}'
        | '\u{2F80A}'..='\u{2FA1F}'
        | '\u{30000}'..='\u{3134A}'
        | '\u{300F7}'..='\u{31288}'
        | '\u{30EDD}' | '\u{30EDE}'
        | '\u{31350}'..='\u{32389}'
    )
}

/// PrefixSet.__contains__：sorted_words 中存在以 p 开头的词
fn is_prefix(data: &Data, p: &str) -> bool {
    let idx = data.sorted_words.partition_point(|w| w.as_ref() < p);
    idx < data.sorted_words.len() && data.sorted_words[idx].starts_with(p)
}

/// mmseg Seg.cut 的精确移植（no_non_phrases=True）
fn mmseg_cut(data: &Data, text: &[char]) -> Vec<String> {
    let mut out = Vec::new();
    let mut start = 0usize; // remain 起点
    while start < text.len() {
        let len = text.len() - start;
        let mut matched_len = 0usize;
        let mut last_valid_len = 0usize;
        let mut broken = false;
        for index in 0..len {
            let word: String = text[start..start + index + 1].iter().collect();
            if is_prefix(data, &word) {
                matched_len = index + 1;
                if data.phrases.contains_key(word.as_str()) {
                    last_valid_len = index + 1;
                }
            } else {
                broken = true;
                if last_valid_len > 0 {
                    out.push(text[start..start + last_valid_len].iter().collect());
                    start += last_valid_len;
                } else {
                    // 严格模式（no_non_phrases=True）：无有效词时只输出第一个字符
                    out.push(text[start..start + 1].iter().collect());
                    start += 1;
                }
                break;
            }
        }
        if !broken {
            // for/else：整个剩余文本都能匹配前缀
            if last_valid_len > 0 {
                out.push(text[start..start + last_valid_len].iter().collect());
                start += last_valid_len;
            } else {
                let rest: String = text[start..].iter().collect();
                if !data.phrases.contains_key(rest.as_str()) {
                    // 严格模式且不在词典中：拆成单字符
                    for c in text[start..].iter() {
                        out.push(c.to_string());
                    }
                    start = text.len();
                } else {
                    out.push(rest);
                    start = text.len();
                }
            }
        }
    }
    out
}

/// DefaultConverter.convert 等价：一个 mmseg chunk 的注音（heteronym=False）
fn convert_chunk(data: &Data, word: &[char], out: &mut Vec<String>) {
    let w: String = word.iter().collect();
    if let Some(syls) = data.phrases.get(w.as_str()) {
        out.extend(syls.iter().map(|s| s.to_string()));
    } else {
        for ch in word.iter() {
            match data.singles.get(ch) {
                Some(s) if !s.is_empty() => out.push(s.to_string()),
                _ => out.push(String::new()), // PINYIN_DICT 缺字 -> errors -> [""]
            }
        }
    }
}

/// pinyin(hans, TONE3, heteronym=False, neutral_tone_with_five=True, errors=[""])
/// 对"全汉字文本"的完整等价实现；返回逐字音节列表（长度可能 != 字数，
/// 与 Python 一致——annotate_run 依赖 len 检查兜底）。
pub fn pinyin_han(data: &Data, chars: &[char]) -> Vec<String> {
    // simple_seg：本实现仅接收已过滤的汉字 run（含 pypinyin RE_HANS 字符）
    let mut pys = Vec::new();
    for chunk in mmseg_cut(data, chars) {
        let cw: Vec<char> = chunk.chars().collect();
        if cw.iter().all(|&c| is_hans(c)) {
            convert_chunk(data, &cw, &mut pys);
        } else {
            // 非汉字块 -> handle_nopinyin -> errors(callable) -> [""]
            pys.push(String::new());
        }
    }
    // _remove_dup_and_empty：heteronym=False 时每项单元素，仅空值保留为 ""
    pys
}
