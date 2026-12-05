# -*- coding: utf-8 -*-
"""tts_pipeline.py 自测：编码探测 / 流式行数 / 批量注音 / 进度 / prompt。

运行：
    python3 test_tts_pipeline.py
"""
import tts_pipeline as tp


def test_charset():
    assert tp.detect_charset("中文".encode("utf-8")) == "UTF-8"
    assert tp.detect_charset(b"\xef\xbb\xbf" + "中文".encode("utf-8")) == "UTF-8"
    assert tp.detect_charset("中文".encode("gb18030")) == "GB18030"
    assert tp.detect_charset("A中".encode("utf-16le")) == "UTF-16LE"
    assert tp.detect_charset("A中".encode("utf-16be")) == "UTF-16BE"


def test_line_counter():
    counter = tp.new_line_counter()
    data = "一\n二\n三".encode("utf-8")
    for i in range(0, len(data), 3):
        counter.feed(data[i:i + 3])
    assert counter.finish() == 3
    counter.reset()
    counter.feed(b"a\nb\n")
    assert counter.finish() == 2


def test_annotator():
    import frontend_adapter
    frontend_adapter.warmup()
    assert frontend_adapter.status().startswith("ready"), frontend_adapter.status()

    session = tp.new_annotator(4)
    out = session.push_lines("\n".join([
        "崔瀺重重关上玄都观的大门。",
        "",
        "# 注释行",
        "银行行长走在路上。",
    ]))
    lines = out.split("\n")
    assert len(lines) == 4
    assert "[[" in lines[0] and "[[" in lines[3]
    assert lines[1] == "" and lines[2] == "# 注释行"
    assert session.done() == 4
    assert session.total_count() == 4
    assert session.progress() == {"done": 4, "total": 4}


def test_prompt():
    prompt = tp.fix_prompt()
    assert prompt.startswith("你是一名听书文本注音校对助手")
    assert "[[字词|拼音" in prompt
    # 儿化写法：合并式 + none5；且明确"儿"作实义不儿化
    assert "zher4 none5" in prompt
    assert "lao3 tour2 none5" in prompt
    assert "不儿化" in prompt


def test_erhua():
    import annotate_tts as A
    # 常见儿化词：前字韵母+r + 儿字 none5
    assert A.annotate_line("这儿") == "[[这儿|zher4 none5]]"
    assert A.annotate_line("那儿") == "[[那儿|nar4 none5]]"
    assert A.annotate_line("一会儿") == "[[一会儿|yi2 huir4 none5]]"
    assert A.annotate_line("老头儿") == "[[老头儿|lao3 tour2 none5]]"
    assert A.annotate_line("一下儿") == "[[一下儿|yi2 xiar4 none5]]"
    # jieba 会切开的词也能整词命中
    assert "[[小孩儿|xiao3 hair2 none5]]" in A.annotate_line("老头儿和小孩儿在玩儿。")
    # "儿"作实义保持本调 er2，不误改
    assert A.annotate_line("女儿") == "[[女儿|nv3 er2]]"
    assert A.annotate_line("儿子") == "[[儿子|er2 zi5]]"
    assert A.annotate_line("侄儿") == "[[侄儿|zhi2 er2]]"
    assert A.annotate_line("婴儿") == "[[婴儿|ying1 er2]]"
    # 所有 [[词|拼音]] 块：字数==音节数（引擎硬约束）
    import re
    out = A.annotate_line("他在这儿站了一会儿，和老头儿玩儿。")
    for m in re.finditer(r"\[\[([^\]|]+)\|([^\]]+)\]\]", out):
        assert len(m.group(1)) == len(m.group(2).split()), (m.group(1), m.group(2))


def test_mu3_fumu():
    import annotate_tts as A
    import re
    # "父母"词尾"母"不与后一词首字跨词连读（父母子女），保持 mu3
    assert A.annotate_line("父母子女") == "[[父母|fu4 mu3]][[子女|zi2 nv3]]"
    assert "[[父母|fu4 mu3]]" in A.annotate_line("父母子女都到场了。")
    # 词内三声连读不受影响：母子/母女
    assert A.annotate_line("母子") == "[[母子|mu2 zi3]]"
    assert A.annotate_line("母女") == "[[母女|mu2 nv3]]"
    # 所有块字数==音节数
    out = A.annotate_line("父母子女都到场了。")
    for m in re.finditer(r"\[\[([^\]|]+)\|([^\]]+)\]\]", out):
        assert len(m.group(1)) == len(m.group(2).split()), (m.group(1), m.group(2))


if __name__ == "__main__":
    test_charset()
    test_line_counter()
    test_annotator()
    test_prompt()
    test_erhua()
    test_mu3_fumu()
    print("tts_pipeline tests OK")
