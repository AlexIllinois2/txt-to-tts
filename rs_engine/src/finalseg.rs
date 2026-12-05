//! jieba finalseg：BMES viterbi 词发现（cut HMM=True 的未知词处理）。

use crate::data::Data;
use crate::jieba::MIN_FLOAT;
use std::collections::HashMap;

/// PrevStatus
fn prev_status(y: u8) -> &'static [&'static str] {
    match y {
        0 => &["E", "S"], // B
        1 => &["M", "B"], // M
        2 => &["S", "E"], // S
        _ => &["B", "M"], // E
    }
}

fn status_name(y: u8) -> &'static str {
    ["B", "M", "S", "E"][y as usize]
}

/// viterbi(obs, 'BMES', start_p, trans_p, emit_p) —— 含 tuple-max tie-break
fn viterbi(data: &Data, obs: &[char]) -> Vec<usize> {
    let states: [usize; 4] = [0, 1, 2, 3]; // B M S E（Python 'BMES' 顺序）
    let n = obs.len();
    let mut v = vec![HashMap::<usize, f64>::new(); n];
    let mut path: Vec<HashMap<usize, Vec<usize>>> = vec![HashMap::new(); n];
    for &y in states.iter() {
        let ys = status_name(y as u8 - 0);
        let _ = ys;
        let e = data
            .f_emit
            .get(status_name(y as u8))
            .and_then(|m| m.get(&obs[0]))
            .copied()
            .unwrap_or(MIN_FLOAT);
        let s = *data.f_start.get(status_name(y as u8)).unwrap_or(&MIN_FLOAT);
        v[0].insert(y, s + e);
        path[0].insert(y, vec![y]);
    }
    for t in 1..n {
        for &y in states.iter() {
            let em = data
                .f_emit
                .get(status_name(y as u8))
                .and_then(|m| m.get(&obs[t]))
                .copied()
                .unwrap_or(MIN_FLOAT);
            // max([(V[t-1][y0] + trans_p[y0].get(y, MIN_FLOAT) + em, y0) for y0 in PrevStatus[y]])
            let mut best_prob = MIN_FLOAT;
            let mut best_state = 0usize;
            let mut first = true;
            for &y0 in prev_status(y as u8) {
                let y0v = match y0 {
                    "B" => 0,
                    "M" => 1,
                    "S" => 2,
                    _ => 3,
                };
                if !v[t - 1].contains_key(&y0v) {
                    continue; // Python: V[t-1][y0] KeyError 不会发生（全状态初始化）
                }
                let tr = data
                    .f_trans
                    .get(y0)
                    .and_then(|m| m.get(status_name(y as u8)))
                    .copied()
                    .unwrap_or(MIN_FLOAT);
                let prob = v[t - 1][&y0v] + tr + em;
                // tuple max：概率相等时 y0 字符串大者胜（'BMES' 顺序内）
                let y0_name = status_name(y0v as u8);
                let cur_name = status_name(best_state as u8);
                if first
                    || prob > best_prob
                    || (prob == best_prob && y0_name > cur_name)
                {
                    best_prob = prob;
                    best_state = y0v;
                    first = false;
                }
            }
            v[t].insert(y, best_prob);
            let mut p = path[t - 1][&best_state].clone();
            p.push(y);
            path[t].insert(y, p);
        }
    }
    // (prob, state) = max((V[-1][y], y) for y in 'ES')
    let mut best_prob = f64::NEG_INFINITY;
    let mut best_state = 2usize; // 'E'
    for &y in &[2usize, 3usize] {
        // 'E', 'S'
        if let Some(p) = v[n - 1].get(&y) {
            if *p > best_prob || (*p == best_prob && status_name(y as u8) > status_name(best_state as u8)) {
                best_prob = *p;
                best_state = y;
            }
        }
    }
    path[n - 1][&best_state].clone()
}

/// finalseg.cut：re_han 块拆分 + __cut
pub fn cut(data: &Data, sentence: &[char]) -> Vec<String> {
    let mut out = Vec::new();
    let mut i = 0usize;
    let n = sentence.len();
    while i < n {
        // re_han = ([\u4E00-\u9FD5]+)
        let start = i;
        while i < n && ('\u{4E00}'..='\u{9FD5}').contains(&sentence[i]) {
            i += 1;
        }
        if i > start {
            let blk = &sentence[start..i];
            let states = viterbi(data, blk);
            let mut begin = 0usize;
            let mut nexti = 0usize;
            for (idx, st) in states.iter().enumerate() {
                match status_name(*st as u8) {
                    "B" => begin = idx,
                    "E" => {
                        out.push(blk[begin..=idx].iter().collect());
                        nexti = idx + 1;
                    }
                    "S" => {
                        out.push(blk[idx].to_string());
                        nexti = idx + 1;
                    }
                    _ => {}
                }
            }
            if nexti < blk.len() {
                out.push(blk[nexti..].iter().collect());
            }
        }
        // 非汉字块：re_skip split（此处输入恒为汉字，理论不触发；按源码保留）
        if i < n && !('\u{4E00}'..='\u{9FD5}').contains(&sentence[i]) {
            let start = i;
            while i < n && !('\u{4E00}'..='\u{9FD5}').contains(&sentence[i]) {
                i += 1;
            }
            let blk: String = sentence[start..i].iter().collect();
            for piece in split_by_skip(&blk) {
                out.push(piece);
            }
        }
    }
    out
}

fn split_by_skip(blk: &str) -> Vec<String> {
    // re_skip = ([a-zA-Z0-9]+(?:\.\d+)?%?) 捕获保留
    let mut out = Vec::new();
    let chars: Vec<char> = blk.chars().collect();
    let mut i = 0usize;
    while i < chars.len() {
        if chars[i].is_ascii_alphanumeric() {
            let start = i;
            while i < chars.len() && chars[i].is_ascii_alphanumeric() {
                i += 1;
            }
            if i < chars.len() && chars[i] == '.' {
                let dot = i;
                i += 1;
                let dstart = i;
                while i < chars.len() && chars[i].is_ascii_digit() {
                    i += 1;
                }
                if i == dstart {
                    i = dot; // 无数字，'.' 不属于本词
                } else if i < chars.len() && chars[i] == '%' {
                    i += 1;
                }
            }
            out.push(chars[start..i].iter().collect());
        } else {
            out.push(chars[i].to_string());
            i += 1;
        }
    }
    out
}
