#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验生成的 tts：格式合规、音节数=字数、关键读音、分段保持。"""
import re, sys, collections

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
BLOCK = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")
SYL = re.compile(r"^[a-z]+[1-5]$")

def main(src, tts):
    src_lines = open(src, encoding="utf-8").read().splitlines()
    t = open(tts, encoding="utf-8").read()
    tts_lines = t.splitlines()

    # 1. 分段/行数保持
    print(f"原文件行数={len(src_lines)}  tts行数={len(tts_lines)}  {'OK' if len(src_lines)==len(tts_lines) else 'MISMATCH'}")

    # 2. 块格式合规 + 音节数==字数
    bad_count = 0; bad_sample = []
    total_blocks = 0
    for m in BLOCK.finditer(t):
        total_blocks += 1
        word, pinyin = m.group(1), m.group(2).split()
        nhan = len(HAN.findall(word))
        if not (1 <= nhan <= 24) or nhan != len(pinyin) or not all(SYL.match(s) for s in pinyin):
            bad_count += 1
            if len(bad_sample) < 10:
                bad_sample.append(m.group(0)[:60])
    print(f"注音块总数={total_blocks}  不合规={bad_count}")
    for s in bad_sample: print("  BAD:", s)

    # 3. 检查是否有遗漏的裸汉字（未被 [[ ]] 包裹）
    stripped = BLOCK.sub("", t)
    bare = HAN.findall(stripped)
    print(f"未注音的裸汉字数={len(bare)}  {'OK' if not bare else 'SAMPLE:'+''.join(bare[:30])}")

    # 4. 关键读音抽查
    keys = {
        "降妖": "xiang2 yao1", "降魔": "xiang2 mo2", "种秋": "chong2 qiu1",
        "陈平安": "chen2 ping2 an1", "阿良": "a1 liang2", "崔瀺": "cui1 chan2",
        "魏檗": "wei4 bo4", "阮邛": "ruan3 qiong2",
    }
    print("--- 关键读音抽查 ---")
    for w, exp in keys.items():
        found = set(re.findall(r"\[\[" + w + r"\|([^\]]+)\]\]", t))
        status = "OK" if found and all(f == exp for f in found) else f"CHECK{found}"
        print(f"  {w}: {status}")

    # 5. 地读音分布
    de5 = len(re.findall(r"\[\[地\|de5\]\]", t)) + len(re.findall(r"\|[^]]* de5\]\]", t))
    print(f"含 de5 的块（含地作助词）粗计={de5}")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
