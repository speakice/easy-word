# 汉字读音与拼音声调改进 · 落地说明

> 仓库：`speakice/easy-word`（v1.11，纯离线 Android，Java + View）
> 范围：用户反馈「汉字读音不太准确」「希望拼音上加声调」，补充反馈「整体读字很生硬、不像标准普通话」
> 本轮结论：**不改仓库代码**，只输出排查结论与落地实现方案。
> 排查日期：2026-12-14

---

## 0. 结论摘要

两条反馈其实是三件事叠加：

1. **拼音数据本身是错的，而且全量没有声调。**
   - `words.json` 里 950 条 `py` **0 条带声调符号**，且 `ü` 被写成 `u`（女 `nu`、绿 `lu`、率 `lu`）。
   - 与仓库自带的有调拼音表 `pinyin.txt` 对比，**50/950（5.3%）读音不一致**：47 条是整个音节选错（如 无 `mo`、听 `yin`、校 `jiao`、薄 `bo`），3 条只是丢了 `ü`。
   - 这些错误不只是"显示错"，还会被「拼读」段直接念出来（如 无 → "摸，喔，mo"），所以**拼音声调与读音不准是同一个数据问题**。

2. **朗读完全依赖系统默认 TTS 引擎，且没有任何语速 / 音调 / 音色设置。**
   - `TTSManager` 初始化永远先绑系统默认引擎，失败才轮询其它引擎；不排序、不校验音色、不持久化选择。
   - 全仓库没有 `setSpeechRate` / `setPitch` / `setVoice` / `getVoices` 调用。
   - 同一 APK 在不同手机（Pico、eSpeak、厂商引擎、讯飞、Google）音质差异巨大，低质引擎听起来就是"生硬、不像普通话"。

3. **朗读方式本身放大问题。**
   - 学习卡片的核心是**单字成句**（读一个汉字），TTS 没有上下文，韵律、轻声、变调都发挥不出来；自动朗读还把一张卡拆成 5~7 个独立 utterance，段间停顿生硬。
   - 「拼读」段把拉丁字母 / 带调拼音直接交给中文 TTS：`spelling()` 生成 `hui，喝，威，hui`，中文引擎通常按英文字母逐个念或直接读错；加声调后会变成 `hǎo，喝，袄，hǎo`，更糟。
   - 多音字没有做任何消歧，TTS 读单字时按引擎自己的默认读音，可能和卡片上展示的拼音不一致。

**推荐路径（完全离线）：**

| 阶段 | 内容 | 包体变化 | 工作量 |
| --- | --- | --- | --- |
| v1.12（先做） | 修拼音数据 + 加声调；拼读去掉拉丁字母；TTS 选中文高质量本地音色、加语速/音调、引擎偏好与试听 | 0（APK 仍 19.2 MB） | 2~3 人日 |
| v1.13（主力） | 预置 950 字标准普通话音频（+声母/韵母 47 个音），单字与听音选字优先走音频，TTS 兜底 | +3~4 MB（APK ≈ 23 MB） | 3~4 人日 |
| v1.14（按需） | 再补 2840 组词、22 篇短文音频 | +9~17 MB | +2 人日 |
| 暂不做 | 内置离线神经 TTS（sherpa-onnx + VITS 等） | +40~70 MB（APK 60~90 MB） | 6~10 人日 |

优先做「950 字音频」而不是「内置神经 TTS」：单字朗读是当前最刺耳、也最影响教学正确性的场景，950 个字的音频只要 3~4 MB 就能 100% 锁定读音与音质；内置神经引擎包体翻 3 倍，且在老年机上首字延迟、内存、稳定性风险都高。

---

## 1. 现状勘查

### 1.1 读音链路

| 场景 | 入口 | 实际交给 TTS 的文本 | 代码位置 |
| --- | --- | --- | --- |
| 卡片自动朗读 | 翻页后 `startReading` → `buildSegments` → `playNext` | 依次：单字 → 拼读串 → 每个组词（`词组+的+字`）→ 例句 → 巧记 | `adapter/WordPagerAdapter.java:178-270` |
| 点范字 / 点卡片 | 首页 `HomeFragment.onWordTap` / 字表学习页 `StudyPagerActivity.onWordTap`（`CardActions` 类仍在，但当前只被构造、没有被调用） | 单个汉字 | `ui/HomeFragment.java:294-296`、`ui/StudyPagerActivity.java:141-143`、`ui/CardActions.java:28-30` |
| 点词组 / 例句 / 巧记的喇叭 | `speakLine` | 该行原文 | `adapter/WordPagerAdapter.java:575-614` |
| 字表里的喇叭 | `WordListActivity.onSpeak` | 单个汉字 | `WordListActivity.java:93-96` |
| 听音选字考试 | `speakCurrent` / 答完再读一次 | 单个汉字 | `ui/TestActivity.java:143-147、174` |
| 阅读页「朗读全文」 | `readAloud` | 整篇短文（一个 utterance） | `ui/ReadingActivity.java:61-87` |
| 拼音页 / 数字页 | `SequenceSpeaker` | 声母/韵母的汉字读音（玻、坡、摸…）、数字中文读法 | `utils/SequenceSpeaker.java:92-140`、`ui/PinyinActivity.java:64-99` |

`TTSManager` 的关键行为（`utils/TTSManager.java`）：

- 单例，全应用复用一个 `TextToSpeech`。
- 初始化顺序：**系统默认引擎**（`DEFAULT_ENGINE = ""`）→ 枚举到的其它引擎（`startInit` 133-143、`installedEngines` 239-260）。
- 每个引擎失败重试 1 次，再换下一个；全部失败给 `NO_ENGINE` / `NO_CHINESE`（`nextAttempt` 192-220）。
- 语言只设置 `Locale.SIMPLIFIED_CHINESE`，失败再试 `Locale.CHINESE`（`onInit` 171-183）。
- 音频属性 `USAGE_MEDIA` + `CONTENT_TYPE_SPEECH`（`applyAudioAttributes` 262-271）。
- **没有** `setSpeechRate`、`setPitch`、`setVoice`、`getVoices`、`isNetworkConnectionRequired` 相关逻辑；也没有引擎偏好。
- 未就绪时暂存文本，就绪后补读；点喇叭会弹缺语音包/缺引擎/音量为 0 的引导。

**拼音在读音链路里的角色**：只用于**显示**和**拼读文本**，**从不参与决定 TTS 读什么音**。TTS 直接读汉字，多音字完全交给引擎默认读音（`buildSegments` 238-270）。

### 1.2 拼音数据格式

| 文件 | 格式 | 覆盖 | 声调 | 用途 |
| --- | --- | --- | --- | --- |
| `assets/library/words.json` | 每条 `{c, py, g, w, r, u}`，`py` 为小写 ASCII 拼音 | 950 字 | **0/950 带声调**；无 `ü`（写成 `u`） | 字库回填数据库，卡片/收藏展示、拼读、听音选字干扰项过滤 |
| `assets/library/pinyin.txt` | 每行 `汉字\t拼音`，由 makemeahanzi `dictionary.txt` 生成（`tools/build_pinyin.py`） | 9533 字 | 99.6% 带声调；含 `ü` | 只给「用户自己添加的字」查拼音（`WordLibrary.pinyin`，`WordLibrary.java:187-191`） |

实测数据（本次排查脚本结果）：

- `words.json`：950 条，`py` 全部小写、无调、无 `ü`；去调后只有 **317 个不同音节**。
- `pinyin.txt`：9533 条，1235 个不同音节，带调比例 99.57%。
- 两者按「去调后是否相同」比较：**50 条不一致**（47 条音节错 + 3 条丢 `ü`）。完整清单见[附录 A](#附录-a读音不一致的-50-个字)。
- 例：
  - 无 `mo`（应 `wú`）、听 `yin`（应 `tīng`）、校 `jiao`（应 `xiào`）、薄 `bo`（应 `bó`）
  - 女 `nu`（应 `nǚ`）、绿 `lu`（应 `lǜ`）、率 `lu`（应 `lǜ`）
- 其中 **了、薄** 两个字连 `pinyin.txt` 的首选读音也不适合本 App 的组词（了：组词"不了/极了/算了"读 `liǎo`，`pinyin.txt` 给 `le`；薄：组词"薄弱/单薄/轻薄"读 `bó`，`pinyin.txt` 给 `báo`），必须单独 override。
- `Word.java:24` 注释写的是"拼音（含声调，如 jiā）"，与真实数据不符，说明设计意图本来是带调，生成环节丢了。

数据进入数据库的方式（`data/WordRepository.java:107-147`）：

- `WordViewModel.init()` 在**每个 ViewModel 实例首次调用时**执行 `seedLibrary`（实例内有 `seeded` 标志去重；`MainActivity` 启动即触发一次，各页面新建 ViewModel 时还会再触发）。
- 已有字的 `py/rhyme/words/usage` 不一致时执行 `updateLibraryContent`，**只刷新内容，不动学习/收藏记录，也不改批次**。
- 因此**改 `words.json` 即可让老用户升级后自动拿到新拼音，不需要数据库迁移**。
- 用户自己添加的字在 `WordViewModel.java:502` 用 `WordLibrary.pinyin()`（`pinyin.txt`）写入，本来就是带调的，和新数据一致。

### 1.3 拼音展示位置

| 页面 | 视图 | 当前展示 | 代码 |
| --- | --- | --- | --- |
| 学习卡片顶部 | `item_word_card.xml` → `textPinyin`，34sp，灰色 | `PinyinHelper.display(word.getPinyin())`，声母/韵母中间加空格：`hui → "h ui"` | `WordPagerAdapter.java:458-460` |
| 收藏页 | `item_favorite_word.xml` → `textFavoritePinyin`，18sp | `word.getPinyin()` 原样 | `adapter/FavoriteWordAdapter.java:76` |
| 字表 / 阅读 / 考试选项 | 无拼音 | — | — |
| 拼音页 | 声母 23 / 韵母 24 表 | 字母 + 读音汉字（玻/坡/摸…），本身没有声调概念 | `ui/PinyinActivity.java:64-66` |
| 布局占位文案 | `textPinyin` / `textFavoritePinyin` | 已经写成 `jiā` | `item_word_card.xml:27`、`item_favorite_word.xml:32` |

所以「拼音加声调」真正要覆盖的运行时展示点只有 **2 处**（卡片、收藏），其余靠数据自动生效。

---

## 2. 根因分析

### 2.1 数据错误（直接导致"读得不准"）

- **50 处拼音与标准读音不符**，其中大部分是把多音字的非教学读音当成了唯一读音（无 `mo`、听 `yin`、校 `jiao`、伯 `ba`、查 `zha`、派 `pa`、盖 `ge`、追 `dui` …）。
- **`ü` 丢失**：`nu/lu` 会显示成 `n u` / `l u`，拼读又读成"讷，乌"，完全不是 `nǚ/lǜ`。
- **全部没有声调**：卡片只显示 `jia`，用户自然觉得"拼音不完整"；拼读也因此没有任何声调信息。
- **`pinyin.txt` 的"首选读音"不等于教学读音**：了、薄、长、觉、血、率、角、都、还、行、重、着、勒等，单字教学读音要和组词统一，必须人工定。
- **组词本身跨读音**：如 长（市长 zhǎng / 长期 cháng）、重（重要 zhòng / 重新 chóng）、行（进行 xíng / 银行 háng）。这会让同一张卡上"拼音、组词、TTS"互相打架，是后续内容治理项。

### 2.2 引擎与音色不可控（"生硬、不像普通话"的主因）

- **默认引擎优先**：`startInit()` 无条件先绑系统默认引擎。很多 ROM 的默认引擎是 Pico/eSpeak 或厂商低质离线引擎，中文机械感很强。
- **没有引擎质量排序**：`installedEngines()` 按 PackageManager 返回顺序，谁先谁上；默认引擎不支持中文时，还会挨个去绑英文引擎、白白多等几轮（`nextAttempt` 192-220）。
- **没有音色选择**：不调用 `getVoices()` / `setVoice()`，用的是引擎的默认发音人；同一个引擎里可能装了更好的 zh-CN 本地音色却没用上。
- **没有语速/音调**：全仓库无 `setSpeechRate` / `setPitch`。对长辈教学，默认语速往往偏快；但更关键的是低质引擎本身。
- **没有用户选择**：App 里没有任何"朗读引擎/音色/语速"设置，用户无法自救。

### 2.3 朗读方式放大问题

- **单字成句**：核心场景读一个汉字，TTS 只能给"孤立音节"，语调平、停顿怪，多音字还容易选错。
- **逐段合成**：自动朗读把「字 / 拼读 / 3 个组词 / 例句 / 巧记」拆成 5~7 个独立 utterance，每段都要重新起停，段间有 100~300ms 机械停顿。
- **拉丁字母进中文 TTS**：`PinyinHelper.spelling()` 返回 `hui，喝，威，hui`；中文引擎读 `hui` 通常按英文字母念，或读成奇怪的音。加声调后 `hǎo` 更不可能读对。
- **多音字无消歧**：`buildSegments` 对单字段没有任何读音提示；组词段虽然有 `词组+的+字` 的上下文，但单字段仍然由引擎自由发挥。

### 2.4 没有音频资产

- 没有网络权限（`AndroidManifest.xml` 只有 VIBRATE / 旧版写存储），也没有任何预置音频，读音质量 100% 取决于用户手机装了什么引擎。

---

## 3. 读音质量方案对比（完全离线）

> 体积假设：AAC-LC 32 kbps 单声道 24 kHz，单字平均 0.8 s（含 120 ms 静音）≈ 3.2 KB/字；组词平均 0.7 s ≈ 2.8 KB/条；短文按 4 字/秒估算。当前 v1.11 APK 为 **19.2 MB**（`README.md:23`）。

| 方案 | 做法 | APK 增量 | 授权 | 工作量 | 效果 | 风险 / 代价 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **A. 参数与选型**（必做） | 引擎按已知优质顺序排序（默认引擎优先，失败再按排序轮询），绑定后用 `setLanguage` 校验中文；`getVoices()` 里选 zh-CN、本地（`isNetworkConnectionRequired=false`）、高质量音色；`setSpeechRate(0.9)`、`setPitch(1.0)`；设置页可选引擎/语速 + 试听 | 0 | 无 | 1.5~2 人日 | 中：同一台手机上明显更自然；差引擎依旧差 | 设置项增加适老化负担；引擎能力参差 | **v1.12 做**，是基线不是终点 |
| **B. 预置 950 字音频**（主力） | 构建期用标准普通话合成/录制 950 个单字（可加 23 声母 + 24 韵母音），运行时优先播放，缺失/失败回退 TTS | **+3~4 MB**（APK ≈ 23 MB） | 见 3.1 | 3~4 人日 | 高：单字音质与读音 100% 可控，听音选字也受益 | 与词组/例句的 TTS 音色不一致；950 个文件需抽检 | **v1.13 推荐** |
| **B2. 再补组词 + 短文** | 2840 个组词 + 22 篇短文（994 字）预置 | 组词 +8~17 MB；短文 +1 MB | 同上 | +2 人日 | 高：全链路统一音色 | APK 约 31~40 MB；安装包接近翻倍 | 视 B 的反馈再上 |
| **C. 内置离线神经 TTS** | sherpa-onnx（Apache-2.0）AAR + 中文 VITS/Matcha 模型（int8） | **+40~70 MB**（APK 60~90 MB） | 工具链 Apache-2.0；模型许可逐个确认 | 6~10 人日 | 很高：任意文本统一音色、可调语速 | 老年机 CPU 弱，首字延迟 0.5~2 s；内存 100~200 MB；ABI/模型打包/崩溃兜底复杂 | **暂不做**，除非要求"所有文本统一音色" |
| **D. 引导安装第三方引擎** | 检测并引导用户装讯飞/Google 语音服务，或跳到系统 TTS 设置 | 0 | 用户自行安装 | 0.5 人日 | 不确定：取决于用户能否装、是否下离线语音包 | 长辈操作门槛高；很多设备装不了；不属于"App 自身可交付质量" | 只作为兜底提示保留 |

**推荐组合：A + B。** A 解决"引擎选错/参数不对"，B 解决"单字音质与多音字读法不可控"。C 的成本与老年机体验不匹配；D 不可控。

### 3.1 音频音源与授权

| 音源 | 质量 | 授权要点 | 一次性成本 | 建议 |
| --- | --- | --- | --- | --- |
| 真人录音（普通话一级甲等） | 最好，最亲切，适合长辈 | 签录音授权，版权最清晰 | 950 字 + 47 音，1~2 小时棚录 + 剪辑，数千元 | 预算允许时**首选** |
| 云 TTS 一次性合成（Azure / Google Cloud） | 很好，统一 | 合成音频嵌入 App 一般被服务条款允许，但禁止做声纹/竞品用途；**发布前核对最新条款并留存记录** | 约 1000 次请求，< ¥10 | 性价比最高 |
| 开源神经 TTS 本地合成（VITS/Piper/Matcha） | 好 | 工具链 Apache-2.0，模型许可（CC-BY-4.0 / Apache-2.0 等）逐个确认 | 构建机算力 | 不想依赖云服务时选 |
| 非官方在线朗读接口 | 好 | 条款与稳定性风险，**不建议商用分发** | — | 不用 |

关键做法：合成单字音频时用 **SSML 音素标签强制读音**（Azure `alphabet="sapi"`、Google `alphabet="cmn-pinyin"`），例如 `ph="wu2"`、`ph="nü3"`，确保音频与修正后的拼音一致，避免云 TTS 自己又选错多音字。生成脚本从 `words.json` 的 `py` 直接取音素，天然和展示一致。

### 3.2 为什么优先"950 字音频"而不是"内置神经引擎"

- 单字朗读是当前最刺耳、也最影响教学正确性的场景（听音选字整场考试都靠它）。
- 950 字音频 3~4 MB 就能 100% 覆盖核心场景；神经引擎要 40~70 MB，且老年机 CPU 合成延迟明显。
- 音频天然离线、稳定、不依赖引擎安装；神经引擎还要处理 ABI、模型解压、内存、崩溃兜底。
- 词组和例句是 2~3 字以上的上下文，系统 TTS 的韵律问题小得多，参数优化后通常可接受；真正不行再按 B2 补。

---

## 4. 拼音声调方案

### 4.1 结论：改数据，不做运行时转换

- 现有 `words.json` 是**纯无调拼音**，没有任何声调数字（如 `hao3`），运行时**无法可靠反推**声调，所以"运行时把数字转符号"这条路在当前数据上不成立。
- 虽然可以运行时用 `pinyin.txt` 按字查带调拼音，但这会绕过数据库中的拼音字段、破坏多音字人工选择，且让"展示拼音"和"数据库拼音"出现两套来源，后续维护更乱。
- 正确做法：**在生成阶段把 `words.json` 的 `py` 改成带声调（含 `ü`）的标准拼音**，一次修好数据；运行时展示代码基本不用改。

### 4.2 数据生成流程

1. 新增 `tools/pinyin_overrides.tsv`：`字<TAB>读音<TAB>理由`，收录附录 A 的 50 条 + 需要按组词定的多音字（了 `liǎo`、薄 `bó`、长/都/还/行/重/觉/角/血/率/勒/着 等，最终以产品确认为准）。
2. 新增 `tools/build_word_pinyin.py`（Python 3 标准库）：
   - 读 `app/src/main/assets/library/pinyin.txt` 作为基础读音（带调、带 `ü`）；
   - 读 `tools/pinyin_overrides.tsv` 覆盖；
   - 只改写 `words.json` 的 `py` 字段（保持 950 条顺序、`c/g/w/r/u` 不变），校验：小写、单音节、只含 `a-z` + `ü` + 声调符号、无空格；
   - 输出 `report`：与旧值逐条 diff（字、旧、新、是否来自 override），方便人工复核。
3. 生成后跑一次自检：
   - 50 处修正全部落盘；其余字按 `pinyin.txt` 带调，轻声（`de`、`le`、`me` 等）允许无调；
   - 不含 `v`；含 `ü` 的字（女、绿、率）必须是 `ǚ/ǜ`；
   - 与 `pinyin.txt` 的差异必须全部能在 overrides 里找到理由。
4. 数据来源与许可写进 `assets/library/SOURCES.txt`（`pinyin.txt` 来自 makemeahanzi，沿用现有说明）。

> 不建议直接把 `pinyin.txt` 整体复制进 `words.json`：`pinyin.txt` 是"首选读音"，了/薄/长/重等仍会错。必须有 override 这一层人工决策。

### 4.3 覆盖所有展示位置

| 位置 | 改动后效果 | 是否改代码 |
| --- | --- | --- |
| 学习卡片 `textPinyin`（34sp） | 现在 `jia` / `h ui` / `n u` → 之后 `jiā` / `h uì` / `n ǚ` | 否（`PinyinHelper.display` 已用 `plain()` 去调判声母，输出保留原字符） |
| 收藏页 `textFavoritePinyin`（18sp） | `jia` → `jiā`，`nu` → `nǚ` | 否（直接 `getPinyin()`） |
| 用户自建字（`WordLibrary.pinyin`） | 原本就来自 `pinyin.txt`，已是带调 | 否 |
| 听音选字干扰项（`TestQuestion.sameReading`） | 数据带调后会变成"同音节不同调算不同读音"，可能把 妈/马 放进同一题 | **是**，见 4.4 |
| 拼音页声母/韵母表 | 不变（本来就不带调） | 否 |
| 布局占位文案 | 已经是 `jiā` | 否 |

### 4.4 必须同步处理的 3 个代码点

1. **拼读不能再读拉丁字母**（`PinyinHelper.spelling` 164-184 + `WordPagerAdapter.buildSegments` 245）：
   - 现在：`会 → "hui，喝，威，hui"`
   - 改后：只念汉字提示，如 `会 → "会，喝，威，会"`；整音节用"这个字本身"来读，声母/韵母仍用汉字（玻/坡/摸…）。
   - 这样既去掉拉丁字母，也为 B 阶段"整音节直接播预置音频"留好接口。
   - 建议新签名 `spelling(String pinyin, String ch)`（需要知道对应的字），调用点同步修改。
2. **`TestQuestion.sameReading` 去调比较**（`TestQuestion.java:83-87`）：
   - 把 `PinyinHelper.plain()` 提升为 public（如 `stripTone()`），比较时双方去调。
   - 保持现有语义：同音节不同调仍视为"读音相同"，不作为干扰项。理由：听音选字考的是"听音辨字"，引擎/音频对声调的区分度不一致，放 妈/马 同题会让老人觉得题目有问题。
   - 若产品希望考声调，可在后续单独做"声调题"，不要混进现有听音选字。
3. **`PinyinHelper.display` 的兼容性验证**（100-111）：
   - `plain()` 已把 `āáǎà…` 映射到 `a/o/e/i/u/v`，`display("hǎo") → "h ǎo"`、`display("lǜ") → "l ǜ"`，逻辑无需改；
   - 需要真机确认 34sp 下 `zh ǎng`、`ch uāng` 不换行、不被裁切；如过宽，优先减小声母/韵母之间的空格（不要降字号，保持适老化）。

### 4.5 数据库与升级

- **不需要 Room schema 迁移**：`Word.pinyin` 字段类型不变，仍是 `TEXT`。
- `seedLibrary` 会把数据库中的 `py` 与 `words.json` 比对，不一致时 `updateLibraryContent`（`WordRepository.java:130-139`）；老用户升级后打开 App 即自动刷新为带调拼音。
- 收藏、学习记录、批次、权重都不动；`WordDiffCallback` 已把 `pinyin` 纳入比较，列表会正常刷新。
- 用户自己添加的字（`category="我的资料"`）不会被 `seedLibrary` 覆盖（它只遍历 950 字库），其拼音本来就是带调的。

---

## 5. 具体改动清单

### 阶段 v1.12：数据 + 声调 + TTS 参数（不改包体）

| # | 文件 | 方法/位置 | 改动 | 数据再生成 |
| --- | --- | --- | --- | --- |
| 1 | `tools/pinyin_overrides.tsv`（新增） | — | 50 条修正 + 多音字教学读音（字、读音、理由） | — |
| 2 | `tools/build_word_pinyin.py`（新增） | — | 用 `pinyin.txt` + overrides 重写 `words.json` 的 `py`，输出 diff 报告与自检 | 是 |
| 3 | `app/src/main/assets/library/words.json` | `py` 字段（950 条） | 改为带调、带 `ü` 的标准拼音 | 由脚本生成 |
| 4 | `utils/PinyinHelper.java` | `plain()` → `stripTone()`（public）；`spelling(String, String)` | 拼读只输出汉字提示；提供去调工具给考试用 | — |
| 5 | `adapter/WordPagerAdapter.java` | `buildSegments` 245 | 调用新 `spelling(pinyin, ch)`；拼读段 say 不再含拉丁字母 | — |
| 6 | `data/TestQuestion.java` | `sameReading` 83-87 | 用 `stripTone()` 比较，保持干扰项语义 | — |
| 7 | `utils/TTSManager.java` | `startInit` / `onInit` / `speakNow` | 引擎按已知优质顺序排序尝试，绑定后用 `setLanguage` 校验中文；`getVoices()` 选 zh-CN 本地高质量音色；`setSpeechRate`/`setPitch` 从设置读取；支持 `setPreferredEngine()` 并持久化 | — |
| 8 | `utils/Settings.java` | 新增 key | `tts_engine`、`speech_rate`、`speech_pitch`（默认 `""` / `0.9` / `1.0`） | — |
| 9 | `ui/SettingsActivity.java` + `res/layout/activity_settings.xml` | 新增"朗读"分组 | 引擎选择（仅列支持中文的已装引擎）、语速（慢/标准）、试听按钮；默认值保证不选也照常工作 | — |
| 10 | `utils/TtsGuide.java` / `strings.xml` | 文案 | 增加"声音不自然？去系统设置换一个中文语音引擎"的引导入口（可选） | — |
| 11 | `README.md` | 更新日志 | 记录数据修正与朗读优化 | — |

阶段 v1.12 验收：卡片/收藏显示带调拼音；50 个字读音与组词一致；拼读不再出现拉丁字母；三台不同引擎手机试听主观改善。

### 阶段 v1.13：预置 950 字标准普通话音频

| # | 文件 | 改动 | 说明 |
| --- | --- | --- | --- |
| 1 | `tools/build_char_audio.py`（新增） | 从 `words.json` 取 950 字 + `py`，用 SSML 音素强制读音，生成音频 | 支持三种后端：真人录音清单 / 云 TTS / 本地开源 TTS；输出 `audio/chars/<Unicode>.m4a` |
| 2 | `app/src/main/assets/audio/chars/*.m4a`（新增） | 950 个单字音频 + 23 声母 + 24 韵母音（可复用现有汉字读音） | 命名用码点（如 `5BB6.m4a`），避免路径编码问题 |
| 3 | `app/src/main/assets/audio/SOURCES.txt`（新增） | 音源、发音人、许可、生成日期 | 发布合规 |
| 4 | `utils/CharAudio.java`（新增） | 单例 MediaPlayer：`play(char, onDone)`、`stop()`、`release()`；文件缺失/解码失败回退 `TTSManager.speak(char)` | 复用同一个 MediaPlayer，避免每次 create/release 的延迟与爆音 |
| 5 | `utils/TTSManager.java` | 不新增单字接口 | 由 UI 调用 `CharAudio`，TTSManager 只负责 TTS 兜底，保持单一职责 | — |
| 6 | `ui/HomeFragment.java`、`ui/StudyPagerActivity.java`、`ui/TestActivity.java`、`WordListActivity.java`（以及目前未被调用的 `ui/CardActions.java`） | 点字/播放按钮/考试读题 → `CharAudio.play()`，失败回退 TTS | 覆盖所有"读单字"入口 |
| 7 | `adapter/WordPagerAdapter.java` | `Segment` 增加"音频段"标记；`playNext` 支持"先播音频、再 TTS"的混合序列；拼读的整音节用字音频，声母/韵母用 TTS 汉字提示 | 保留现有逐段高亮逻辑 |
| 8 | `app/build.gradle` | 可选：`androidResources { noCompress += 'm4a' }` | `.m4a` 本身已压缩，通常不需要；确认打包后未二次压缩即可 |

阶段 v1.13 验收：断网、装任意引擎/无中文语音包的手机上，单字与考试读题仍为标准普通话；删掉某个音频文件能自动回退 TTS；APK ≤ 24 MB。

### 阶段 v1.14（按需）

- 同一脚本生成 2840 个组词音频、22 篇短文音频；`Segment` 优先音频；TTS 退为兜底。
- APK 预计 31~40 MB；若嫌大，可只补第 1~3 批（300 字）对应组词，控制 +3~5 MB。

### 代码示意（非本轮提交）

`TTSManager` 选音色/语速：

```java
// onInit() 里 setLanguage 成功后
Voice best = null;
int bestScore = -1;
Set<Voice> voices = tts.getVoices();          // 可能为 null，需判空
if (voices != null) {
    for (Voice v : voices) {
        if (!"zh".equals(v.getLocale().getLanguage())) continue;
        if (v.isNetworkConnectionRequired()) continue;       // 离线优先
        if (v.getFeatures().contains("notInstalled")) continue;
        int score = ("CN".equals(v.getLocale().getCountry()) ? 4 : 0)
                + (v.getQuality() >= Voice.QUALITY_HIGH ? 2 : 0);
        if (score > bestScore) { bestScore = score; best = v; }
    }
}
if (best != null) tts.setVoice(best);
tts.setSpeechRate(Settings.speechRate(appContext));   // 默认 0.9
tts.setPitch(Settings.speechPitch(appContext));       // 默认 1.0
```

拼读改为纯汉字提示：

```java
/** 拼读：整音节用字本身，声母/韵母用汉字读音，最后再读一遍字。 */
public static String spelling(String pinyin, String ch) {
    // 例：好 hǎo → "好，喝，袄，好"
    ...
}
```

单字音频播放：

```java
public final class CharAudio {
    /** 播放该字的预置音频；没有文件或解码失败时回退 TTS。 */
    public void play(String ch, Runnable onDone) { ... }
}
```

---

## 6. 风险与回归点

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 拼音数据改错 | 卡片显示/拼读/考试干扰项全受影响 | 脚本自检 + 附录 A 全量人工复核 + 抽检 50 字 |
| 带调拼音变宽 | 34sp 卡片上 `zh ǎng` 可能换行/裁切 | 真机看 320/360/411dp 三档；必要时只缩小声母/韵母间距，不降字号 |
| 听音选字变难 | 同音节不同调可能同题 | `sameReading` 去调比较，保持现状 |
| 音频与 TTS 音色不一致 | 单字是 A 音色，词组/例句是 B 音色，听感割裂 | 选与常见系统引擎接近的音色；或按 B2 补齐组词/短文；至少在设置页提供"统一用系统朗读"开关 |
| 音频文件缺失/损坏 | 点字没声 | `CharAudio` 捕获异常并回退 TTS；启动时抽查 1 个文件 |
| 音频播放延迟 | 点字后 50~150ms 才出声 | 复用 MediaPlayer；预取下一个字（可选） |
| 包体增大 | 19.2 → 23 MB | 音频 32kbps 单声道；不放进 `res/raw` 避免重复；发布说明里写清 |
| 引擎偏好选错 | 用户选了不支持中文的引擎 | 设置页只列绑定后 `isLanguageAvailable(zh)` 通过的引擎；选后试听 |
| 老用户升级 | 担心学习记录丢失 | `seedLibrary` 只更新内容字段；升级测试覆盖 v1.11 → 新版覆盖安装 |
| `pinyin.txt` 本身有 1 条异常（`ḿ`） | 自定义字可能显示异常 | 与 950 字无关；后续可清理 `build_pinyin.py` 的异常值 |

**必须回归的既有行为**：自动朗读逐段高亮、拼读时拼音变红、点范字先 `stopReading` 只读一个字、退后台停止朗读、OPPO/vivo 无引擎/无中文包引导、媒体音量 0 提示、阅读页 `onRangeStart` 逐字高亮、切页/切 Tab 的朗读停止。

---

## 7. 真机验证步骤

### 7.1 构建

1. 环境：JDK 17 + Android SDK 34（`compileSdk 34 / minSdk 24 / AGP 8.7.3`）。
2. **先处理 wrapper**：`gradle/wrapper/gradle-wrapper.properties` 声明的 `gradle-9.3.0` 与 AGP 8.7.3 不兼容，先降到 8.9~8.11（或升级 AGP），否则首次构建会失败。
3. `./gradlew :app:assembleDebug`，产物 `app/build/outputs/apk/debug/app-debug.apk`。
4. 记录 APK 体积（v1.12 应仍约 19.2 MB；v1.13 应 ≤ 24 MB）。

### 7.2 数据与拼音

1. 跑 `python3 tools/build_word_pinyin.py --check`：确认 50 处修正全部生效、不含 `v`、0 处无法解释的差异。
2. 逐字核对附录 A 的 50 个字：卡片拼音、拼读提示、组词读音三者一致；重点看 无 wú、女 nǚ、绿 lǜ、薄 bó、了 liǎo、校 xiào、率 lǜ。
3. 打开收藏页：拼音带调、不裁切；`nǚ / lǜ` 显示正确。
4. 设置里添加一个自定义字（如姓名里的生僻字）：拼音仍带调（来自 `pinyin.txt`）。
5. 覆盖安装 v1.11 → 新版：已学/收藏/批次不变，拼音自动刷新。

### 7.3 朗读

至少 3 台设备/引擎（Google 语音服务、讯飞、OPPO/vivo 自带）各听一遍：

1. 点范字：单字读音正确、无英文/字母音。
2. 自动朗读整卡：字 → 拼读（只有汉字，无 `hui/hǎo` 拉丁串）→ 3 个组词 → 例句 → 巧记；高亮跟随正常，段间无明显长停顿。
3. 点组词/例句/巧记喇叭：读该行，逐字高亮正常。
4. 听音选字：连续 20 题，读音清晰；确认同一题不会同时出现 妈/马（去调比较生效）。
5. 阅读页：整篇朗读 + 高亮；中途返回/退后台立即停止。
6. 异常路径：卸载中文语音包 → 出现引导；媒体音量 0 → 出现提示；引擎被系统限制 → 不崩溃。
7. 蓝牙耳机/外放各试一次；调节系统媒体音量时 App 内朗读音量跟随正常。

### 7.4 阶段 v1.13 音频专项

1. 飞行模式 + 删除中文语音包：单字、考试读题仍有标准普通话（走音频）。
2. 临时改名一个音频文件（如 `5BB6.m4a` → `.bak`）：点该字应回退 TTS，不崩溃、不静默。
3. 连续快速点 20 个字：无爆音、无叠加、无 ANR；MediaPlayer 正确释放。
4. 自动朗读混合序列：字音频 → 拼读 TTS → 组词 TTS 的衔接自然，不出现"上一条没停就下一条"。
5. 安装体积、首次启动时间、内存（`adb shell dumpsys meminfo`）对比 v1.12。

### 7.5 验收指标

- 拼音：950 字抽检 100 字，读音/声调/`ü` 正确率 100%；50 处历史错误全部修正。
- 拼读：所有 TTS 文本中不再出现拉丁字母。
- 音频：950/950 覆盖；单字首响 < 200 ms（中端机）。
- 包体：v1.12 ≤ 19.5 MB；v1.13 ≤ 24 MB。
- 回归：第 6 节列出的既有行为全部通过。

---

## 附录 A：读音不一致的 50 个字

> 「现有 py」= `words.json` 当前值；「建议」= 本次推荐的教学读音（`长/都/还/行/重/觉/角/血/率/勒/着` 等组词跨读音的字，需产品最终确认；确认后可同步调整组词，使三个组词同一读音）。

| 字 | 现有 py | 建议 | 组词 | 说明 |
| --- | --- | --- | --- | --- |
| 了 | `liao` | `liǎo` | 不了/极了/算了 | 组词均读 liǎo；`pinyin.txt` 给 le（轻声），需覆盖 |
| 着 | `zhao` | `zhe` | 有着/活着/着手 | 「有着/活着」读 zhe，「着手」读 zhuó，组词跨读音 |
| 都 | `du` | `dōu` | 首都/全都/建都 | 「全都」dōu，「首都/建都」dū，组词跨读音 |
| 还 | `huan` | `hái` | 还有/还好/还给 | 「还有/还好」hái，「还给」huán，组词跨读音 |
| 无 | `mo` | `wú` | 无法/无人/无数 | 原值是明显错误（疑取到「毋」的音） |
| 女 | `nu` | `nǚ` | 女人/女儿/女孩 | 原值丢掉了 ü（nu → nǚ） |
| 行 | `hang` | `xíng` | 进行/银行/行为 | 「进行/行为」xíng，「银行」háng，组词跨读音 |
| 长 | `chang` | `zhǎng` | 市长/增长/长期 | 「市长/增长」zhǎng，「长期」cháng，组词跨读音，建议产品定 |
| 重 | `chong` | `zhòng` | 重要/重新/重大 | 「重要/重大」zhòng，「重新」chóng，组词跨读音 |
| 听 | `yin` | `tīng` | 听到/听说/听见 | 原值错误 |
| 觉 | `jiao` | `jué` | 觉得/感觉/睡觉 | 「觉得/感觉」jué，「睡觉」jiào，组词跨读音 |
| 万 | `mo` | `wàn` | 千万/百万/万一 | 原值错误 |
| 解 | `xie` | `jiě` | 解决/理解/解释 | 原值是「解送」的音 |
| 提 | `di` | `tí` | 提供/提出/提高 | 原值是「提防」的音 |
| 曾 | `zeng` | `céng` | 曾经/不曾/未曾 | 原值是姓氏音 |
| 离 | `chi` | `lí` | 离开/离婚/距离 | 原值错误 |
| 约 | `yao` | `yuē` | 大约/条约/节约 | 原值是「约一斤」的口语音 |
| 读 | `dou` | `dú` | 读书/阅读/读者 | 原值是「句读」的音 |
| 适 | `kuo` | `shì` | 适合/适应/合适 | 原值是「南宫适」人名音 |
| 底 | `de` | `dǐ` | 到底/底下/年底 | 原值是「的」的轻声误配 |
| 校 | `jiao` | `xiào` | 学校/校长/校名 | 原值是「校对」的音；组词均为 xiào |
| 若 | `re` | `ruò` | 若干/恍若/自若 | 原值是「般若」的音 |
| 角 | `jue` | `jiǎo` | 角色/角度/三角 | 「角度/三角」jiǎo，「角色」jué，组词跨读音 |
| 尺 | `che` | `chǐ` | 尺寸/尺度/英尺 | 原值是工尺谱音 |
| 番 | `pan` | `fān` | 轮番/翻番/番茄 | 原值是地名「番禺」音 |
| 区 | `ou` | `qū` | 地区/区别/社区 | 原值是姓氏音 |
| 转 | `zhuai` | `zhuǎn` | 转移/转变/转化 | 原值是方言音 |
| 单 | `shan` | `dān` | 简单/名单/单词 | 原值是「单县/单于」音 |
| 血 | `xie` | `xuè` | 流血/血压/出血 | 「血压/出血」xuè；「流血」口语可读 xiě，组词跨读音 |
| 落 | `la` | `luò` | 落后/落下/部落 | 原值是「丢三落四」的口语音 |
| 广 | `yan` | `guǎng` | 广场/广告/广泛 | 原值是古音/人名音 |
| 鸟 | `diao` | `niǎo` | 鸟类/鸟儿/花鸟 | 原值是旧读 |
| 强 | `jiang` | `qiáng` | 强烈/强大/强调 | 原值是「倔强」的音 |
| 绿 | `lu` | `lǜ` | 绿色/常绿/绿豆 | 原值丢掉了 ü（lu → lǜ） |
| 奇 | `ji` | `qí` | 奇怪/好奇/奇特 | 原值是「奇数」的音 |
| 足 | `ju` | `zú` | 不足/足球/满足 | 原值是古音 |
| 叶 | `xie` | `yè` | 茶叶/树叶/落叶 | 原值是「叶韵」的音 |
| 雀 | `qiao` | `què` | 麻雀/鸟雀/雀斑 | 原值是「雀子」的口语音 |
| 伯 | `ba` | `bó` | 伯伯/大伯/伯父 | 原值是「大伯子」的口语音 |
| 查 | `zha` | `chá` | 调查/检查/查看 | 原值是姓氏音 |
| 价 | `jie` | `jià` | 价格/价值/代价 | 原值是旧读 |
| 藏 | `zang` | `cáng` | 收藏/隐藏/藏身 | 原值是「宝藏」的音；组词均为 cáng |
| 摩 | `ma` | `mó` | 按摩/观摩/摩擦 | 原值是「摩挲」的音 |
| 追 | `dui` | `zhuī` | 追求/追加/追问 | 原值是旧读 |
| 派 | `pa` | `pài` | 派对/派出/学派 | 原值是「派司」的音 |
| 率 | `lu` | `lǜ` | 率领/利率/功率 | 「利率/功率」lǜ，「率领」shuài，组词跨读音；原值还丢了 ü |
| 勒 | `le` | `lēi` | 勒紧/勒令 | 「勒紧」lēi，「勒令」lè，组词跨读音 |
| 称 | `chen` | `chēng` | 称为/又称/名称 | 原值是「对称」的音 |
| 盖 | `ge` | `gài` | 覆盖/掩盖/涵盖 | 原值是姓氏音 |
| 薄 | `bo` | `bó` | 薄弱/单薄/轻薄 | 组词均读 bó；`pinyin.txt` 给 báo，需覆盖 |

> 统计口径：按 `PinyinHelper.plain()` 的去调规则比较，47 条音节不同 + 3 条仅 `ü` 不同 = 50 条。

## 附录 B：音频体积测算

| 内容 | 数量 | 单条时长假设 | 32 kbps 体积 | 备注 |
| --- | --- | --- | --- | --- |
| 单字 | 950 | 0.8 s（含静音） | ≈ 3.0 MB | 核心场景，优先做 |
| 声母 + 韵母音 | 47 | 0.8 s | ≈ 0.15 MB | 可与单字同批录制 |
| 组词 | 2840 | 0.7 s | ≈ 8 MB | 按需；也可只做前 3 批 |
| 短文 | 22（994 字） | 4 字/秒 | ≈ 1 MB | 按需 |
| 合计（全量） | — | — | ≈ 12~21 MB | APK 19.2 → ≈ 31~40 MB |
| 仅单字 + 音素 | — | — | ≈ 3.2 MB | APK 19.2 → ≈ 23 MB |

编码建议：AAC-LC 32 kbps / 单声道 / 22.05 或 24 kHz（兼容性最好）；Opus 24 kbps 可再省 30%，但个别老机型/容器的兼容性需要验证，不作为首选。

## 附录 C：相关文件索引

- 朗读：`app/src/main/java/com/easyword/learn/utils/TTSManager.java`、`TtsGuide.java`、`SequenceSpeaker.java`
- 卡片与分页：`adapter/WordPagerAdapter.java`（`buildSegments`、`playNext`、`onBindViewHolder`）
- 拼音工具：`utils/PinyinHelper.java`
- 字库与回填：`utils/WordLibrary.java`、`data/WordRepository.java`、`data/WordDao.java`
- 展示：`res/layout/item_word_card.xml`、`res/layout/item_favorite_word.xml`、`adapter/FavoriteWordAdapter.java`
- 数据：`app/src/main/assets/library/words.json`、`pinyin.txt`、`passages.json`、`SOURCES.txt`
- 脚本：`tools/build_library.py`、`tools/build_pinyin.py`、`tools/fetch_strokes.py`
- 构建：`app/build.gradle`（`versionName 1.11`、`minSdk 24`、`compileSdk 34`）、`gradle/wrapper/gradle-wrapper.properties`

> 本轮未修改任何仓库代码，仅新增本文档。
