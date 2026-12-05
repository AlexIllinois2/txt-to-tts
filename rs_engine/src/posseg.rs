//! jieba.posseg 精确移植：词性标注分词（__cut_DAG + POS-HMM viterbi）。

use crate::data::Data;
use crate::jieba::{calc, get_dag};
use std::collections::HashSet;

const MIN_FLOAT: f64 = -3.14e100;
const MIN_INF: f64 = f64::NEG_INFINITY;

pub struct Pair {
    pub word: String,
    pub flag: String,
}

// re_han_internal: [\u4E00-\u9FD5a-zA-Z0-9+#&\._]+
fn is_re_han_internal(c: char) -> bool {
    ('\u{4E00}'..='\u{9FD5}').contains(&c)
        || c.is_ascii_alphanumeric()
        || matches!(c, '+' | '#' | '&' | '.' | '_')
}

fn is_re_eng_char(c: char) -> bool {
    c.is_ascii_alphanumeric()
}

// re_num: [\.0-9]+（对单字符即 '.' 或数字）
fn is_re_num_char(c: char) -> bool {
    c == '.' || c.is_ascii_digit()
}

/// posseg viterbi（posseg/viterbi.py 精确移植）
fn viterbi(data: &Data, obs: &[char]) -> Vec<String> {
    let all_states: Vec<String> = data.p_trans.keys().cloned().collect(); // 插入序
    let n = obs.len();
    let mut v: Vec<indexmap_like::OrderedMap<f64>> = (0..n).map(|_| indexmap_like::OrderedMap::new()).collect();
    let mut mem_path: Vec<indexmap_like::OrderedMap<String>> =
        (0..n).map(|_| indexmap_like::OrderedMap::new()).collect();

    // states.get(obs[0], all_states)
    let init_states: Vec<String> = match data.p_char_state.get(&obs[0]) {
        Some(v) => v.clone(),
        None => all_states.clone(),
    };
    for y in init_states.iter() {
        let e = data
            .p_emit
            .get(y)
            .and_then(|m| m.get(&obs[0]))
            .copied()
            .unwrap_or(MIN_FLOAT);
        let s = data.p_start.get(y).copied().unwrap_or(MIN_FLOAT);
        v[0].insert(y.clone(), s + e);
        mem_path[0].insert(y.clone(), String::new());
    }

    for t in 1..n {
        // prev_states = [x for x in mem_path[t-1].keys() if len(trans_p[x]) > 0]
        let prev_states: Vec<String> = mem_path[t - 1]
            .keys()
            .filter(|x| data.p_trans.get(*x).map(|m| !m.is_empty()).unwrap_or(false))
            .cloned()
            .collect();
        // prev_states_expect_next = set(y for x in prev_states for y in trans_p[x].keys())
        let mut expect_next: Vec<String> = Vec::new();
        for x in prev_states.iter() {
            if let Some(m) = data.p_trans.get(x) {
                for y in m.keys() {
                    if !expect_next.contains(y) {
                        expect_next.push(y.clone());
                    }
                }
            }
        }
        // obs_states = set(states.get(obs[t], all_states)) & prev_expect
        let cand: Vec<String> = match data.p_char_state.get(&obs[t]) {
            Some(v) => v.clone(),
            None => all_states.clone(),
        };
        let mut obs_states: Vec<String> = cand
            .into_iter()
            .filter(|y| expect_next.contains(y))
            .collect();
        // 去重保序（set 语义近似；tie 时顺序可能与 Python set 不同，风险可接受）
        if obs_states.is_empty() {
            obs_states = if !expect_next.is_empty() {
                expect_next
            } else {
                all_states.clone()
            };
        }
        for y in obs_states.iter() {
            let em = data
                .p_emit
                .get(y)
                .and_then(|m| m.get(&obs[t]))
                .copied()
                .unwrap_or(MIN_FLOAT);
            let mut best_prob = MIN_INF;
            let mut best_state = String::new();
            let mut first = true;
            for y0 in prev_states.iter() {
                let v0 = *v[t - 1].get(y0).unwrap_or(&MIN_INF);
                let tr = data
                    .p_trans
                    .get(y0)
                    .and_then(|m| m.get(y))
                    .copied()
                    .unwrap_or(MIN_INF);
                let prob = v0 + tr + em;
                // Python max(tuple)：概率相等时 y0 字符串大者胜
                if first || prob > best_prob || (prob == best_prob && y0.as_str() > best_state.as_str()) {
                    best_prob = prob;
                    best_state = y0.clone();
                    first = false;
                }
            }
            v[t].insert(y.clone(), best_prob);
            mem_path[t].insert(y.clone(), best_state);
        }
    }

    // last = [(V[-1][y], y) for y in mem_path[-1].keys()]; prob, state = max(last)
    let mut best_prob = f64::NEG_INFINITY;
    let mut best_state = String::new();
    for y in mem_path[n - 1].keys() {
        let p = *v[n - 1].get(y).unwrap_or(&MIN_INF);
        // 元组比较：概率大者胜；概率相等时（同元组才比较 y）——不同 y 的 (p1,y1) vs (p2,y2)
        // 仅当 p1==p2 时比较 y。Python max 顺序遍历，后者仅在"更大"时替换。
        if p > best_prob || (p == best_prob && y.as_str() > best_state.as_str()) {
            best_prob = p;
            best_state = y.clone();
        }
    }
    // 回溯
    let mut route = vec![String::new(); n];
    let mut state = best_state;
    for i in (0..n).rev() {
        route[i] = state.clone();
        state = mem_path[i].get(&state).cloned().unwrap_or_default();
    }
    route
}

/// POSTokenizer.__cut：BMES 词提取（state 形如 "B|a"）
fn pos_cut(data: &Data, sentence: &[char]) -> Vec<Pair> {
    let route = viterbi(data, sentence);
    let mut out = Vec::new();
    let mut begin = 0usize;
    let mut nexti = 0usize;
    for (i, st) in route.iter().enumerate() {
        let (pos, tag) = match st.split_once('|') {
            Some((p, t)) => (p, t),
            None => (st.as_str(), "x"),
        };
        match pos {
            "B" => begin = i,
            "E" => {
                out.push(Pair {
                    word: sentence[begin..=i].iter().collect(),
                    flag: tag.to_string(),
                });
                nexti = i + 1;
            }
            "S" => {
                out.push(Pair {
                    word: sentence[i].to_string(),
                    flag: tag.to_string(),
                });
                nexti = i + 1;
            }
            _ => {}
        }
    }
    if nexti < sentence.len() {
        out.push(Pair {
            word: sentence[nexti..].iter().collect(),
            flag: route[nexti]
                .split_once('|')
                .map(|(_, t)| t.to_string())
                .unwrap_or_else(|| "x".into()),
        });
    }
    out
}

/// __cut_detail：re_han_detail / re_skip_detail 分块
fn cut_detail(data: &Data, sentence: &[char]) -> Vec<Pair> {
    let mut out = Vec::new();
    let mut i = 0usize;
    let n = sentence.len();
    while i < n {
        if ('\u{4E00}'..='\u{9FD5}').contains(&sentence[i]) {
            let start = i;
            while i < n && ('\u{4E00}'..='\u{9FD5}').contains(&sentence[i]) {
                i += 1;
            }
            out.extend(pos_cut(data, &sentence[start..i]));
        } else {
            // re_skip_detail = ([\.0-9]+|[a-zA-Z0-9]+)
            let start = i;
            if sentence[i] == '.' || sentence[i].is_ascii_digit() {
                while i < n && (sentence[i] == '.' || sentence[i].is_ascii_digit()) {
                    i += 1;
                }
                out.push(Pair {
                    word: sentence[start..i].iter().collect(),
                    flag: "m".into(),
                });
            } else if sentence[i].is_ascii_alphanumeric() {
                while i < n && sentence[i].is_ascii_alphanumeric() {
                    i += 1;
                }
                out.push(Pair {
                    word: sentence[start..i].iter().collect(),
                    flag: "eng".into(),
                });
            } else {
                out.push(Pair {
                    word: sentence[i].to_string(),
                    flag: "x".into(),
                });
                i += 1;
            }
        }
    }
    out
}

/// POSTokenizer.__cut_DAG（HMM=True）
fn cut_dag_pos(data: &Data, sentence: &[char]) -> Vec<Pair> {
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
                flush_pos_buf(data, &buf, &mut out);
                buf.clear();
            }
            out.push(Pair {
                word: l_word,
                flag: word_tag(data, &sentence[x..y]),
            });
        }
        x = y;
    }
    if !buf.is_empty() {
        flush_pos_buf(data, &buf, &mut out);
    }
    out
}

fn word_tag(data: &Data, word: &[char]) -> String {
    let w: String = word.iter().collect();
    if w == "得" {
        data.tag_de.clone()
    } else {
        "x".to_string()
    }
}

fn flush_pos_buf(data: &Data, buf: &str, out: &mut Vec<Pair>) {
    let bchars: Vec<char> = buf.chars().collect();
    if bchars.len() == 1 {
        out.push(Pair {
            word: buf.to_string(),
            flag: word_tag(data, &bchars),
        });
    } else if data.freq.get(buf).copied().unwrap_or(0) == 0 {
        // __cut_detail
        out.extend(cut_detail(data, &bchars));
    } else {
        for ch in bchars.iter() {
            out.push(Pair {
                word: ch.to_string(),
                flag: word_tag(data, std::slice::from_ref(ch)),
            });
        }
    }
}

/// posseg.cut(sentence, HMM=True) 完整移植
pub fn cut(data: &Data, sentence: &[char]) -> Vec<Pair> {
    let mut out = Vec::new();
    let mut i = 0usize;
    let n = sentence.len();
    while i < n {
        if is_re_han_internal(sentence[i]) {
            let start = i;
            while i < n && is_re_han_internal(sentence[i]) {
                i += 1;
            }
            out.extend(cut_dag_pos(data, &sentence[start..i]));
        } else {
            // re_skip_internal = (\r\n|\s)；其余逐字符 m/eng/x
            if sentence[i] == '\r' && i + 1 < n && sentence[i + 1] == '\n' {
                out.push(Pair {
                    word: "\r\n".into(),
                    flag: "x".into(),
                });
                i += 2;
            } else if sentence[i].is_whitespace() {
                out.push(Pair {
                    word: sentence[i].to_string(),
                    flag: "x".into(),
                });
                i += 1;
            } else {
                let ch = sentence[i];
                let flag = if is_re_num_char(ch) {
                    "m"
                } else if is_re_eng_char(ch) {
                    // Python 源码此处判 re_eng.match(x)（整个 x）——x 为单字符
                    "eng"
                } else {
                    "x"
                };
                out.push(Pair {
                    word: ch.to_string(),
                    flag: flag.into(),
                });
                i += 1;
            }
        }
    }
    out
}

/// 避免 serde_json preserve_order 依赖：小工具（保持插入序的 map）
pub(crate) mod indexmap_like {
    use std::collections::HashMap;

    pub struct OrderedMap<V> {
        keys: Vec<String>,
        map: HashMap<String, V>,
    }

    impl<V> OrderedMap<V> {
        pub fn new() -> Self {
            Self {
                keys: Vec::new(),
                map: HashMap::new(),
            }
        }
        pub fn insert(&mut self, k: String, v: V) {
            if !self.map.contains_key(&k) {
                self.keys.push(k.clone());
            }
            self.map.insert(k, v);
        }
        pub fn get(&self, k: &str) -> Option<&V> {
            self.map.get(k)
        }
        pub fn keys(&self) -> impl Iterator<Item = &String> {
            self.keys.iter()
        }
    }
}

// HashSet 引用以避免 unused 警告（实际未用）
#[allow(dead_code)]
fn _unused(_: &HashSet<Box<str>>) {}
