#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Python 注音引擎的最终数据状态 dump 成 Rust 侧的单一真相源数据文件。

输出到 rs_engine/data/：
  phrases.tsv   合并后短语词典（word \t TONE3音节串，含大词表+PHRASES+内置覆盖结果）
  singles.tsv   合并后单字词典（char \t TONE3，含 load_single_dict 覆盖）
  freq.tsv      jieba FREQ（word \t freq），首行 TOTAL
  tags.tsv      posseg word_tag_tab（word \t flag）
  hmm.json      jieba finalseg HMM（B/M/E/S 词发现模型）
  posseg.json   posseg HMM（char_state_tab + start/trans/emit）
  novel_keys.txt   NOVEL_KEYS（整词重查集合）
  erhua.json       儿化词表
所有 TONE3 转换都由 Python 侧 pypinyin 自己完成，保证与引擎行为逐位一致。
"""
import os, json, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import jieba
jieba.setLogLevel(60)
jieba.initialize()

import annotate_tts as A  # noqa: F401  触发全部词典装载
from pypinyin.constants import PHRASES_DICT, PINYIN_DICT
from pypinyin.contrib.tone_convert import tone_to_tone3

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(OUT, exist_ok=True)


def t3(s):
    """ syllable -> TONE3 digit form（与 pinyin(..., TONE3, neutral_tone_with_five=True) 一致）"""
    return tone_to_tone3(s, v_to_u=False, neutral_tone_with_five=True)


# ---- phrases ----
mismatch = 0
with open(os.path.join(OUT, "phrases.tsv"), "w", encoding="utf-8") as f:
    for w, pylist in PHRASES_DICT.items():
        syls = [t3(item[0]) for item in pylist if item]
        if len(syls) != len(w):
            mismatch += 1
            continue  # pypinyin convert_styles 会 IndexError/错位；跳过并统计（正常应为 0）
        f.write(w + "\t" + " ".join(syls) + "\n")
print("phrases dumped, length-mismatch skipped:", mismatch)

# ---- singles ----
with open(os.path.join(OUT, "singles.tsv"), "w", encoding="utf-8") as f:
    for code, s in PINYIN_DICT.items():
        first = s.split(",")[0]
        f.write(chr(code) + "\t" + t3(first) + "\n")
print("singles dumped:", len(PINYIN_DICT))

# ---- jieba freq + tags ----
total = jieba.dt.total
with open(os.path.join(OUT, "freq.tsv"), "w", encoding="utf-8") as f:
    f.write("TOTAL\t%d\n" % total)
    for w, fq in jieba.dt.FREQ.items():
        f.write(w + "\t" + str(fq) + "\n")
print("freq dumped:", len(jieba.dt.FREQ), "total:", total)

wt = jieba.posseg.dt.word_tag_tab
with open(os.path.join(OUT, "tags.tsv"), "w", encoding="utf-8") as f:
    for w, t in wt.items():
        f.write(w + "\t" + t + "\n")
print("tags dumped:", len(wt))

# ---- HMM models ----
from jieba.finalseg import start_P as f_start, trans_P as f_trans, emit_P as f_emit
with open(os.path.join(OUT, "hmm.json"), "w", encoding="utf-8") as f:
    json.dump({"start": f_start, "trans": f_trans, "emit": f_emit}, f, ensure_ascii=False)

from jieba.posseg import char_state_tab_P, start_P as p_start, trans_P as p_trans, emit_P as p_emit

def st(t):
    """状态元组 ('B','a') -> "B|a"；已是字符串则原样。"""
    return "|".join(t) if isinstance(t, tuple) else t

with open(os.path.join(OUT, "posseg.json"), "w", encoding="utf-8") as f:
    json.dump({
        "char_state": {k: [st(x) for x in v] for k, v in char_state_tab_P.items()},
        "start": {st(k): v for k, v in p_start.items()},
        "trans": {st(k): {st(k2): v2 for k2, v2 in v.items()} for k, v in p_trans.items()},
        "emit": {st(k): v for k, v in p_emit.items()},
    }, f, ensure_ascii=False)
print("hmm/posseg dumped")

# ---- NOVEL_KEYS / CHU_NOUN_BLOCKS / erhua ----
with open(os.path.join(OUT, "novel_keys.txt"), "w", encoding="utf-8") as f:
    for w in sorted(A.NOVEL_KEYS):
        f.write(w + "\n")
with open(os.path.join(OUT, "chu_blocks.txt"), "w", encoding="utf-8") as f:
    for w in sorted(A.CHU_NOUN_BLOCKS):
        f.write(w + "\n")
with open(os.path.join(OUT, "erhua.json"), "w", encoding="utf-8") as f:
    json.dump(A.ERHUA_WORDS, f, ensure_ascii=False)
print("novel_keys:", len(A.NOVEL_KEYS), "| chu_blocks:", len(A.CHU_NOUN_BLOCKS),
      "| erhua:", len(A.ERHUA_WORDS))

# 大小报告
for fn in sorted(os.listdir(OUT)):
    print("%12.1f MB  %s" % (os.path.getsize(os.path.join(OUT, fn)) / 1e6, fn))
