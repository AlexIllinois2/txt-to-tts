//! annotate_run / annotate_line 完整移植（与 annotate_tts.py 逐阶段对应）。

use crate::data::Data;
use crate::jieba;
use crate::posseg;
use crate::pypinyin::pinyin_han;
use crate::rules::*;

/// 单字符合法音节：^[a-z]+[1-5]$
fn is_syl(s: &str) -> bool {
    let b = s.as_bytes();
    !b.is_empty()
        && b[b.len() - 1] >= b'1'
        && b[b.len() - 1] <= b'5'
        && b[..b.len() - 1].iter().all(|&c| c.is_ascii_lowercase())
}

fn is_han_char(c: char) -> bool {
    matches!(c,
        '\u{3400}'..='\u{4DBF}'
        | '\u{4E00}'..='\u{9FFF}'
        | '\u{F900}'..='\u{FAFF}'
    )
}

pub fn annotate_run(data: &Data, run: &[char]) -> String {
    let mut py = pinyin_han(data, run);
    if py.len() != run.len() {
        return run.iter().collect();
    }
    py = fix_context(run, py);

    // jieba 分块
    let tokens = jieba::cut(data, run);
    let mut words: Vec<(usize, usize, String)> = Vec::new();
    {
        let mut p = 0usize;
        for w in tokens {
            let k = w.chars().count();
            words.push((p, k, w));
            p += k;
        }
    }

    // 单字块位置
    let single_pos: Vec<usize> = words.iter().filter(|(_, k, _)| *k == 1).map(|(s, _, _)| *s).collect();

    // "得"词性信息（posseg）
    let mut de_pos_info: std::collections::HashMap<usize, (String, usize, usize)> =
        std::collections::HashMap::new();
    if run.contains(&'得') && single_pos.iter().any(|&s| run[s] == '得') {
        let pairs = posseg::cut(data, run);
        let mut p = 0usize;
        for pair in pairs {
            let k = pair.word.chars().count();
            for j in 0..k {
                de_pos_info.insert(p + j, (pair.flag.clone(), k, j));
            }
            p += k;
        }
    }

    // 高频虚词决策层（单字块）
    for &start in single_pos.iter() {
        let ch = run[start];
        let cur = py[start].clone();
        let newpy = match ch {
            '的' => decide_de(start, run, &cur),
            '了' => decide_le(start, run, &cur),
            '更' => decide_geng(start, run, &cur),
            '曾' => decide_zeng(start, run, &cur),
            '和' => decide_he(start, run, &cur),
            '着' => decide_zhe(start, run, &cur),
            '都' => decide_dou(start, run, &cur),
            '只' => decide_zhi(start, run, &cur),
            '与' => decide_yu(start, run, &cur),
            _ => None,
        };
        if let Some(np) = newpy {
            py[start] = np;
        }
        let extra = match ch {
            '得' => decide_de_modal(start, run, &py[start], de_pos_info.get(&start).cloned()),
            '卷' => decide_juan(start, run),
            '处' => decide_chu(start, run, &py[start]),
            _ => None,
        };
        if let Some(np) = extra {
            py[start] = np;
        }
    }

    // 块级覆盖：NOVEL_KEYS 整词重查 / CHU 块兜底 / 长长叠词
    for &(start, k, ref word) in words.iter() {
        if k == 0 || start + k > py.len() {
            continue;
        }
        if data.novel_keys.contains(word.as_str()) {
            let wchars: Vec<char> = word.chars().collect();
            let wp = pinyin_han(data, &wchars);
            if wp.len() == k && wp.iter().all(|s| is_syl(s)) {
                for j in 0..k {
                    py[start + j] = wp[j].clone();
                }
            }
        }
        if data.chu_blocks.contains(word.as_str()) && py[start + k - 1] == "chu3" {
            py[start + k - 1] = "chu4".into();
        }
        if word == "长长"
            && start + k < run.len()
            && run[start + k] != '的'
        {
            py[start] = "zhang3".into();
            py[start + 1] = "zhang3".into();
        }
    }

    // 单字成块兜底
    for &(start, k, ref word) in words.iter() {
        if k != 1 {
            continue;
        }
        let wch = word.chars().next().unwrap();
        let cur = py[start].clone();
        let next_ch = if start + 1 < run.len() { run[start + 1] } else { '\0' };
        if wch == '操' && cur == "cao1" && !(start + 1 < run.len() && run[start + 1] == '起') {
            py[start] = "cao4".into();
        } else if wch == '儿' && cur == "er2" {
            py[start] = "er5".into();
        } else if wch == '倒' && cur == "dao4" && start + 1 >= run.len() {
            py[start] = "dao3".into();
        } else if wch == '得' && cur == "de2" {
            let prev = if start > 0 { run[start - 1] } else { '\0' };
            let nxt = next_ch;
            if !cs(DEI3_PREV, prev)
                && prev != '少'
                && !cs(DE2_AFTER, nxt)
                && nxt != '了'
            {
                py[start] = "de5".into();
            }
        } else if wch == '量' && cur == "liang4" {
            py[start] = "liang2".into();
        } else if wch == '露' && cur == "lu4" && start + 1 < run.len()
            && sin(next_ch, "不了出面脸马脚富怯头")
        {
            py[start] = "lou4".into();
        } else if wch == '睛' && cur == "jing1" && start > 0 && run[start - 1] == '眼' {
            py[start] = "jing5".into();
        } else if wch == '数' && cur == "shu4" {
            py[start] = "shu3".into();
        } else if wch == '假' && cur == "jia3" && start > 0 && sin(run[start - 1], "请薪放") {
            py[start] = "jia4".into();
        } else if wch == '干' && cur == "gan1" && start + 1 < run.len()
            && sin(next_ch, "事正活点了起")
        {
            py[start] = "gan4".into();
        } else if wch == '待' && cur == "dai4" && next_ch == '的' {
            // 在这里待的时间久了：停留义读 dai1（只限"待+的"，不影响"等待/对待"等 dai4）
            py[start] = "dai1".into();
        }
    }

    // 三声连读变调
    let py = tone3_sandhi(run, py);

    // 儿化合并式覆写
    let n = run.len();
    let mut py = py;
    let mut i = 0usize;
    while i < n {
        let mut hit: Option<(usize, &Vec<String>)> = None;
        for (w, syl) in data.erhua.iter() {
            let wc: Vec<char> = w.chars().collect();
            let l = wc.len();
            if i + l <= n && run[i..i + l] == wc[..] {
                hit = Some((l, syl));
                break;
            }
        }
        if let Some((l, syl)) = hit {
            for j in 0..l {
                py[i + j] = syl[j].clone();
            }
            i += l;
        } else {
            i += 1;
        }
    }

    // 组装
    let mut out = String::new();
    let mut p = 0usize;
    while p < n {
        let mut hit: Option<(String, &Vec<String>, usize)> = None;
        for (w, syl) in data.erhua.iter() {
            let wc: Vec<char> = w.chars().collect();
            let l = wc.len();
            if p + l <= n && run[p..p + l] == wc[..] {
                hit = Some((w.clone(), syl, l));
                break;
            }
        }
        if let Some((w, syl, l)) = hit {
            out.push_str("[[");
            out.push_str(&w);
            out.push('|');
            out.push_str(&syl.join(" "));
            out.push_str("]]");
            p += l;
            continue;
        }
        // 非儿化：沿用 jieba 块
        let mut consumed = false;
        for &(start, k, ref word) in words.iter() {
            if start == p {
                let part: Vec<&str> = (0..k).map(|j| py[start + j].as_str()).collect();
                if part.iter().all(|s| is_syl(s)) {
                    out.push_str("[[");
                    out.push_str(word);
                    out.push('|');
                    out.push_str(&part.join(" "));
                    out.push_str("]]");
                } else {
                    out.push_str(word);
                }
                p += k;
                consumed = true;
                break;
            }
        }
        if !consumed {
            out.push(run[p]);
            p += 1;
        }
    }
    out
}

/// annotate_line：汉字 run 切分 + 逐 run 注音
pub fn annotate_line(data: &Data, line: &str) -> String {
    let chars: Vec<char> = line.chars().collect();
    let mut out = String::new();
    let mut i = 0usize;
    let n = chars.len();
    while i < n {
        if is_han_char(chars[i]) {
            let start = i;
            while i < n && is_han_char(chars[i]) {
                i += 1;
            }
            out.push_str(&annotate_run(data, &chars[start..i]));
        } else {
            out.push(chars[i]);
            i += 1;
        }
    }
    out
}
