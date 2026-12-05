//! 数据装载：dump_data.py 生成的单一真相源数据文件。

use serde::Deserialize;
use std::collections::HashMap;
use std::fs;
use std::path::Path;

pub struct Data {
    /// 合并后短语词典（含大词表 + PHRASES + 内置），值 = TONE3 数字调音节
    pub phrases: HashMap<Box<str>, Box<[Box<str>]>>,
    /// 短语词典全部词的有序列表（用于 mmseg 前缀判断的二分查找）
    pub sorted_words: Vec<Box<str>>,
    /// 单字词典：char -> TONE3（缺字 -> ""）
    pub singles: HashMap<char, Box<str>>,
    /// jieba FREQ
    pub freq: HashMap<Box<str>, i64>,
    pub total: f64,
    /// posseg word_tag_tab：只需要 '得'（decide_de_modal 唯一消费点）
    pub tag_de: String,
    /// finalseg HMM（jieba cut 的词发现模型）
    pub f_start: HashMap<String, f64>,
    pub f_trans: HashMap<String, HashMap<String, f64>>,
    pub f_emit: HashMap<String, HashMap<char, f64>>,
    /// posseg HMM
    pub p_char_state: HashMap<char, Vec<String>>,
    pub p_start: HashMap<String, f64>,
    pub p_trans: HashMap<String, HashMap<String, f64>>,
    pub p_emit: HashMap<String, HashMap<char, f64>>,
    /// NOVEL_KEYS（整词重查）
    pub novel_keys: std::collections::HashSet<Box<str>>,
    /// CHU_NOUN_BLOCKS
    pub chu_blocks: std::collections::HashSet<Box<str>>,
    /// 儿化词（词 -> 音节列表）
    pub erhua: Vec<(String, Vec<String>)>, // 按词长降序
}

#[derive(Deserialize)]
struct Posseg {
    char_state: HashMap<String, Vec<String>>,
    start: HashMap<String, f64>,
    trans: HashMap<String, HashMap<String, f64>>,
    emit: HashMap<String, HashMap<String, f64>>,
}

#[derive(Deserialize)]
struct Hmm {
    start: HashMap<String, f64>,
    trans: HashMap<String, HashMap<String, f64>>,
    emit: HashMap<String, HashMap<String, f64>>,
}

pub fn load(data_dir: &Path) -> Data {
    // phrases.tsv
    let text = fs::read_to_string(data_dir.join("phrases.tsv")).expect("phrases.tsv");
    let mut phrases: HashMap<Box<str>, Box<[Box<str>]>> = HashMap::with_capacity(500_000);
    for line in text.lines() {
        let (w, p) = match line.split_once('\t') {
            Some(x) => x,
            None => continue,
        };
        let syls: Box<[Box<str>]> = p.split(' ').map(Box::from).collect();
        phrases.insert(Box::from(w), syls);
    }
    let mut sorted_words: Vec<Box<str>> = phrases.keys().cloned().collect();
    sorted_words.sort();

    // singles.tsv
    let text = fs::read_to_string(data_dir.join("singles.tsv")).expect("singles.tsv");
    let mut singles: HashMap<char, Box<str>> = HashMap::with_capacity(45_000);
    for line in text.lines() {
        let (c, p) = match line.split_once('\t') {
            Some(x) => x,
            None => continue,
        };
        if let Some(ch) = c.chars().next() {
            singles.insert(ch, Box::from(p));
        }
    }

    // freq.tsv
    let text = fs::read_to_string(data_dir.join("freq.tsv")).expect("freq.tsv");
    let mut freq: HashMap<Box<str>, i64> = HashMap::with_capacity(520_000);
    let mut total: f64 = 0.0;
    for line in text.lines() {
        let (w, p) = match line.split_once('\t') {
            Some(x) => x,
            None => continue,
        };
        if w == "TOTAL" {
            total = p.parse().unwrap();
            continue;
        }
        let fq: i64 = p.parse().unwrap();
        freq.insert(Box::from(w), fq);
    }

    // tags.tsv —— 只保留 '得'
    let text = fs::read_to_string(data_dir.join("tags.tsv")).expect("tags.tsv");
    let mut tag_de = String::from("x");
    for line in text.lines() {
        if let Some(("得", t)) = line.split_once('\t') {
            tag_de = t.to_string();
            break;
        }
    }

    // hmm.json（finalseg）
    let hmm: Hmm =
        serde_json::from_str(&fs::read_to_string(data_dir.join("hmm.json")).unwrap()).unwrap();
    let f_start = hmm.start;
    let f_trans = hmm.trans;
    let f_emit: HashMap<String, HashMap<char, f64>> = hmm
        .emit
        .into_iter()
        .map(|(k, v)| (k, v.into_iter().map(|(c, p)| (c.chars().next().unwrap(), p)).collect()))
        .collect();

    // posseg.json
    let ps: Posseg =
        serde_json::from_str(&fs::read_to_string(data_dir.join("posseg.json")).unwrap()).unwrap();
    let p_char_state: HashMap<char, Vec<String>> = ps
        .char_state
        .into_iter()
        .map(|(k, v)| (k.chars().next().unwrap(), v))
        .collect();
    let p_start = ps.start;
    let p_trans = ps.trans;
    let p_emit: HashMap<String, HashMap<char, f64>> = ps
        .emit
        .into_iter()
        .map(|(k, v)| (k, v.into_iter().map(|(c, p)| (c.chars().next().unwrap(), p)).collect()))
        .collect();

    // novel_keys.txt / chu_blocks.txt
    let read_lines = |name: &str| -> std::collections::HashSet<Box<str>> {
        fs::read_to_string(data_dir.join(name))
            .unwrap()
            .lines()
            .filter(|l| !l.is_empty())
            .map(Box::from)
            .collect()
    };
    let novel_keys = read_lines("novel_keys.txt");
    let chu_blocks = read_lines("chu_blocks.txt");

    // erhua.json —— 按词长降序
    let raw: serde_json::Map<String, serde_json::Value> =
        serde_json::from_str(&fs::read_to_string(data_dir.join("erhua.json")).unwrap()).unwrap();
    let mut erhua: Vec<(String, Vec<String>)> = raw
        .into_iter()
        .map(|(w, v)| {
            (
                w,
                v.as_array()
                    .unwrap()
                    .iter()
                    .map(|s| s.as_str().unwrap().to_string())
                    .collect(),
            )
        })
        .collect();
    erhua.sort_by_key(|(w, _)| std::cmp::Reverse(w.chars().count()));

    Data {
        phrases,
        sorted_words,
        singles,
        freq,
        total,
        tag_de,
        f_start,
        f_trans,
        f_emit,
        p_char_state,
        p_start,
        p_trans,
        p_emit,
        novel_keys,
        chu_blocks,
        erhua,
    }
}
