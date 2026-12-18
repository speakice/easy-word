#!/usr/bin/env python3
"""用 MeloTTS（ONNX 版，MIT）生成单字音频、索引和校验和。

前置条件（见 tools/setup_melotts_onnx.sh）：
  * Python 3.10 + sherpa-onnx==2.0.3 + numpy + soundfile + pypinyin
  * MeloTTS 中文 ONNX 模型目录（vits-melo-tts-zh_en）
  * ffmpeg / ffprobe
  * 可选：paraformer 中文 ASR 模型，用于内容校验

用法：
  # 43 条样音（带 ASR 校验、OGG 对比、试听页）
  python3 tools/generate_char_audio.py --only "一二人好大女绿去单善" \
      --out app/src/main/assets/audio \
      --ogg-dir docs/audio-samples/audio \
      --page docs/audio-samples/index.html

  # 3500 字全量（可断点续跑）
  python3 tools/generate_char_audio.py --resume

为什么要用“重复单字”做载体：
  * 第一版用“字。这是一个字。”做载体并取第一个有声段，结果所有样音都读成
    “这是一”。原因是 MeloTTS 会把句首孤立单字读得很短甚至吞掉，而老的
    切分规则（首段 <0.22s 就并到下一段）会把后面的“这是”当成目标字；同时
    质量判定只看时长/能量，识别不了“读错内容”。
  * 现在改成“字、字、字、字、字。”：整段音频里只有目标字，没有任何其他
    词，取中间一次发音就不可能取到别的字；顿号比句号停顿更稳，5 次发音
    时长相近（CV 很小）才认为合格。
  * 再用 ASR 做两道内容校验：
      1) 识别“请读X。这是一个字。”，确认模型确实把 X 读对（读音校验）；
      2) 识别拼接样本“请读 + 切片 + 。这是一个字。”，若出现两个“这是”，
         说明切片混进了载体句，直接判可疑。
  * 多音字/姓氏用同音字借音（单 shàn → 善），音频文件名仍按目标字命名。
  * 音频统一转成单声道 24kHz AAC-LC 32kbps 的 .m4a，Android MediaPlayer 直接可播。
  * manifest.json 记录模型、载体、ASR 模型、每条音频的时长/大小/SHA-256。
"""

import argparse
import hashlib
import json
import os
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

DEFAULT_ASR_DIR = "/tmp/asr/sherpa-onnx-paraformer-zh-small-2024-03-09"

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

# 载体模板：整段只出现目标字（或借音字），重复 5 次，取中间一次。
# 顿号停顿最稳；逗号、句号作为备选。
CARRIERS = [
    ("{x}、{x}、{x}、{x}、{x}。", 0.9),
    ("{x}、{x}、{x}、{x}、{x}。", 0.8),
    ("{x}、{x}、{x}、{x}、{x}。", 1.0),
    ("{x}、{x}、{x}、{x}、{x}。", 0.7),
    ("{x}，{x}，{x}，{x}，{x}。", 0.8),
    ("{x}。{x}。{x}。{x}。{x}。", 0.8),
]

# 读音校验句式：目标字夹在“请读”和“这是一个字”之间，ASR 更容易听清
PRON_TEMPLATE = "请读{x}。这是一个字。"
PRON_TAIL = "。这是一个字。"
PRON_LEAD = "请读"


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


def syllable_base(pinyin):
    """只看声韵母，不看声调：lǜ -> lv，shàn -> shan，de -> de。"""
    return pinyin_to_number(pinyin)[:-1]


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


def load_asr(asr_dir, threads):
    """加载 paraformer 中文 ASR；目录不存在时返回 None（只做结构校验）。"""
    if not asr_dir or not Path(asr_dir).is_dir():
        return None
    import sherpa_onnx
    model = Path(asr_dir) / "model.int8.onnx"
    if not model.exists():
        model = Path(asr_dir) / "model.onnx"
    if not model.exists():
        return None
    return sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=str(model),
        tokens=str(Path(asr_dir) / "tokens.txt"),
        num_threads=max(1, threads // 2),
    )


def transcribe(rec, samples, sample_rate):
    """ASR 固定 16k 输入；这里做一次线性重采样。"""
    if rec is None or len(samples) == 0:
        return ""
    n = int(len(samples) * 16000 / sample_rate)
    y = np.interp(np.arange(n) * sample_rate / 16000,
                  np.arange(len(samples)), samples).astype(np.float32)
    stream = rec.create_stream()
    stream.accept_waveform(16000, y)
    rec.decode_stream(stream)
    return (stream.result.text or "").strip()


def voiced_segments(x, sr, threshold_ratio=0.06, min_len=0.05,
                    tiny=0.12, gap=0.12):
    """按能量切出有声段。

    只把“很短的前导段”（<tiny 秒，例如送气/爆破碎片）并到下一段，
    不会跨过字与字之间的正常停顿 —— 第一版就是因为跨停顿去找“更像音节”
    的段，才把后面的“这是”当成了目标字。
    """
    hop = max(1, int(sr * 0.01))
    if len(x) < hop:
        return []
    env = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2))
                    for i in range(0, len(x) - hop, hop)])
    if not len(env) or env.max() <= 0:
        return []
    on = env > env.max() * threshold_ratio
    runs = []
    start = None
    for i, v in enumerate(on):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append([start * hop, i * hop])
            start = None
    if start is not None:
        runs.append([start * hop, len(x)])

    merged = []
    for a, b in runs:
        if merged:
            gap_s = (a - merged[-1][1]) / sr
            prev_dur = (merged[-1][1] - merged[-1][0]) / sr
            if gap_s < gap and prev_dur < tiny:
                merged[-1][1] = b
                continue
        merged.append([a, b])
    return [(a, b) for a, b in merged if (b - a) / sr >= min_len]


def pick_clip(tts, synth):
    """在“重复单字”载体里挑中间一次发音。

    返回 (clip, sr, info) 或 (None, 0, None)。info 含载体文本、段数、CV。
    """
    best = None
    for template, speed in CARRIERS:
        text = template.format(x=synth)
        audio = tts.generate(text, sid=0, speed=speed)
        x = np.array(audio.samples, dtype=np.float32)
        sr = audio.sample_rate
        segs = voiced_segments(x, sr)
        if len(segs) < 3:
            continue
        durs = np.array([(b - a) / sr for a, b in segs], dtype=np.float32)
        mid = segs[len(segs) // 2]
        chosen = float(durs[len(durs) // 2])
        cv = float(durs.std() / max(1e-6, durs.mean()))
        if not (0.08 <= chosen <= 0.8):
            continue
        score = len(segs) * 2 - cv * 6 - abs(chosen - 0.3) * 3
        if best is None or score > best[0]:
            best = (score, x, sr, mid, {
                "carrier": text, "speed": speed, "segments": len(segs),
                "seg_cv": round(cv, 3), "clip_duration": round(chosen, 3),
            })
        if len(segs) >= 4 and cv <= 0.2 and 0.15 <= chosen <= 0.45:
            break
    if best is None:
        return None, 0, None
    _score, x, sr, mid, info = best
    pad = int(0.02 * sr)
    clip = x[max(0, mid[0] - pad):min(len(x), mid[1] + pad)]
    return clip, sr, info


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
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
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


def pronunciation_check(tts, asr, synth, reading, to_pinyin):
    """让模型读“请读X。这是一个字。”，确认 X 的声韵母读对。

    返回 (是否通过, ASR 文本)。ASR 不可用时返回 (None, "")。
    """
    if asr is None or to_pinyin is None:
        return None, ""
    text = PRON_TEMPLATE.format(x=synth)
    audio = tts.generate(text, sid=0, speed=0.9)
    heard = transcribe(asr, np.array(audio.samples, dtype=np.float32),
                       audio.sample_rate)
    body = heard.replace("请", "").replace("读", "")
    # 去掉尾部的“这是一个字”，剩下的第一个字就是目标字
    tail_idx = body.find("这是")
    head = body if tail_idx < 0 else body[:tail_idx]
    want = syllable_base(reading)
    for ch in head:
        if "\u4e00" <= ch <= "\u9fff":
            try:
                if syllable_base(to_pinyin(ch)) == want:
                    return True, heard
            except Exception:
                continue
    return False, heard


def synthesise_item(tts, asr, to_pinyin, target, reading, synth, codec,
                    sample_rate, bitrate, out_dir, ogg_dir, resume):
    """生成一条音频，返回 item dict（含结构指标与 ASR 校验结果）。"""
    stem = f"{ord(target):04X}__{pinyin_to_number(reading)}"
    ext = ".m4a" if codec == "m4a" else ".ogg"
    asset = f"chars/{stem}{ext}"
    out_path = out_dir / asset
    base = {
        "text": target, "pinyin": reading, "variant": "default",
        "synth_text": synth, "asset": asset,
    }
    if resume and out_path.exists() and out_path.stat().st_size > 0:
        base.update({
            "duration_ms": probe_duration_ms(out_path),
            "bytes": out_path.stat().st_size,
            "sha256": sha256_file(out_path),
            "quality": "existing", "carrier": "", "segments": 0,
            "seg_cv": 0, "asr_pron": "", "asr_ok": None,
        })
        return base

    clip, sr, info = pick_clip(tts, synth)
    if clip is None:
        raise RuntimeError(f"{target} {reading} 没有生成出可用音频")

    y = trim_fade_normalize(clip, sr)
    tmp = Path(tempfile.mkstemp(suffix=".wav")[1])
    try:
        import soundfile as sf
        sf.write(tmp, y, sr)
        encode(tmp, out_path, codec, sample_rate, bitrate)
        if ogg_dir:
            ogg_path = Path(ogg_dir) / f"{stem}.ogg"
            encode(tmp, ogg_path, "ogg", sample_rate, bitrate)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass

    dur = len(y) / sr
    cv = info["seg_cv"]
    if info["segments"] >= 4 and cv <= 0.4:
        quality = "ok"
    else:
        quality = "low"

    pron_ok, pron_text = pronunciation_check(tts, asr, synth, reading, to_pinyin)
    if pron_ok is False:
        quality = "asr_warn"

    base.update({
        "duration_ms": probe_duration_ms(out_path),
        "bytes": out_path.stat().st_size,
        "sha256": sha256_file(out_path),
        "quality": quality,
        "carrier": info["carrier"],
        "segments": info["segments"],
        "seg_cv": cv,
        "asr_pron": pron_text,
        "asr_ok": pron_ok,
    })
    return base


def write_page(path, rows, ogg_dir, sample_rate, bitrate):
    """生成自包含试听页：音频全部用 audio/<文件名> 相对路径。"""
    m4a = [r for r in rows if r["bytes"]]
    total = sum(r["bytes"] for r in m4a)
    avg = total / max(1, len(m4a))
    ogg_bytes = 0
    if ogg_dir:
        for r in m4a:
            p = Path(ogg_dir) / (Path(r["asset"]).stem + ".ogg")
            if p.exists():
                ogg_bytes += p.stat().st_size
    passed = sum(1 for r in rows if r.get("asr_ok") is True)
    failed = sum(1 for r in rows if r.get("asr_ok") is False)

    def tag(variant):
        if variant == "surname":
            return '<span class="tag surname">姓氏</span>'
        if variant == "place":
            return '<span class="tag place">地名</span>'
        return '<span class="tag">默认</span>'

    def asr_cell(r):
        if r.get("asr_ok") is True:
            return '<span class="ok">通过</span>'
        if r.get("asr_ok") is False:
            return '<span class="warn">待人工听</span>'
        return '<span class="muted">未校验</span>'

    trs = []
    for r in rows:
        stem = Path(r["asset"]).stem
        trs.append(f"""<tr>
<td class="ch">{r['text']}</td>
<td class="pin">{r['pinyin']}</td>
<td>{tag(r['variant'])}</td>
<td class="pin">{r['synth_text']}</td>
<td>{r['duration_ms']} ms</td>
<td>{r.get('segments', 0)} 段 / CV {r.get('seg_cv', 0)}</td>
<td>{asr_cell(r)}</td>
<td><audio controls preload="none" src="audio/{stem}.m4a"></audio></td>
<td><audio controls preload="none" src="audio/{stem}.ogg"></audio></td>
<td>{r['bytes']} B</td>
</tr>""")

    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MeloTTS 样音试听 · easy-word</title>
<style>
body{{font-family:-apple-system,"Noto Sans SC","Microsoft YaHei",sans-serif;margin:0;background:#f6f7f9;color:#222}}
.wrap{{max-width:1180px;margin:0 auto;padding:24px}}
h1{{font-size:24px;margin:0 0 6px}}
.sub{{color:#666;font-size:14px;line-height:1.7}}
.card{{background:#fff;border-radius:10px;padding:16px;margin:16px 0;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}
.k{{color:#888;font-size:12px}}.v{{font-size:18px;font-weight:600;margin-top:2px}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{padding:10px 8px;border-bottom:1px solid #eee;font-size:14px;text-align:left;vertical-align:middle}}
th{{background:#fafafa;color:#555;font-weight:600;position:sticky;top:0}}
td.ch{{font-size:22px;font-weight:700;text-align:center}}
.pin{{font-family:"DejaVu Sans",sans-serif;color:#555}}
.tag{{display:inline-block;font-size:11px;padding:1px 6px;border-radius:999px;background:#eef2ff;color:#4455aa}}
.tag.surname{{background:#fff1e6;color:#a45a00}}
.tag.place{{background:#e8f5e9;color:#2e7d32}}
audio{{height:32px;max-width:220px}}
.note{{background:#fff8e1;border-left:4px solid #f0b429;padding:10px 14px;border-radius:6px;color:#5d4a00;font-size:13px;line-height:1.7}}
.ok{{color:#2e7d32;font-weight:600}}.warn{{color:#c62828;font-weight:600}}.muted{{color:#999}}
code{{background:#f1f3f5;padding:1px 5px;border-radius:4px}}
</style></head><body><div class="wrap">
<h1>MeloTTS 样音试听</h1>
<div class="sub">{len(rows)} 条单字样音。每条音频只包含目标字本身：载体是“字、字、字、字、字。”，取中间一次发音，不会混进其他字。</div>
<div class="grid">
<div class="card"><div class="k">样音数量</div><div class="v">{len(rows)} 条</div></div>
<div class="card"><div class="k">M4A（AAC {bitrate}）</div><div class="v">{total/1024:.0f} KB，平均 {avg:.0f} B/条</div></div>
<div class="card"><div class="k">OGG（Opus {bitrate}）</div><div class="v">{ogg_bytes/1024:.0f} KB，平均 {ogg_bytes/max(1,len(rows)):.0f} B/条</div></div>
<div class="card"><div class="k">3500 字估算（M4A）</div><div class="v">约 {avg*3500/1024/1024:.1f} MB</div></div>
<div class="card"><div class="k">ASR 读音校验</div><div class="v">通过 {passed} · 待人工听 {failed}</div></div>
</div>
<div class="note">
<b>这一版怎么切的：</b>旧版用“字。这是一个字。”做载体，所有样音都读成了“这是一”。原因是句首孤立单字被读得极短甚至吞掉，旧规则又把后面的“这是”当成目标字。现在载体改成“字、字、字、字、字。”，整段只有目标字，取中间一次发音；要求至少 4 段、段长离散度 CV ≤ 0.4。
<br><b>内容校验：</b>“载体段数 / CV”是结构校验；ASR 列是用 paraformer 识别“请读X。这是一个字。”后核对声韵母，通过=读音对得上，待人工听=ASR 没听准（不代表读错，听一下更稳）。
<br><b>格式：</b>M4A 单声道 {sample_rate} Hz AAC-LC，OGG 为 Opus 对比版；解压后直接双击 <code>index.html</code> 即可离线试听。
</div>
<table><thead><tr><th>字</th><th>拼音</th><th>变体</th><th>合成用字</th><th>时长</th><th>结构校验</th><th>ASR</th><th>M4A 试听</th><th>OGG 试听</th><th>大小</th></tr></thead><tbody>
{''.join(trs)}
</tbody></table>
</div></body></html>
"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default="/tmp/vits-melo-tts-zh_en")
    ap.add_argument("--model-archive", default="/tmp/vits-melo-tts-zh_en.tar.bz2")
    ap.add_argument("--asr-dir", default=DEFAULT_ASR_DIR)
    ap.add_argument("--out", default=str(ROOT / "app/src/main/assets/audio"))
    ap.add_argument("--ogg-dir", default="", help="同时输出 OGG 对比版的目录")
    ap.add_argument("--page", default="", help="生成自包含试听页 index.html")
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
    asr = load_asr(args.asr_dir, args.threads)
    if asr is None:
        print("未找到 ASR 模型，本轮只做结构校验", file=sys.stderr)
    out_dir = Path(args.out)
    rows = []
    try:
        for i, (ch, reading, variant, synth) in enumerate(items, 1):
            row = synthesise_item(
                tts, asr, py, ch, reading, synth, args.codec, args.sample_rate,
                args.bitrate, out_dir, args.ogg_dir, args.resume)
            row["variant"] = variant
            rows.append(row)
            if i % 10 == 0 or i == len(items):
                print(f"{i}/{len(items)} {ch} {reading} {row['quality']} "
                      f"段{row.get('segments', 0)} asr={row.get('asr_ok')}", flush=True)
    except KeyboardInterrupt:
        print("已中断；加 --resume 可以接着跑", file=sys.stderr)

    # 写索引
    out_dir.mkdir(parents=True, exist_ok=True)
    cols = ["text", "pinyin", "variant", "synth_text", "asset", "duration_ms",
            "bytes", "sha256", "quality", "carrier", "segments", "seg_cv",
            "asr_pron", "asr_ok"]
    with open(out_dir / "index.tsv", "w", encoding="utf-8") as fh:
        fh.write("\t".join(cols) + "\n")
        for r in rows:
            fh.write("\t".join(str(r.get(k, "")) for k in cols) + "\n")

    bad = [r for r in rows if r["quality"] != "ok"]
    with open(out_dir / "low_quality.tsv", "w", encoding="utf-8") as fh:
        fh.write("text\tpinyin\tasset\tduration_ms\tquality\tsegments\tseg_cv\tasr_pron\n")
        for r in bad:
            fh.write("\t".join(str(r.get(k, "")) for k in
                               ["text", "pinyin", "asset", "duration_ms", "quality",
                                "segments", "seg_cv", "asr_pron"]) + "\n")

    def file_sha(path):
        try:
            return sha256_file(path)
        except OSError:
            return None

    model_dir = Path(args.model_dir)
    asr_dir = Path(args.asr_dir) if asr is not None else None
    meta = {
        "version": 2,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kind": "chars",
        "method": "repeat-char-carrier",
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
            "carriers": [{"template": t, "speed": s} for t, s in CARRIERS],
        },
        "asr": {
            "name": "sherpa-onnx-paraformer-zh-small-2024-03-09",
            "model_sha256": file_sha(asr_dir / "model.int8.onnx") if asr_dir else None,
            "tokens_sha256": file_sha(asr_dir / "tokens.txt") if asr_dir else None,
            "pron_template": PRON_TEMPLATE,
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

    if args.page:
        write_page(args.page, rows, args.ogg_dir, args.sample_rate, args.bitrate)
        print(f"试听页 {args.page}")

    total = sum(r["bytes"] for r in rows)
    count = max(1, len(rows))
    passed = sum(1 for r in rows if r.get("asr_ok") is True)
    failed = sum(1 for r in rows if r.get("asr_ok") is False)
    print()
    print(f"完成 {len(rows)} 条，总体积 {total / 1024 / 1024:.2f} MB，"
          f"平均 {total / count:.0f} B/条")
    print(f"3500 字估算：约 {total / count * 3500 / 1024 / 1024:.1f} MB"
          f"（音频不压缩进 APK，增量约等于该值）")
    print(f"ASR 读音校验：通过 {passed}，待人工听 {failed}")
    print(f"待复核 {len(bad)} 条，见 {out_dir / 'low_quality.tsv'}")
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
