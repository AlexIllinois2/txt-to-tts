//! 调试：输出 mmseg 分块、pinyin_han、jieba tokens
use txt_annotate_rs::data;
use txt_annotate_rs::pypinyin::pinyin_han;
use txt_annotate_rs::jieba;
fn main() {
    let data_dir = std::env::args().nth(1).unwrap_or_else(|| "data".into());
    let d = data::load(std::path::Path::new(&data_dir));
    use std::io::BufRead;
    for line in std::io::stdin().lock().lines() {
        let line = line.unwrap();
        let chars: Vec<char> = line.chars().collect();
        // 找汉字 run（简化：整行当 run，若含非汉字则逐 run 处理）
        let mut segs: Vec<(usize, usize)> = Vec::new();
        let mut i = 0;
        while i < chars.len() {
            let is_han = matches!(chars[i], '\u{3400}'..='\u{4DBF}' | '\u{4E00}'..='\u{9FFF}' | '\u{F900}'..='\u{FAFF}');
            if is_han { let s = i; while i < chars.len() && matches!(chars[i], '\u{3400}'..='\u{4DBF}' | '\u{4E00}'..='\u{9FFF}' | '\u{F900}'..='\u{FAFF}') { i += 1; } segs.push((s, i)); } else { i += 1; }
        }
        print!("LINE {line}\n");
        for (s, e) in segs {
            let run = &chars[s..e];
            let chunks = {
                // 复制 mmseg_cut 逻辑（借 pub API 不够，直接用 pinyin_han 的中间层不可见，改用 jieba + pinyin）
                pinyin_han(&d, run)
            };
            let toks = jieba::cut(&d, run);
            print!("  RUN {:?}\n  PY {:?}\n  JIEBA {:?}\n", 
                run.iter().collect::<String>(), chunks, toks);
        }
    }
}
