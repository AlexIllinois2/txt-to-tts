//! 规则层差分验证 CLI：与 Python frontend_adapter（引擎+规则全链路）对比。
//!
//! 用法：ruletest <data_dir> <rules_file> [extra_lines_file] < input > output
//! 逐行读 stdin，输出 annotate_full 结果（SSML/TAG 保护 + 核心注音 + 增量规则）。

use std::io::{BufRead, Write};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 {
        eprintln!("usage: ruletest <data_dir> <rules_file> [extra_file]");
        std::process::exit(2);
    }
    let data_dir = &args[1];
    let rules_text = std::fs::read_to_string(&args[2]).expect("rules file");
    let extra_text = args
        .get(3)
        .map(|p| std::fs::read_to_string(p).expect("extra file"));
    let engine = txt_annotate_rs::init(std::path::Path::new(data_dir));
    let desc = engine.set_rules(Some(&rules_text), extra_text.as_deref());
    eprintln!("rules: {}", desc);
    let stdin = std::io::stdin();
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for line in stdin.lock().lines() {
        let line = line.unwrap();
        let r = engine.annotate_full(&line).unwrap_or_else(|| line.clone());
        writeln!(out, "{}", r).unwrap();
    }
}
