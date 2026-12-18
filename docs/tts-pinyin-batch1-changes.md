# 第一批落地说明：读音、拼音、TTS 设置与预置音频

> 版本基线：easy-word v1.11（Java + View，纯离线）
> 日期：2026-12-18
> 范围：不依赖外部账号的改动；预置音频由沙箱内 MeloTTS 生成
> 状态：拼音 / TTS 设置 / 多音字表 / SpeechRouter 已提交（仓库根提交 `d79955c`）；43 条样音已按“重复单字载体 + ASR 校验”重做，试听包在工作区；沙箱无 JDK / Android SDK，未编译
> 音频专题：[docs/tts-audio-melotts.md](tts-audio-melotts.md)

---

## 1. 这一批做了什么

| # | 目标 | 结果 |
| --- | --- | --- |
| 1 | 修正字库读音 | `words.json` 950 条拼音全部带声调，`ü` 写作 `ǚ/ǜ`；人工覆盖 55 条（附录 A 的 50 条 + 重生成时新发现 5 条声调错误） |
| 2 | 提升系统 TTS 音质 | 设置页可选朗读引擎；自动优先本地 zh-CN 音色；语速 / 音调可调；新增“试听” |
| 3 | 单字朗读不拆段、拼读不读拉丁字母 | 单字 + 拼读合并成一次 TTS；拼读提示改为“会，喝，威，会”全中文 |
| 4 | 多音字基础表 | 新增姓氏 / 地名表，用于用户自己添加的姓名、籍贯等字 |
| 5 | 自定义文本朗读 + SpeechRouter | `SpeechRouter` 已实现并接入单字点击 / 逐行朗读；MeloTTS 43 条样音已生成，等确认后批量生成 3500 字 |

---

## 2. 文件清单

### 2.1 新增文件

| 文件 | 作用 |
| --- | --- |
| `tools/pinyin_overrides.tsv` | 55 条人工教学读音覆盖（字、读音、理由） |
| `tools/build_word_pinyin.py` | 用 `pinyin.txt` + 覆盖表重建 `words.json` 的 `py`，并做格式校验、输出 diff 报告 |
| `tools/pinyin_report.tsv` | 生成报告：950 行的“字 / 旧拼音 / 新拼音 / 来源 / 理由” |
| `app/src/main/assets/library/polyphones.tsv` | 多音字基础表：23 个常见姓氏 + 4 个地名 |
| `app/src/main/java/com/easyword/learn/utils/Polyphones.java` | 多音字表加载与“按资料上下文取读音” |

### 2.2 修改文件

| 文件 | 改动点 |
| --- | --- |
| `app/src/main/assets/library/words.json` | 只改 `py` 字段，950 条顺序、`c/g/w/r/u` 全部不变；945 条值变化，5 条轻声保持无调 |
| `app/src/main/java/com/easyword/learn/utils/PinyinHelper.java` | 新增 `stripTone()`；`spelling(String pinyin, String ch)` 改为全中文拼读 |
| `app/src/main/java/com/easyword/learn/adapter/WordPagerAdapter.java` | 单字与拼读合并为一段 `TYPE_CHAR_SPELL`；高亮同步标红整字 + 拼音 |
| `app/src/main/java/com/easyword/learn/data/TestQuestion.java` | `sameReading()` 改为去调比较，避免“妈 / 马”进同一题 |
| `app/src/main/java/com/easyword/learn/utils/Settings.java` | 新增 TTS 引擎、语速、音调三个偏好 |
| `app/src/main/java/com/easyword/learn/utils/TTSManager.java` | 引擎偏好排序；本地 zh-CN 音色选择；语速/音调应用；`reload()`、`availableEngines()`、`describeEngine()` |
| `app/src/main/java/com/easyword/learn/ui/SettingsActivity.java` | 朗读设置区：引擎选择、语速/音调滑杆、试听 |
| `app/src/main/res/layout/activity_settings.xml` | 新增“朗读设置”卡片 |
| `app/src/main/res/values/strings.xml` | 新增朗读设置文案 |
| `app/src/main/java/com/easyword/learn/viewmodel/WordViewModel.java` | 自定义字入库时优先使用姓氏 / 地名读音 |

> 预置音频、生成脚本与 `SpeechRouter` 的文件清单见 [docs/tts-audio-melotts.md](tts-audio-melotts.md)。

---

## 3. 拼音数据：改了什么、怎么复核

### 3.1 生成方式

```bash
# 只检查，不写文件
python3 tools/build_word_pinyin.py --check

# 真正重生成
python3 tools/build_word_pinyin.py
```

脚本只做三件事：

1. 读 `assets/library/pinyin.txt`（本来带调、带 `ü`）作为基础读音；
2. 用 `tools/pinyin_overrides.tsv` 覆盖 55 条教学读音；
3. 校验“单音节、带调、无 `v`、无空格、无数字声调”后写回 `words.json`，并输出 `tools/pinyin_report.tsv`。

### 3.2 典型修正

| 字 | 旧值 | 新值 | 说明 |
| --- | --- | --- | --- |
| 女 | `nu` | `nǚ` | 补回 ü |
| 绿 | `lu` | `lǜ` | 补回 ü |
| 率 | `lu` | `lǜ` | 补回 ü |
| 无 | `mo` | `wú` | 原值取错 |
| 听 | `yin` | `tīng` | 原值取错 |
| 了 | `liao` | `liǎo` | 组词均读 liǎo |
| 薄 | `bo` | `bó` | 组词均读 bó |
| 呢 | `ne` | `ní` | 组词“呢子 / 毛呢”读 ní |
| 罗 | `luo` | `luó` | pinyin.txt 给 luō，组词均读 luó |
| 只 | `zhi` | `zhǐ` | 组词“只能 / 只好 / 只见”读 zhǐ |
| 地 | `de` | `dì` | 组词“地方 / 地区 / 地上”读 dì |
| 佛 | `fu` | `fó` | “抱佛脚 / 佛塔”读 fó |

### 3.3 轻声与跨读音

- 轻声允许无调：的 `de`、们 `men`、子 `zi`、么 `me`、吗 `ma`、着 `zhe`。
- 组词跨读音的字（都、还、行、长、重、觉、角、血、率、勒、着）取“主要教学读音”，仍会有一个组词与卡片拼音不一致。这是“按字教学”的固有限制，后续用**按词音频**解决，不在本批强行改。
- 重生成时还发现 3 个组词跨读音、但两三个词都常用的字：干（干部 gàn / 干净 gān）、处（处理 chǔ / 到处 chù）、卷（考卷 juàn / 卷起 juǎn）。本批**没有**改，留给产品确认后再加入覆盖表。

### 3.4 数据完整性

已验证：

- `total` 仍为 950，`batches` 完全一致；
- 除 `py` 外没有任何字段变化；
- 不含 `v`、空格、数字声调；
- `tools/pinyin_report.tsv` 可逐条复核 945 条变化。

---

## 4. 代码改动说明

### 4.1 拼读不再读拉丁字母

`PinyinHelper.spelling(pinyin, ch)` 现在返回：

| 字 | 拼音 | 返回值 |
| --- | --- | --- |
| 会 | `huì` | `喝，威，会` |
| 绿 | `lǜ` | `勒，迂，绿` |
| 安 | `ān` | 空串（零声母，直接读“安”） |
| 知 | `zhī` | 空串（整体认读，直接读“知”） |

调用方先读整字，所以卡片实际朗读是：

- 会：`会，喝，威，会`（一次 TTS 调用）
- 安：`安`（一次 TTS 调用）

### 4.2 单字不再拆成多段

`WordPagerAdapter.buildSegments()` 不再生成“单字一段 + 拼读一段”，而是：

- 有拼读：一个 `TYPE_CHAR_SPELL` 段，文本 `字 + “，” + 拼读提示`；
- 无拼读：一个 `TYPE_CHAR` 段，只读字。

这样同一个字只进一次 `TextToSpeech.speak()`，语调不会被切断。拼音高亮仍在第一段开始时标红，进入词组段后恢复灰色。

### 4.3 听音选字去调比较

`TestQuestion.sameReading()` 改用 `PinyinHelper.stripTone()`。拼音带调后，“妈 mā”和“马 mǎ”不会被当成同一个读音放进同一题的 4 个选项里，保持原有出题行为。

### 4.4 TTS 设置

设置页新增“朗读设置”卡片：

- **朗读引擎**：系统默认 + 手机上已安装的 TTS 引擎。选择后写入 `Settings`，`TTSManager.reload()` 重新绑定；新引擎不可用时自动退回系统默认。
- **中文音色**：初始化成功后自动在引擎的 `getVoices()` 里选**本地**（`isNetworkConnectionRequired() == false`）的 `zh-CN` 音色，优先国家 CN、质量高、名称含 `zh-cn/cmn`。App 没有 INTERNET 权限，网络音色直接跳过。
- **语速 / 音调**：50~150，100 为正常；拖动即写入 `Settings` 并调用 `setSpeechRate` / `setPitch`。
- **试听**：先应用当前语速/音调，再朗读一句示例；引擎正在重绑时会把试听文本暂存，就绪后补读。

### 4.5 多音字基础表

`polyphones.tsv` 两类行：

- 单字行：只在“姓名”这一项的第一个汉字上生效，例如 单 `shàn`、解 `xiè`、区 `ōu`；
- 多字行：只在资料里出现整词时生效，按字的位置取音节，例如 六安 `lù ān`、厦门 `xià mén`。

`WordViewModel.addCustomChars()` 对新字先查 `Polyphones.readingFor()`，查不到再用 `WordLibrary.pinyin()`。

**限制**：如果这个字本来就在 950 字库里（例如“单”），用户加进姓名时只会移动批次，不会改数据库里已有的拼音；卡片仍显示内置读音 `dān`。要彻底解决，需要按“用户资料覆盖”单独存一份读音，留到后续批次。

---

## 5. 自定义文本朗读入口 + SpeechRouter（已落地部分）

### 5.0 这一轮已经实现的内容

- 新增 `utils/speech/` 六个类：`SpeechRouter`、`SpeechRequest`、`SpeechCallback`、`SpeechSource`、`SystemTtsSource`、`PrebakedAudioSource`、`AudioManifest`（共 7 个文件）。
- `SpeechRouter` 的回退链：**预置音频 → 系统 TTS**；预置音频缺失 / 解码失败 / 700ms 没起播都会静默回退。
- 单字点击（首页、字表学习页）已经走 `SpeechRequest.charOf(字, 拼音)`：命中了 43 条样音就播音频，没命中就系统 TTS。
- 逐行朗读按钮已经走 `SpeechRequest.sentenceOf(text)`：目前没有预置词/句音频，等价于原来的系统 TTS。
- 翻页时 `WordPagerAdapter.stopReading()` 会同时停掉系统 TTS 和预置音频，避免两路声音叠在一起。
- `app/build.gradle` 增加 `noCompress += ['m4a', 'ogg']`，保证 `MediaPlayer` 能用 `AssetFileDescriptor` 直接读 assets。
- 43 条样音与索引在 `app/src/main/assets/audio/`，试听页 [docs/audio-samples/index.html](audio-samples/index.html)。

**还没迁移的路径**：字卡自动朗读（需要保留“会，喝，威，会”的拼读提示）、阅读页、听音选字、考试页。它们继续走 `TTSManager`，等 3500 字音频确认后再统一改成 `SpeechRouter`。

> 本批**不实现**，等 3500 字音频 / 音源确认后再接线。下面是可以直接照着写的接口和文件清单。

### 5.1 目标

- 内置字库、组词、22 篇短文：优先播预置音频，音色统一、读音可控；
- 用户自定义的单字、词组、整句：预置音频覆盖不到，必须能实时发音；
- 三种形态都不能退回“逐字拆读”，否则又会出现生硬、变调。

### 5.2 接口

```java
public enum SpeechKind { CHAR, WORD, SENTENCE, UI }

public final class SpeechRequest {
    public final SpeechKind kind;
    public final String text;       // 原文，用于 TTS 与高亮
    public final String pinyin;     // 单字可选，用来选音频/拼读
    public final String assetKey;   // 预置音频键；没有预置时为 null
    public final boolean allowSplit; // 整句超长时是否允许按标点分段
    // 构造器 + 静态工厂：charOf / wordOf / sentenceOf / uiOf
}

public interface SpeechCallback {
    void onStart(String source);          // "audio" / "tts" / "neural"
    void onRange(int start, int end);     // 原文下标，驱动逐字高亮
    void onDone();
    void onError(String message);
}

public interface SpeechSource {
    boolean canHandle(SpeechRequest request);
    void speak(SpeechRequest request, SpeechCallback callback);
    void stop();
}

public final class SpeechRouter {
    public static SpeechRouter get(Context context);
    public void speak(SpeechRequest request, SpeechCallback callback);
    public void stop();
}
```

### 5.3 源选择与回退

```
SpeechRouter
  ├─ PrebakedAudioSource（canHandle = manifest 有这条文本）
  │     失败 / 文件缺失 / 300ms 未起播 → 立即回退
  ├─ SystemTtsSource（包装现有 TTSManager）
  │     引擎不可用 → 现有 TtsGuide 引导
  └─ NeuralTtsSource（可选，默认不启用）
```

原则：

- 回退**静默**，不弹“音频失败”；
- 预置音频播到一半出错，从当前句重新用 TTS 读，不从头再来；
- `SpeechRouter` 统一 `stop()`，页面切换不会两路声音叠加。

### 5.4 三种文本形态的朗读策略

| 形态 | 预置音频命中 | 未命中 / 自定义内容 | 关键约束 |
| --- | --- | --- | --- |
| 单字 | 播 `chars/<码点>.m4a` | 系统 TTS 只读这一个字 | 绝不拆成“字 + 拼音字母”；多音字由 `polyphones.tsv` 决定展示与拼读提示 |
| 词组 | 播 `words/<hash>.m4a` | 系统 TTS **整词**读，不逐字拆 | 自定义姓名优先整名读，让引擎按上下文定音；不要先读姓再读名 |
| 整句 | 播 `passages/<id>.m4a`（带时间戳可逐字高亮） | 系统 TTS 整句读，保留标点；超过 60 字才按 `。！？；\n` 分段 | 分段只在标点处，不能按字切 |

回退顺序统一为：**预置音频 → 系统 TTS → 引导装语音包**；神经 TTS 只作为可选最后一层，不改变这个顺序。

### 5.5 改动清单（本轮已实现 / 后续待迁移）

**本轮已实现**：`utils/speech/` 下 7 个类、`CardActions`、`HomeFragment`、`StudyPagerActivity`、`WordPagerAdapter.stopReading()`、`app/build.gradle` 的 `noCompress`。
**后续待迁移**：字卡自动朗读、阅读页、听音选字、考试页；等 3500 字音频确认后统一接入。

| 文件 | 改动 |
| --- | --- |
| `utils/speech/SpeechRouter.java` | 新增，按 5.3 选源、回退、统一 stop |
| `utils/speech/SpeechRequest.java` | 新增，`SpeechKind` + 静态工厂 |
| `utils/speech/SpeechCallback.java` | 新增，回调接口 |
| `utils/speech/SpeechSource.java` | 新增，源接口 |
| `utils/speech/SystemTtsSource.java` | 新增，包装 `TTSManager`，把 `onRangeStart` 转成 `onRange` |
| `utils/speech/PrebakedAudioSource.java` | 新增，`MediaPlayer`/`SoundPool` 播放 assets 音频，读 manifest |
| `utils/speech/AudioManifest.java` | 新增，解析 `assets/audio/manifest.json`（text/asset/duration/timestamps） |
| `utils/TTSManager.java` | 保留引擎职责，不再直接决定“读哪段文本” |
| `adapter/WordPagerAdapter.java` | `buildSegments` 的每个 Segment 改成 `SpeechRequest`；高亮回调统一走 `SpeechCallback` |
| `ui/CardActions.java` | `onWordTap` / `onSpeak` 改为 `SpeechRouter` |
| `ui/ReadingActivity.java`、`ui/ReadingFragment.java` | 短文整篇 / 整段走 `SpeechKind.SENTENCE` |
| `ui/TestActivity.java` | 听音选字走 `SpeechKind.CHAR` |
| `ui/StudyPagerActivity.java`、`ui/HomeFragment.java`、`WordListActivity.java` | 点击朗读统一走 `SpeechRouter` |
| `res/layout/item_custom_text.xml` | 每行加一个 `btnSpeakValue`（🔊），试听这一条资料 |
| `ui/SettingsActivity.java` | `renderCustomRows()` 绑定 `btnSpeakValue`：有内容读内容，没内容读“名称 + 内容” |
| `tools/synthesize_audio.py` | 新增，生成 950/3500 字音频（MeloTTS 或商用云 TTS） |
| `tools/build_audio_manifest.py` | 新增，生成 `assets/audio/manifest.json` 与校验和 |

`utils/speech/` 的 7 个类和单字点击路径已经落地；预置音频目前只有 43 条样音，没命中的字仍走系统 TTS，所以运行路径是“能命中就播音频，命中不了自动回退”，不会出现没声音。

### 5.6 自定义文本朗读入口（具体交互）

1. 设置页“常用写字”每行右侧加 🔊：
   - “姓名 / 单雄信” → `SpeechRequest.sentenceOf("单雄信")`，整名读，避免把“单”读成 dān；
   - “籍贯 / 六安” → 整词读，命中地名表时优先播预置词音频；
   - “住址 / 某小区 3 栋” → 整句读，保留数字与标点。
2. 字卡里的自定义单字：`WordPagerAdapter` 按 `SpeechKind.CHAR` 请求，优先播该字预置音频；没有则系统 TTS 只读一个字。
3. 自定义词组：只在“常用写字”试听入口按 `WORD` 请求；字卡仍然按“字”教学，不把整条资料拆成多个字卡。

### 5.7 预置音频命名（为 3500 字预留）

```
assets/audio/chars/4F1A.m4a        # 会 U+4F1A
assets/audio/words/<sha1>.m4a      # 词组，按 UTF-8 SHA-1 命名，避免中文文件名
assets/audio/passages/p01.m4a      # 22 篇短文
assets/audio/manifest.json         # {"version":1,"items":[{"text":"会","asset":"chars/4F1A.m4a","duration":780,"timestamps":[...]}]}
```

- 音频与 `manifest.json` 同时存在才 `canHandle`，缺一个就走 TTS；
- 3500 字扩量只增加 `chars/` 文件与 manifest 条目，不改路由代码；
- 多音字“一个字一个默认读音”的限制仍在：姓氏 / 地名要在 `polyphones.tsv` 与词级音频里解决，不能靠单字音频。

---

## 6. 验证步骤

### 6.1 数据（无需 Android 环境）

```bash
python3 tools/build_word_pinyin.py --check
# 期望：共 950 字；覆盖表 55 条；未使用 0 条；校验失败 0 条

python3 - <<'PY'
import json
lib = json.load(open('app/src/main/assets/library/words.json', encoding='utf-8'))
for ch in '女绿率了薄呢罗只地佛':
    for w in lib['words']:
        if w['c'] == ch:
            print(ch, w['py'])
PY
# 期望：nǚ lǜ lǜ liǎo bó ní luó zhǐ dì fó
```

再确认没有 `v`、空格、数字声调：

```bash
grep -n '"py": "[^"]*[v0-9 ]' app/src/main/assets/library/words.json
# 期望：无输出
```

### 6.2 构建

沙箱没有 JDK / Android SDK，需要在用户本机执行：

```bash
# 先把 gradle wrapper 从 9.3.0 降到 8.11.1（AGP 8.7.3 支持 8.x）
# gradle/wrapper/gradle-wrapper.properties: distributionUrl=...gradle-8.11.1-bin.zip
./gradlew :app:assembleDebug
```

产物：`app/build/outputs/apk/debug/app-debug.apk`。本批没有新增音频资源，APK 体积应与 v1.11 基本一致。

### 6.3 真机回归（重点）

1. **拼音展示**：进入字卡，确认“女”显示 `n ǚ`、“绿/率”显示 `l ǜ`、“会”显示 `h uì`；收藏页同样带调。
2. **单字朗读**：翻到“会”，自动朗读应是“会，喝，威，会”一整段，中间没有明显断句；点大字喇叭只读“会”。
3. **拼读不含拉丁字母**：听“绿”应为“绿，勒，迂，绿”，不能听到 “lü” 或 “lu”。
4. **听音选字**：连续出题，确认“妈 / 马”不会同时出现在 4 个选项里（去调比较生效）。
5. **TTS 设置**：
   - 设置页能看到“朗读设置”，引擎默认显示“系统默认”；
   - 选择手机自带中文引擎后，试听有声音；切换到一个不支持中文的引擎，应自动退回能读中文的引擎，不能永久没声音；
   - 语速拖到 70 / 130、音调拖到 90 / 110，试听应有明显变化；
   - 退出设置再进入，滑杆位置保持。
6. **多音字**：
   - “常用写字”新增“姓名 / 单雄信”，加入字库后，“单”的拼音应显示 `shàn`；
   - 新增“籍贯 / 六安”，加入字库后，“六”的拼音应显示 `lù`；
   - 注意：字卡朗读“单”时系统 TTS 仍可能读 dān，这是系统引擎的单字限制，等预置音频 / SpeechRouter 解决。
7. **无语音包 / 无引擎**：在模拟器或一台没装中文语音包的手机上，点喇叭仍应弹出原有引导，不崩溃。
8. **后台停止**：朗读中按 Home 或返回，声音应停止。

### 6.4 预置音频样音（新增）

1. 解压 `docs/audio-samples.zip`，双击 `index.html`，逐条试听 43 条样音（M4A 优先），重点确认：目标字是否就是读出来的字、声调是否对、多音字借音是否可接受；表中 ASR 列标“待人工听”的 8 条务必听。
2. 装到真机后，点“会 / 女 / 绿 / 单（dān）”等已生成样音的字：应直接出声，不弹“安装中文语音包”。
3. 点“的 / 是”等没有样音的字：应自动回退系统 TTS。
4. 点“单”的自定义姓氏卡片（拼音 shàn）：应播 `5355__shan4.m4a`；如果只生成了 dān，则回退 TTS，不能播错读音。
5. 临时把 `assets/audio/manifest.json` 改名后重新安装：所有字都应回退 TTS，不能崩溃。

### 6.5 回归风险清单

- `WordPagerAdapter` 的 `TYPE_CHAR_SPELL` 是新增分支，重点看：自动朗读结束后高亮是否全部恢复、翻页是否停止上一页朗读、点词组喇叭是否仍逐字高亮。
- `TTSManager.reload()` 会重建引擎，重点看：切换引擎后立即点试听、连续快速切换引擎，不能崩溃或双声。
- `Settings.ttsRate/Pitch` 读写频繁，重点看：拖动滑杆后退出设置再进入，值是否保存。
- `Polyphones` 读 assets 失败时静默退回字库拼音，不能影响自定义字入库。

---

## 7. 已知限制（本批不解决）

1. **系统 TTS 无法强制单字多音字读音**：卡片读“单”仍可能是 dān；拼音已按姓氏显示 shàn。需要预置单字音频或按词音频。
2. **组词跨读音**：都 / 还 / 行 / 长 / 重 / 觉 / 角 / 血 / 率 / 勒 / 着，以及待确认的 干 / 处 / 卷，卡片只显示一个主读音，会有一个组词对不上。
3. **内置字被加进自定义资料**：只移动批次，不改已有拼音（例如“单”仍 dān）。
4. **音色 / 引擎差异**：不同 ROM 的 `getVoices()` 返回差异很大，自动选音色可能选不到理想音色；设置页可手动换引擎兜底。
5. **本批未编译**：沙箱无 JDK / SDK，所有 Java / XML 改动需要在用户本机 `assembleDebug` 验证；`words.json` 已用脚本和 Python 校验。

---

## 8. 下一步（等样音确认）

1. 试听 [docs/audio-samples/index.html](audio-samples/index.html)，确认音质、M4A / OGG 格式与命名；
2. 确认后运行 `python3 tools/generate_char_audio.py --resume` 批量生成 3500 字（命令与校验见 [docs/tts-audio-melotts.md](tts-audio-melotts.md)）；
3. 把字卡自动朗读、阅读页、听音选字、考试页迁移到 `SpeechRouter`；
4. 设置页“常用写字”每行加 🔊，验证自定义姓名 / 地名 / 住址的整词、整句朗读；
5. 再评估是否给组词、22 篇短文做预置音频。
