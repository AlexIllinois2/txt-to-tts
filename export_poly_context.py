#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出每个多音字各读音的原文上下文样本，供逐字定性。
重点：少数读音（次读音）优先，因为错读往往藏在里面。
"""
import re, collections, json, random

TTS = "/home/v/Downloads/txt/剑来.tts"
SRC = "/home/v/Downloads/txt/剑来.txt"
src = open(SRC, encoding="utf-8").read()
t = open(TTS, encoding="utf-8").read()

BLOCK = re.compile(r"\[\[([^]|]+)\|([^]]+)\]\]")
items = []; pos = 0; i = 0
while i < len(t):
    m = BLOCK.match(t, i)
    if m:
        items.append((m.group(1), m.group(2), pos)); pos += len(m.group(1)); i = m.end()
    else:
        pos += 1; i += 1

single = collections.defaultdict(list)
for w, p, pp in items:
    if len(w) == 1:
        single[w].append((p, pp))

poly = {c: v for c, v in single.items() if len(set(p for p, _ in v)) >= 2 and len(v) >= 20}

# 轻声读音集合（作为词缀的5声，多半正常，但不排除错）
random.seed(123)
lines = []
# 按总实例数降序
for ch in sorted(poly, key=lambda c: -len(poly[c])):
    lst = poly[ch]
    pyc = collections.Counter(p for p, _ in lst)
    total = len(lst)
    lines.append(f"\n########## {ch}  共{total}  " + " ".join(f"{p}:{n}" for p,n in pyc.most_common()) + " ##########")
    for py, n in pyc.most_common():
        locs = [pp for p, pp in lst if p == py]
        # 少数读音多取样(10)，主读音少取(4)
        k = 12 if n/total < 0.3 else 5
        sample = random.sample(locs, min(k, len(locs)))
        lines.append(f"  --- {py} ({n}处, {n/total*100:.0f}%) ---")
        for pp in sample:
            ctx = src[max(0,pp-8):pp+9].replace("\n","\\n").replace("\u3000","　")
            lines.append(f"     …{ctx}…")

open("/tmp/poly_context.txt","w",encoding="utf-8").write("\n".join(lines))
print("导出的多音字数:", len(poly))
print("文件行数:", len(lines))
print("文件大小:", sum(len(x) for x in lines), "字符")
