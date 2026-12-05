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
pub mod rules_layer;

use std::path::Path;
use std::sync::{Arc, OnceLock, RwLock};

pub struct Engine {
    data: data::Data,
    rules: RwLock<Arc<rules_layer::RulesState>>,
}

static ENGINE: OnceLock<Engine> = OnceLock::new();

impl Engine {
    /// 从数据目录装载（约 1-2 秒，纯解析无 Python 式重型结构）
    pub fn new(data_dir: &Path) -> Engine {
        Engine {
            data: data::load(data_dir),
            rules: RwLock::new(Arc::new(rules_layer::RulesState::empty())),
        }
    }

    pub fn annotate_line(&self, line: &str) -> String {
        engine::annotate_line(&self.data, line)
    }

    /// 装载增量规则（merged = merged_unified_rule 文本；extra = 外挂 LINES 文本，
    /// 追加在后 → 最高权重）。任一 None = 清空对应层；两个都 None = 清空全部。
    pub fn set_rules(&self, merged: Option<&str>, extra: Option<&str>) -> String {
        let st = Arc::new(rules_layer::RulesState::load(merged, extra));
        let desc = st.describe();
        *self.rules.write().unwrap() = st;
        desc
    }

    /// 规则概况（诊断页）。
    pub fn describe_rules(&self) -> String {
        self.rules.read().unwrap().describe()
    }

    /// 完整编排入口（frontend_adapter.annotate 的 Rust 对应）：
    ///   - SSML（<speak>/<phoneme>）→ 原样放行
    ///   - 显示格式注音 字词(pin1 yin2) → 转成引擎格式（前端主用格式，见 rules_layer）
    ///   - 已有 [[...]] 标记 → 原样保留，只注标记外的裸汉字段
    ///   - 每段：核心注音 → 增量规则（规则未装载则跳过）
    /// 输出恒为引擎格式 [[...]]（PinyinInline 只认这个）；要显示格式由调用方
    /// 经 tags_to_display 转出（.tts 写盘）。
    pub fn annotate_full(&self, text: &str) -> Option<String> {
        if text.is_empty() {
            return Some(text.to_string());
        }
        if rules_layer::is_ssml(text) {
            return Some(text.to_string()); // SSML 原样放行，绝不二次加工
        }
        // 前端主用显示格式 字词(pin1)：入口先归一成引擎格式，非法括号内容原样保留
        let text = rules_layer::display_to_tags(text);
        let tag_re = fancy_regex::Regex::new(rules_layer::TAG_OK).ok()?;
        if !rules_layer::han_outside_tags(&text) {
            return Some(text); // 已全注音 / 纯英文数字：直通（返回归一后的引擎格式）
        }
        let st = self.rules.read().unwrap().clone();
        let mut out: Vec<String> = vec![];
        let mut pos = 0usize; // 字节偏移
        for m in tag_re.find_iter(&text).flatten() {
            out.push(self._seg(&text[pos..m.start()], &st));
            out.push(m.as_str().to_string()); // 已有标记原样保留
            pos = m.end();
        }
        out.push(self._seg(&text[pos..], &st));
        Some(out.join(""))
    }

    fn _seg(&self, seg: &str, st: &Arc<rules_layer::RulesState>) -> String {
        let ann = self.annotate_line(seg);
        rules_layer::apply(&self.data, seg, &ann, st)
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
