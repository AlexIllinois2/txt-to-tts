"""合并子代理的错误记录，在原文上定位、替换，生成修复文件和带上下文的错误记录。

工作目录 WORK 里的输入（都可缺省）：
  errs/NN.json        子代理回传的记录 [{"line","text","wrong","right","ctx"}, ...]
  fixes.json          人工补充/修正的记录，格式同上
  fixes_gen*.json     由 gen_rules.py 等生成的记录，格式同上
  decisions.json      {"drop": [[词,错音,正音],...], "reright": {"词|错音>正音": "新正音"},
                        "drop_lines": [[行号,词,错音],...]}
  --propagate FILE    [[词,错音,正音], ...] 全文替换表（只放无歧义的多字词）

用法：
  python3 -I apply.py report     --work WORK --src 书.tts [--propagate F]
  python3 -I apply.py candidates --work WORK --src 书.tts [--propagate F]   # 多字词同类遗漏候选
  python3 -I apply.py apply      --work WORK --src 书.tts --propagate F --out fixed.tts --csv err_recorder.csv
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

NEAR = 3  # 行号允许的偏差
GEN_CHARS = set('地得着了应还的一不给是我你')  # 这些单字由逐处规则按全文处理，不做模糊定位


class Ctx:
    def __init__(self, src, work):
        self.work = work
        self.text, self.bom = common.read_src(src)
        self.fmt = common.detect(self.text)
        self.E = common.entry_re(self.fmt)
        self.lines = self.text.split('\n')

    def plain(self, s):
        return self.E.sub(r'\1', s)

    def load_json(self, name):
        p = os.path.join(self.work, name)
        return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None

    def records(self, include_gen=True):
        recs = []
        srcs = []
        for p in sorted(glob.glob(os.path.join(self.work, 'errs', '*.json'))):
            srcs.append((os.path.basename(p), json.load(open(p, encoding='utf-8'))))
        if self.load_json('fixes.json'):
            srcs.append(('fixes.json', self.load_json('fixes.json')))
        if include_gen:
            for p in sorted(glob.glob(os.path.join(self.work, 'fixes_gen*.json'))):
                srcs.append((os.path.basename(p), json.load(open(p, encoding='utf-8'))))
        for name, data in srcs:
            for r in data:
                recs.append([name, int(r['line']), r['text'], r['wrong'], r['right'], r.get('ctx', '')])
        d = self.load_json('decisions.json') or {}
        drop = {tuple(x) for x in d.get('drop', [])}
        drop_lines = {tuple(x) for x in d.get('drop_lines', [])}   # [行号, 词, 错音]：只丢某一条记录
        reright = d.get('reright', {})
        out = []
        for r in recs:
            k = (r[2], r[3], r[4])
            if k in drop or (r[1], r[2], r[3]) in drop_lines:
                continue
            if '%s|%s>%s' % k in reright:
                r[4] = reright['%s|%s>%s' % k]
            out.append(r)
        return out

    def spans(self, l):
        """一行的词条序列 [(start, end, 词, [音节]), ...]"""
        out = []
        for m in self.E.finditer(l):
            a, b = m.group(1), m.group(2).split()
            lead = len(a) - len(common.strip_lead(a)) if self.fmt == 'B' else 0
            a2 = a[lead:]
            if len(a2) == len(b):
                out.append((m.start() + lead, m.end(), a2, b))
        return out

    def resolve(self, recs):
        """定位每条记录 -> edits[(行, 起, 止)] = (词, 旧音节, 新音节, [各词条的词])"""
        edits, issues = {}, []
        for src, ln, text, wrong, right, ctx in recs:
            ws, rs = wrong.split(), right.split()
            if len(text) != len(rs) or len(text) != len(ws):
                issues.append(('字音数不符', ln, text, wrong, right))
                continue
            if wrong == right:
                continue
            k = common.key(self.fmt, text, wrong)

            def find(n, use_ctx):
                if n < 1 or n > len(self.lines):
                    return []
                l, out, s = self.lines[n - 1], [], 0
                while True:
                    i = l.find(k, s)
                    if i < 0:
                        return out
                    if not use_ctx or not ctx or self.plain(l[:i]).endswith(ctx):
                        out.append(i)
                    s = i + 1

            cand = [(ln, i) for i in find(ln, True)]
            if not cand and ctx and find(ln, False):
                cand = [(ln, i) for i in find(ln, False)]
            if cand:
                for n, i in cand:
                    old = self.E.match(self.lines[n - 1], i).group(2).split()
                    e = (n, i, i + len(k))
                    if e in edits and edits[e][2] != rs:
                        issues.append(('同位置冲突', n, text, edits[e][2], rs))
                    edits[e] = (text, old, rs, [text])
                continue
            if len(text) == 1 and text in GEN_CHARS:
                issues.append(('单字由逐处规则处理', ln, text, wrong, right))
                continue
            # 行号偏差或分词不一致：在邻近行按"连续词条拼出的文本"找，候选必须唯一
            found = []
            for n in range(max(1, ln - NEAR), min(len(self.lines), ln + NEAR) + 1):   # 含本行：词条可能被拆开
                sp = self.spans(self.lines[n - 1])
                concat = ''.join(x[2] for x in sp)
                syl = [y for x in sp for y in x[3]]
                start = 0
                while text in concat[start:]:
                    p = concat.index(text, start)
                    start = p + 1
                    if syl[p:p + len(ws)] != ws or (ctx and not concat[:p].endswith(ctx)):
                        continue
                    first, pos = None, 0
                    for idx, x in enumerate(sp):
                        pos += len(x[2])
                        if pos > p and first is None:
                            first = idx
                        if pos >= p + len(text):
                            last = idx + 1
                            break
                    found.append((n, first, last, p))
                    break
            own = [f for f in found if f[0] == ln]      # 本行的候选优先（行号没偏，只是词条被拆开）
            if not found:
                issues.append(('全文无此词条', ln, text, wrong, right))
            elif len(found) > 1 and not own:
                issues.append(('邻近多处候选', ln, text, wrong, right))
            else:
                n, first, last, p = (own or found)[0]
                sp = self.spans(self.lines[n - 1])
                e = (n, sp[first][0], sp[last - 1][1])
                old = [y for x in sp[first:last] for y in x[3]]
                p0 = sum(len(x[2]) for x in sp[:first])
                if old[p - p0:p - p0 + len(ws)] != ws:
                    issues.append(('定位异常', ln, text, wrong, right))
                    continue
                new = list(old)
                new[p - p0:p - p0 + len(ws)] = rs
                if e in edits and edits[e][2] != new:
                    issues.append(('同位置冲突', n, text, edits[e][2], new))
                edits[e] = (text, old, new, [x[2] for x in sp[first:last]])
                issues.append(('行号偏移', ln, text, wrong, right, n))
        return edits, issues

    def build(self, recs, prop=()):
        edits, issues = self.resolve(recs)
        applied = collections.Counter()
        by_line = collections.defaultdict(list)
        for (ln, st, en), (text, old, new, pieces) in edits.items():
            by_line[ln].append((st, en, text, old, new, pieces))
        out = list(self.lines)
        for ln, lst in by_line.items():
            l = out[ln - 1]
            for st, en, text, old, new, pieces in sorted(lst, reverse=True):
                if old == new:
                    continue
                # 该区间可能跨多个词条（子代理合并了相邻词条）。与更窄的改动重叠时窄的优先：
                # 音节仍等于旧值的词条才替换，已被别的改动改过的保持不动。
                rebuilt, pos, off = '', st, 0
                for piece in pieces:
                    m = self.E.match(l, pos)
                    assert m, (ln, st, text)
                    cur = m.group(2).split()
                    seg = new[off:off + len(piece)]
                    if cur == old[off:off + len(piece)]:
                        cur = seg
                    rebuilt += common.key(self.fmt, piece, ' '.join(cur))
                    pos = m.end()
                    off += len(piece)
                if rebuilt != l[st:pos]:
                    applied[(text, ' '.join(old), ' '.join(new))] += 1
                l = l[:st] + rebuilt + l[pos:]

            out[ln - 1] = l
        pm = {(t, w): r for t, w, r in prop}
        if pm:
            def sub(m):
                r = pm.get((m.group(1), m.group(2)))
                if r is None:
                    return m.group(0)
                applied[(m.group(1), m.group(2), r)] += 1
                return common.key(self.fmt, m.group(1), r)
            out = [self.E.sub(sub, l) for l in out]
        return out, applied, issues, edits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['report', 'apply', 'candidates'])
    ap.add_argument('--work', required=True)
    ap.add_argument('--src', required=True)
    ap.add_argument('--propagate')
    ap.add_argument('--out')
    ap.add_argument('--csv')
    a = ap.parse_args()
    c = Ctx(a.src, a.work)
    prop = [tuple(x) for x in c.load_json(a.propagate)] if a.propagate else []
    recs = c.records()
    new_lines, applied, issues, edits = c.build(recs, prop)
    kinds = collections.Counter(i[0] for i in issues)
    print('格式', c.fmt, '记录', len(recs), '定位处数', len(edits), '应用', sum(applied.values()), '处', len(applied), '种')
    print('问题', dict(kinds))
    if a.mode == 'report':
        for it in issues:
            if it[0] not in ('行号偏移', '单字由逐处规则处理'):
                print('!!', *it)
    elif a.mode == 'candidates':
        occ = collections.defaultdict(list)
        for i, l in enumerate(new_lines, 1):
            for m in c.E.finditer(l):
                occ[(m.group(1), m.group(2))].append((i, m.start()))
        rows = []
        for (t, w, r), n in sorted(applied.items()):
            if len(t) > 1 and occ.get((t, w)):
                ss = []
                for i, st in occ[(t, w)][:2]:
                    end = st + len(common.key(c.fmt, t, w))
                    ss.append(c.plain(new_lines[i - 1][max(0, st - 50):st])[-5:] + '<' + t + '>' + c.plain(new_lines[i - 1][end:end + 60])[:4])
                rows.append('%s|%s>%s\t剩%d 已改%d\t%s' % (t, w, r, len(occ[(t, w)]), n, ' ; '.join(ss)))
        open(os.path.join(a.work, 'prop_candidates.txt'), 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
        print('有剩余的多字词种类', len(rows), '已写入 prop_candidates.txt')
        for r in rows:
            print(r[:130])
    else:
        fixed = '\n'.join(new_lines)
        orig = '\n'.join(c.lines)
        assert c.plain(fixed) == c.plain(orig), '去注音后的正文发生了变化'
        assert len(c.E.findall(fixed)) == len(c.E.findall(orig)), '词条数发生变化'
        open(a.out, 'w', encoding='utf-8-sig' if c.bom else 'utf-8', newline='').write(fixed)
        n = 0
        with open(a.csv, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['text', 'wrong', 'right', 'line', 'context'])
            for ln, (x, y) in enumerate(zip(c.lines, new_lines), 1):
                if x == y:
                    continue
                ex, ey = list(c.E.finditer(x)), list(c.E.finditer(y))
                assert len(ex) == len(ey)
                for mx, my in zip(ex, ey):
                    if mx.group(2) != my.group(2):
                        n += 1
                        before = c.plain(y[max(0, my.start() - 240):my.start()])[-12:]
                        after = c.plain(y[my.end():my.end() + 240])[:12]
                        w.writerow([my.group(1), mx.group(2), my.group(2), ln, before + '【' + my.group(1) + '】' + after])
        print('已写入', a.out, '和', a.csv, '共', n, '处')


if __name__ == '__main__':
    main()
