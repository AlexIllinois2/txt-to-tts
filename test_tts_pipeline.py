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


if __name__ == "__main__":
    test_charset()
    test_line_counter()
    test_annotator()
    test_prompt()
    print("tts_pipeline tests OK")
