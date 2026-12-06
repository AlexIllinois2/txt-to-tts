// 诊断工具：stdin 逐行读入，stdout 输出 display_to_tags（与 App RustBridge.fromDisplay 同函数）。
use std::io::{self, BufRead, Write};

fn main() {
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = stdout.lock();
    for line in stdin.lock().lines() {
        let line = line.unwrap();
        writeln!(out, "{}", txt_annotate_rs::rules_layer::display_to_tags(&line)).unwrap();
    }
}
