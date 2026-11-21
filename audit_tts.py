# -*- coding: utf-8 -*-
"""全量自检：用 g2pM 神经消歧模型对全书注音做逐字交叉体检。

用途：替代"人肉试听找错"。对 TTS 文件里每个 [[词|拼音]] 块，
取原文对应汉字，让 g2pM 独立预测读音，与文件里的注音对比，
把所有分歧按 (词块, 位置读音串) 聚合列出——这就是"机器替你听全书"的清单。

设计要点：
- g2pM 是上下文模型（看整句），不靠词表/枚举，对"朝会/无处/倒是/生角"
  这类语境词泛化最好，换书同样有效。
- g2pM 的弱项（专名/成语/变调/助词）已知，清单里会体现为"分歧"，
  过滤掉这些系统性缺失后剩下的就是真正需要定性的"真可疑"。
- 格式归一：g2pM 用 lu:/nu:/lu:e 表示 ü，统一转成 v（lv3/nv3/lve4）。
- 多进程：默认用 CPU 核数-1 个 worker 并行，全书从 30 分钟降到约 10 分钟。
- 结果写到项目目录（非 /tmp），避免被系统清理丢失。

用法:
  python3 audit_tts.py SRC TTS [OUT_JSON] [--jobs N]
  SRC  = 原文 txt
  TTS  = 注音 tts 文件
  OUT_JSON = 分歧清单输出（默认与 TTS 同目录的 <书名>.audit.json）
  --jobs N = 并行进程数（默认 CPU 核数-1，最少 1）
"""
import sys
import re
import json
import os
import multiprocessing as mp
from collections import Counter, defaultdict

from g2pM import G2pM

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
HAN1 = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
BLOCK = re.compile(r"\[\[([^]|]+)\|([^]]+)\]\]")


def norm_g2p(syl):
    """g2pM 音节 -> 规则格式：ü 用 v 表示（lu:3->lv3, lu:e4->lve4）。"""
    if not syl:
        return syl
    return syl.replace("u:", "v").replace("ü:", "v")


def g2p_line(model, line):
    """对一行原文，返回 {字符位置: 预测音节}（只汉字位置有值）。"""
    result = {}
    for m in HAN.finditer(line):
        run = m.group(0)
        pred = model(run)  # g2pM 对纯汉字串严格一一对应
        if len(pred) != len(run):
            continue
        for j, ch in enumerate(run):
            result[m.start() + j] = norm_g2p(pred[j])
    return result


def worker(chunk):
    """处理一段 (行号, src_line, tts_line) 列表，返回局部统计。"""
    start_line, pairs = chunk
    model = G2pM()
    disagreements = defaultdict(Counter)
    examples = defaultdict(list)
    total_pos = agree_pos = no_pred = 0
    for line_no, src_line, tts_line in pairs:
        gpred = g2p_line(model, src_line)
        src_pos = 0
        i = 0
        while i < len(tts_line):
            m = BLOCK.match(tts_line, i)
            if m:
                word = m.group(1)
                phs = m.group(2).split()
                found = src_line.find(word, src_pos)
                if found < 0:
                    found = src_line.find(word)
                if found >= 0 and len(phs) == len(word):
                    for j, ch in enumerate(word):
                        if not HAN1.match(ch):
                            continue
                        total_pos += 1
                        gp = gpred.get(found + j)
                        if not gp:
                            no_pred += 1
                            continue
                        tp = phs[j]
                        if tp == gp:
                            agree_pos += 1
                        else:
                            disagreements[(word, j)][(tp, gp)] += 1
                            if len(examples[word]) < 3:
                                ctx = src_line[max(0, found - 6):found + len(word) + 6].strip()
                                examples[word].append(ctx)
                    src_pos = found + len(word)
                i = m.end()
            else:
                i += 1
    return (start_line, dict(disagreements), dict(examples), total_pos, agree_pos, no_pred)


def classify(word, tp, gp):
    """区分 g2pM 系统性缺失（我们正确）与真可疑。"""
    if tp.endswith("5") and not gp.endswith("5"):
        return "light_tone"
    if word == "一" or (word.startswith("一") and tp in ("yi2", "yi4") and gp == "yi1"):
        return "sandhi"
    if word == "不" or (word.startswith("不") and tp in ("bu2",) and gp == "bu4"):
        return "sandhi"
    if tp in ("de5", "dei3") and gp in ("de2", "di4"):
        return "particle"
    if word == "地" and tp == "de5":
        return "particle"
    # 教：g2pM 完全不识传授义 jiāo，把"教书/教给/教过/教人做人"全标 jiào。
    # 这两个读音上 g2pM 与 pypinyin 同错，不可作判据；我们对 jiao1、它给 jiao4
    # 一律是它的盲区（换书通用，避免每本书都重新人工定性这一批）。
    if "教" in word and tp == "jiao1" and gp == "jiao4":
        return "jiao_blind"
    return "real"


def audit(src_path, tts_path, out_path, jobs):
    src = open(src_path, encoding="utf-8").read()
    src_lines = src.splitlines(keepends=True)
    tts_lines = open(tts_path, encoding="utf-8").read().splitlines(keepends=True)
    n = min(len(src_lines), len(tts_lines))

    # 分块（每块约 8000 行，避免单块过大/过小）
    chunk_size = 8000
    chunks = []
    for s in range(0, n, chunk_size):
        e = min(s + chunk_size, n)
        pairs = [(i + 1, src_lines[i], tts_lines[i]) for i in range(s, e)]
        chunks.append((s, pairs))

    disagreements = defaultdict(Counter)
    examples = defaultdict(list)
    total_pos = agree_pos = no_pred = 0

    if jobs <= 1:
        results = [worker(c) for c in chunks]
    else:
        with mp.Pool(processes=jobs) as pool:
            results = pool.imap_unordered(worker, chunks)
            for k, r in enumerate(results, 1):
                _, d, ex, tp, ap, npd = r
                for key, cnt in d.items():
                    disagreements[key].update(cnt)
                for w, exs in ex.items():
                    if len(examples[w]) < 3:
                        examples[w].extend(exs[:3 - len(examples[w])])
                total_pos += tp; agree_pos += ap; no_pred += npd
                print(f"  进度: {k}/{len(chunks)} 块", flush=True)
            results = None

    if jobs <= 1:
        for _, d, ex, tp, ap, npd in results:
            for key, cnt in d.items():
                disagreements[key].update(cnt)
            for w, exs in ex.items():
                if len(examples[w]) < 3:
                    examples[w].extend(exs[:3 - len(examples[w])])
            total_pos += tp; agree_pos += ap; no_pred += npd

    rows_all = []
    rows_real = []
    for (word, j), cnt in disagreements.items():
        tot = sum(cnt.values())
        pairs = ", ".join(f"{tp}→{gp}({num})" for (tp, gp), num in cnt.most_common(4))
        rows_all.append((tot, word, j, pairs))
        cats = set()
        for seg in pairs.split(", "):
            head = seg.split("(")[0]
            if "→" in head:
                tp, gp = head.split("→")
                cats.add(classify(word, tp, gp))
        if "real" in cats:
            rows_real.append((tot, word, j, pairs))

    rows_all.sort(reverse=True)
    rows_real.sort(reverse=True)
    result = {
        "stats": {
            "total_han_positions": total_pos,
            "agree": agree_pos,
            "disagree": sum(r[0] for r in rows_all),
            "no_prediction": no_pred,
            "agree_rate": round(agree_pos / total_pos, 4) if total_pos else 0,
            "real_suspicious_items": len(rows_real),
            "real_suspicious_total": sum(r[0] for r in rows_real),
        },
        "disagreements": [
            {"word": w, "char_idx": j, "total": tot, "pairs": pairs,
             "examples": examples.get(w, [])}
            for tot, w, j, pairs in rows_all
        ],
        "real_suspicious": [
            {"word": w, "char_idx": j, "total": tot, "pairs": pairs,
             "examples": examples.get(w, [])}
            for tot, w, j, pairs in rows_real
        ],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)

    print(f"=== 全量自检结果 ===")
    print(f"汉字位置总计: {total_pos}")
    print(f"一致: {agree_pos}  ({result['stats']['agree_rate']*100:.2f}%)")
    print(f"总分歧: {result['stats']['disagree']}  (轻声/变调/助词=g2pM系统性缺失，我们正确)")
    print(f"真可疑: {result['stats']['real_suspicious_total']}  分布条目 {len(rows_real)}")
    print(f"无预测: {no_pred}")
    print(f"已写出: {out_path}")
    print()
    print("=== 真可疑清单 TOP 80（注音→g2pM预测）===")
    for tot, w, j, pairs in rows_real[:80]:
        ex = examples.get(w, [])
        ctx = " | " + ex[0].strip() if ex else ""
        print(f"  {tot:6d}  {w}[{j}]  {pairs}{ctx}")


if __name__ == "__main__":
    args = sys.argv[1:]
    jobs = 1
    if "--jobs" in args:
        k = args.index("--jobs")
        jobs = int(args[k + 1])
        del args[k:k + 2]
    else:
        jobs = max(1, (os.cpu_count() or 2) - 1)
    if len(args) not in (2, 3):
        print("usage: audit_tts.py SRC TTS [OUT_JSON] [--jobs N]", file=sys.stderr)
        sys.exit(2)
    out = args[2] if len(args) == 3 else os.path.join(
        os.path.dirname(os.path.abspath(args[1])),
        os.path.splitext(os.path.basename(args[1]))[0] + ".audit.json")
    print(f"并行进程: {jobs}, 输出: {out}", flush=True)
    audit(args[0], args[1], out, jobs)
