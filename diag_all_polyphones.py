#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量诊断：遍历 TTS 中所有"单字成块"且有多种读音的汉字，
精确映射回原文，统计每个读音的前后字语境，自动标记读音冲突（同一语境多种读音）。
"""
import re, collections, json, sys

TTS = "/home/v/Downloads/txt/剑来.tts"
SRC = "/home/v/Downloads/txt/剑来.txt"

src = open(SRC, encoding="utf-8").read()
t = open(TTS, encoding="utf-8").read()

BLOCK = re.compile(r"\[\[([^]|]+)\|([^]]+)\]\]")
# 精确映射：块 -> 原文位置
items = []  # (word, py, pos)
pos = 0; i = 0
while i < len(t):
    m = BLOCK.match(t, i)
    if m:
        items.append((m.group(1), m.group(2), pos))
        pos += len(m.group(1)); i = m.end()
    else:
        pos += 1; i += 1

# 只取单字块，按字聚合读音
single = collections.defaultdict(list)  # ch -> [(py, pos)]
for w, p, pp in items:
    if len(w) == 1:
        single[w].append((p, pp))

poly = {c: v for c, v in single.items() if len(set(p for p, _ in v)) >= 2}
print("单字成块且多读音的字数:", len(poly))
print("这些字实例总数:", sum(len(v) for v in poly.values()))

report = []
for ch, lst in poly.items():
    total = len(lst)
    if total < 20:   # 太少的先看样本量门槛，后面可调
        continue
    pycount = collections.Counter(p for p, _ in lst)
    # 每个读音的前1字、后1字分布
    front = collections.defaultdict(collections.Counter)
    back  = collections.defaultdict(collections.Counter)
    for py, pp in lst:
        if pp > 0: front[py][src[pp-1]] += 1
        if pp+1 < len(src): back[py][src[pp+1]] += 1
    # 冲突度：同一个后字，被多个读音使用的次数（取后字在>=2读音中都出现）
    back2py = collections.defaultdict(set)
    for py, pp in lst:
        if pp+1 < len(src): back2py[src[pp+1]].add(py)
    conflict_after = sum(1 for nxt, pys in back2py.items() if len(pys) >= 2 and sum(1 for _,pp in lst if pp+1<len(src) and src[pp+1]==nxt) >= 10)
    front2py = collections.defaultdict(set)
    for py, pp in lst:
        if pp > 0: front2py[src[pp-1]].add(py)
    conflict_before = sum(1 for prv, pys in front2py.items() if len(pys) >= 2 and sum(1 for _,pp in lst if pp>0 and src[pp-1]==prv) >= 10)
    report.append({
        "ch": ch, "total": total,
        "py": dict(pycount),
        "front": {py: front[py].most_common(8) for py in pycount},
        "back": {py: back[py].most_common(8) for py in pycount},
        "conflict_after": conflict_after,
        "conflict_before": conflict_before,
        "score": (conflict_after + conflict_before) * 100 + total,
    })

report.sort(key=lambda r: r["score"], reverse=True)
print("进入报告的字(实例>=20):", len(report))
json.dump(report, open("/tmp/poly_report.json","w",encoding="utf-8"), ensure_ascii=False)
print("\n=== 冲突度 top 40 ===")
for r in report[:40]:
    print(f"{r['ch']:2s} 共{r['total']:6d} 冲突后{r['conflict_after']:3d} 冲突前{r['conflict_before']:3d} {r['py']}")
