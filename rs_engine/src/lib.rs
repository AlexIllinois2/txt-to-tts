//! Rust 注音引擎（txt-to-tts 的 Rust 移植）。
//!
//! 行为目标：与 Python 版 annotate_tts.annotate_line 逐字节一致。
//! 数据来源：dump_data.py 生成的 data/ 目录（单一真相源）。

pub mod data;
pub mod engine;
pub mod finalseg;
pub mod jieba;
#[cfg(target_os = "android")]
pub mod jni;
pub mod posseg;
pub mod pypinyin;
pub mod rules;

use std::path::Path;
use std::sync::OnceLock;

pub struct Engine {
    data: data::Data,
}

static ENGINE: OnceLock<Engine> = OnceLock::new();

impl Engine {
    /// 从数据目录装载（约 1-2 秒，纯解析无 Python 式重型结构）
    pub fn new(data_dir: &Path) -> Engine {
        Engine {
            data: data::load(data_dir),
        }
    }

    pub fn annotate_line(&self, line: &str) -> String {
        engine::annotate_line(&self.data, line)
    }
}

/// 全局单例（数据目录默认为本 crate 的 data/，或由调用方指定）
pub fn init(data_dir: &Path) -> &'static Engine {
    let mut dir = data_dir.to_path_buf();
    if !dir.join("phrases.tsv").exists() {
        // 尝试相对当前目录 / 可执行文件位置
        for cand in ["data", "../data", "./rs_engine/data"] {
            let p = Path::new(cand);
            if p.join("phrases.tsv").exists() {
                dir = p.to_path_buf();
                break;
            }
        }
    }
    ENGINE.get_or_init(|| Engine::new(&dir))
}

pub fn annotate_line(line: &str) -> String {
    init(Path::new("data")).annotate_line(line)
}

/// 已初始化的全局引擎（JNI 桥用）；未初始化返回 None。
pub fn engine_ready() -> Option<&'static Engine> {
    ENGINE.get()
}
