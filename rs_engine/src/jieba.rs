//! jieba 精确移植：DAG + route 动态规划 + HMM 词发现（finalseg）。
//! 与 pip jieba __init__.py 逐行为对齐（含 tie-breaking：tuple max）。

use crate::data::Data;
use crate::finalseg;
use std::collections::HashMap;

pub const MIN_FLOAT: f64 = -3.14e100;

/// re_han_default: [\u4E00-\u9FD5a-zA-Z0-9+#&\._%\-]+
fn is_re_han(c: char) -> bool {
    ('\u{4E00}'..='\u{9FD5}').contains(&c)
        || c.is_ascii_alphanumeric()
        || matches!(c, '+' | '#' | '&' | '.' | '_' | '%' | '-')
}

fn is_re_skip(c: char) -> bool {
    c.is_whitespace() || c == '\r' || c == '\n'
}

/// Tokenizer.get_DAG
pub fn get_dag(data: &Data, sentence: &[char]) -> HashMap<usize, Vec<usize>> {
    let mut dag = HashMap::new();
    let n = sentence.len();
    for k in 0..n {
        let mut tmplist = Vec::new();
        let mut i = k;
        let mut frag: String = sentence[k..k + 1].iter().collect();
        while i < n && data.freq.contains_key(frag.as_str()) {
            if data.freq[frag.as_str()] != 0 {
                tmplist.push(i);
            }
            i += 1;
            if i < n {
                frag = sentence[k..=i].iter().collect();
            }
        }
        if tmplist.is_empty() {
            tmplist.push(k);
        }
        dag.insert(k, tmplist);
    }
    dag
}

/// Tokenizer.calc：route[idx] = max((logprob, x) for x in DAG[idx])
/// tuple max 的 tie-break：概率相等时更大的 x 胜出（Python tuple 比较）。
pub fn calc(data: &Data, sentence: &[char], dag: &HashMap<usize, Vec<usize>>) -> Vec<(f64, usize)> {
    let n = sentence.len();
    let mut route = vec![(0.0f64, 0usize); n + 1];
    let logtotal = data.total.ln();
    for idx in (0..n).rev() {
        let mut best = (MIN_FLOAT, 0usize);
        let mut first = true;
        for &x in &dag[&idx] {
            let fq = data.freq.get(&*sentence[idx..=x].iter().collect::<String>());
            let prob = (fq.copied().unwrap_or(1).max(1) as f64).ln() - logtotal + route[x + 1].0;
            if first || prob > best.0 || (prob == best.0 && x > best.1) {
                best = (prob, x);
                first = false;
            }
        }
        route[idx] = best;
    }
    route
}

/// finalseg.cut：对未知 buf 做 HMM 词发现
fn finalseg_cut(data: &Data, sentence: &[char]) -> Vec<String> {
    finalseg::cut(data, sentence)
}

/// __cut_DAG（HMM=True），返回 token 列表
fn cut_dag(data: &Data, sentence: &[char]) -> Vec<String> {
    let dag = get_dag(data, sentence);
    let route = calc(data, sentence, &dag);
    let n = sentence.len();
    let mut out = Vec::new();
    let mut buf = String::new();
    let mut x = 0usize;
    while x < n {
        let y = route[x].1 + 1;
        let l_word: String = sentence[x..y].iter().collect();
        if y - x == 1 {
            buf.push_str(&l_word);
        } else {
            if !buf.is_empty() {
                flush_buf(data, &buf, &mut out);
                buf.clear();
            }
            out.push(l_word);
        }
        x = y;
    }
    if !buf.is_empty() {
        flush_buf(data, &buf, &mut out);
    }
    out
}

fn flush_buf(data: &Data, buf: &str, out: &mut Vec<String>) {
    let bchars: Vec<char> = buf.chars().collect();
    if bchars.len() == 1 {
        out.push(buf.to_string());
    } else if data.freq.get(buf).copied().unwrap_or(0) == 0 {
        out.extend(finalseg_cut(data, &bchars));
    } else {
        for ch in bchars.iter() {
            out.push(ch.to_string());
        }
    }
}

/// jieba.cut(sentence, cut_all=False, HMM=True) 完整移植
pub fn cut(data: &Data, sentence: &[char]) -> Vec<String> {
    let mut out = Vec::new();
    // blocks = re_han_default.split(sentence)
    let mut i = 0usize;
    let n = sentence.len();
    while i < n {
        if is_re_han(sentence[i]) {
            let start = i;
            while i < n && is_re_han(sentence[i]) {
                i += 1;
            }
            out.extend(cut_dag(data, &sentence[start..i]));
        } else {
            // 非 han 块：re_skip_default split（(\r\n|\s) 捕获保留）
            if sentence[i] == '\r' && i + 1 < n && sentence[i + 1] == '\n' {
                out.push("\r\n".to_string());
                i += 2;
            } else if is_re_skip(sentence[i]) {
                out.push(sentence[i].to_string());
                i += 1;
            } else {
                out.push(sentence[i].to_string());
                i += 1;
            }
        }
    }
    out
}
