#!/usr/bin/env python3
"""重建 assets/library/words.json 的拼音（py）字段：统一带声调，ü 写作 ǖǘǚǜ。

数据来源：
  * assets/library/pinyin.txt   每个字的“首选读音”，本身带声调（makemeahanzi，
                                由 tools/build_pinyin.py 生成）
  * tools/pinyin_overrides.tsv  人工教学读音覆盖（附录 A 的 50 条 + 多音字决策）

用法:
    python3 tools/build_word_pinyin.py
    python3 tools/build_word_pinyin.py --check   # 只检查，不写文件

规则：
  * 只改写 py 字段，c / g / w / r / u 与 950 条顺序保持不变；
  * 拼音必须单音节、带声调符号；轻声（de / le / zhe 等）允许无声调；
  * 禁止 v、空格、数字声调（如 hao3）。
"""

import argparse
import json
import re
import sys

# 允许的字母、声调符号（含 ü）与几个特殊音节
ALLOWED = set("abcdefghijklmnopqrstuvwxyzü")
TONE_MARKS = set("āáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜ")
SPECIAL = set("ḿńňǹê")
SYLLABLE = re.compile(r"^[a-züāáǎàōóǒòēéěèīíǐìūúǔùǖǘǚǜḿńňǹê]+$")


def load_pinyin(path):
    """pinyin.txt：字<TAB>带调读音，返回 char -> 读音。"""
    table = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if "\t" not in line:
                continue
            ch, py = line.split("\t", 1)
            ch, py = ch.strip(), py.strip()
            if ch and py:
                table[ch] = py
    return table


def load_overrides(path):
    """pinyin_overrides.tsv：字<TAB>读音<TAB>理由，返回 char -> (读音, 理由)。"""
    table = {}
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                raise SystemExit(f"{path}:{lineno} 需要“字<TAB>读音<TAB>理由”三列")
            ch, py = parts[0].strip(), parts[1].strip()
            reason = parts[2].strip() if len(parts) > 2 else ""
            if len(ch) != 1:
                raise SystemExit(f"{path}:{lineno} 第一列必须是一个汉字：{ch!r}")
            table[ch] = (py, reason)
    return table


def validate(ch, py, source):
    """校验一条拼音，返回错误信息；合法返回 None。"""
    if not py:
        return "拼音为空"
    if " " in py or "\t" in py:
        return f"拼音含空格：{py!r}"
    if "v" in py or "V" in py:
        return f"不要用 v 表示 ü：{py!r}"
    if "u:" in py:
        return f"不要用 u: 表示 ü：{py!r}"
    if any(c.isdigit() for c in py):
        return f"不要用数字声调：{py!r}"
    for c in py:
        if c not in ALLOWED and c not in TONE_MARKS and c not in SPECIAL:
            return f"含非法字符 {c!r}：{py!r}"
    if not SYLLABLE.match(py):
        return f"不是合法音节：{py!r}"
    marks = [c for c in py if c in TONE_MARKS]
    if len(marks) > 1:
        return f"声调符号超过一个：{py!r}"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", default="app/src/main/assets/library/words.json")
    ap.add_argument("--pinyin", default="app/src/main/assets/library/pinyin.txt")
    ap.add_argument("--overrides", default="tools/pinyin_overrides.tsv")
    ap.add_argument("--report", default="tools/pinyin_report.tsv")
    ap.add_argument("--check", action="store_true", help="只检查，不写 words.json")
    args = ap.parse_args()

    with open(args.words, encoding="utf-8") as fh:
        library = json.load(fh)
    pinyin = load_pinyin(args.pinyin)
    overrides = load_overrides(args.overrides)

    errors = []
    rows = []
    stats = {"total": 0, "changed": 0, "override": 0, "fallback": 0}
    used_overrides = set()

    for item in library["words"]:
        ch = item.get("c", "")
        old = item.get("py", "")
        stats["total"] += 1

        override = overrides.get(ch)
        if override:
            new, reason = override
            source = "override"
            used_overrides.add(ch)
        else:
            new, reason = pinyin.get(ch, ""), ""
            source = "pinyin"
            if not new:
                # pinyin.txt 缺字：保留旧值并显式报错，避免悄悄留下无调拼音
                errors.append(f"{ch}: pinyin.txt 没有这个字，保留旧值 {old!r}")
                new = old

        problem = validate(ch, new, source)
        if problem:
            errors.append(f"{ch}: {problem}（来源 {source}，旧值 {old!r}）")

        if new != old:
            stats["changed"] += 1
        if source == "override":
            stats["override"] += 1
        else:
            stats["fallback"] += 1
        item["py"] = new
        rows.append((ch, old, new, source, reason))

    unused = sorted(set(overrides) - used_overrides)
    if unused:
        errors.append("覆盖表里有字不在 950 字库中：" + "".join(unused))

    for ch, old, new, source, reason in rows:
        if old != new:
            print(f"{ch}\t{old} -> {new}\t{source}\t{reason}")

    print()
    print(f"共 {stats['total']} 字：修改 {stats['changed']} 条，"
          f"覆盖表命中 {stats['override']} 条，pinyin.txt 兜底 {stats['fallback']} 条")
    print(f"覆盖表 {len(overrides)} 条，未使用 {len(unused)} 条")

    if errors:
        print("\n校验失败：", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        return 1

    if args.check:
        print("\n--check：未写文件。")
        return 0

    with open(args.words, "w", encoding="utf-8") as fh:
        json.dump(library, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("字\t旧拼音\t新拼音\t来源\t理由\n")
        for ch, old, new, source, reason in rows:
            fh.write("\t".join((ch, old, new, source, reason)) + "\n")

    print(f"\n已写入 {args.words}，明细 {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
