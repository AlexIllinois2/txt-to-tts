#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A/B 评测：当前注音方案 vs g2pW，看 g2pW 的纠错与回归风险。

评测集（两份都在项目里，不引入外部标注）：
1. errors/err_record1.csv —— 366 条用户实际听书发现的错误词（孤立词，无上下文）
2. .tmp/check_errs.py 的 REGRESSION —— 92 条已修好的读音钉子（当前方案 100% 通过）

注意：g2pW 是上下文模型，在孤立词上天然吃亏；REGRESSION 上的表现
更能反映"让 g2pW 接管生成会不会把已修好的读音冲掉"。

用法（模型 / tokenizer 首次需联网，之后可离线）:
  pip install g2pw && pip install torch --index-url https://download.pytorch.org/whl/cpu
  # 模型约 589MB，从 hf-mirror 下载后解压到 .tmp/G2PWModel/
  curl -L -o /tmp/g2pw.zip https://hf-mirror.com/YC-Chen/g2pW/resolve/main/G2PWModel-v2-onnx.zip
  python3 -c "import zipfile; zipfile.ZipFile('/tmp/g2pw.zip').extractall('.tmp')"
  HF_ENDPOINT=https://hf-mirror.com python3 eval_g2pw.py [--model-dir DIR]

注意：g2pW 不是运行时依赖，只用于对比评测；模型与 .tmp/ 均在 .gitignore 内。
"""
import os
import sys
import csv
import re
import ast
import argparse

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import annotate_tts as A

# 只比 base 读音，关掉三声连读变调，避免跨词变调噪声（与 check_errs.py 一致）
A.tone3_sandhi = lambda py, chars=None: py

BLOCK = re.compile(r"\[\[([^\]|]+)\|([^\]]+)\]\]")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")


def current_readings(text):
    """当前方案：返回 text 每个汉字位置的 base 读音，非汉字为 None。"""
    out = [None] * len(text)
    for m in HAN.finditer(text):
        annotated = A.annotate_run(m.group(0))
        pos = 0
        for bm in BLOCK.finditer(annotated):
            word, pys = bm.group(1), bm.group(2).split()
            if len(pys) == len(word):
                for j, py in enumerate(pys):
                    out[m.start() + pos + j] = py
            pos += len(word)
    return out


def g2pw_readings(conv, text):
    """g2pW：返回每个汉字位置的读音，非汉字为 None。"""
    rows = conv([text])
    return rows[0] if rows else [None] * len(text)


def load_regression():
    path = os.path.join(ROOT, ".tmp", "check_errs.py")
    if not os.path.exists(path):
        return {}, set()
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    ns = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("REGRESSION", "BASELINE_FAILS"):
                    ns[target.id] = ast.literal_eval(node.value)
    return ns.get("REGRESSION", {}), ns.get("BASELINE_FAILS", set())


def eval_csv(rows, conv):
    """错误集：只看目标位置读音是否与 right 一致。"""
    ok_cur = ok_g2 = both = neither = total = 0
    g2_fixes = []
    g2_breaks = []
    for r in rows:
        text = r["text"]
        right = r["right"].split()
        if len(right) != len(text):
            continue
        total += 1
        cur = current_readings(text)
        g2 = g2pw_readings(conv, text)
        cur_ok = all(cur[i] == right[i] for i in range(len(text)))
        g2_ok = all(g2[i] == right[i] for i in range(len(text)))
        if cur_ok:
            ok_cur += 1
        if g2_ok:
            ok_g2 += 1
        if cur_ok and g2_ok:
            both += 1
        elif not cur_ok and g2_ok:
            g2_fixes.append((text, " ".join(x or "-" for x in cur),
                             " ".join(x or "-" for x in g2), r["right"]))
        elif cur_ok and not g2_ok:
            g2_breaks.append((text, r["right"],
                              " ".join(x or "-" for x in g2)))
        else:
            neither += 1
    return {
        "total": total,
        "current_ok": ok_cur,
        "g2pw_ok": ok_g2,
        "g2pw_fixes": g2_fixes,
        "g2pw_breaks": g2_breaks,
    }


def eval_regression(reg, skip, conv):
    """回归集：整串与目标读音完全一致才算通过。"""
    ok_cur = ok_g2 = 0
    breaks = []
    fixes = []
    for text, expect in reg.items():
        if text in skip:
            continue
        want = expect.split()
        cur = current_readings(text)
        g2 = g2pw_readings(conv, text)
        cur_ok = cur == want
        g2_ok = g2 == want
        ok_cur += int(cur_ok)
        ok_g2 += int(g2_ok)
        if cur_ok and not g2_ok:
            breaks.append((text, expect, " ".join(x or "-" for x in g2)))
        elif not cur_ok and g2_ok:
            fixes.append((text, expect, " ".join(x or "-" for x in cur)))
    return {
        "total": len(reg) - len(skip),
        "current_ok": ok_cur,
        "g2pw_ok": ok_g2,
        "g2pw_breaks": breaks,
        "g2pw_fixes": fixes,
    }


def fmt(name, r):
    t = r["total"]
    print(f"\n=== {name} (n={t}) ===")
    print(f"  当前方案: {r['current_ok']}/{t} ({r['current_ok']/t*100:.1f}%)")
    print(f"  g2pW    : {r['g2pw_ok']}/{t} ({r['g2pw_ok']/t*100:.1f}%)")
    fixes = r["g2pw_fixes"]
    breaks = r["g2pw_breaks"]
    print(f"  g2pW 纠正当前错误: {len(fixes)}    g2pW 冲掉当前正确: {len(breaks)}")
    if fixes:
        print("  --- g2pW 纠正的样例 ---")
        for x in fixes[:20]:
            print("   ", x)
    if breaks:
        print("  --- g2pW 冲掉的样例 ---")
        for x in breaks[:30]:
            print("   ", x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=os.path.join(ROOT, ".tmp", "G2PWModel"))
    args = ap.parse_args()

    from g2pw import G2PWConverter
    conv = G2PWConverter(model_dir=args.model_dir, style="pinyin",
                         enable_non_tradional_chinese=True, turnoff_tqdm=True)
    print("g2pW 模型加载完成:", args.model_dir, flush=True)

    csv_path = os.path.join(ROOT, "errors", "err_record1.csv")
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    fmt("错误集 err_record1.csv（孤立词）", eval_csv(rows, conv))

    reg, skip = load_regression()
    if reg:
        fmt("回归钉子 REGRESSION（带上下文）", eval_regression(reg, skip, conv))


if __name__ == "__main__":
    main()
