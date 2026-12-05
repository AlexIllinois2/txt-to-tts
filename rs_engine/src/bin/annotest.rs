//! 对齐测试 CLI：每行输入一个句子，输出 Rust annotate_line 结果（一行一句）。
//! 用法: annotest [数据目录] < input.txt > output.txt

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let data_dir = if args.len() > 1 {
        std::path::PathBuf::from(&args[1])
    } else {
        std::path::PathBuf::from("data")
    };
    let engine = txt_annotate_rs::Engine::new(&data_dir);
    use std::io::{BufRead, Write};
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut w = std::io::BufWriter::new(stdout.lock());
    for line in stdin.lock().lines() {
        let line = line.unwrap();
        let result = engine.annotate_line(&line);
        writeln!(w, "{}", result).unwrap();
    }
}
