#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第23轮定向复核：6类读音修复分布 + 前几轮回归。"""
import re
from collections import Counter

TTS = "/home/v/Downloads/txt/剑来.tts"
BAK = "/home/v/Downloads/txt/剑来.tts.v22.bak"

PATTERNS = {
    "单字 只": r'\[\[只\|([^\]]+)\]\]',
    "单字 白": r'\[\[白\|([^\]]+)\]\]',
    "单字 生": r'\[\[生\|([^\]]+)\]\]',
    "单字 指": r'\[\[指\|([^\]]+)\]\]',
    "单字 上": r'\[\[上\|([^\]]+)\]\]',
    "单字 为": r'\[\[为\|([^\]]+)\]\]',
    "明白整块": r'\[\[明白\|([^\]]+)\]\]',
    "先生整块": r'\[\[先生\|([^\]]+)\]\]',
    "手指整块": r'\[\[手指\|([^\]]+)\]\]',
    "说书先生": r'\[\[说书先生\|([^\]]+)\]\]',
    "名义上": r'\[\[名义上\|([^\]]+)\]\]',
}


def dist(path):
    out = {k: Counter() for k in PATTERNS}
    with open(path, encoding="utf-8") as f:
        for line in f:
            for k, pat in PATTERNS.items():
                for m in re.findall(pat, line):
                    out[k][m] += 1
    return out


new = dist(TTS)
old = dist(BAK)
print("=== 目标读音分布（旧 -> 新）===")
for k in PATTERNS:
    print(f"\n[{k}]")
    print(f"  旧: {dict(old[k].most_common(8))}")
    print(f"  新: {dict(new[k].most_common(8))}")

print("\n=== 回归检查（前几轮钉子户）===")
REG = {
    "念叨": r'\[\[念叨\|([^\]]+)\]\]',
    "倒春寒": r'\[\[倒春寒\|([^\]]+)\]\]',
    "马马虎虎": r'\[\[马马虎虎\|([^\]]+)\]\]',
    "栅栏": r'\[\[栅栏\|([^\]]+)\]\]',
    "倒是": r'\[\[倒\|(dao[34])\]\]',
    "种": r'\[\[种\|([^\]]+)\]\]',
    "教": r'\[\[教\|([^\]]+)\]\]',
    "脏": r'\[\[脏\|([^\]]+)\]\]',
    "肚": r'\[\[肚\|([^\]]+)\]\]',
    "颇": r'\[\[颇\|([^\]]+)\]\]',
    "刚": r'\[\[刚\|([^\]]+)\]\]',
    "得": r'\[\[得\|([^\]]+)\]\]',
}
reg = dist  # 复用
out = {k: Counter() for k in REG}
with open(TTS, encoding="utf-8") as f:
    for line in f:
        for k, pat in REG.items():
            for m in re.findall(pat, line):
                out[k][m] += 1
for k in out:
    print(f"  {k:12s} 共{sum(out[k].values()):7d}: {dict(out[k].most_common(6))}")
