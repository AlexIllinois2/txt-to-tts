#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第24轮定向复核：你/地/得/思/小子 5 类读音 + 前几轮回归 + 目标句逐字抽查。"""
import re
from collections import Counter

SRC = "/home/v/Downloads/txt/剑来.txt"
TTS = "/home/v/Downloads/txt/剑来.tts"
BAK = "/home/v/Downloads/txt/剑来.tts.v23.bak"
BM = re.compile(r'\[\[([^\]|]+)\|([^\]]+)\]\]')


def build(sl, tl):
    """严格对齐：返回每个原文字符对应的读音(或None)。"""
    arr = [None] * len(sl)
    pos = 0
    idx = 0
    for m in BM.finditer(tl):
        for _ in tl[idx:m.start()]:
            pos += 1
        w = m.group(1)
        py = m.group(2).split()
        for y in py:
            if pos < len(sl):
                arr[pos] = y
                pos += 1
        idx = m.end()
    return arr


def phrase_dist(path, phrases):
    out = {k: Counter() for k in phrases}
    with open(path, encoding="utf-8") as f:
        for line in f:
            for k in phrases:
                for m in re.findall(r'\[\[' + re.escape(k) + r'\|([^\]]+)\]\]', line):
                    out[k][m] += 1
    return out


src = open(SRC, encoding="utf-8").read().splitlines("\n")
tts = open(TTS, encoding="utf-8").read().splitlines("\n")

print("=== 1. 整词块读音分布（新 TTS）===")
for kw in ["小子", "心思"]:
    c = Counter()
    for l in tts:
        for m in re.findall(r'\[\[' + kw + r'\|([^\]]+)\]\]', l):
            c[m] += 1
    print(f"  [{kw}] {dict(c.most_common(8))}")

print("\n=== 2. 目标句逐字抽查（用户报的位置 + 反例）===")
targets = [
    # 用户本轮报的 5 个
    "见你死鬼爹娘", "满地找牙", "猜得出", "少年心思", "你小子",
    # 你 反例（应保持 ni2 变调）
    "你可以", "你也", "你有空",
    # 地 反例
    "满地都是", "天地", "不由自主地", "慢慢地",
    # 得 反例（得出结论 de2）
    "得出结论", "得出答案", "看得出来", "拿得出手",
    # 思 反例（si1）
    "心思缜密", "心思细腻", "心思急转",
    # 小子 反例
    "大小子",
]
for kw in targets:
    hit = None
    for ln, (sl, tl) in enumerate(zip(src, tts)):
        if kw in sl:
            arr = build(sl, tl)
            i = sl.find(kw)
            frag = ' '.join(f"{c}({arr[i+k]})" if arr[i+k] else c for k, c in enumerate(kw))
            hit = (ln, frag)
            break
    if hit:
        print(f"  {kw:12s} L{hit[0]}: {hit[1]}")
    else:
        print(f"  {kw:12s} (未找到)")

print("\n=== 3. 单字读音分布（你/地/得/思，全 TTS）===")
for ch in ["你", "地", "得", "思"]:
    c = Counter()
    for l in tts:
        for m in re.findall(r'\[\[' + ch + r'\|([^\]]+)\]\]', l):
            c[m] += 1
    print(f"  [单字 {ch}] {dict(c.most_common(10))}")

print("\n=== 4. 回归检查（前几轮钉子户）===")
REG = {
    "念叨": r'\[\[念叨\|([^\]]+)\]\]',
    "倒春寒": r'\[\[倒春寒\|([^\]]+)\]\]',
    "马马虎虎": r'\[\[马马虎虎\|([^\]]+)\]\]',
    "栅栏": r'\[\[栅栏\|([^\]]+)\]\]',
    "种": r'\[\[种\|([^\]]+)\]\]',
    "教": r'\[\[教\|([^\]]+)\]\]',
    "脏": r'\[\[脏\|([^\]]+)\]\]',
    "肚": r'\[\[肚\|([^\]]+)\]\]',
    "颇": r'\[\[颇\|([^\]]+)\]\]',
    "刚": r'\[\[刚\|([^\]]+)\]\]',
    "只": r'\[\[只\|([^\]]+)\]\]',
    "明白": r'\[\[明白\|([^\]]+)\]\]',
    "先生": r'\[\[先生\|([^\]]+)\]\]',
    "手指": r'\[\[手指\|([^\]]+)\]\]',
    "名义上": r'\[\[名义上\|([^\]]+)\]\]',
    "为": r'\[\[为\|([^\]]+)\]\]',
}
out = {k: Counter() for k in REG}
with open(TTS, encoding="utf-8") as f:
    for line in f:
        for k, pat in REG.items():
            for m in re.findall(pat, line):
                out[k][m] += 1
for k in out:
    print(f"  {k:10s} 共{sum(out[k].values()):7d}: {dict(out[k].most_common(6))}")
