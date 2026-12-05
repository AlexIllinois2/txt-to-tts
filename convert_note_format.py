#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TTS 注音格式互转工具（大文件流式处理，带日志与进度显示）。

支持的两种格式：
  bracket : [[你好|ni2 hao3]]
  paren   : 你好(ni2 hao3)

处理流程（两遍，内存占用与文件大小无关）：
  第一遍  流式扫描，统计两种合法注音块数量，自动判断输入格式
  第二遍  逐行转换并流式写出（先写临时文件，成功后原子替换目标）

正文、标点、分段与换行原样保留。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time

HAN_CHARS = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
WORD_RE = re.compile(rf"[{HAN_CHARS}]+")
SYL_RE = re.compile(r"^[a-züv]+[1-5]$")
# 字词必须全为汉字，避免把正文里的 [[...]] 结构误判为注音块。
BRACKET_RE = re.compile(r"\[\[([^\[\]|]+)\|([^\[\]]+)\]\]")
# 同时接受半角/全角括号；括号内容先宽松取出，再按拼音规则严格校验，
# 因此正文里正常的括号（如「他看了看（3）眼」）不会被误转。
PAREN_RE = re.compile(rf"([{HAN_CHARS}]+)[(（]([^()（）]*)[)）]")

FORMAT_ALIASES = {
    "bracket": "bracket", "brackets": "bracket", "square": "bracket",
    "inline": "bracket", "tts": "bracket", "1": "bracket",
    "paren": "paren", "parens": "paren", "parentheses": "paren",
    "round": "paren", "plain": "paren", "2": "paren",
}

WARN_LIMIT = 20
PROGRESS_INTERVAL_TTY = 0.2   # 秒，TTY 原地刷新
PROGRESS_INTERVAL_PIPE = 1.0  # 秒，重定向到日志时降低刷屏频率
PROGRESS_MIN_BYTES = 1 << 20  # 小于 1 MB 的文件不显示进度条


def fmt_size(n: float) -> str:
    if n < 1024:
        return f"{int(n)} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.1f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{n / 1024 ** 3:.2f} GB"


def fmt_dur(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"
    if seconds < 3600:
        return f"{int(seconds // 60)}m{int(seconds % 60)}s"
    return f"{int(seconds // 3600)}h{int(seconds % 3600 // 60)}m"


class Progress:
    """TTY 下原地刷新进度条；非 TTY 下按间隔输出进度行。"""

    def __init__(self, total: int, label: str, quiet: bool = False):
        self.total = total
        self.label = label
        self.tty = sys.stderr.isatty()
        self.quiet = quiet or total < PROGRESS_MIN_BYTES
        self.done = 0
        self.start = time.monotonic()
        self.last = self.start
        self.width = 0
        self.finished = False
        self.last_pct = -1.0

    def clear(self) -> None:
        if self.tty and self.width and not self.finished:
            sys.stderr.write("\r" + " " * self.width + "\r")
            sys.stderr.flush()

    def redraw(self) -> None:
        self.last = 0.0
        self._render(time.monotonic())

    def update(self, delta: int) -> None:
        self.done += delta
        now = time.monotonic()
        interval = PROGRESS_INTERVAL_TTY if self.tty else PROGRESS_INTERVAL_PIPE
        if now - self.last < interval and self.done < self.total:
            return
        self.last = now
        self._render(now)

    def finish(self) -> None:
        self.done = self.total
        self.finished = True
        self._render(time.monotonic())
        if self.tty and not self.quiet:
            sys.stderr.write("\n")
            sys.stderr.flush()

    def _render(self, now: float) -> None:
        if self.quiet:
            return
        pct = min(self.done / self.total, 1.0) if self.total else 1.0
        if self.finished and abs(pct - self.last_pct) < 1e-9:
            return  # update 已渲染过 100%，finish 不再重复输出
        self.last_pct = pct
        elapsed = max(now - self.start, 1e-6)
        speed = self.done / elapsed
        eta = (self.total - self.done) / speed if speed > 0 else 0.0
        filled = int(24 * pct)
        bar = "█" * filled + "░" * (24 - filled)
        msg = (f"{self.label} |{bar}| {pct * 100:5.1f}% "
               f"({fmt_size(self.done)}/{fmt_size(self.total)}) "
               f"{fmt_size(speed)}/s 剩余 {fmt_dur(eta)}")
        if self.tty:
            sys.stderr.write("\r" + msg + " " * max(self.width - len(msg), 0))
            sys.stderr.flush()
            self.width = len(msg)
        else:
            sys.stderr.write(msg + "\n")
            sys.stderr.flush()


class Logger:
    """带时间戳的日志，输出到 stderr，可选同时追加到日志文件。"""

    def __init__(self, log_path: str | None = None, quiet: bool = False):
        self.quiet = quiet
        self.progress: Progress | None = None
        self.fh = None
        if log_path:
            parent = os.path.dirname(os.path.abspath(log_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            self.fh = open(log_path, "a", encoding="utf-8")

    def _write(self, level: str, msg: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{level}] {msg}"
        if self.progress is not None:
            self.progress.clear()
        if not self.quiet or level == "ERROR":
            print(line, file=sys.stderr, flush=True)
        if self.fh:
            self.fh.write(line + "\n")
            self.fh.flush()
        if self.progress is not None:
            self.progress.redraw()

    def info(self, msg: str) -> None:
        self._write("INFO", msg)

    def warn(self, msg: str) -> None:
        self._write("WARN", msg)

    def error(self, msg: str) -> None:
        self._write("ERROR", msg)

    def close(self) -> None:
        if self.fh:
            self.fh.close()


def parse_pinyin(text: str) -> tuple[str, ...] | None:
    """拼音串必须是若干「小写拼音+声调数字 1~5」，空格分隔。"""
    parts = text.split()
    if not parts or any(not SYL_RE.match(part) for part in parts):
        return None
    return tuple(parts)


def render_word(word: str, syl: tuple[str, ...], target: str) -> str:
    py = " ".join(syl)
    return f"[[{word}|{py}]]" if target == "bracket" else f"{word}({py})"


def detect(counts: dict[str, int]) -> tuple[str | None, str]:
    """按数量判断输入格式；无块或平局均返回 None。"""
    b, p = counts["bracket"], counts["paren"]
    reason = f"bracket={b}, paren={p}"
    if b == 0 and p == 0:
        return None, reason
    if b > p:
        return "bracket", reason
    if p > b:
        return "paren", reason
    return None, reason


def scan_file(path: str, logger: Logger) -> tuple[dict[str, int], float]:
    """第一遍：流式扫描统计两种合法注音块，不缓存内容，内存 O(单行)。"""
    counts = {"bracket": 0, "paren": 0}
    prog = Progress(os.path.getsize(path), "扫描", logger.quiet)
    logger.progress = prog
    started = time.monotonic()
    with open(path, "rb") as fh:
        for raw in fh:
            line = raw.decode("utf-8")
            for kind, regex in (("bracket", BRACKET_RE), ("paren", PAREN_RE)):
                for m in regex.finditer(line):
                    if WORD_RE.fullmatch(m.group(1)) and parse_pinyin(m.group(2)) is not None:
                        counts[kind] += 1
            prog.update(len(raw))
    logger.progress = None
    prog.finish()
    return counts, time.monotonic() - started


def convert_file(path: str, out_path: str, source: str, target: str,
                 logger: Logger, strict: bool) -> tuple[int, int, float]:
    """第二遍：逐行转换并流式写出，先写临时文件再原子替换，内存 O(单行)。"""
    total = os.path.getsize(path)
    prog = Progress(total, "转换", logger.quiet)
    logger.progress = prog
    regex = BRACKET_RE if source == "bracket" else PAREN_RE
    converted = 0
    warned = 0
    shown = 0
    started = time.monotonic()

    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{out_path}.tmp.{os.getpid()}"
    try:
        with open(path, "rb") as src, open(tmp_path, "w", encoding="utf-8", newline="") as dst:
            for lineno, raw in enumerate(src, 1):
                line = raw.decode("utf-8")
                matches = list(regex.finditer(line))
                if matches:
                    pieces: list[str] = []
                    last = 0
                    for m in matches:
                        word, py_raw = m.group(1), m.group(2)
                        syl = parse_pinyin(py_raw)
                        if syl is None or not WORD_RE.fullmatch(word):
                            continue
                        if len(word) != len(syl):
                            warned += 1
                            if strict:
                                raise ValueError(
                                    f"第 {lineno} 行: {word} —— {len(syl)} 音节 / {len(word)} 字"
                                )
                            if shown < WARN_LIMIT:
                                logger.warn(
                                    f"第 {lineno} 行: {word} —— {len(syl)} 音节 / {len(word)} 字"
                                )
                                shown += 1
                            elif shown == WARN_LIMIT:
                                logger.warn("……其余同类告警已省略，仅统计总数")
                                shown += 1
                        pieces.append(line[last:m.start()])
                        pieces.append(render_word(word, syl, target))
                        last = m.end()
                        converted += 1
                    pieces.append(line[last:])
                    line = "".join(pieces)
                dst.write(line)
                prog.update(len(raw))
        os.replace(tmp_path, out_path)
    except BaseException:
        logger.progress = None
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
    logger.progress = None
    prog.finish()
    if warned > WARN_LIMIT:
        logger.warn(f"共 {warned} 处音节数与汉字数不符")
    return converted, warned, time.monotonic() - started


def normalize_fmt(value: str) -> str | None:
    return FORMAT_ALIASES.get(value.strip().lower())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="TTS 注音格式互转（流式处理大文件）：[[字词|pin1 yin2 ...]] <-> 字词(pin1 yin2 ...)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python convert_note_format.py -i in.tts -t bracket out.tts\n"
            "  python convert_note_format.py -i in.tts -t paren   out.tts\n"
            "  python convert_note_format.py -i in.tts -f bracket -t paren -o out.tts\n"
            "  python convert_note_format.py -i big.tts -t paren --log convert.log out.tts\n"
            "\n目标格式别名: 1/bracket/inline/tts -> [[字词|拼音]]; 2/paren/plain -> 字词(拼音)\n"
        ),
    )
    ap.add_argument("-i", "--input", required=True, help="输入 .tts 文件路径")
    ap.add_argument(
        "-f", "--from", dest="from_fmt", default="auto",
        help="强制指定输入格式（1/bracket 或 2/paren），默认 auto 自动判断",
    )
    ap.add_argument("-t", "--to", required=True, help="目标格式（1/bracket 或 2/paren，支持别名）")
    ap.add_argument("output", nargs="?", help="输出文件路径（也可放在命令末尾）")
    ap.add_argument("-o", "--output", dest="output_opt", help="输出文件路径（优先于位置参数）")
    ap.add_argument("--strict", action="store_true", help="音节数 != 字数时报错退出（默认仅告警并继续）")
    ap.add_argument("--log", dest="log_path", help="同时把日志追加写入指定文件")
    ap.add_argument("--quiet", action="store_true", help="不输出进度条与常规日志（错误仍输出，--log 照常记录）")
    args = ap.parse_args(argv)

    target = normalize_fmt(args.to)
    if target is None:
        ap.error(f"未知目标格式 {args.to!r}，可选 1/bracket 或 2/paren")

    source = None
    if args.from_fmt.strip().lower() != "auto":
        source = normalize_fmt(args.from_fmt)
        if source is None:
            ap.error(f"未知输入格式 {args.from_fmt!r}，可选 1/bracket、2/paren 或 auto")

    out_path = args.output_opt or args.output
    if not out_path:
        ap.error("缺少输出路径：请在命令末尾给出 <out-path>，或用 -o 指定")
    if not os.path.isfile(args.input):
        ap.error(f"输入文件不存在: {args.input}")

    logger = Logger(args.log_path, args.quiet)
    overall_started = time.monotonic()
    try:
        total_size = os.path.getsize(args.input)
        logger.info(f"开始转换: 输入={args.input}, 输出={out_path}, 目标={target}, "
                    f"大小={fmt_size(total_size)}")
        if os.path.abspath(out_path) == os.path.abspath(args.input):
            logger.info("输出路径与输入相同，将原子替换原文件")

        counts, scan_sec = scan_file(args.input, logger)
        reason = f"bracket={counts['bracket']}, paren={counts['paren']}"
        logger.info(f"扫描完成: {reason}, 耗时={scan_sec:.2f}s")

        if source is None:
            source, _ = detect(counts)
            if source is None:
                if counts["bracket"] == counts["paren"] == 0:
                    ap.error("未发现合法的注音块，无需转换")
                ap.error(f"两种格式数量相同（{reason}），无法自动判断，请用 -f 指定输入格式")
            logger.info(f"自动判断输入格式={source}")
        else:
            logger.info(f"输入格式={source}（{reason}）")

        if counts[source] == 0:
            ap.error(f"未发现 {source} 格式的合法注音块，请检查 -f 指定的输入格式")
        opposite = "paren" if source == "bracket" else "bracket"
        if counts[opposite]:
            logger.info(f"混合格式: {counts[opposite]} 处 {opposite} 块保持原样")
        if source == target:
            logger.info(f"输入已是 {target} 格式，输出仅做规范化（全角括号/多余空格等）")

        try:
            converted, warned, conv_sec = convert_file(
                args.input, out_path, source, target, logger, args.strict
            )
        except ValueError as exc:
            ap.error(f"严格模式中止: {exc}")
        except OSError as exc:
            ap.error(f"写出失败: {exc}")

        logger.info(
            f"转换完成: {converted} 处注音块 -> {target}, 输出={out_path}, "
            f"耗时={conv_sec:.2f}s, 速度={fmt_size(total_size / max(conv_sec, 1e-6))}/s, "
            f"音节数告警={warned}, 总耗时={time.monotonic() - overall_started:.2f}s"
        )
        return 0
    finally:
        logger.close()


if __name__ == "__main__":
    raise SystemExit(main())
