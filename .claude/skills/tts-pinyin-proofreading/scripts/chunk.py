"""统计源文件规模，或把它切成带行号的分块。

  python3 -I chunk.py --stat "书.tts"
  python3 -I chunk.py "书.tts" --work WORK [--size 60000]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def wrap_line(fmt, line, limit=600):
    if len(line) <= limit:
        return [line]
    parts = common.entry_re(fmt).split(line)  # 交替: 文本, 词, 音, 文本, ...
    segs, out, cur = [], [], ''
    for i in range(0, len(parts), 3):
        piece = parts[i] + (common.key(fmt, parts[i + 1], parts[i + 2]) if i + 2 < len(parts) else '')
        if cur and len(cur) + len(piece) > limit:
            out.append(cur)
            cur = piece
        else:
            cur += piece
    if cur:
        out.append(cur)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--work')
    ap.add_argument('--size', type=int, default=60000)
    ap.add_argument('--stat', action='store_true')
    a = ap.parse_args()
    src = a.src
    st = common.stat(src)
    if a.stat:
        for k, v in st.items():
            print(k, v)
        chunks = max(1, -(-st['chars'] // a.size))
        per = 140000 if st['fmt'] == 'A' else 160000
        print('预计块数约 %d，按每块 %d token 估算约 %.0f 万 token' % (chunks, per, chunks * per / 10000))
        return
    text, _ = common.read_src(src)
    fmt = st['fmt']
    os.makedirs(os.path.join(a.work, 'chunks'), exist_ok=True)
    os.makedirs(os.path.join(a.work, 'errs'), exist_ok=True)
    chunks, cur, size = [], [], 0
    for i, line in enumerate(text.split('\n'), 1):
        if not line.strip():
            continue
        segs = wrap_line(fmt, line)
        s = sum(len(x) + 8 for x in segs)
        if cur and size + s > a.size:
            chunks.append(cur)
            cur, size = [], 0
        cur += [(i, x) for x in segs]
        size += s
    if cur:
        chunks.append(cur)
    lines = []
    for n, c in enumerate(chunks, 1):
        body = ''.join('L%d\t%s\n' % (i, x) for i, x in c)
        open(os.path.join(a.work, 'chunks', '%02d.txt' % n), 'w', encoding='utf-8').write(body)
        lines.append(body.count('\n'))
    print('格式', fmt, '分块', len(chunks), '每块行数 %d–%d' % (min(lines), max(lines)))


if __name__ == '__main__':
    main()
