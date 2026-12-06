"""生成复核表：每种 (词, 错音, 正音) 的处数和原文样例，自动把三声连读变调标成 S。

  python3 -I review.py --work WORK --src 书.tts
输出 WORK/review_table.tsv（全部）、review_nonS.txt、review_S.txt
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply


def tone(s):
    return s[-1] if s else ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--src', required=True)
    a = ap.parse_args()
    c = apply.Ctx(a.src, a.work)
    recs = c.records()
    new_lines, applied, issues, edits = c.build(recs)
    samples = collections.defaultdict(list)
    kinds = collections.Counter()
    for (ln, st, en), (text, old, new, pieces) in sorted(edits.items()):
        l = c.lines[ln - 1]
        k = (text, ' '.join(old), ' '.join(new))
        kinds[k] += 1
        if len(samples[k]) < 4:
            ms = [x for x in c.E.finditer(l) if x.start() >= en]
            samples[k].append((c.plain(l[max(0, st - 200):st])[-7:], c.plain(l[en:en + 200])[:5],
                               ms[0].group(2).split()[0] if ms else ''))
    rows = []
    for k, n in kinds.items():
        t, w, r = k
        wp, rp = w.split(), r.split()
        t2 = apply.common.strip_lead(t)
        flag = ''
        if len(wp) == len(rp) == len(t2):
            idx = [i for i, (x, y) in enumerate(zip(wp, rp)) if x != y and x[:-1] == y[:-1] and {x[-1], y[-1]} == {'2', '3'}]
            if idx and len(idx) == sum(1 for x, y in zip(wp, rp) if x != y):
                for i in idx:
                    if i + 1 < len(wp) and tone(wp[i + 1]) == '3' or i == len(wp) - 1 and any(tone(s[2]) == '3' for s in samples[k]):
                        flag = 'S'
        rows.append((n, flag, t, w, r, samples[k]))
    rows.sort(key=lambda x: (-len(x[2]), x[2], -x[0]))
    fmt = lambda r: '%s\t%d\t%s|%s>%s\t%s' % (r[1] or '-', r[0], r[2], r[3], r[4], ' ; '.join('%s<%s>' % (s[0], s[1]) for s in r[5][:3]))
    full = [fmt(r) for r in rows]
    open(os.path.join(a.work, 'review_table.tsv'), 'w', encoding='utf-8').write('\n'.join(full) + '\n')
    open(os.path.join(a.work, 'review_nonS.txt'), 'w', encoding='utf-8').write('\n'.join(x for x in full if not x.startswith('S')) + '\n')
    open(os.path.join(a.work, 'review_S.txt'), 'w', encoding='utf-8').write('\n'.join(x for x in full if x.startswith('S')) + '\n')
    print('种类', len(rows), '处数', sum(r[0] for r in rows), '| S(变调)', sum(1 for r in rows if r[1] == 'S'), '种',
          sum(r[0] for r in rows if r[1] == 'S'), '处')


if __name__ == '__main__':
    main()
