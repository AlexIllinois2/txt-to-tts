"""按前后文列出剩余的可疑读音，供写逐处规则时参考。

  python3 -I sweep.py --work WORK --src 书.tts [--propagate F] [--targets "地:di4,得:de2,着:zhao2"]
不带 --targets 时用默认清单（两本书里成批出过问题的字）。
每个 (字, 读音) 写一个 WORK/sweep_字_读音.txt，每行: 处数  前两字<字>后两字|下一个音节  首次出现行号
"""
import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply

DEFAULT = ('地:di4 得:de2 得:dei3 得:de5 着:zhao2 着:zhuo2 了:liao2 了:liao3 还:huan2 应:ying1 儿:er2 操:cao1 挑:tiao1 '
           '长:zhang3 长:chang2 更:geng1 倒:dao4 系:xi4 和:huo2 和:he4 处:chu4 露:lu4 拧:ning2 假:jia3 背:bei4 好:hao4 '
           '晃:huang3 怔:zheng1 拽:zhuai1 写:xie2 干:gan1 调:diao4 量:liang4 空:kong1 数:shu4 散:san4 没:mo4 没:mei2 '
           '落:la4 曲:qu1 撇:pie1 咽:yan1 弹:dan4 看:kan1 朝:zhao1 蒙:meng2 解:xie4 差:cha4 当:dang1 省:sheng3 '
           '降:jiang4 难:nan2 种:zhong3 相:xiang1 重:zhong4 血:xie3 谁:shei2 薄:bao2 扫:sao3 尽:jin3 笼:long2 么:mo3 '
           '掺:can4 抹:mo4 喝:he1 晃:huang2 教:jiao1 只:zhi3 哪:na3 啥:sha2 塞:sai1').split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--src', required=True)
    ap.add_argument('--propagate')
    ap.add_argument('--targets')
    a = ap.parse_args()
    c = apply.Ctx(a.src, a.work)
    prop = [tuple(x) for x in c.load_json(a.propagate)] if a.propagate else []
    new_lines, applied, issues, edits = c.build(c.records(include_gen=False), prop)
    targets = [tuple(x.split(':')) for x in (a.targets.split(',') if a.targets else DEFAULT)]
    summary = []
    for ch, pin in targets:
        cnt, ex = collections.Counter(), {}
        for i, l in enumerate(new_lines, 1):
            ms = list(c.E.finditer(l))
            for k, m in enumerate(ms):
                if m.group(1) == ch and m.group(2) == pin:
                    pre = c.plain(l[max(0, m.start() - 60):m.start()])[-2:]
                    nx = ms[k + 1] if k + 1 < len(ms) else None
                    post = c.plain(l[m.end():m.end() + 60])[:2]
                    key = '%s<%s>%s|%s' % (pre, ch, post, nx.group(2).split()[0] if nx else '')
                    cnt[key] += 1
                    ex.setdefault(key, i)
        if cnt:
            open(os.path.join(a.work, 'sweep_%s_%s.txt' % (ch, pin)), 'w', encoding='utf-8').write(
                '\n'.join('%d\t%s\tL%d' % (n, k, ex[k]) for k, n in cnt.most_common()) + '\n')
            summary.append('%s%s %d处/%d种' % (ch, pin, sum(cnt.values()), len(cnt)))
    print(' '.join(summary))


if __name__ == '__main__':
    main()
