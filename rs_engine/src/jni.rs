//! Android JNI 桥：bd-tts 的 RustBridge.kt（com.bd.tts.frontend.RustBridge）通过
//! System.loadLibrary("txttts") 加载本 cdylib，调用以下导出函数。
//!
//! 生命周期约定：
//!   1. Kotlin 先把 assets 里的数据文件释放到应用私有目录，再调 nativeInit(dataDir)
//!      装载词典（约 1 秒；失败返回 false，此后 annotate 一律返回 null 走原文兜底）；
//!   2. 每次 annotate 用 catch_unwind 包住：单句 panic 决不允许冲出 JNI 边界
//!      （unwind 跨 JNI 是 UB），返回 null 让 Kotlin 按原文朗读。
//!
//! 注意：RustBridge 是 Kotlin `object`，external 方法是**实例方法**（挂在单例上），
//! 因此这里的第二个参数是 jobject（实例引用），不是 jclass。

use jni::objects::{JObject, JString};
use jni::JNIEnv;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::atomic::{AtomicBool, Ordering};

static INIT_OK: AtomicBool = AtomicBool::new(false);

/// boolean：装载成功 true / 失败 false。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeInit(
    mut env: JNIEnv,
    _thiz: JObject,
    data_dir: JString,
) -> bool {
    let result = catch_unwind(AssertUnwindSafe(|| -> Result<(), String> {
        let dir: String = env
            .get_string(&data_dir)
            .map_err(|e| e.to_string())?
            .to_string_lossy()
            .into_owned();
        let engine = crate::init(std::path::Path::new(&dir));
        // 冒烟自检：一条固定句子走通全管线才算就绪
        let probe = engine.annotate_line("水井深处还有一口井");
        if probe.is_empty() {
            return Err("smoke probe returned empty".to_string());
        }
        Ok(())
    }));
    match result {
        Ok(Ok(())) => {
            INIT_OK.store(true, Ordering::Release);
            true
        }
        _ => {
            INIT_OK.store(false, Ordering::Release);
            false
        }
    }
}

/// 返回注音文本；未就绪 / panic / 任何错误返回 null（Kotlin 按原文兜底）。
/// 完整编排（frontend_adapter.annotate 的 Rust 对应）：SSML 放行 / 已有
/// [[...]] 标记保留 / 逐段核心注音 + 增量规则。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeAnnotateLine(
    mut env: JNIEnv,
    _thiz: JObject,
    text: JString,
) -> *mut jni::sys::_jobject {
    if !INIT_OK.load(Ordering::Acquire) {
        return std::ptr::null_mut();
    }
    let result = catch_unwind(AssertUnwindSafe(|| -> Option<String> {
        let input: String = env
            .get_string(&text)
            .ok()?
            .to_string_lossy()
            .into_owned();
        let engine = crate::engine_ready()?;
        engine.annotate_full(&input)
    }));
    match result {
        Ok(Some(out)) => match env.new_string(&out) {
            Ok(s) => s.into_raw(),
            Err(_) => std::ptr::null_mut(),
        },
        _ => std::ptr::null_mut(),
    }
}

/// 装载增量规则。merged = merged_unified_rule 文本（null = 清空）；
/// extra = 外挂规则 LINES 文本（最高权重；null = 清外挂层）。
/// 返回规则概况（诊断页文案），失败返回 null（Kotlin 记日志）。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeSetRules(
    mut env: JNIEnv,
    _thiz: JObject,
    merged: JString,
    extra: JString,
) -> *mut jni::sys::_jobject {
    if !INIT_OK.load(Ordering::Acquire) {
        return std::ptr::null_mut();
    }
    let result = catch_unwind(AssertUnwindSafe(|| -> Option<String> {
        let engine = crate::engine_ready()?;
        let m = if merged.is_null() {
            None
        } else {
            Some(
                env.get_string(&merged)
                    .ok()?
                    .to_string_lossy()
                    .into_owned(),
            )
        };
        let e = if extra.is_null() {
            None
        } else {
            Some(
                env.get_string(&extra)
                    .ok()?
                    .to_string_lossy()
                    .into_owned(),
            )
        };
        Some(engine.set_rules(m.as_deref(), e.as_deref()))
    }));
    match result {
        Ok(Some(desc)) => match env.new_string(&desc) {
            Ok(s) => s.into_raw(),
            Err(_) => std::ptr::null_mut(),
        },
        _ => std::ptr::null_mut(),
    }
}

/// jieba 分词（String[]；frontend_rules.py 的 WORD_INSIDE 条件用）。
/// 与 jieba 0.42 get_DAG + HMM 输出逐字节对齐（已在 3846 行语料上验证）。
/// 未就绪 / panic 返回 null。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeSegment(
    mut env: JNIEnv,
    _thiz: JObject,
    text: JString,
) -> *mut jni::sys::_jobject {
    if !INIT_OK.load(Ordering::Acquire) {
        return std::ptr::null_mut();
    }
    let result = catch_unwind(AssertUnwindSafe(|| -> Option<Vec<String>> {
        let input: String = env
            .get_string(&text)
            .ok()?
            .to_string_lossy()
            .into_owned();
        let engine = crate::engine_ready()?;
        let chars: Vec<char> = input.chars().collect();
        Some(crate::jieba::cut(&engine.data, &chars))
    }));
    let words = match result {
        Ok(Some(w)) => w,
        _ => return std::ptr::null_mut(),
    };
    let ok = catch_unwind(AssertUnwindSafe(|| -> Option<jni::objects::JObjectArray> {
        let class = env.find_class("java/lang/String").ok()?;
        let arr = env
            .new_object_array(words.len() as i32, &class, JObject::null())
            .ok()?;
        for (i, w) in words.iter().enumerate() {
            let jw = env.new_string(w).ok()?;
            env.set_object_array_element(&arr, i as i32, jw).ok()?;
        }
        Some(arr)
    }));
    match ok {
        Ok(Some(arr)) => arr.into_raw(),
        _ => std::ptr::null_mut(),
    }
}

// ---- 注音格式转换（纯字符串函数，不依赖引擎数据/初始化）----
// 前端主用显示格式 字词(pin1 yin2)，引擎格式恒为 [[字词|pin1 yin2]]；
// 转换语义与校验见 rules_layer（音节 [a-züv]+[1-5]、音节数=字数、词纯汉字）。

/// [[字词|pin1]] → 字词(pin1)（.tts 写盘前用）；非法 TAG 原样保留。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeToDisplay(
    mut env: JNIEnv,
    _thiz: JObject,
    text: JString,
) -> *mut jni::sys::_jobject {
    let result = catch_unwind(AssertUnwindSafe(|| -> Option<String> {
        let input: String = env
            .get_string(&text)
            .ok()?
            .to_string_lossy()
            .into_owned();
        Some(crate::rules_layer::tags_to_display(&input))
    }));
    match result {
        Ok(Some(out)) => match env.new_string(&out) {
            Ok(s) => s.into_raw(),
            Err(_) => std::ptr::null_mut(),
        },
        _ => std::ptr::null_mut(),
    }
}

/// 字词(pin1) → [[字词|pin1]]；非法括号内容视作普通文本原样保留。
/// annotate_full 入口已内置调用；此导出供显示层（去注音/切句保护）复用同一套校验。
#[no_mangle]
pub extern "system" fn Java_com_bd_tts_frontend_RustBridge_nativeFromDisplay(
    mut env: JNIEnv,
    _thiz: JObject,
    text: JString,
) -> *mut jni::sys::_jobject {
    let result = catch_unwind(AssertUnwindSafe(|| -> Option<String> {
        let input: String = env
            .get_string(&text)
            .ok()?
            .to_string_lossy()
            .into_owned();
        Some(crate::rules_layer::display_to_tags(&input))
    }));
    match result {
        Ok(Some(out)) => match env.new_string(&out) {
            Ok(s) => s.into_raw(),
            Err(_) => std::ptr::null_mut(),
        },
        _ => std::ptr::null_mut(),
    }
}
