# MeloTTS 预置音频方案（样音已按新方法重做）

> 日期：2026-12-18
> 状态：第一版样音切片有误（全部读成“这是一”），已改为“重复单字载体”并重出 43 条，等试听确认后批量生成 3500 字
> 试听包：[docs/audio-samples.zip](audio-samples.zip)（解压后双击 `index.html`）

---

## 1. 结论

| 项目 | 结论 |
| --- | --- |
| 模型 | MeloTTS 中文+英文模型 `vits-melo-tts-zh_en` 的 ONNX 版（MyShell.ai，MIT） |
| 运行时 | sherpa-onnx 2.0.3，CPU 4 线程，单条约 0.1~0.2 秒 |
| 音频格式 | **M4A / AAC-LC，单声道 24 kHz，32 kbps**（Android 兼容性最好） |
| 备选格式 | OGG / Opus，单声道 24 kbps，体积约为 M4A 的 60% |
| 命名 | `chars/<Unicode 码点>__<数字声调>.m4a`，例如 `5355__shan4.m4a` |
| 资源目录 | `app/src/main/assets/audio/`（`chars/`、`manifest.json`、`index.tsv`） |
| 3500 字体积 | M4A 约 **8.0 MB**；OGG 约 **5.0 MB** |
| APK 增量 | 音频以 `noCompress` 原样进包，预计约 **8.5 MB**（M4A） |
| 回退链 | 预置音频 → 系统 TTS；缺失 / 解码失败 / 700ms 未起播自动回退 |

**推荐**：先按 M4A 批量生成 3500 字。M4A 比 OGG 多约 3 MB，但 Android 4.4+ 都能直接播，和现有 minSdk 24 完全匹配；OGG 作为备选，等确认音质后再决定是否换。

---

## 2. 为什么是 sherpa-onnx 的 MeloTTS ONNX

官方 MeloTTS 是 PyTorch 项目，中文推理还要额外加载 `hfl/chinese-roberta-wwm-ext-large`（约 1.3 GB），在构建机上安装 PyTorch + BERT 后单条推理更慢，环境也更容易坏。

`sherpa-onnx` 提供的是 **MeloTTS 的 zh_en 模型导出的 ONNX 版**（不是官方 `MeloTTS-Chinese` 权重的逐字节复刻），模型包 160 MB，只依赖 onnxruntime，CPU 上单条 0.1~0.2 秒，内存占用低，适合一次生成 3500 条。模型包内附 MIT LICENSE（MyShell.ai），可以随 App 分发合成音频。

代价：ONNX 版对“孤立单字”不稳定（有的字会静音、只剩爆破音，句首单字还容易被读得极短），所以生成脚本用“重复单字载体 + 取中间一次发音”解决，详见第 5.3 节。

---

## 3. 样音结果（第二版）

- 样音数量：**43 条**（38 个目标字 + 5 个多音字变体）
- M4A 总体积：**103,533 B（约 101 KB）**，平均 **2,408 B/条**
- OGG 总体积：**62,743 B（约 61 KB）**，平均 **1,459 B/条**
- 时长：最短 190 ms，最长 480 ms，平均 303 ms
- 结构校验：43 条全部为 5 段载体，段长离散度 CV ≤ 0.21（要求 ≤ 0.4）
- ASR 读音校验：通过 **35** 条，待人工听 **8** 条（女、马、安、罗、佛、单 dān、曾 céng、曾 zēng）
- 多音字变体：单 shàn、解 xiè、查 zhā、曾 zēng、乐 yuè（默认读音也各有一条）

按平均大小外推 3500 字：

| 格式 | 3500 条估算 | 说明 |
| --- | --- | --- |
| M4A 32k | **8.0 MB** | 推荐，Android 原生支持 |
| OGG 24k | **5.0 MB** | 体积小，但部分老 ROM 的 MediaPlayer 对 Ogg Opus 支持不完整 |
| 加上约 30 条多音字变体 | +0.07 MB | 可忽略 |

试听文件：

- M4A：`app/src/main/assets/audio/chars/`
- OGG：`docs/audio-samples/audio/`（与 M4A 同名，仅试听，不随包发布）
- 试听包：`docs/audio-samples.zip`（解压后双击 `index.html`）

---

## 4. 命名、目录与索引

### 4.1 文件命名

```
chars/4F1A__hui4.m4a      # 会 huì
chars/5973__nv3.m4a       # 女 nǚ
chars/5355__dan1.m4a      # 单 dān（默认）
chars/5355__shan4.m4a     # 单 shàn（姓氏，音频内容借“善”）
```

- 码点：4 位以上大写十六进制，避免中文文件名；
- 声调：数字 1~4，轻声 5；`ü` 写成 `v`；
- 同一个字的不同读音用不同后缀，manifest 里用 `pinyin` 区分。

### 4.2 目录

```
app/src/main/assets/audio/
├── chars/                 # 单字音频
├── words/                 # 预留：词组音频
├── passages/              # 预留：短文音频
├── manifest.json          # 索引 + 模型信息 + 校验和
├── index.tsv              # 人工可读索引
└── manifest.sha256        # manifest 自身校验和
```

### 4.3 manifest 字段

```json
{
  "version": 2,
  "generated_at": "2026-12-18T...Z",
  "kind": "chars",
  "method": "repeat-char-carrier",
  "model": {
    "name": "MeloTTS Chinese+English (ONNX)",
    "package": "vits-melo-tts-zh_en",
    "license": "MIT (MyShell.ai)",
    "tar_sha256": "e58351...",
    "onnx_sha256": "bf3058...",
    "lexicon_sha256": "723688...",
    "tokens_sha256": "d18664...",
    "runtime": "sherpa-onnx 2.0.3",
    "noise_scale": 0.2,
    "carriers": [{"template": "{x}、{x}、{x}、{x}、{x}。", "speed": 0.9}]
  },
  "asr": {
    "name": "sherpa-onnx-paraformer-zh-small-2024-03-09",
    "model_sha256": "...", "tokens_sha256": "...",
    "pron_template": "请读{x}。这是一个字。"
  },
  "format": {"container": "m4a", "codec": "aac-lc", "sample_rate": 24000,
             "channels": 1, "bitrate": "32k"},
  "script_sha256": "...",
  "items": [
    {"text": "会", "pinyin": "huì", "variant": "default",
     "synth_text": "会", "asset": "chars/4F1A__hui4.m4a",
     "duration_ms": 390, "bytes": 2700, "sha256": "...",
     "quality": "ok", "carrier": "会、会、会、会、会。",
     "segments": 5, "seg_cv": 0.132,
     "asr_pron": "你读会这是一个字", "asr_ok": true}
  ]
}
```

- `text + pinyin` 精确命中；没有精确命中时按去调音节再比一次；
- 有明确拼音但找不到对应变体时**不拿别的读音凑数**，直接回退 TTS；
- 没有预置音频 / manifest 缺失 / 解析失败时，`AudioManifest.find()` 返回 null，`SpeechRouter` 自动走系统 TTS。

---

## 5. 生成流程（可复现）

### 5.1 环境

```bash
bash tools/setup_melotts_onnx.sh
```

脚本会：

1. 建 Python 3.10 虚拟环境（有 `uv` 用 `uv`，没有用 `venv`）；
2. 安装 `sherpa-onnx==2.0.3`、`numpy==1.26.4`、`soundfile==0.14.0`、`pypinyin==0.50.0`；
3. 下载 `vits-melo-tts-zh_en.tar.bz2`（约 160 MB）并解压；
4. 校验模型 tar 的 SHA-256：`e58351ed7149f290a54534538badd4077cdbe6fddc964b24d0bee870415d1514`。

### 5.2 样音 / 批量命令

```bash
# 43 条样音：M4A 进 assets，OGG 进试听目录，同时生成试听页
python3 tools/generate_char_audio.py \
  --only "一二人好大女绿去妈麻马骂知吃是儿安我会学写家你薄呢罗只地佛单解查曾乐长重行率" \
  --out app/src/main/assets/audio \
  --ogg-dir docs/audio-samples/audio \
  --page docs/audio-samples/index.html

# 3500 字全量（可断点续跑）
python3 tools/generate_char_audio.py --resume
```

脚本参数：

- `--out` 默认 `app/src/main/assets/audio`；
- `--ogg-dir` 同时输出 OGG 对比版到指定目录（可选）；
- `--page` 生成自包含试听页（音频用相对路径 `audio/`）；
- `--asr-dir` ASR 模型目录，默认 `/tmp/asr/sherpa-onnx-paraformer-zh-small-2024-03-09`，不存在时只做结构校验；
- `--chars` 默认 `tools/data/cn3500.txt`（《通用规范汉字表》一级字表 3500 字）；
- `--polyphones` 默认 `app/src/main/assets/library/polyphones.tsv`；
- `--codec m4a|ogg`、`--bitrate 32k`、`--sample-rate 24000`；
- `--resume` 已有文件直接复用并重新计算校验和（复用条目标 `existing`，不重做 ASR）；
- `--dry-run` 只打印计划。

### 5.3 单字切片：重复载体 + 内容校验

**第一版为什么全错**：载体是“字。这是一个字。”，脚本取第一个有声段，且规定“首段 < 0.22s 就并到下一段”。MeloTTS 把句首孤立单字读得极短（一只有 110ms 左右，还会被切成两小段），于是规则跳到后面的“这是”，而成品仍然是 0.4s 左右、能量正常的一整段。质量判定只检查时长/峰值/RMS，没有任何内容校验，所以 43 条全部 `quality=ok`，人耳一听却都是“这是一”。

**第二版做法**：

```
字、字、字、字、字。
```

1. 载体里**只有目标字**，没有任何其他词，取中间一次发音不可能取到别的字；
2. 按 10ms 能量包络切段，只把“很短的前导段”（< 0.12s，送气/爆破碎片）并到下一段，**不跨字间停顿**；
3. 要求至少 4 段，取中间一段，做去直流、峰值归一化（0.8）、10ms 淡入淡出；
4. 结构门槛：段数 ≥ 4 且段长离散度 CV ≤ 0.4 才算 `ok`，否则换模板 / 语速重试；
5. ffmpeg 转 24 kHz 单声道 AAC 32k。

载体模板优先用顿号（停顿最稳），备选逗号、句号，语速在 0.7~1.0 之间挑。

**内容校验（两道）**：

| 校验 | 做法 | 判定 |
| --- | --- | --- |
| 结构校验 | 载体段数、段长 CV、中间段时长 | 段数 ≥ 4、CV ≤ 0.4 才记 `ok` |
| ASR 读音校验 | 合成“请读X。这是一个字。”，用 paraformer 识别后核对 X 的声韵母 | 对得上记 `通过`；对不上记 `asr_warn`，列入人工复听 |

ASR 模型：`sherpa-onnx-paraformer-zh-small-2024-03-09`（约 78 MB，只用于生成阶段，不进 APK），下载地址 `https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-paraformer-zh-small-2024-03-09.tar.bz2`，其 `model.int8.onnx` 与 `tokens.txt` 的 SHA-256 已写进 manifest。

**ASR 的边界**：小模型对孤立音节本来就容易听错（“女”听成“率”、“佛”听成“福”），所以 `asr_warn` 只代表“机器没听准”，不等于读错。真正兜底的是“载体里只有目标字”这个结构约束；ASR 用来发现“整条读成别的词”这类硬错误。批量生成后仍建议人工抽听 20~50 条，重点是 8 条 `asr_warn`。

**质量字段的含义**（`index.tsv` / `manifest.json`）：

- `ok`：结构合格 + ASR 读音通过；
- `asr_warn`：结构合格，但 ASR 没对上，需人工听；
- `low`：结构不合格（段数不足或 CV 过大），必须重生成；
- `existing`：`--resume` 复用的旧文件，未重新校验。

### 5.4 多音字 / 姓氏怎么读对

MeloTTS 只接受文本，不接受拼音。脚本用**同音字借音**：

| 目标 | 读音 | 借音字 | 说明 |
| --- | --- | --- | --- |
| 单 | shàn | 善 | 姓氏 |
| 解 | xiè | 谢 | 姓氏 |
| 查 | zhā | 渣 | 姓氏 |
| 曾 | zēng | 增 | 姓氏 |
| 乐 | yuè | 月 | 姓氏 |
| 长 | zhǎng | 掌 | 多音 |
| 重 | zhòng | 众 | 多音 |
| 行 | xíng | 形 | 多音 |
| 率 | lǜ | 律 | 多音 |
| 薄 | bó | 博 | 多音 |
| 呢 | ní | 尼 | 多音 |
| 罗 | luó | 萝 | 多音 |
| 只 | zhǐ | 纸 | 多音 |
| 地 | dì | 弟 | 多音 |

- 优先用 `tools/pinyin_overrides.tsv` 的教学读音；
- 如果 `pypinyin` 对目标字的默认读音和目标一致，直接读目标字；
- 不一致时，从 `pinyin.txt` + 人工表里找同音字，优先 950 字库、再 3500 字表；
- manifest 里同时记录 `text`（目标字）和 `synth_text`（借音字），审计时能看出用了哪个字。

**限制**：借音字和原字音色可能有一点差异；单音节听感通常可接受，但成品需要抽检。

### 5.5 可复现性

manifest 记录：

- 模型包 URL、tar SHA-256、`model.onnx` / `lexicon.txt` / `tokens.txt` 的 SHA-256；
- 模型许可证、运行时版本、`noise_scale`、`length_scale`、全部载体模板与语速；
- ASR 模型名与 `model.int8.onnx` / `tokens.txt` 的 SHA-256、读音校验句式；
- 生成脚本自身的 SHA-256；
- 每条音频的载体文本、段数、段长 CV、时长、字节数、SHA-256、ASR 识别文本与结论；
- `manifest.sha256` 记录 manifest 自身的 SHA-256。

注意：`sherpa-onnx` 的 VITS 有随机噪声（`noise_scale=0.2`），**两次生成不会逐字节完全一致**，但模型、参数、脚本、索引都可追溯。要完全确定，可把 `noise_scale` 设为 0，但部分字会退化，不推荐。

---

## 6. 播放方式

### 6.1 为什么用 MediaPlayer + AssetFileDescriptor

- 单条音频 2~4 KB，`MediaPlayer` 启动延迟约几十毫秒，足够点读；
- 不需要引入 ExoPlayer，包体最小；
- `assets/audio/chars/*.m4a` 通过 `AssetFileDescriptor` 直接播，不复制到缓存；
- 如果 assets 被压缩导致 `openFd` 失败，自动复制到 `cacheDir` 再播，兼容老机型。

`app/build.gradle` 已加：

```gradle
androidResources {
    noCompress += ['m4a', 'ogg']
}
```

### 6.2 回退链

```
SpeechRouter.speak(request)
  ├─ PrebakedAudioSource
  │    canHandle = manifest 里有 (text, pinyin)
  │    缺失 / 解码失败 / 700ms 未起播 → onError
  ├─ SystemTtsSource（包装 TTSManager）
  │    引擎不可用 → 原有 TtsGuide 引导装语音包
  └─ onError（理论上不会走到）
```

- 预置音频失败**静默**回退，不弹“音频损坏”；
- 预置音频命中时，`onStart` 立即回调，`onRange(0, text.length())` 让整字高亮；
- 系统 TTS 仍走原来的 `onRangeStart`，逐字高亮不变。

### 6.3 已接入的调用点

| 调用点 | 现状 |
| --- | --- |
| 首页 / 字表学习页单击卡片 | 已走 `SpeechRouter.charOf`，命中样音播音频，否则 TTS |
| 卡片逐行朗读按钮 | 已走 `SpeechRouter.sentenceOf`，目前无词/句音频，等价 TTS |
| 翻页停止 | `WordPagerAdapter.stopReading()` 同时停 TTS 和预置音频 |
| 字卡自动朗读 | 仍走 TTS（要保留“会，喝，威，会”的拼读提示） |
| 阅读页 / 听音选字 / 考试页 | 仍走 TTS，等 3500 字音频确认后迁移 |

---

## 7. 3500 字批量计划

### 7.1 字表

`tools/data/cn3500.txt`：教育部《通用规范汉字表》一级字表 3500 字，按原表顺序一行一字。950 个内置字全部包含在内。

### 7.2 读音来源

1. `app/src/main/assets/library/pinyin.txt`（带调首选读音）；
2. `tools/pinyin_overrides.tsv`（55 条教学读音覆盖）；
3. `app/src/main/assets/library/polyphones.tsv`（姓氏 / 地名变体）。

### 7.3 预计产出

| 项目 | 估算 |
| --- | --- |
| 单字音频 | 3500 条 |
| 多音字变体 | 约 25~30 条（单/解/查/曾/乐/六/厦/蚌/铅等） |
| M4A 总体积 | 约 8.0 MB |
| OGG 总体积 | 约 5.0 MB |
| APK 增量（M4A） | 约 8.5 MB |
| 单条生成耗时 | 约 0.3~0.6 秒（CPU 4 线程，含 ASR 校验，不含 ffmpeg） |

### 7.4 验收

1. `index.tsv` 行数 = 3500 + 变体数；
2. `low_quality.tsv` 为空，或逐条人工复听；
3. 结构校验全部 5 段、CV ≤ 0.4；`asr_warn` 条目逐条人工听；
4. 随机抽 50 字，用系统 TTS / 人耳对比声调；
5. 多音字 14 条全部试听（单 shàn、解 xiè、查 zhā、曾 zēng、乐 yuè、长 zhǎng、重 zhòng、行 xíng、率 lǜ、薄 bó、呢 ní、罗 luó、只 zhǐ、地 dì）；
6. 安装到真机，点读命中率 = 已生成字 / 总字数；未生成字应自动回退 TTS。

---

## 8. 风险与待确认

1. **单字音质**：重复载体能保证“切出来的一定是目标字”，但 5 次发音的语调仍会受模型随机性影响；需要试听后确认。
2. **ASR 误判**：paraformer 小模型对孤立音节识别率有限，`asr_warn` 不代表读错，但也不能当成“已确认”；8 条待人工听。
3. **借音字的音色**：多音字用同音字生成，音色和原字可能有细微差异；如果不可接受，需要按“词”生成（如“单雄信”）再切片。
4. **`noise_scale=0.2` 非确定性**：同一字两次生成不会逐字节一致；manifest 记录的是实际产物校验和。
5. **OGG 兼容性**：Ogg Opus 在部分老 ROM 的 MediaPlayer 上可能不支持；M4A 更稳。
6. **APK 体积**：3500 字 M4A 约 8.0 MB，加上现有 46 MB 笔顺资源，安装包会到约 54 MB；用户已表示不介意体积。
7. **自动朗读未迁移**：字卡自动朗读仍走系统 TTS，因为预置单字音频不含“喝，威，会”的拼读提示；需要决定是否为拼读也生成短句音频。

---

## 9. 文件清单

### 9.1 音频与索引

| 路径 | 说明 |
| --- | --- |
| `app/src/main/assets/audio/chars/*.m4a` | 43 条样音（3500 字批量后会扩到 3500+ 条） |
| `app/src/main/assets/audio/manifest.json` | 索引 + 模型信息 + 每条音频的校验和与 ASR 结论 |
| `app/src/main/assets/audio/index.tsv` | 人工可读索引（含载体、段数、CV、ASR 结果） |
| `app/src/main/assets/audio/low_quality.tsv` | 结构或 ASR 待复核清单 |
| `app/src/main/assets/audio/manifest.sha256` | manifest 自身校验和 |
| `docs/audio-samples/index.html` | 自包含试听页（相对路径 `audio/`） |
| `docs/audio-samples/audio/*.m4a`、`*.ogg` | 43 组 M4A + OGG 对照样音（不随包发布） |
| `docs/audio-samples.zip` | 打包好的试听包，解压后双击 `index.html` |

### 9.2 生成工具

| 路径 | 说明 |
| --- | --- |
| `tools/setup_melotts_onnx.sh` | 建环境、装依赖、下载并校验模型 |
| `tools/generate_char_audio.py` | 生成单字音频、载体切片、借音、索引、校验和 |
| `tools/patch_melotts.py` | 给 PyTorch 版 MeloTTS 打“只加载中文”补丁（可选，ONNX 路线不需要） |
| `tools/data/cn3500.txt` | 《通用规范汉字表》一级字表 3500 字 |

### 9.3 播放代码

> 下表路径均在 `app/src/main/java/com/easyword/learn/` 下。

| 路径 | 说明 |
| --- | --- |
| `utils/speech/SpeechRouter.java` | 预置音频 → 系统 TTS 的路由与回退 |
| `utils/speech/PrebakedAudioSource.java` | `MediaPlayer` 播放 assets 音频 |
| `utils/speech/AudioManifest.java` | 解析 manifest，按文字 + 拼音命中 |
| `utils/speech/SystemTtsSource.java` | 包装 `TTSManager` |
| `utils/speech/SpeechRequest.java` / `SpeechCallback.java` / `SpeechSource.java` | 请求、回调、音源接口 |
| `app/build.gradle` | `noCompress += ['m4a', 'ogg']` |
| `ui/CardActions.java`、`ui/HomeFragment.java`、`ui/StudyPagerActivity.java` | 单字点击 / 逐行朗读接入路由 |
| `adapter/WordPagerAdapter.java` | 翻页时停掉预置音频 |
