#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v4 生成后的剩余风险审计：找出未被任何词典覆盖的 (词,读音) 对，按频次排序."""
import re, collections, json, os, sys
import pypinyin.phrases_dict as pdr

ROOT = os.path.dirname(os.path.abspath(__file__))
tts = sys.argv[1] if len(sys.argv) > 1 else "/home/v/Downloads/剑来.tts"

t = open(tts, encoding="utf-8").read()
pairs = collections.Counter()
for m in re.finditer(r"\[\[([^]]+)\|([^\]]+)\]\]", t):
    pairs[(m.group(1), m.group(2).strip())] += 1
total = sum(pairs.values())
print("注音块:", total, "唯一对:", len(pairs))

builtin = set(pdr.phrases_dict.keys())
big = set()
lp = os.path.join(ROOT, "large_pinyin_digits.tsv")
if os.path.exists(lp):
    with open(lp, encoding="utf-8") as f:
        big = set(line.split("\t", 1)[0] for line in f if "\t" in line)

heter = set(json.load(open("/tmp/heter_chars.json")))
risk = [(n, w, p) for (w, p), n in pairs.items()
        if w not in builtin and w not in big and any(c in heter for c in w)]
risk.sort(reverse=True)
covered = total - sum(n for n, _, _ in risk)
print("词典已覆盖块: {:.1f}%".format(covered / total * 100))
print("剩余风险对:", len(risk), "块:", sum(n for n, _, _ in risk),
      "({:.1f}%)".format(sum(n for n, _, _ in risk) / total * 100))
for th in [2, 5, 20, 100]:
    sub = [x for x in risk if x[0] >= th]
    print(f"  频次>={th}: {len(sub)} 对, {sum(n for n,_,_ in sub)} 块")
with open("/tmp/v4_risk.tsv", "w", encoding="utf-8") as f:
    for n, w, p in risk:
        f.write(f"{n}\t{w}\t{p}\n")
print("导出 /tmp/v4_risk.tsv")
