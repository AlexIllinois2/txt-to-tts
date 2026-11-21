#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本轮(第22轮)定向复核：5个目标词读音分布 + 倒字 dao3/dao4 变化 + 前几轮回归。"""
import re
from collections import Counter

TTS = "/home/v/Downloads/txt/剑来.tts"
BAK = "/home/v/Downloads/txt/剑来.tts.v21.bak"

TARGETS = {
    "念叨": r'\[\[念叨\|([^\]]+)\]\]',
    "唠叨": r'\[\[唠叨\|([^\]]+)\]\]',
    "絮叨": r'\[\[絮叨\|([^\]]+)\]\]',
    "倒春寒": r'\[\[倒春寒\|([^\]]+)\]\]',
    "马马虎虎": r'\[\[马马虎虎\|([^\]]+)\]\]',
    "栅栏": r'\[\[栅栏\|([^\]]+)\]\]',
    "木栅栏": r'\[\[木栅栏\|([^\]]+)\]\]',
}


def dist(path, pats):
    out = {k: Counter() for k in pats}
    dao = Counter()
    with open(path, encoding="utf-8") as f:
        for line in f:
            for k, pat in pats.items():
                for m in re.findall(pat, line):
                    out[k][m] += 1
            for m in re.findall(r'\[\[倒\|(dao[34])\]\]', line):
                dao[m] += 1
    return out, dao


print("=== 目标词读音分布 ===")
new, newdao = dist(TTS, TARGETS)
old, olddao = dist(BAK, TARGETS)
for k in TARGETS:
    print(f"\n[{k}]")
    print(f"  旧: {dict(old[k])}")
    print(f"  新: {dict(new[k])}")

print("\n=== 单字'倒' dao3/dao4 分布 ===")
print(f"  旧: {dict(olddao)}")
print(f"  新: {dict(newdao)}")

print("\n=== 回归检查（前几轮修复词）===")
REG = {
    "倒是(应dao4)": (r'\[\[倒是\|([^\]]+)\]\]', None),
    "找(任意)": (r'\[\[找\|([^\]]+)\]\]', None),
    "种(分布)": (r'\[\[种\|([^\]]+)\]\]', None),
    "脏(分布)": (r'\[\[脏\|([^\]]+)\]\]', None),
    "肚(分布)": (r'\[\[肚\|([^\]]+)\]\]', None),
    "教(分布)": (r'\[\[教\|([^\]]+)\]\]', None),
    "颇(分布)": (r'\[\[颇\|([^\]]+)\]\]', None),
    "刚(分布)": (r'\[\[刚\|([^\]]+)\]\]', None),
    "卷(分布)": (r'\[\[卷\|([^\]]+)\]\]', None),
    "得(分布)": (r'\[\[得\|([^\]]+)\]\]', None),
}
reg, _ = dist(TTS, {k: v[0] for k, v in REG.items()})
for k in reg:
    d = reg[k]
    top = d.most_common(8)
    print(f"  {k:16s} 共{sum(d.values()):6d}: {top}")
