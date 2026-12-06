"""逐处规则：对剩余的 (字, 读音) 按前后文判断，生成 WORK/fixes_gen.json。

  python3 -I gen_rules.py --work WORK --src 书.tts [--propagate F]

先应用 errs/decisions/fixes/propagate，再在"剩余项"上逐处判断，所以重复运行是安全的。
规则分两种，按本书实际情况增删：

  FIX_ALL  默认改，列例外的前后文键          —— 适合"绝大多数都错"的字
  ONLY     只有列出的前后文键才改            —— 适合"多数是对的"的字

前后文键的格式: 前两字<字>后两字   （在 sweep.py 的输出里能直接看到全部键）
下面的规则来自两本书的实测，带"例:"的是只在那本书成立、换书要重新确认的。
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply

# (字, 读音) -> (改成, 例外判定函数(pre, post, next_tone) 为 True 时不改)
FIX_ALL = {   # 值: (默认改成, 例外函数[True 不改], 可选的覆盖函数[返回别的读音])
    ('地', 'di4'): ('de5', lambda pre, post, nt: pre.endswith(('在', '着')) or post.startswith(('三鲜', '上爬', '。'))
                    or (pre.endswith(('下了', '他下', '，下')) and post.startswith(('，', '出', '拧')))),
    ('得', 'de2'): ('de5', lambda pre, post, nt: pre.endswith(('该', '赠')) or post.startswith(('的东', '着你', '越来', '还少', '第一', '了。')),
                    lambda pre, post, nt: 'dei3' if post.startswith(('去', '赶', '回', '买', '花', '付')) else None),   # 得去医院 = děi
    ('了', 'liao3'): ('le5', lambda pre, post, nt: post.startswith(('断', '事')) or post.startswith('结') and not post.startswith('结论')),   # 了断/了结/了事 保留
    ('应', 'ying1'): ('ying4', lambda pre, post, nt: post.startswith(('该', '茴', '许')) or pre.endswith('姓')),
    ('儿', 'er2'): ('er5', lambda pre, post, nt: nt == '3'),          # 后接三声时 er2 是变调写法
    ('操', 'cao1'): ('cao4', lambda pre, post, nt: pre.endswith(('为他', '那样', '列腺')) or post.startswith(('碎', '场', '作', '之', '持', '纵'))),
    ('怔', 'zheng1'): ('zheng4', None),
    ('拽', 'zhuai1'): ('zhuai4', None),
    ('写', 'xie2'): ('xie3', None),
    ('晃', 'huang3'): ('huang4', lambda pre, post, nt: pre.endswith('一')),     # 一晃(yī huǎng) 例外
    ('挑', 'tiao1'): ('tiao3', lambda pre, post, nt: not post.startswith(('了下', '着眉', '眉', '衅', '逗', '拨'))),  # 挑眉/挑衅 tiǎo，挑选 tiāo
    ('好', 'hao4'): ('hao3', lambda pre, post, nt: post.startswith(('客', '战', '色', '胜')) or post.startswith('奇') and not post.startswith('奇怪')),  # hào 只在 好客/好战/好色/好胜/好奇
    ('和', 'huo2'): ('he2', lambda pre, post, nt: post.startswith(('泥', '面', '馅', '弄', '稀'))),                      # 和泥/和面 huó
    ('系', 'xi4'): ('ji4', lambda pre, post, nt: post.startswith(('毕业', '统', '列', '数', '关')) or pre.endswith('养成')),   # 系扣子/系鞋带 jì
    ('咽', 'yan1'): ('yan4', lambda pre, post, nt: post.startswith('喉')),
    ('么', 'mo3'): ('me5', None),
    ('撇', 'pie1'): ('pie3', lambda pre, post, nt: post.startswith(('开', '去', '下', '干'))),   # 撇开/撇去 piē
    ('掺', 'can4'): ('chan1', None),
    ('尽', 'jin3'): ('jin4', lambda pre, post, nt: post.startswith(('管', '力', '量', '快', '早', '量'))),
    ('更', 'geng1'): ('geng4', None),        # gèng；书里 geng1 shen1(更深) 是错的
    ('没', 'mo4'): ('mei2', lambda pre, post, nt: post.startswith(('出', '落', '收', '埋'))),
    ('发', 'fa4'): ('fa1', lambda pre, post, nt: post.startswith(('现', '生', '明', '现', '呆', '抖', '送', '表', '布', '言', '起'))),
}

# (字, 读音) -> (改成, 要改的前后文键)；键不够唯一时用 ctx 字段另行指定
ONLY = {
    # 例:《本能游戏》（着火/着急/睡不着/拿不着 该读 zhao2，所以只列确定要改的键）
    ('着', 'zhao2'): ('zhe5', ('生正<着>翻过', '，拿<着>花洒', '天换<着>花样', '跃动<着>火光', '晃动<着>迷离', '他扇<着>风。', '腿铲<着>地滑')),
    ('长', 'zhang3'): ('chang2', ('那么<长>的艰', '有点<长>。', '不够<长>，杨', '的还<长>。那', '筒抻<长>了对', '去抻<长>了脖', '比较<长>的，',
                                 '感的<长>睫毛', '江的<长>睫毛', '应该<长>一点')),
    ('系', 'xi4'): ('ji4', ('快速<系>扣子', '　　<系>扣子', '皮带<系>这么')),
    ('处', 'chu4'): ('chu3', ('广生<处>得相', '还是<处>吧？', '射的<处>男样', '这个<处>男开', '纯情<处>男的', '还是<处>，所')),
    ('露', 'lu4'): ('lou4', ('平时<露>不出', '记得<露>了双')),
    ('拧', 'ning2'): ('ning3', ('毛膏<拧>好放', '往左<拧>了一', '齿轮<拧>近了')),
    ('假', 'jia3'): ('jia4', ('请个<假>啊！', '带薪<假>。”', '请的<假>。”')),
    ('背', 'bei4'): ('bei1', ('搭着<背>走了', '手机<背>到背', '那我<背>你？')),
    ('调', 'diao4'): ('tiao2', ('表都<调>半天', '入框<调>出来')),
    ('量', 'liang4'): ('liang2', ('张嘴<量>自己', '时候<量>才准')),
    ('空', 'kong1'): ('kong4', ('了个<空>包间', '上的<空>杯子', '握着<空>杯子')),
    ('数', 'shu4'): ('shu3', ('仰头<数>了一', '好好<数>你的')),
    ('干', 'gan1'): ('gan4', ('转行<干>点别', '紧着<干>正事')),
    ('倒', 'dao4'): ('dao3', ('泳池<倒>过去', '推飞<倒>在一', '屁就<倒>。自', '还没<倒>过气', '，又<倒>在了', '向后<倒>着，')),
    ('还', 'huan2'): ('hai2', ('刚才<还>情绪', '大了<还>钱，')),
    ('得', 'dei3'): ('de5', ('，痒<得>要命', '舒服<得>要死', '就堵<得>要死', '尴尬<得>要死', '心痛<得>要命', '担心<得>要命', '把勒<得>要死')),
    # 例:《纸飞机》
    ('笼', 'long2'): ('long3', ('像是<笼>在[', '方才<笼>在[', '湖面<笼>了[')),   # 笼罩 lǒng；笼中 lóng 不改
    ('恶', 'e4'): ('e3', ('的头：“<恶>不', '的你<恶>不')),
}


def ctx_for(c, l, i, k):
    plain = c.plain(l[:i])
    for n in (6, 10, 16, 24):
        s = plain[-n:]
        if sum(1 for m in c.E.finditer(l) if l[m.start():m.end()] == k and c.plain(l[:m.start()]).endswith(s)) == 1:
            return s
    return plain[-24:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--src', required=True)
    ap.add_argument('--propagate')
    a = ap.parse_args()
    c = apply.Ctx(a.src, a.work)
    prop = [tuple(x) for x in c.load_json(a.propagate)] if a.propagate else []
    new_lines, applied, issues, edits = c.build(c.records(include_gen=False), prop)
    out, log = [], collections.Counter()
    for ln, l in enumerate(new_lines, 1):
        ms = list(c.E.finditer(l))
        for k, m in enumerate(ms):
            t, p = m.group(1), m.group(2)
            if len(t) != 1:
                continue
            pre = c.plain(l[max(0, m.start() - 80):m.start()])[-2:]
            nx = ms[k + 1] if k + 1 < len(ms) else None
            nt = nx.group(2).split()[0][-1] if nx else ''
            post = c.plain(l[m.end():m.end() + 80])[:2]
            right = None
            hit_only = False
            if (t, p) in ONLY:
                r, keys = ONLY[(t, p)]
                if '%s<%s>%s' % (pre, t, post) in keys:
                    right, hit_only = r, True
            if not hit_only and (t, p) in FIX_ALL:
                r = FIX_ALL[(t, p)][0]
                skip = FIX_ALL[(t, p)][1]
                override = FIX_ALL[(t, p)][2] if len(FIX_ALL[(t, p)]) > 2 else None
                if override:
                    right = override(pre, post, nt) or r
                elif not (skip and skip(pre, post, nt)):
                    right = r
            if right:
                out.append({'line': ln, 'text': t, 'wrong': p, 'right': right, 'ctx': ctx_for(c, l, m.start(), m.group(0))})
                log[(t, p, right)] += 1
    json.dump(out, open(os.path.join(a.work, 'fixes_gen.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(len(out), '处')
    for k, n in sorted(log.items(), key=lambda x: -x[1]):
        print(' ', k, n)


if __name__ == '__main__':
    main()
