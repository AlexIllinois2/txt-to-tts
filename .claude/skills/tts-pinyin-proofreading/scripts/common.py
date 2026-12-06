"""两种注音格式的公共定义。

A: [[词|pin1 yin2]]
B: 词(pin1 yin2)   词条前可能带标点，如 "，又(you4)"
"""
import collections
import re

FMT_A = re.compile(r'\[\[([^|\]]*)\|([^\]]*)\]\]')
FMT_B = re.compile(r'([^\s()（）]+)\(([^()（）]*)\)')


def detect(text):
    return 'A' if text.count('[[') > text.count('(') else 'B'


def entry_re(fmt):
    return FMT_A if fmt == 'A' else FMT_B


def key(fmt, text, pin):
    return '[[%s|%s]]' % (text, pin) if fmt == 'A' else '%s(%s)' % (text, pin)


def wrap(fmt, text, pin):
    return key(fmt, text, pin)


def read_src(path):
    raw = open(path, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    return raw.decode('utf-8-sig'), bom


def plain(fmt, s):
    return entry_re(fmt).sub(r'\1', s)


def strip_lead(text):
    """格式 B 的词条去掉前导标点。"""
    return text.lstrip(''.join(c for c in text if not (('\u4e00' <= c <= '\u9fff') or c.isalnum())))


def stat(path):
    text, bom = read_src(path)
    fmt = detect(text)
    E = entry_re(fmt)
    words = E.findall(text)
    per_char = collections.defaultdict(collections.Counter)
    for a, b in words:
        syl = b.split()
        a2 = strip_lead(a) if fmt == 'B' else a
        if len(a2) == len(syl):
            for c, s in zip(a2, syl):
                per_char[c][s] += 1
    multi = [c for c, v in per_char.items() if len(v) > 1]
    return {
        'fmt': fmt, 'bom': bom, 'chars': len(text), 'lines': text.count('\n') + 1,
        'entries': len(words), 'unique_words': len(set(words)), 'unique_chars': len(per_char),
        'polyphones': len(multi),
        'sandhi3': sum(n for c in ('我', '你', '把', '给') for s, n in per_char[c].items() if s in ('wo2', 'ni2', 'ba2', 'gei2')),
        'yi': dict(per_char['一']), 'bu': dict(per_char['不']), 'de': dict(per_char['的']), 'di': dict(per_char['地']),
        'dei': dict(per_char['得']), 'zhe': dict(per_char['着']), 'le': dict(per_char['了']),
    }
