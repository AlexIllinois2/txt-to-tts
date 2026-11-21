#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 mozillazg/phrase-pinyin-data 的 large_pinyin.txt 转成 数字调 TSV 缓存.
格式: 词<TAB>pin1 yin2 ...   (ü->v, 轻声->5)
调号规则: 去掉声调符号取基础字母, 数字放音节末尾 (gēng -> geng1).
"""
import re

SRC = "/tmp/large_pinyin.txt"
DST = "/home/v/.local/project/txt/large_pinyin_digits.tsv"

TONE_OF = {
    "ā":("a",1),"á":("a",2),"ǎ":("a",3),"à":("a",4),
    "ē":("e",1),"é":("e",2),"ě":("e",3),"è":("e",4),
    "ī":("i",1),"í":("i",2),"ǐ":("i",3),"ì":("i",4),
    "ō":("o",1),"ó":("o",2),"ǒ":("o",3),"ò":("o",4),
    "ū":("u",1),"ú":("u",2),"ǔ":("u",3),"ù":("u",4),
    "ǖ":("v",1),"ǘ":("v",2),"ǚ":("v",3),"ǜ":("v",4),
    "ê":("e",None),"ń":("n",2),"ň":("n",3),"ǹ":("n",4),"ḿ":("m",2),
}
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+$")

def conv_syl(s):
    s = s.replace("ng5", "ng")  # 防御
    tone = None
    out = []
    for ch in s:
        if ch in TONE_OF:
            base, t = TONE_OF[ch]
            out.append(base)
            if t is not None and tone is None:
                tone = t
        elif ch == "ü":
            out.append("v")
        else:
            out.append(ch)
    syl = "".join(out)
    if tone is None:
        tone = 5   # 无调号 => 轻声
    return syl + str(tone)

n_in = n_ok = n_skip = 0
out = []
for line in open(SRC, encoding="utf-8"):
    line = line.rstrip("\n")
    if not line or line.startswith("#") or ":" not in line:
        continue
    n_in += 1
    word_part, py_part = line.split(":", 1)
    try:
        pys = [conv_syl(s) for s in py_part.split()]
    except Exception:
        n_skip += 1
        continue
    if any(not re.fullmatch(r"[a-z]+[1-5]", p) for p in pys):
        n_skip += 1
        continue
    for w in word_part.split(","):
        w = w.strip()
        if HAN.match(w) and len(pys) == len(w):
            out.append(w + "\t" + " ".join(pys))
            n_ok += 1
        else:
            n_skip += 1

with open(DST, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print(f"in={n_in} ok={n_ok} skip={n_skip} -> {DST}")
