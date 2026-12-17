#!/usr/bin/env python3
"""用 MeloTTS（ONNX 版，MIT）生成单字音频、索引和校验和。

前置条件（见 tools/setup_melotts_onnx.sh）：
  * Python 3.10 + sherpa-onnx==2.0.3 + numpy + soundfile + pypinyin
  * MeloTTS 中文 ONNX 模型目录（vits-melo-tts-zh_en）
  * ffmpeg / ffprobe

用法：
  # 30 条样音
  python3 tools/generate_char_audio.py --only "一二人好大女绿去单善" --out /tmp/audio-sample

  # 3500 字全量（可断点续跑）
  python3 tools/generate_char_audio.py --resume

设计说明：
  * MeloTTS 对“孤立单字”不稳定（有的字会静音或只剩爆破音），所以用
    “字。这是一个字。”做载体，取第一个音节；遇到爆破/送气段会自动并到下一段。
  * 多音字/姓氏用同音字借音（单 shàn → 善），音频文件名仍按目标字命名。
  * 音频统一转成单声道 24kHz AAC-LC 32kbps 的 .m4a，Android MediaPlayer 直接可播。
  * manifest.json 记录模型、参数、每条音频的时长/大小/SHA-256，便于复现和校验。
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import build_word_pinyin as pinyin_data  # noqa: E402

# 带调字符 -> (无调字母, 声调)
TONE_TABLE = {}
for _chars, _base in [
    ("āáǎà", "a"), ("ōóǒò", "o"), ("ēéěè", "e"),
    ("īíǐì", "i"), ("ūúǔù", "u"), ("ǖǘǚǜ", "v"),
]:
    for _i, _c in enumerate(_chars, 1):
        TONE_TABLE[_c] = (_base, _i)

# 常见多音字/姓氏的借音字（优先于自动从 pinyin.txt 找同音字）
EXTRA_HOMOPHONES = {
    "shàn": "善", "xiè": "谢", "zhā": "渣", "zēng": "增", "céng": "层",
    "yuè": "月", "zhǎng": "掌", "zhòng": "众", "xíng": "形", "lǜ": "律",
    "bó": "博", "ní": "尼", "luó": "萝", "zhǐ": "纸", "dì": "弟",
    "háng": "航", "huán": "环", "jiào": "叫", "cháng": "常", "chóng": "虫",
    "shuài": "帅", "lè": "勒", "sàn": "散", "chǔ": "楚", "juàn": "倦",
}

# 载体模板：{c} 会被替换成目标字或借音字
CARRIERS = [
    ("{}。这是一个字。", 0.9, 3.0),
    ("{}。这是一个字。", 0.7, 2.8),
    ("{}！这是一个字。", 0.9, 2.5),
    ("{}。这是字。", 0.9, 2.2),
    ("{}。这是字。", 0.7, 2.0),
    ("{}。这个字。", 0.9, 1.8),
    ("{}，这是一个字。", 0.9, 1.6),
    ("{}。读这个字。", 0.9, 1.4),
    ("{}。字。", 0.7, 1.2),
    ("{}。这是一个字。", 0.6, 1.0),
    ("{}。这是一个字。", 1.1, 0.8),
]


def pinyin_to_number(pinyin):
    """带调拼音 -> ASCII 数字声调：lǜ -> lv4，shàn -> shan4，de -> de5。"""
    out = []
    tone = 5
    for c in (pinyin or "").strip():
        if c in TONE_TABLE:
            base, tone = TONE_TABLE[c]
            out.append(base)
        elif c == "ü":
            out.append("v")
        else:
            out.append(c)
    return "".join(out) + str(tone)


def same_reading(a, b):
    return bool(a) and bool(b) and pinyin_to_number(a) == pinyin_to_number(b)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_chars(path):
    chars = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for c in line:
                if "\u4e00" <= c <= "\u9fff" and c not in chars:
                    chars.append(c)
    return chars


def load_polyphones(path, chars):
    """返回 [(char, reading, variant, note)]，只保留在目标字表里的字。"""
    wanted = set(chars)
    out = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return out
    with fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            key, value = parts[0].strip(), parts[1].strip()
            note = parts[2].strip() if len(parts) > 2 else ""
            syllables = value.split()
            if len(key) == 1:
                if key in wanted:
                    out.append((key, syllables[0], "surname", note))
            elif len(syllables) == len(key):
                for i, c in enumerate(key):
                    if c in wanted:
                        out.append((c, syllables[i], "place", note))
    return out


def build_homophones(pinyin_table, common, all_chars):
    """reading(数字声调) -> 按常用度排序的候选字。"""
    groups = {}
    for c, py in pinyin_table.items():
        groups.setdefault(pinyin_to_number(py), []).append(c)
    extra_chars = set(EXTRA_HOMOPHONES.values())
    for reading, c in EXTRA_HOMOPHONES.items():
        groups.setdefault(pinyin_to_number(reading), []).insert(0, c)

    def rank(c):
        # 人工挑的借音字优先，避免“解 xiè”被排到“亵”这种生僻字
        if c in extra_chars:
            return -1
        if c in common:
            return 0
        if c in all_chars:
            return 1
        return 2

    for key in groups:
        # 去重并按优先级、码点排序
        groups[key] = sorted(set(groups[key]), key=lambda c: (rank(c), ord(c)))
    return groups


def load_tts(model_dir, threads):
    import sherpa_onnx
    cfg = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(Path(model_dir) / "model.onnx"),
                lexicon=str(Path(model_dir) / "lexicon.txt"),
                tokens=str(Path(model_dir) / "tokens.txt"),
                dict_dir=str(Path(model_dir) / "dict"),
                noise_scale=0.2,
            ),
            num_threads=threads,
            provider="cpu",
        ),
        max_num_sentences=1,
    )
    return sherpa_onnx.OfflineTts(cfg)


def first_segment(x, sr, threshold_ratio=0.06, min_len=0.02):
    """取第一个音节；遇到很短的爆破/送气段就并到下一段。"""
    hop = max(1, int(sr * 0.01))
    if len(x) < hop:
        return None
    env = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2))
                    for i in range(0, len(x) - hop, hop)])
    if not len(env) or env.max() <= 0:
        return None
    on = env > env.max() * threshold_ratio
    start = None
    segs = []
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if (i - start) * 0.01 >= min_len:
                segs.append((start, i))
            start = None
    if start is not None:
        segs.append((start, len(env)))
    if not segs:
        return None
    a, b = segs[0]
    if (b - a) * 0.01 < 0.22 and len(segs) > 1:
        na, nb = segs[1]
        gap = (na - b) * 0.01
        ndur = (nb - na) * 0.01
        if gap <= 0.3 and 0.22 <= ndur <= 0.75:
            a, b = na, nb
    return a * hop, min(len(x), b * hop)


def trim_fade_normalize(y, sr):
    y = y.astype(np.float32)
    y = y - float(np.mean(y))
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0:
        y = y * (0.8 / peak)
    fade = max(1, int(sr * 0.01))
    if len(y) > 2 * fade:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        y[:fade] *= ramp
        y[-fade:] *= ramp[::-1]
    return y


def encode(wav_path, out_path, codec, sample_rate, bitrate):
    if codec == "m4a":
        args = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path),
                "-ar", str(sample_rate), "-ac", "1", "-c:a", "aac",
                "-b:a", bitrate, "-movflags", "+faststart", str(out_path)]
    else:
        args = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path),
                "-ar", str(sample_rate), "-ac", "1", "-c:a", "libopus",
                "-b:a", bitrate, str(out_path)]
    subprocess.run(args, check=True)


def probe_duration_ms(path):
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)], text=True).strip()
        return int(float(out) * 1000)
    except Exception:
        return 0


def choose_synth_char(target, reading, homophones, pypinyin):
    """优先直接读目标字；读不对就借同音字。"""
    if pypinyin is None:
        return target
    try:
        default = pypinyin(target)
    except Exception:
        default = ""
    if same_reading(default, reading):
        return target
    for cand in homophones.get(pinyin_to_number(reading), []):
        if cand == target:
            continue
        try:
            if same_reading(pypinyin(cand), reading):
                return cand
        except Exception:
            continue
    return target


def synthesise_item(tts, target, reading, synth, codec, sample_rate, bitrate,
                    out_dir, resume):
    """生成一条音频，返回 (asset 相对路径, duration_ms, quality, bytes, sha)。"""
    stem = f"{ord(target):04X}__{pinyin_to_number(reading)}"
    ext = ".m4a" if codec == "m4a" else ".ogg"
    asset = f"chars/{stem}{ext}"
    out_path = out_dir / asset
    if resume and out_path.exists() and out_path.stat().st_size > 0:
        return asset, probe_duration_ms(out_path), "existing", \
            out_path.stat().st_size, sha256_file(out_path)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    best = None
    for template, speed, bonus in CARRIERS:
        text = template.format(synth)
        audio = tts.generate(text, sid=0, speed=speed)
        x = np.array(audio.samples, dtype=np.float32)
        sr = audio.sample_rate
        seg = first_segment(x, sr)
        if not seg:
            continue
        s, e = seg
        y = x[s:e]
        dur = len(y) / sr
        peak = float(np.max(np.abs(y))) if len(y) else 0.0
        rms = float(np.sqrt(np.mean(y * y))) if len(y) else 0.0
        if not (0.22 <= dur <= 0.72 and s / sr <= 0.5
                and peak >= 0.008 and rms >= 0.0015):
            continue
        score = bonus * 2 - abs(dur - 0.38) * 200 + peak * 800 + rms * 2000
        if best is None or score > best[0]:
            best = (score, y, sr, dur, peak, rms, text)

    if best is None:
        # 没有合格片段：再放宽一次，取最长且非静音的一段，标记 low
        for template, speed, _bonus in CARRIERS[:4]:
            text = template.format(synth)
            audio = tts.generate(text, sid=0, speed=speed)
            x = np.array(audio.samples, dtype=np.float32)
            sr = audio.sample_rate
            seg = first_segment(x, sr)
            if not seg:
                continue
            s, e = seg
            y = x[s:e]
            dur = len(y) / sr
            peak = float(np.max(np.abs(y))) if len(y) else 0.0
            if peak < 0.003:
                continue
            if best is None or dur > best[3]:
                best = (0.0, y, sr, dur, peak, 0.0, text)
    if best is None:
        raise RuntimeError(f"{target} {reading} 没有生成出可用音频")

    _score, y, sr, dur, _peak, _rms, _text = best
    y = trim_fade_normalize(y, sr)
    quality = "ok" if 0.22 <= dur <= 0.72 else "low"
    tmp = Path(tempfile.mkstemp(suffix=".wav")[1])
    try:
        import soundfile as sf
        sf.write(tmp, y, sr)
        encode(tmp, out_path, codec, sample_rate, bitrate)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return asset, probe_duration_ms(out_path), quality, \
        out_path.stat().st_size, sha256_file(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default="/tmp/vits-melo-tts-zh_en")
    ap.add_argument("--model-archive", default="/tmp/vits-melo-tts-zh_en.tar.bz2")
    ap.add_argument("--out", default=str(ROOT / "app/src/main/assets/audio"))
    ap.add_argument("--chars", default=str(ROOT / "tools/data/cn3500.txt"))
    ap.add_argument("--pinyin", default=str(ROOT / "app/src/main/assets/library/pinyin.txt"))
    ap.add_argument("--overrides", default=str(ROOT / "tools/pinyin_overrides.tsv"))
    ap.add_argument("--polyphones", default=str(ROOT / "app/src/main/assets/library/polyphones.tsv"))
    ap.add_argument("--only", default="", help="只生成这些字，例如 一二人")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--codec", choices=["m4a", "ogg"], default="m4a")
    ap.add_argument("--bitrate", default="32k")
    ap.add_argument("--sample-rate", type=int, default=24000)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    chars = load_chars(args.chars)
    if args.only:
        chars = [c for c in args.only if "\u4e00" <= c <= "\u9fff"]
    if args.limit:
        chars = chars[:args.limit]
    if not chars:
        raise SystemExit("没有要生成的字")

    pinyin_table = pinyin_data.load_pinyin(args.pinyin)
    overrides = pinyin_data.load_overrides(args.overrides)
    common = set()
    lib_path = ROOT / "app/src/main/assets/library/words.json"
    try:
        lib = json.loads(lib_path.read_text(encoding="utf-8"))
        common = {w["c"] for w in lib["words"]}
    except Exception:
        pass
    all_chars = set(pinyin_table) | set(chars)
    homophones = build_homophones(pinyin_table, common, all_chars)

    try:
        from pypinyin import lazy_pinyin, Style
        def py(ch):
            return lazy_pinyin(ch, style=Style.TONE)[0]
    except Exception:
        py = None

    items = []
    missing = []
    for ch in chars:
        override = overrides.get(ch)
        reading = override[0] if override else pinyin_table.get(ch, "")
        if not reading:
            missing.append(ch)
            continue
        items.append((ch, reading, "default", choose_synth_char(ch, reading, homophones, py)))

    for ch, reading, variant, note in load_polyphones(args.polyphones, chars):
        default = overrides.get(ch)
        default_reading = default[0] if default else pinyin_table.get(ch, "")
        if same_reading(default_reading, reading):
            continue
        items.append((ch, reading, variant, choose_synth_char(ch, reading, homophones, py)))

    # 去重（同一个字同一个读音只留一条，默认读音优先）
    dedup = {}
    for item in items:
        key = (item[0], pinyin_to_number(item[1]))
        if key not in dedup or item[2] == "default":
            dedup[key] = item
    items = list(dedup.values())

    print(f"目标 {len(chars)} 字，生成 {len(items)} 条（含多音字变体），"
          f"缺拼音 {len(missing)} 字")
    if missing:
        print("缺拼音：" + "".join(missing), file=sys.stderr)
    if args.dry_run:
        for ch, reading, variant, synth in items[:20]:
            print(ch, reading, variant, "借音=" + synth)
        return 0

    tts = load_tts(args.model_dir, args.threads)
    out_dir = Path(args.out)
    rows = []
    try:
        for i, (ch, reading, variant, synth) in enumerate(items, 1):
            asset, dur, quality, size, digest = synthesise_item(
                tts, ch, reading, synth, args.codec, args.sample_rate,
                args.bitrate, out_dir, args.resume)
            rows.append({
                "text": ch, "pinyin": reading, "variant": variant,
                "synth_text": synth, "asset": asset, "duration_ms": dur,
                "bytes": size, "sha256": digest, "quality": quality,
            })
            if i % 25 == 0 or i == len(items):
                print(f"{i}/{len(items)} {ch} {reading} {quality}", flush=True)
    except KeyboardInterrupt:
        print("已中断；加 --resume 可以接着跑", file=sys.stderr)

    # 写索引
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "index.tsv", "w", encoding="utf-8") as fh:
        fh.write("text\tpinyin\tvariant\tsynth_text\tasset\tduration_ms\tbytes\tsha256\tquality\n")
        for r in rows:
            fh.write("\t".join(str(r[k]) for k in
                               ["text", "pinyin", "variant", "synth_text", "asset",
                                "duration_ms", "bytes", "sha256", "quality"]) + "\n")

    low = [r for r in rows if r["quality"] == "low"]
    with open(out_dir / "low_quality.tsv", "w", encoding="utf-8") as fh:
        fh.write("text\tpinyin\tasset\tduration_ms\tbytes\n")
        for r in low:
            fh.write("\t".join(str(r[k]) for k in
                               ["text", "pinyin", "asset", "duration_ms", "bytes"]) + "\n")

    def file_sha(path):
        try:
            return sha256_file(path)
        except OSError:
            return None

    model_dir = Path(args.model_dir)
    meta = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kind": "chars",
        "model": {
            "name": "MeloTTS Chinese+English (ONNX)",
            "package": "vits-melo-tts-zh_en",
            "source": "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-melo-tts-zh_en.tar.bz2",
            "license": "MIT (MyShell.ai)",
            "tar_sha256": file_sha(args.model_archive),
            "onnx_sha256": file_sha(model_dir / "model.onnx"),
            "lexicon_sha256": file_sha(model_dir / "lexicon.txt"),
            "tokens_sha256": file_sha(model_dir / "tokens.txt"),
            "runtime": _runtime_version(),
            "noise_scale": 0.2,
            "length_scale": 1.0,
            "carriers": [{"template": t, "speed": s} for t, s, _b in CARRIERS],
        },
        "format": {
            "container": args.codec,
            "codec": "aac-lc" if args.codec == "m4a" else "opus",
            "sample_rate": args.sample_rate,
            "channels": 1,
            "bitrate": args.bitrate,
        },
        "script_sha256": file_sha(Path(__file__)),
        "items": rows,
    }
    manifest = out_dir / "manifest.json"
    manifest.write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")
    (out_dir / "manifest.sha256").write_text(
        sha256_file(manifest) + "\n", encoding="utf-8")

    total = sum(r["bytes"] for r in rows)
    count = max(1, len(rows))
    print()
    print(f"完成 {len(rows)} 条，总体积 {total / 1024 / 1024:.2f} MB，"
          f"平均 {total / count:.0f} B/条")
    print(f"3500 字估算：约 {total / count * 3500 / 1024 / 1024:.1f} MB"
          f"（音频不压缩进 APK，增量约等于该值）")
    print(f"低质量待复核 {len(low)} 条，见 {out_dir / 'low_quality.tsv'}")
    print(f"索引 {out_dir / 'index.tsv'}")
    print(f"清单 {manifest}（SHA-256 见 manifest.sha256）")
    return 0


def _runtime_version():
    try:
        import sherpa_onnx
        return "sherpa-onnx " + sherpa_onnx.__version__
    except Exception:
        return "sherpa-onnx unknown"


if __name__ == "__main__":
    sys.exit(main())
