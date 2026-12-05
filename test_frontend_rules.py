"""frontend_rules 解析器回归测试。

核心案例：TEXT 备选类里的空备选项必须被丢弃。
上游规则曾出现 `分 fen4 TEXT([天|安|成|水|养|糖|本|过|缘|情|](分))` ——
末尾多写一个 `|`，旧解析器把它转成 `(?:天|…|情|)`，空臂可在任意位置
匹配空串，导致全书所有"分"被强制改成 fen4（十分/分明/分析全错）。
"""
import frontend_rules as F


def _parse_one(line):
    rules, skipped = F.parse(line)
    assert len(rules) == 1, (line, rules, skipped)
    return rules[0]


def test_empty_alternative_dropped():
    # 末尾空备选：只应对 天/安/…/情 后的"分"生效
    r = _parse_one("分\tfen4\tTEXT([天|安|成|水|养|糖|本|过|缘|情|](分))")
    pat = r.text_res[0]
    assert pat.search("天分"), "天分 应命中"
    assert pat.search("缘分"), "缘分 应命中"
    assert not pat.search("十分"), "十分 不应命中"
    assert not pat.search("分明"), "分明 不应命中"
    assert not pat.search("分析"), "分析 不应命中"


def test_all_empty_alternative_never_matches():
    # 备选全空：规则应永不命中，而不是匹配一切
    r = _parse_one("分\tfen4\tTEXT([|](分))")
    pat = r.text_res[0]
    assert not pat.search("天分")
    assert not pat.search("任何分")


def test_normal_alternatives_untouched():
    r = _parse_one("分\tfen4\tTEXT([天|安|成](分))")
    pat = r.text_res[0]
    assert pat.search("天分")
    assert pat.search("安分")
    assert pat.search("成分")
    assert not pat.search("十分")


def test_leading_and_middle_empty_also_dropped():
    r = _parse_one("分\tfen4\tTEXT([|天|安|](分))")
    pat = r.text_res[0]
    assert pat.search("天分")
    assert pat.search("安分")
    assert not pat.search("十分")


def test_negative_charset_pipe_stripped():
    # 否定字符集里的 | 是字面字符，原样去 | 保留
    r = _parse_one("了\tle5\tTEXT([^城|](了))")
    pat = r.text_res[0]
    assert pat.search("好了")
    assert not pat.search("城了")


if __name__ == "__main__":
    test_empty_alternative_dropped()
    test_all_empty_alternative_never_matches()
    test_normal_alternatives_untouched()
    test_leading_and_middle_empty_also_dropped()
    test_negative_charset_pipe_stripped()
    print("frontend_rules tests OK")
