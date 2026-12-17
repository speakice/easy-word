# 汉字读音与拼音声调改进 · 落地说明

> 仓库：`speakice/easy-word`（v1.11，纯离线 Android，Java + View）
> 范围：用户反馈「汉字读音不太准确」「希望拼音上加声调」，补充反馈「整体读字很生硬、不像标准普通话」「自定义单字/词组/整句都需要实时发音」
> 本轮结论：**不改仓库代码**，只输出排查结论与落地实现方案。
> 排查/更新：2026-12-14 初版；2026-12-16 补充自定义文本实时朗读前提、3500 字覆盖测算与混合架构。

---

## 0. 结论摘要

两条反馈加上自定义文本前提，实际是四件事叠加：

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

4. **自定义文本目前只被拆成单字，词组/整句没有整体朗读。**
   - 设置页「我的资料」保存的是任意文本（每条内容当前上限 30 字），但 `addCustomChars` 只提取汉字逐个加进字库；词组/整句被塞进 `words` 字段，朗读时变成「整句 + 的 + 字」。
   - 这印证了本次前提：预置音频无法覆盖任意自定义文本，**必须保留运行时 TTS 能力**。

**推荐路径（完全离线）：**

| 阶段 | 内容 | 包体变化 | 工作量 |
| --- | --- | --- | --- |
| v1.12（先做） | 修拼音数据 + 加声调；拼读去掉拉丁字母；TTS 选中文高质量本地音色、加语速/音调、引擎偏好与试听 | 0（APK 仍 19.2 MB） | 2~3 人日 |
| v1.13（主力） | 预置 **3500 常用字**单字音频（含现有 950），内置单字与自定义单字都优先命中 | +8~9 MB（APK ≈31 MB） | 4~5 人日 |
| v1.14（按需） | 再补 2840 组词、22 篇短文音频 | +9~17 MB（APK 39~49 MB） | +2 人日 |
| v1.15（新增） | 自定义文本朗读入口 + `SpeechRouter`：单字走预置，词组/整句走系统 TTS | 0 | 3~5 人日 |
| 条件方案 | 内置神经 TTS（默认不进包；仅当"自定义文本也必须统一音色"且 PoC 达标） | +60~200 MB（APK 80~220 MB） | 9~13 人日 |

优先做「预置字音频 + 系统 TTS 兜底」的混合架构：内置内容靠 3500 字音频锁定质量，自定义词组/整句靠系统 TTS 覆盖任意文本；内置神经 TTS 只在"必须统一音色"时才考虑，且要先过 3.3 的门槛测试。神经 TTS 也可以在构建期用来生成预置音频，不必塞进 App。

**给决策者的 4 条结论**

1. **现状**：自定义文本只被拆成单字加进字库，词组/整句没有整体朗读入口（1.4）。
2. **推荐架构**：H3 混合——3500 字预置 + 内置内容预置 + 自定义词组/整句系统 TTS + 高端设备可选神经（3.4.8）。
3. **3500 覆盖**：内置短文 92.5%→100%、组词 91.0%→99.8%、自定义单字约 99.5%；但自定义词组/整句的预置覆盖仍是 0%，必须实时 TTS（3.4.5）。
4. **全量神经 TTS**：只有在"自定义文本也必须统一音色"且目标机型通过 PoC（首响 ≤800 ms、RTF ≤0.3、内存 ≤250 MB）时才成立；否则默认不进包（3.3、3.4.4）。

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

### 1.4 自定义文字：现有实现与朗读方式

> 这是本次新增的关键前提：自定义内容不只有单字，还有词组和整句/短文。先确认仓库现状。

**入口与存储**

- 设置页「我的资料」：`SettingsActivity` 维护若干「名称 + 内容」行，预置项为 姓名 / 性别 / 籍贯 / 住址 / 单位 / 电话（`CustomText.PRESETS`，`CustomText.java:30`）。
- 输入限制：名称 `maxLength=8`、内容 `maxLength=30`，都是单行 `EditText`（`item_custom_text.xml:19,34`）；也就是说"整句/短文"目前最多 30 字/条，多条可拼出更长文本。若产品要真正的长短文，需要把内容框改成多行并放宽长度。
- 内容以 JSON 存本机 SharedPreferences（`easyword_custom_text`），字段 `l`/`v`（`CustomText.java:42-75`）。
- 用户点「加入字库」后：`mergeCustomText`（`SettingsActivity.java:293-315`）→ `analyzeCustomText`（`WordViewModel.java:400-429`）→ 选批次 → `addCustomChars`（`WordViewModel.java:452-524`）。

**加入字库时生成什么**

- `analyzeCustomText` 遍历所有 `label + value`，**只保留 U+4E00–U+9FFF 的汉字**，去重；数字、字母、标点直接忽略。
- 对每个新字（`WordViewModel.java:500-510`）：
  - `word = 该字`；
  - `pinyin = WordLibrary.pinyin()`（查 `pinyin.txt`，查不到就是空串）；
  - `category = "我的资料"`；
  - `words` = 最多 3~4 条包含该字的**整条资料文本**（如「住址北京市朝阳区…」）；
  - `usage` = 第一条资料的 `label：value`；
  - `rhyme` = 「你在「住址」里会写到这个字。」；
  - 插入到选定批次，负 id 排在最前面；每批超过 100 字时顺延到后面的批次。

**实际朗读方式（重点）**

卡片朗读由 `WordPagerAdapter.buildSegments`（`WordPagerAdapter.java:238-271`）统一生成：

| 自定义形态 | 现在实际怎么读 | 问题 |
| --- | --- | --- |
| 单字 | 读该字 → 拼读（拼音非空时）→ 每个 `words` 项读「文本 + 的 + 字」→ `usage` → `rhyme` | 基本可用；拼音查不到时拼读段直接消失；笔顺缺字时范字为空 |
| 词组 | 只作为某个单字的 `words` 文本，读成「张三的 三」 | 读的不是词组本身；顺序和语义都错 |
| 整句 / 短文 | 同上，整句被塞进 `words` / `usage`，读成「住址北京市朝阳区…的 朝」 | 没有「朗读整句」入口；长句会拖长朗读、打断高亮节奏；`words` 还会被空格切分，地址中的空格会进一步切碎 |

**结论**

- 仓库当前的自定义能力是「**从任意文本里挖出单字，加进字库**」，不是「**把任意文本整体读出来**」。
- 单字卡片能读，但词组/整句没有被当作"文本"朗读；如果产品前提是"自定义内容也要能实时发音"，这块需要新增入口和朗读路由，不能只靠现有卡片。
- 另外，电话之类的数字/字母内容目前**完全不会进入朗读链路**；若产品要求读电话/门牌号，还要做数字/字母归一化。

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
- **自定义词组/整句没有整体朗读**：现有链路把整句塞进 `words`，再读成「整句 + 的 + 字」；自定义内容越多，这种读法越别扭，且没有独立的"朗读我的资料"入口。

### 2.4 没有音频资产

- 没有网络权限（`AndroidManifest.xml` 只有 VIBRATE / 旧版写存储），也没有任何预置音频，读音质量 100% 取决于用户手机装了什么引擎。

---

## 3. 读音质量方案对比（完全离线）

> 体积假设：AAC-LC 32 kbps 单声道 24 kHz，单字平均 0.8 s（含 120 ms 静音）≈ 3.2 KB/字；组词平均 0.7 s ≈ 2.8 KB/条；短文按 4 字/秒估算。当前 v1.11 APK 为 **19.2 MB**（`README.md:23`）。

| 方案 | 做法 | APK 增量 | 授权 | 工作量 | 效果 | 风险 / 代价 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **A. 参数与选型**（必做） | 引擎按已知优质顺序排序（默认引擎优先，失败再按排序轮询），绑定后用 `setLanguage` 校验中文；`getVoices()` 里选 zh-CN、本地（`isNetworkConnectionRequired=false`）、高质量音色；`setSpeechRate(0.9)`、`setPitch(1.0)`；设置页可选引擎/语速 + 试听 | 0 | 无 | 1.5~2 人日 | 中：同一台手机上明显更自然；差引擎依旧差 | 设置项增加适老化负担；引擎能力参差 | **v1.12 做**，是基线不是终点 |
| **B. 预置单字音频**（主力） | 构建期用标准普通话合成/录制 950~3500 个单字（可加 23 声母 + 24 韵母音），运行时优先播放，缺失/失败回退 TTS | **+3~12 MB**（APK 23~31 MB） | 见 3.1 | 4~5 人日（含 3500 扩量） | 高：单字音质与读音 100% 可控，内置与自定义单字都受益 | 与词组/例句的 TTS 音色不一致；3500 个文件需抽检 | **v1.13 推荐** |
| **B2. 再补组词 + 短文** | 2840 个组词 + 22 篇短文（994 字）预置 | 组词 +8~17 MB；短文 +1 MB | 同上 | +2 人日 | 高：全链路统一音色 | APK 约 31~40 MB；安装包接近翻倍 | 视 B 的反馈再上 |
| **C. 内置离线神经 TTS** | sherpa-onnx（Apache-2.0）AAR + 中文 VITS/Matcha 模型（int8） | **APK 80~220 MB** | 工具链 Apache-2.0；模型许可逐个确认（多数不明） | 9~13 人日（含 PoC） | 音质好、可统一音色 | 老年机 CPU 弱，单字 1~3 s；内存 180~400 MB；ABI/16 KB page/崩溃兜底复杂 | **先 PoC，默认不进包**（见 3.3） |
| **D. 引导安装第三方引擎** | 检测并引导用户装讯飞/Google 语音服务，或跳到系统 TTS 设置 | 0 | 用户自行安装 | 0.5 人日 | 不确定：取决于用户能否装、是否下离线语音包 | 长辈操作门槛高；很多设备装不了；不属于"App 自身可交付质量" | 只作为兜底提示保留 |

**推荐组合：A + B。** A 解决"引擎选错/参数不对"，B 解决"单字音质与多音字读法不可控"。C 的成本与老年机体验不匹配；D 不可控。

### 3.1 音频授权落地：三条路线

**授权要闭合的四件事**（缺一项都会在分发/维权时留瑕疵）：

1. **复制、发行、信息网络传播**：音频要能嵌进 APK、随安装包分发、在应用商店/网盘传播；
2. **修改**：剪辑、降噪、变速、补静音、转码（教学音频几乎一定要做后期）；
3. **商业使用**：App 即使免费，也属于商业性提供，不能只拿"个人学习/研究"授权；
4. **期限与地域**：永久、全球、不可撤销、可转授权（后续换主体/上架海外）。

建议在仓库外建一个归档目录，三条路线共用：

```
legal/voice/
  01-contract/            合同、授权书、签署页
  02-license-terms/       云服务 Product Terms / Service Terms 版本快照（含生效日期）
  03-invoices/            发票、账单、付款凭证
  04-generation/          合成清单 CSV + 生成脚本 + SSML + 音频 SHA-256
  05-source-audio/        真人干音、工程文件、录音清单
  06-acceptance/          试听记录、问题字复读记录、验收签字
```

#### 3.1.1 真人录音（权利链最干净，预算允许时首选）

**适用**：想要"慢一点、亲切一点、像家里人在教"的语气；对音色统一和长期可控要求高。

**必须拿到的文件**

1. 《录音制作委托合同》＋《表演者授权书》（播音员签署）；
2. 录音制作者权归属条款（归 App 方，录音棚/制作人不主张邻接权）；
3. 权利保证与赔偿条款（保证无第三方权利、不违反播音员与电台/机构的独家协议）；
4. 交付与验收单（字数、文件清单、错读重录、噪声标准）；
5. 付款凭证、发票；
6. 如用于宣传：单独的肖像/姓名使用许可；
7. 如播音员未成年：监护人签署。

**合同必须写清的 8 条**

- 授权范围：复制、发行、信息网络传播、改编/剪辑/降噪/变速/转码；
- 使用场景：可嵌入 App、可随安装包分发、可用于应用商店截图/宣传视频；
- 期限/地域：永久、全球、不可撤销、可转授权；
- 署名：明确"无需署名"或约定署名方式（建议写"无需署名"，避免每处标注）；
- 权利归属：录音制品（邻接权）归委托方，播音员仅保留不得歪曲的表演者人身权；
- 保证：无背景音乐/采样/环境音侵权，无独家协议冲突；
- 验收：错读/噪声/口水音的重录义务与时限；
- 违约：下架、索赔、律师费的承担。

**留存材料**：合同与授权书原件（或可靠电子签）、付款凭证、干音（48 kHz/24 bit WAV）、工程文件、录音清单（字、文件名、时长、SHA-256）、验收记录、版本变更记录。

**随 App 分发要求**：合同里必须出现"可随软件产品复制、发行、信息网络传播"字样；只在合同里写"用于教学"不够。建议同时在 App「关于」页写"发音：XXX（经授权）"。

**常见坑**

- 只签"使用许可"，没写修改/剪辑/降噪 → 后期处理超范围；
- 没约定录音制作者权归属 → 录音棚/制作人仍可主张；
- 播音员与电台/机构有独家协议 → 声音不能商用；
- 背景音乐、环境音、采样没清权；
- 只买"一次性使用/单项目使用" → 不能长期随 App 分发；
- 没约定重录 → 音质不达标无法退换；
- 合同主体是个人但收款走工作室 → 权利链条断裂；
- 用了 AI 变声/修音但合同没写 → 可能侵犯表演者人身权。

**预算与工期**

| 项目 | 估算 |
| --- | --- |
| 播音员（普通话一级甲等） | 500~1500 元/小时 |
| 录音棚 | 200~600 元/小时 |
| 录音时长 | 950 字约 1~2 小时；3500 字约 3~5 小时（含重录） |
| 后期剪辑/降噪/切分 | 1~2 人日（950 字）；2~3 人日（3500 字） |
| 法务审合同/授权书 | 0.5~1 人日 |
| 现金合计 | **950 字约 3000~8000 元；3500 字约 6000~15000 元** |
| 工程接入（同一套 CharAudio 管线） | 1 人日 |

#### 3.1.2 商用云 TTS 一次性合成（默认推荐，性价比最高）

**适用**：想快速拿到统一、标准的普通话；**只在构建期联网合成，运行时完全离线**。

**Azure AI Speech（推荐）**

- 关键条款（以最新 Product Terms 为准）：
  - **只有付费层（S0）** 的预置神经语音（prebuilt neural voices）输出，才明确授予"可用于商业用途"的输出使用权；**F0 免费层不授予同等的商业再分发权**。
  - 输出内容按 Customer Data 处理，Microsoft 不主张所有权；但语音技术/模型仍归 Microsoft。
  - 不得用于训练竞争性 TTS、不得做声音克隆/冒充；Custom Neural Voice 属于受限功能，需单独审批与本人同意。
- 需要留存：
  - Azure 订阅协议 + Product Terms 的版本快照（PDF/截图，含生效日期）；
  - S0 资源的账单/发票（证明是付费层生成）；
  - 合成清单：字、拼音、voice name、SSML、时间、输出文件 SHA-256；
  - 生成脚本与配置（可复现）。
- 随 App 分发：付费层预置语音的输出可嵌入 App、可商业分发，无额外版税；通常不需要署名，建议在「关于」页写"语音由 Azure AI Speech 合成"。
- 常见坑：
  - 用 F0 免费额度生成后直接商用；
  - 用 HD/Professional/Custom 等受限 voice，却没走审批；
  - 把合成音频当"独立语音包"单独售卖/授权（是否属于允许的输出使用，需书面确认）；
  - 条款更新后没留旧版本，无法证明生成时的授权状态；
  - 用个人账号/试用订阅生成，主体与 App 发行主体不一致。

**Google Cloud Text-to-Speech**

- 关键条款：合成音频可用于应用和媒体内容，**无署名要求**；不得用于训练竞争性 TTS；需遵守 GCP Terms 与 Service Specific Terms。
- 建议启用计费项目生成（免费试用/额度的商用边界不如付费清晰），留存账单与条款版本。
- 常见坑：免费试用输出商用；Chirp/Studio 等 voice 的额外条款；把音频当独立音库分发；数据驻留/地区选择。

**国内云（讯飞/百度/阿里）**

- 通常需要企业实名 + 商用授权合同；"离线 SDK"多数按设备/年收费；输出音频再分发条款要商务书面确认；免费套餐通常只限测试。
- 留存：商用合同、授权书、发票、设备/调用量清单。

**成本与工期**

| 项目 | 估算 |
| --- | --- |
| 合成量 | 3500 字 + 47 音 +（可选）2840 词，约 5~8 万字符 |
| 云费用 | 神经语音约 US$16/百万字符，**< US$5** |
| 脚本（SSML 音素、重试、清单、哈希） | 0.5~1 人日 |
| 试听/问题字重合成 | 1 人日 |
| 法务核对条款/留存 | 0.5 人日 |

**关键做法**：合成单字时用 **SSML 音素标签强制读音**（Azure `alphabet="sapi"`、Google `alphabet="cmn-pinyin"`），例如 `ph="wu2"`、`ph="nü3"`，确保音频与修正后的拼音一致，避免云 TTS 自己又选错多音字；生成脚本从 `words.json` 的 `py` 直接取音素。

#### 3.1.3 开源语料 / 开源模型（零许可费，但法务成本最高）

**三条子路径**

1. **开源模型构建期合成**（推荐）：如 MeloTTS（MIT）、Kokoro（Apache-2.0），在构建机生成 3500 字音频；
2. **开源语料自己训练/微调**：如 AISHELL-3（Apache-2.0），需要 GPU 与训练经验；
3. **直接剪开源录音语料**：切字/对齐/降噪成本高，不推荐。

**许可证核查清单（语料、模型、前端都要看）**

| 对象 | 可用示例 | 不可用/高风险示例 | 要求 |
| --- | --- | --- | --- |
| 语料 | AISHELL-3（Apache-2.0）、Common Voice（CC0） | DataBaker/baker 系列（非商用）、MagicData 多数（研究）、Huayan 数据集（license unknown） | 必须允许商业使用与衍生 |
| 模型权重 | MeloTTS-Chinese（MIT）、Kokoro-82M（Apache-2.0） | fanchen/eula/theresa/zh-ll 等无 model card 或 dataset N/A（视为未授权）；matcha-icefall-zh-baker（数据集非商用） | 模型卡 license 必须明确允许商用 |
| 前端/依赖 | sherpa-onnx（Apache-2.0） | espeak-ng（GPL-3.0）、部分 piper-phonemize 组合 | 闭源 App 不要静态链接 GPL |
| 署名 | Apache-2.0 保留 LICENSE/NOTICE；CC-BY 在「关于」页署名并给链接 | CC-BY-NC、CC-BY-ND | 按许可证原文执行 |

**结论（按当前公开信息）**

- **可用**：MeloTTS-Chinese（MIT，明确允许商用；但 163 MB、44.1 kHz，适合构建期离线合成，不适合塞进老年机）。
- **可用但音质受限**：AISHELL-3 训练的 VITS（语料 Apache-2.0，模型权重许可需再核；模型多为 8 kHz，声音发闷，不适合教学主音色）。
- **不要用**：`vits-zh-hf-fanchen-C/wnj`、`vits-zh-hf-eula/theresa`、`vits-zh-ll`（无 model card / dataset N/A，商用授权无法举证）；`matcha-icefall-zh-baker`（数据集明确非商用）；Piper `zh_CN-huayan-medium`（仓库 MIT，但 MODEL_CARD 写数据集 license unknown）。

**留存材料**：模型/语料的 LICENSE、NOTICE、model card 快照、下载地址与版本、训练/合成脚本、输出音频清单与哈希、法务意见。

**常见坑**

- "开源"≠"可商用"（baker 数据集、Huayan 数据集）；
- 模型卡 license 为空/`other`，却被默认当成 MIT；
- 用动漫/明星/主播音色微调的社区模型（侵权风险极高）；
- 前端依赖 GPL（espeak-ng）静态链接进闭源 App；
- CC-BY 忘记署名；CC-BY-ND 不允许剪辑；
- 用未授权语料微调出的"二创模型"；
- 输出音频的邻接权仍有争议，商用前让法务出书面意见。

**成本**：算力/时间低；法务审 1~2 人日；自己训练另加 3~10 人日 + GPU。

#### 3.1.4 推荐默认路线（可直接决策）

| 路线 | 需拿到的授权文件 | 留存重点 | 现金成本 | 工作量 | 风险 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| **Azure S0 一次性合成** | 订阅协议 + Product Terms（S0 输出使用条款） | 账单、条款版本、合成清单/哈希 | < US$5 | 2~3 人日（含试听） | 条款变更、voice 限制 | **默认推荐** |
| Google Cloud TTS | GCP Terms + Service Specific Terms | 账单、条款版本、清单/哈希 | < US$5 | 2~3 人日 | 免费额度边界、voice 条款 | 备选 |
| 真人录音 | 委托合同 + 表演者授权 + 权利归属 | 合同、干音、验收、付款 | 3000~15000 元（950~3500 字） | 5~10 人日（含后期） | 合同漏洞、重录 | 预算允许时首选（品牌升级） |
| MeloTTS（MIT）构建期合成 | MIT LICENSE + NOTICE | 模型卡、脚本、清单/哈希 | 0 | 2~3 人日 | 音质需试听、模型体积只在构建机 | 零许可费备选 |
| 国内云商用授权 | 商用合同/离线 SDK 授权 | 合同、发票、设备清单 | 数千~数万元 | 3~5 人日 + 商务周期 | 价格、再分发条款 | 有现成商务关系时再考虑 |
| 来源不明社区模型/非官方接口 | 无 | 无 | 0 | — | 侵权/下架 | **禁用** |

**一句话结论**：默认走 **Azure S0（或 Google）构建期一次性合成 + 音频随包**；预算允许升级真人录音；需要零许可费就用 **MeloTTS（MIT）在构建机合成**。三条路都产出同一套 `audio/chars/*.m4a`，App 代码完全一样。

**授权参考链接**

- Azure Product Terms（Text to Speech 输出使用条款，S0）：https://www.microsoft.com/licensing/terms/
- Azure 输出使用权问答（F0 vs S0）：https://learn.microsoft.com/en-us/answers/questions/6084229/usage-rights-for-azure-ai-speech-neural-tts-audio
- Google Cloud Service Specific Terms：https://cloud.google.com/terms/service-terms
- AISHELL-3（Apache-2.0）：https://www.openslr.org/93/
- MeloTTS-Chinese（MIT）：https://huggingface.co/myshell-ai/MeloTTS-Chinese
- Piper voices（逐 voice 看 MODEL_CARD）：https://huggingface.co/rhasspy/piper-voices

#### 3.1.5 三个高频问题（直接给结论）

1. **合成音能不能作为"独立音频"分发？**
   - 嵌在 App 里、作为 App 功能的一部分播放：Azure 付费层/Google 的条款都允许，这是常规用法。
   - 单独打包成"语音包/音库"售卖、授权给第三方、或做成独立音频产品：超出"应用内使用"的常规解释，**必须书面确认**；默认不要做。
   - 云 TTS 没有单独的"授权书"文件，授权凭证 = **付费订阅协议 + Product Terms 版本 + 账单**；用 F0 免费层生成再商用是典型违规点。
2. **开源语料的许可证是否允许商用？**
   - 看**语料 LICENSE**，不要看模型仓库的 license；AISHELL-3 是 Apache-2.0（可商用），DataBaker/baker 系列明确非商用，Huayan 数据集 license unknown，MagicData 多数限研究。
   - 模型卡 license 为空/`other`/`dataset N/A` 的，一律按"未授权"处理，除非拿到作者书面许可。
   - 前端依赖也要看：espeak-ng 是 GPL-3.0，闭源 App 不要静态链接。
3. **署名要求怎么做？**
   - 云 TTS：Azure/Google 通常不要求署名；建议在「关于」页写"语音由 Azure AI Speech 合成"即可。
   - Apache-2.0：保留 LICENSE/NOTICE，并在「关于」页列出组件与许可证链接。
   - CC-BY：必须在「关于」页署名 + 许可证链接；CC-BY-NC/ND 直接排除。
   - 真人录音：合同里写"无需署名"最省事；如约定署名，就在「关于」页统一写"发音：XXX"。

### 3.2 为什么优先"预置音频 + 运行时 TTS"而不是"内置神经引擎"

- 单字朗读是当前最刺耳、也最影响教学正确性的场景（听音选字整场考试都靠它）。
- 3500 字音频约 11 MB，就能把内置内容与常见自定义单字覆盖到 99% 量级；内置神经引擎按 3.3 的公开数据，包体会到 80~220 MB，且老年机 CPU 合成延迟明显。
- 自定义词组/整句无法预置，**必须**保留运行时 TTS；系统 TTS 对任意文本、数字、标点的处理比小型 VITS 更成熟，正好补上这一块。
- 音频天然离线、稳定、不依赖引擎安装；神经引擎还要处理 ABI、模型解压、内存、崩溃兜底。
- 词组和例句是 2~3 字以上的上下文，系统 TTS 的韵律问题小得多，参数优化后通常可接受；真正不行再按 B2 补。
- 如果只是想要"神经 TTS 的音质"，用它在**构建期**生成字/词/短文音频即可，不必把引擎塞进 App（见 3.3、3.4）。

### 3.3 内置神经 TTS：选型、集成与 go/no-go

#### 3.3.1 结论先行

技术上可行，但按公开数据**目前没有中文模型同时满足"音质可教学 + 许可证清晰 + 老年机可接受延迟"**：

- 许可证清晰的 MeloTTS（MIT）音质好，但在 Raspberry Pi 4 上 RTF 2.5~6.7（4~1 线程），老年机上单字可能等 1~5 秒；
- 延迟可接受的 AISHELL-3 VITS（RTF 0.16~0.37）只有 8 kHz，声音发闷，教学音质不如好的系统 TTS；
- 其余 116~117 MB 的中文 VITS 多数没有 model card（商用授权无法举证），且 RTF 1.6~6.0；
- Kokoro 多语种（Apache-2.0）311 MB、RTF 3.2~7.6，更重。

**建议**：不把神经 TTS 打进 App；用 MeloTTS/AISHELL-3 在构建期生成 **3500 常用字**音频（覆盖内置 950 字 + 自定义单字，与 3.1 打通）。自定义词组/整句仍走系统 TTS；若产品坚持"所有文本统一音色"，先做 1 周 PoC，按 3.3.5 的门槛测试，不达标就停（架构对比见 3.4）。

#### 3.3.2 引擎与模型选型

**引擎：sherpa-onnx v2.0.4**（Apache-2.0，2026-12 发布）

- 官方 GitHub Release 提供 `sherpa-onnx-2.0.4.aar`，大小 **58,117,176 B（约 55.4 MiB）**，含全部 ABI（arm64-v8a / armeabi-v7a / x86 / x86_64）；只保留 arm64-v8a + armeabi-v7a 可裁掉约 15~25 MB。
- 运行时（不含模型）约 7 MB/ABI（官方文档数据）；minSdk 21，Java/Kotlin 均可调用。
- Java API 核心对象：`OfflineTts`、`OfflineTtsConfig`、`OfflineTtsModelConfig`、`OfflineTtsVitsModelConfig`、`GeneratedAudio`。
- Piper 系列模型的前端需要 `piper-phonemize`（JitPack 依赖）；其底层 espeak-ng 是 **GPL-3.0**，闭源 App 要特别审。
- 另一条零集成路线：引导用户安装 sherpa-onnx 官方 **TTS engine APK**（系统级 TTS 服务），App 继续用标准 `TextToSpeech` API。省掉 AAR/模型集成，但需要用户手动安装（未知来源）、引擎 APK 只带一个模型/一个 ABI，只能作为高级选项，不能做默认。

**中文模型候选（公开数据，2026-12）**

| 模型 | 说话人/采样率 | 体积 | 许可证（公开信息） | RTF（RPi4，1/2/3/4 线程） | 判断 |
| --- | --- | --- | --- | --- | --- |
| `vits-melo-tts-zh_en` | 1 / 44.1 kHz | 163 MB | **MIT**（模型卡明确可商用） | 6.73 / 3.88 / 2.91 / 2.52 | 音质好、许可清晰；**太慢**，只适合构建期 |
| `aishell3` VITS | 174 / 8 kHz | 30~116 MB | 语料 **Apache-2.0**；模型卡需再核 | 0.37 / 0.22 / 0.17 / 0.16 | 延迟最好；**8 kHz 音质差** |
| `vits-zh-hf-fanchen-C` | 187 / 16 kHz | 116 MB | 无 model card（未知） | 4.31 / 2.45 / 1.85 / 1.60 | 授权无法举证；慢 |
| `vits-zh-hf-fanchen-wnj` | 1 男 / 16 kHz | 116 MB | 无 model card（未知） | 4.28 / 2.51 / 1.83 / 1.61 | 同上 |
| `vits-zh-hf-theresa` | 804 / 22.05 kHz | 117 MB | 无 model card（未知） | 6.03 / 3.45 / 2.57 / 2.21 | 同上 |
| `vits-zh-hf-eula` | 804 / 22.05 kHz | 117 MB | 无 model card（未知） | 6.01 / 3.47 / 2.54 / 2.23 | 同上 |
| `sherpa-onnx-vits-zh-ll` | 5 / 16 kHz | 116 MB | dataset N/A（未知） | 4.28 / 2.49 / 1.84 / 1.59 | 同上 |
| `matcha-icefall-zh-baker` | 1 女 / 22.05 kHz | 73 MB | **数据集非商用** | 0.89 / 0.54 / 0.43 / 0.39 | **禁止商用** |
| `kokoro-multi-lang-v1_0` | 53 / 24 kHz | 311 MB | Apache-2.0（Kokoro-82M） | 7.64 / 4.47 / 3.43 / 3.19 | 太重 |
| `vits-piper-zh_CN-huayan-medium` | 1 女 / 22.05 kHz | 63.2 MB | 仓库 MIT，但 MODEL_CARD 写数据集 **license unknown** | 未单列（同类 medium 约 0.8 / 0.5 / 0.4 / 0.35） | 授权风险，不建议商用 |

> RTF 来自 sherpa-onnx 官方 RTF 表（Raspberry Pi 4B，Cortex-A72）。手机通常比 RPi4 快 1.5~4 倍（中高端）或接近/更慢（低端 A53），**必须用目标机型实测**；不能直接把 RPi4 数字当手机结论。
> 体积/RTF 表中 aishell3 同时出现 30 MB 与 116 MB，推测为 int8 与 fp32 两个版本，落地前以实际下载包为准。

**选型结论**

- 只做"构建期生成 3500 字音频"：**MeloTTS（MIT）** 优先，音质与授权都最稳；AISHELL-3 作为低成本备选（8 kHz 需试听）。
- 要做"App 内任意文本朗读"：许可证清晰的只有 MeloTTS/Kokoro/AISHELL-3，但前两个太重、AISHELL-3 音质差，**没有推荐项**。

#### 3.3.3 集成步骤（可执行）

**Step 0：PoC 门槛（先做，不写产品代码）**

- 目标机型：最低端一台（4 核 A53、2 GB RAM、Android 8~10，如红米 9A / OPPO A5 一档）+ 一台中端。
- 指标：冷启动模型初始化 ≤ 2 s；单字首响 ≤ 800 ms；RTF ≤ 0.3（4 线程）；峰值内存 ≤ 250 MB；连续 50 次合成无 ANR/崩溃。
- 不达标 → 停止，走"构建期音频"路线，不进入 Step 1。

**Step 1：引入 AAR**

1. 下载 `sherpa-onnx-2.0.4.aar` 放到 `app/libs/`；
2. `app/build.gradle` 加 `implementation files('libs/sherpa-onnx-2.0.4.aar')`；
3. `defaultConfig.ndk { abiFilters 'arm64-v8a', 'armeabi-v7a' }`；
4. `packaging { jniLibs { pickFirsts += ['**/libonnxruntime.so', '**/libsherpa-onnx-jni.so'] } }`；
5. 保留 sherpa-onnx 的 LICENSE/NOTICE 到「关于」页。

**Step 2：模型资产**

1. 从 `https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models` 下载所选模型 tar.bz2；
2. 解压到 `app/src/main/assets/tts/<model>/`；
3. 典型文件：`model.onnx`、`tokens.txt`、`lexicon.txt`、`dict/`、`phone.fst`/`date.fst`/`number.fst`（中文 VITS）；Piper 模型则是 `*.onnx` + `*.onnx.json` + `espeak-ng-data/`；
4. `androidResources { noCompress += ['onnx'] }`，避免安装时反复解压；或首次启动复制到 `filesDir`（需占双份空间）；
5. 模型目录名、版本、SHA-256 写进 `assets/tts/MANIFEST.json`，便于回退。

**Step 3：Java 调用骨架**

```java
// 只示意调用顺序，非本轮提交
OfflineTtsVitsModelConfig vits = OfflineTtsVitsModelConfig.builder()
        .setModel("tts/melo/model.onnx")
        .setLexicon("tts/melo/lexicon.txt")
        .setTokens("tts/melo/tokens.txt")
        .setDictDir("tts/melo/dict")
        .build();
OfflineTtsModelConfig model = OfflineTtsModelConfig.builder()
        .setVits(vits)
        .setNumThreads(4)
        .setProvider("cpu")
        .build();
OfflineTtsConfig config = OfflineTtsConfig.builder().setModel(model).build();
OfflineTts tts = new OfflineTts(getAssets(), config);   // 构造在后台线程
GeneratedAudio audio = tts.generate(text, 0, 0.9f);    // 后台线程；返回 float 采样
// AudioTrack（USAGE_MEDIA / CONTENT_TYPE_SPEECH）播放，或写成 WAV 缓存
```

**Step 4：线程、生命周期与缓存**

- 初始化、`generate` 全部放单线程 `Executor`，主线程只收结果；
- 用 token/序号取消过期请求（快速翻页、连续点字）；
- 合成结果按"字 + 模型版本 + 语速"缓存到 `filesDir/tts-cache/`，第二次直接播；
- `onTrimMemory`/`onLowMemory` 时清缓存并释放 `OfflineTts`；
- 进程退后台/退出页面时停止播放并释放 AudioTrack。

**Step 5：回退系统 TTS**

- 初始化失败、OOM、生成超时（建议 1500 ms）、模型缺失/校验失败 → `TTSManager.speak(text)`；
- 在 `TTSManager` 之上抽一层 `SpeechEngine` 接口（`speak/stop/release`），系统 TTS 与神经 TTS 各自实现，页面只依赖接口；否则以后换引擎要改 6 个调用点；
- 神经 TTS 只用于单字/考试读题时，词组/例句仍是系统 TTS，会出现音色割裂；要统一音色就得全量走神经 TTS，成本和延迟都要重算；
- `ActivityManager.isLowRamDevice()` 为 true 时默认不初始化神经 TTS；
- 设置页提供"使用内置语音（实验）"开关，默认关闭；打开前先跑一次 5 秒自检，失败自动关回；
- 崩溃兜底：`try/catch(Throwable)`，记录本地日志（无网络上报），下次启动降级。

**Step 6：打包与 QA**

- 校验 APK 体积、安装时间、首次启动时间、`dumpsys meminfo`；
- 覆盖 32 位/64 位、2 GB/4 GB 内存、Android 8/12/15；
- 验证 Android 15 的 16 KB page size 兼容性（native so 对齐），不通过则不能上 Android 15 设备；
- 验证音频焦点、蓝牙、外放、耳机、息屏、来电打断。

#### 3.3.4 包体与内存占用（估算，需实测）

| 组成 | 估算 |
| --- | --- |
| sherpa-onnx AAR（全 ABI） | 55.4 MiB |
| 裁剪到 arm64-v8a + armeabi-v7a | 约 30~40 MB |
| 模型（aishell3 int8 / MeloTTS / 其他 VITS） | 30 / 163 / 116~117 MB |
| **APK 合计** | **约 80~220 MB**（当前 19.2 MB） |
| 运行内存（模型加载后） | 约为模型体积的 1.2~1.5 倍：aishell3 约 60~100 MB；116 MB VITS 约 180~280 MB；MeloTTS 约 250~400 MB |
| 初始化时间（中端机） | 0.5~1.5 s（int8 更快）；低端机 1~3 s |
| 额外磁盘 | 若模型复制到 filesDir，再占一份模型体积 |

> 内存是比包体更硬的门槛：2 GB 内存的老年机，加载 116 MB 模型 + 系统 TTS + 应用本体，很容易被 LMK 杀掉。

#### 3.3.5 延迟预估（单字 0.5 s 音频）

| 模型 | RPi4 RTF（4 线程） | RPi4 合成 0.5 s 音频 | 低端 A53 估算（×1.5~2.5） | 结论 |
| --- | --- | --- | --- | --- |
| aishell3 | 0.16 | ≈ 0.08 s | ≈ 0.12~0.2 s | 延迟达标，音质 8 kHz 差 |
| Piper medium（参照） | 0.35~0.4 | ≈ 0.2 s | ≈ 0.3~0.5 s | 延迟可接受，授权存疑 |
| fanchen-C/wnj/ll | 1.6 | ≈ 0.8 s | ≈ 1.2~2.0 s | 明显卡顿 |
| theresa/eula | 2.2~2.3 | ≈ 1.1 s | ≈ 1.7~2.8 s | 不可接受 |
| MeloTTS | 2.5 | ≈ 1.25 s | ≈ 1.9~3.1 s | 不可接受 |
| Kokoro 多语种 | 3.2 | ≈ 1.6 s | ≈ 2.4~4.0 s | 不可接受 |

> 以上是稳态合成时间；首次还要加模型初始化。实际必须按 Step 0 在目标机型实测。

#### 3.3.6 工作量

| 工作 | 人日 |
| --- | --- |
| 模型/许可证调研（含法务确认） | 1~2 |
| PoC：AAR 接入 + 单模型跑通 + 3 台机型 benchmark | 3~4 |
| 生产集成：生命周期、线程、缓存、回退、设置开关 | 3~4 |
| QA：低端机/32 位/Android 15/16 KB page/长时间稳定性 | 2~3 |
| **合计** | **9~13 人日**（不含模型训练） |

#### 3.3.7 最终建议

1. **默认不把神经 TTS 打进 App**：包体 80~220 MB、内存 180~400 MB、老机延迟 1~3 s，和"给长辈用的离线识字 App"不匹配。
2. **用神经 TTS 在构建期生成 3500 常用字音频**：优先 MeloTTS（MIT，授权最稳）；AISHELL-3（语料 Apache-2.0，模型许可需再核、8 kHz 需试听）作备选。产物约 11 MB，运行时不背引擎包袱。
3. **自定义词组/整句用系统 TTS 兜底**（见 3.4）；若一定要内置：先按 Step 0 做 PoC，只在中高端设备默认开启，低端设备强制回退系统 TTS；不达标就停，不要为了"统一音色"牺牲可用性。
4. 无论哪条路，**读音正确性仍靠 4.2 的拼音数据 + SSML 音素/词典**；神经 TTS 只解决音色，不解决多音字。

#### 3.3.8 参考链接

- sherpa-onnx（Apache-2.0）：https://github.com/k2-fsa/sherpa-onnx
- v2.0.4 Release（含 `sherpa-onnx-2.0.4.aar`）：https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.4
- 中文 VITS 模型列表与体积：https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/vits.html
- RTF 实测表（Raspberry Pi 4）：https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/rtf.html
- MeloTTS-Chinese（MIT）：https://huggingface.co/myshell-ai/MeloTTS-Chinese
- AISHELL-3（Apache-2.0）：https://www.openslr.org/93/
- Piper voices（仓库 MIT，逐 voice 看 MODEL_CARD）：https://huggingface.co/rhasspy/piper-voices
- Huayan MODEL_CARD（数据集 license unknown）：https://huggingface.co/rhasspy/piper-voices/blob/main/zh/zh_CN/huayan/medium/MODEL_CARD
- Azure TTS 输出使用条款（S0）：https://www.microsoft.com/licensing/terms/
- Google Cloud TTS 条款：https://cloud.google.com/terms/service-terms

### 3.4 自定义文本前提下的架构重排：混合 vs 全量神经 TTS

#### 3.4.1 需求边界

自定义内容已确认包含 **单字、词组、整句/短文** 三种形态，且要求"实时发音"。这意味着：

- 预置音频只能覆盖**有限集合**（内置 950 字、固定组词、22 篇短文，以及可枚举的 3500 常用字单字）；
- **任意词组、任意整句不可能预置**，必须在运行时合成；
- 运行时合成只有两条路：**系统 TTS**（装在哪台手机就用哪台）或**内置神经 TTS**（模型随包）；
- 离线、无网络权限、老年机低算力这三个约束不变；
- 当前每条自定义内容最多 30 字、单行；若产品要更长的短文，需要先放宽输入限制（见 1.4）。

#### 3.4.2 路线 A：混合架构（预置 + 实时 TTS）

**组成**

1. **内置内容**：950 字（可扩到 3500 字）单字音频；2840 组词、22 篇短文按需预置；
2. **自定义单字**：命中 3500 字音频就播预置；未命中回退系统 TTS；
3. **自定义词组/整句**：整段交给系统 TTS（不再拆成单字逐个读）；
4. **可选增强**：在高端设备上启用内置神经 TTS，只处理自定义文本；低端设备不加载。

**优点**

- 内置内容音质、读音 100% 可控，不受设备影响；
- 任意文本有兜底，不会出现"自定义内容读不出来"；
- 包体可控（3500 字音频约 +8~9 MB，全部内置内容预置约 +20 MB）；
- 不依赖模型许可、ABI、内存、16 KB page，失败隔离简单；
- 系统 TTS 对数字、标点、长句、多音字的处理通常比小型 VITS 更成熟。

**缺点**

- 自定义词组/整句的音质仍取决于手机装的引擎，和内置预置音频可能音色不一致；
- 需要新增"自定义文本朗读"入口和路由，不能只靠现有卡片；
- 需要处理引擎缺失、无中文包、超时、音量 0 等异常。

#### 3.4.3 路线 B：全量内置神经 TTS

**组成**：所有文本（内置 + 自定义）都走同一个离线神经 TTS 模型，音色统一。

**优点**

- 不依赖用户手机装了什么引擎，所有设备音色一致；
- 自定义文本也能用"自己的声音"读。

**缺点（按 3.3 的实测/公开数据）**

- APK 80~220 MB，内存 180~400 MB，老年机单字 1~3 s；
- 许可证清晰且音质可用的模型很少（MeloTTS MIT 但 163 MB/RTF 2.5~6.7；AISHELL-3 快但 8 kHz）；
- **"能合成"不等于"读对"**：自定义姓名/地址里的生僻字、数字、英文、标点都需要文本归一化与词典，VITS 前端可能 OOV；系统 TTS 反而更成熟；
- 长句需要切块、排队、超时与缓存，工程复杂度高；
- 模型加载/释放、低内存、32 位 ABI、Android 15 16 KB page 都是额外风险。

#### 3.4.4 对比表（按本项目约束打分）

| 维度 | A. 混合（3500 字预置 + 系统 TTS） | B. 全量内置神经 TTS |
| --- | --- | --- |
| 内置单字音质 | 高、稳定 | 高，但受模型限制 |
| 内置词组/短文音质 | 预置则高；否则系统 TTS | 高且统一 |
| 自定义单字 | 3500 内高；生僻字回退 TTS | 高（生僻字可能 OOV） |
| 自定义词组 | 系统 TTS，可用 | 高，但需前端支持 |
| 自定义整句/短文 | 系统 TTS，可用 | 高，但长句延迟/切块复杂 |
| 首响 | 预置 <100 ms；TTS 100~500 ms | 0.8~3 s（老机更久） |
| 包体 | +8~20 MB（APK 27~40 MB） | +60~200 MB（APK 80~220 MB） |
| 运行内存 | 低（MediaPlayer + TTS 引擎） | 180~400 MB |
| 许可风险 | 低（系统引擎 + 自产音频） | 高（多数中文模型许可不明） |
| 设备差异 | 有（自定义文本的 TTS 音色） | 无 |
| 开发量 | 8~13 人日（不含神经） | 9~13 人日（含 PoC） |
| 失败隔离 | 简单（音频→TTS） | 复杂（模型/内存/ABI/崩溃） |
| 适合老年机 | **是** | 否（低端机风险高） |

**结论**：在"内置内容要稳定、自定义内容要能读"的前提下，**混合架构是默认解**；全量神经 TTS 只在"自定义文本也必须统一音色、且目标设备通过 PoC"时才成立。

#### 3.4.5 预置扩到 3500 常用字的覆盖率（实测 + 估算）

**数据基础**

- 采用《通用规范汉字表》一级字表 3500 字（现代汉语常用字表）；
- 3500 字全部能在 `pinyin.txt` 查到拼音（3500/3500），也都在 `strokes/`（9574 字）范围内；
- 现有 950 字 **全部包含在 3500 内**。

**对本项目内容的实测覆盖**

| 内容 | 950 字预置 | 3500 字预置 | 说明 |
| --- | --- | --- | --- |
| 22 篇短文：汉字覆盖率 | 92.5% | **100%** | 950 缺 31 个字（习、买、伞、健、冬、右、喝、园、妹、季、床、忘、慢、扫、擦、朋、桌、汽、爸、睛、睡、窗、纪、街、贴、躺、辛、锅、闪、闹、鲜） |
| 22 篇短文：整篇完全覆盖 | 9.1%（2/22） | **100%** | 950 下几乎每篇都有字读不到 |
| 2840 组词：整词完全覆盖 | 91.0% | **99.8%** | 3500 仅剩 6 个字未覆盖：卯、楠、榈、湛、瑙、窦 |
| 自定义单字（一般现代文本） | 约 90~95% | **约 99.5%**（公开统计） | 3500 常被引用为覆盖现代汉语语料 99.5% 左右 |
| 自定义单字（姓名/地址） | 约 80~90% | **约 90~97%**（估算） | 生僻姓氏、地名用字是主要缺口，需用真实用户样本验收 |
| 自定义词组 | 0%（不可预知） | 0%（不可预知） | 即使每个字都有音频，逐字拼接也不自然，必须整词 TTS |
| 自定义整句/短文 | 0% | 0% | 必须运行时合成；系统 TTS 文本覆盖 100%（引擎支持的前提下） |

**结论**

- 3500 字预置把**内置内容**从"九成能读"提升到"基本全读"，并把**自定义单字**的覆盖率拉到 99% 量级；
- 但它**解决不了自定义词组/整句**：这部分必须实时 TTS；
- 3500 字音频按 3.2 KB/字估算约 **11.2 MB**（比 950 多约 8.2 MB），APK 从 19.2 MB 到约 30~31 MB；如果连 2840 组词、22 篇短文都预置，总增量约 20 MB，APK 约 40 MB。
- **扩量风险**：新增的 2550 个字直接用 `pinyin.txt` 的首选读音生成音频，没有像 950 字那样逐条人工审；多音字（如「佛」「角」「差」）仍可能选错。建议按字频抽检前 500 个 + 全部多音字表，发现即加入 `pinyin_overrides.tsv` 重生成；无法保证 3500 字 100% 正确。

#### 3.4.6 分形态朗读策略（推荐实现）

| 形态 | 首选 | 回退 | 要点 |
| --- | --- | --- | --- |
| 内置单字 | 950/3500 预置音频 | 系统 TTS | 与笔顺、拼音高亮同步 |
| 内置组词/例句/短文 | 预置音频（若按 B2 做） | 系统 TTS | 整段一个 utterance，按标点切块 |
| 自定义单字 | 3500 预置音频 | 系统 TTS → 可选神经 | 未命中不提示，静默回退 |
| 自定义词组 | 系统 TTS（整词一次） | 可选神经 | **不要**拆成单字拼接 |
| 自定义整句/短文 | 系统 TTS（按标点切 ≤60 字） | 可选神经 | 逐句排队；支持停止/重播 |
| 电话/门牌号等数字串 | 系统 TTS（数字归一化） | — | 预置音频不适合数字串；先做数字/字母归一化 |

**多音字与读音**

- 预置音频在生成时已用 SSML 音素锁定读音；但 3500 字音频每个字只能有**一个**默认读音。
- 自定义整句由 TTS 按上下文判断，通常比读单字更准；自定义姓名/地名里的多音字是例外：
  - 姓氏：单 shàn、仇 qiú、解 xiè、区 ōu、查 zhā、朴 piáo、乐 yuè、曾 zēng、覃 qín、召 shào、繁 pó、种 chóng、秘 bì、折 shé、盖 gě、句 gōu、过 guō、华 huà、任 rén、燕 yān、纪 jǐ、舍 shè、尉 yù；
  - 地名：六安 lù、厦门 xià、蚌埠 bèng、铅山 yán 等。
- 如果直接把预置音频套到这些字上，会把姓名读错（例如「单」读成 dān）；`pinyin.txt` 的首选读音也不一定是姓氏读音。
- 建议：
  1. 新增 `assets/library/polyphones.tsv`（字、姓氏/地名读音、上下文），约 25~30 条；
  2. 加自定义字时，若来源是「姓名」且该字位于值的首位，用姓氏读音写 `Word.pinyin`；
  3. 为这些字额外生成一个音频变体（`{codePoint}_{pinyin}.m4a`），自定义单字按读音选文件；没有变体就回退系统 TTS；
  4. 自定义整句仍交给系统 TTS，不逐字套预置音频，避免把姓名拆错。
- 成本：+0.5~1 人日（词表 + 变体音频 + 选择逻辑），音频增量可忽略。

**高亮与节奏**

- 预置音频没有 `onRangeStart`：整段高亮，或按字的固定时长估算；
- 系统 TTS 的整句朗读可用 `onRangeStart` 做逐字高亮；
- 长句按标点切块，每块 ≤60 字，避免引擎超时和内存峰值。

#### 3.4.7 回退链（SpeechRouter）

```text
speak(text, type):
  type == CHAR 且 audio/chars/{codePoint}.m4a 存在
      → CharAudio.play()；失败 → 下一步
  可选：neural 已开启 且 !isLowRamDevice 且 模型就绪
      → NeuralTts.generate()；超时 1500 ms / OOM / 异常 → 下一步
  → SystemTts.speak(text)；无引擎/无中文包 → 引导页 / Toast
  → 仍然失败：保持界面可操作，提示"未安装中文语音引擎"
```

- 所有播放入单一队列，新请求取消旧请求（`QUEUE_FLUSH` + token）；
- 神经 TTS 结果按"文本 + 模型版本 + 语速"缓存；系统 TTS 不缓存；
- 引擎/音色切换后重新初始化；
- 低内存设备（`isLowRamDevice`）默认不加载神经模型。

#### 3.4.8 推荐架构与工作量

**推荐：H3 混合架构**

1. 预置 **3500 常用字**单字音频（覆盖内置 950 + 自定义单字）；
2. 内置 2840 组词、22 篇短文按需预置（不介意体积就一次做完）；
3. 自定义词组/整句走**系统 TTS**，并做引擎选择、语速/音调、试听；
4. 高端设备可选开启神经 TTS，仅处理自定义文本；默认关闭。

**理由**：内置内容用预置音频锁定质量与读音；任意文本用系统 TTS 兜底；神经 TTS 只在"必须统一音色"时作为增强项，不承担默认路径。

| 工作 | 人日 |
| --- | --- |
| 950 → 3500 字音频生成与抽检 | 1.5~2 |
| 内置组词/短文音频（可选） | +2 |
| 自定义文本朗读入口（"我的资料"试听/整段朗读） | 1~1.5 |
| `SpeechRouter` + `SpeechEngine` 抽象 + 回退/超时/缓存 | 2~2.5 |
| 系统 TTS 选型/语速/试听（沿用 3.1 A） | 1.5~2 |
| 多音字/姓名读音表与音频变体 | 0.5~1 |
| 回归：自定义单字/词组/整句、缺引擎、低端机 | 2~3 |
| **混合架构合计** | **8~13 人日** |
| 可选：内置神经 TTS（仅自定义文本） | +9~13 人日 |

**决策表**

| 产品目标 | 选择 |
| --- | --- |
| 内置内容要稳，自定义文本能读即可 | **H3 混合（推荐）** |
| 预算/工期紧，只保内置 + 自定义单字 | H2（950/3500 字音频 + TTS） |
| 所有文本必须统一音色 | 全量神经 TTS，但先过 3.3 的 PoC 门槛 |
| 低端机也不能接受系统 TTS 音色 | 只能全量神经，或接受设备差异；没有第三条路 |

#### 3.4.9 隐私与合规

- 预置音频只使用固定的 950/3500 字表，**不包含任何用户自定义内容**；
- 自定义姓名/地址/电话只存在本机 SharedPreferences，TTS 在本机合成，App 无网络权限；
- 如果未来引入云端合成，必须单独做隐私政策与用户同意；当前方案不需要。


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
| 用户自建字（`WordLibrary.pinyin`） | 能查到的来自 `pinyin.txt`，带调；查不到则为空（v1.15 用 TTS 兜底） | 否 |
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
- 用户自己添加的字（`category="我的资料"`）不会被 `seedLibrary` 覆盖（它只遍历 950 字库）；能查到拼音的带调，查不到的为空（需要 TTS 兜底）。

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

### 阶段 v1.13：预置 3500 常用字标准普通话音频

| # | 文件 | 改动 | 说明 |
| --- | --- | --- | --- |
| 0 | `tools/data/cn3500.txt`（新增） | 3500 常用字表（《通用规范汉字表》一级字表），作为音频生成输入 | 与 `SOURCES.txt` 一起记录来源与版本 |
| 1 | `tools/build_char_audio.py`（新增） | 从 `words.json` 取 950 字，并补到 3500 常用字；用 SSML 音素强制读音，生成音频 | 先按 3.1.4 定后端（Azure/Google、真人、MeloTTS），再生成；输出 `audio/chars/<Unicode>.m4a` |
| 2 | `app/src/main/assets/audio/chars/*.m4a`（新增） | 3500 个单字音频 + 23 声母 + 24 韵母音（可复用现有汉字读音） | 命名用码点（如 `5BB6.m4a`），避免路径编码问题 |
| 3 | `app/src/main/assets/audio/SOURCES.txt`（新增） | 音源、发音人、许可、生成日期 | 发布合规 |
| 4 | `utils/CharAudio.java`（新增） | 单例 MediaPlayer：`play(char, onDone)`、`stop()`、`release()`；文件缺失/解码失败回退 `TTSManager.speak(char)` | 复用同一个 MediaPlayer，避免每次 create/release 的延迟与爆音 |
| 5 | `utils/TTSManager.java` | 不新增单字接口 | 由 UI 调用 `CharAudio`，TTSManager 只负责 TTS 兜底，保持单一职责 | — |
| 6 | `ui/HomeFragment.java`、`ui/StudyPagerActivity.java`、`ui/TestActivity.java`、`WordListActivity.java`（以及目前未被调用的 `ui/CardActions.java`） | 点字/播放按钮/考试读题 → `CharAudio.play()`，失败回退 TTS | 覆盖所有"读单字"入口 |
| 7 | `adapter/WordPagerAdapter.java` | `Segment` 增加"音频段"标记；`playNext` 支持"先播音频、再 TTS"的混合序列；拼读的整音节用字音频，声母/韵母用 TTS 汉字提示 | 保留现有逐段高亮逻辑 |
| 8 | `app/build.gradle` | 可选：`androidResources { noCompress += 'm4a' }` | `.m4a` 本身已压缩，通常不需要；确认打包后未二次压缩即可 |
| 9 | `legal/voice/`（仓库外归档，见 3.1） | 按 3.1.4 收齐合同/条款快照/账单/合成清单/验收记录 | 先定音源与授权，再生成音频，避免返工 |

阶段 v1.13 验收：断网、装任意引擎/无中文语音包的手机上，内置单字与自定义单字（3500 内）仍为标准普通话；删掉某个音频文件能自动回退 TTS；APK ≤ 32 MB。

### 阶段 v1.14（按需）

- 同一脚本生成 2840 个组词音频、22 篇短文音频；`Segment` 优先音频；TTS 退为兜底。
- APK 预计 39~49 MB；若嫌大，可只补第 1~3 批（300 字）对应组词，控制 +3~5 MB。

### 阶段 v1.15：自定义文本实时朗读（本次新增前提）

> 目标：让「我的资料」里的单字、词组、整句/短文都能发音，且不破坏内置内容的预置音频体验。

| # | 文件 | 改动 | 说明 |
| --- | --- | --- | --- |
| 1 | `utils/SpeechEngine.java`（新增） | 接口：`speak(text, type, callback)`、`stop()`、`release()`、`isReady()` | `type = CHAR / WORD / SENTENCE` |
| 2 | `utils/SystemTtsEngine.java`（新增） | 包装现有 `TTSManager`；`SENTENCE` 按标点切 ≤60 字 | 复用现有引擎选择/引导逻辑 |
| 3 | `utils/NeuralTtsEngine.java`（可选） | 仅高端设备；懒加载、超时 1500 ms、失败回退 | 默认关闭，见 3.3 |
| 4 | `utils/SpeechRouter.java`（新增） | 单字命中音频 → 音频；否则神经（可选）→ 系统 TTS | 统一入口，替换页面里直接调 `TTSManager` |
| 5 | `utils/CharAudio.java`（新增） | 3500 字音频播放；缺失/解码失败回调路由 | 复用 MediaPlayer，避免爆音 |
| 6 | `ui/CustomTextActivity.java`（新增，可选） | "我的资料"朗读页：整段朗读、逐句高亮、重播/停止 | 也可以先在设置页每行加"试听"按钮，成本更低 |
| 7 | `ui/SettingsActivity.java` + `activity_settings.xml` + `item_custom_text.xml` | 每条资料右侧加"试听"；底部加"朗读我的资料"；朗读引擎/语速入口；内容框改多行并放宽长度（若做长文） | 适老化：按钮 ≥48dp，文案直白 |
| 8 | `WordPagerAdapter.java` | 自定义卡片的 `words` 段不再拼接「整句 + 的 + 字」；长文本走 `usage`/独立朗读页 | 修复 1.4 里"住址…的 朝"的读法 |
| 9 | `WordViewModel.java` | 自定义字补齐拼音（查不到时留空）、清洗 `words`（只取 3 条短词）、保留 `entries` 供朗读页使用；姓名首字按多音字表选读音 | 不改 Room schema，不加迁移 |
| 10 | `assets/library/polyphones.tsv`（新增） | 姓氏/地名多音字读音表（单 shàn、仇 qiú、解 xiè…约 25~30 条） | 防止自定义姓名被预置音频读错 |
| 11 | `audio/chars/{codePoint}_{pinyin}.m4a`（新增） | 多音字音频变体，仅对表内字生成 | 文件数很少，体积可忽略 |

**分形态策略**

- 自定义单字：`SpeechRouter` 查 `audio/chars/{codePoint}.m4a`；命中播音频，未命中系统 TTS。
- 自定义词组：整词一次 `SystemTtsEngine.speak(WORD)`，不拆字。
- 自定义整句/短文：按 `。！？；\n` 切块（每块 ≤60 字），逐块 `speak(SENTENCE)`；支持停止/重播；高亮按块或按 `onRangeStart`。
- 电话/门牌号：先做数字/字母归一化（逐位读或按中文数字），再交给系统 TTS。
- 内置内容：仍走 v1.13/v1.14 的预置音频，不经过系统 TTS。

**验收**

- 自定义单字（3500 内）与内置单字音色一致；3500 外自动回退 TTS，不静默失败。
- 自定义词组不再读成「张三的 三」；整句能完整读完，不截断、不超时。
- 卸载中文语音包/无引擎时，页面给出引导，不崩溃。
- 连续朗读 20 条不同资料，无重叠、无 ANR、无内存增长。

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
| 包体增大 | 19.2 → 31 MB（3500 字）；全量约 40~49 MB | 音频 32kbps 单声道；不放进 `res/raw` 避免重复；发布说明里写清 |
| 自定义词组/整句读错或音色割裂 | 用户最常用的姓名/地址体验受损 | 引擎选择 + 语速/音调 + 试听；高端设备可选神经；保留"改用系统朗读"开关 |
| 自定义姓名多音字读错 | 「单」读成 dān 等 | `polyphones.tsv` + 姓氏音频变体；未命中回退 TTS |
| 自定义内容过长 | 超过 30 字被截断/输入不了 | 若产品需要长文，先把内容框改多行并放宽 `maxLength`；TTS 按标点切块 |
| 自定义内容隐私 | 姓名/地址/电话泄露 | 全部本机 SharedPreferences + 本机 TTS；无网络权限；预置音频只用固定字表 |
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
4. 记录 APK 体积（v1.12 应仍约 19.2 MB；v1.13 应 ≤ 32 MB；v1.14 应 ≤ 50 MB）。

### 7.2 数据与拼音

1. 跑 `python3 tools/build_word_pinyin.py --check`：确认 50 处修正全部生效、不含 `v`、0 处无法解释的差异。
2. 逐字核对附录 A 的 50 个字：卡片拼音、拼读提示、组词读音三者一致；重点看 无 wú、女 nǚ、绿 lǜ、薄 bó、了 liǎo、校 xiào、率 lǜ。
3. 打开收藏页：拼音带调、不裁切；`nǚ / lǜ` 显示正确。
4. 设置里添加一个 3500 内的自定义字：拼音应带调（来自 `pinyin.txt`）；再添加一个 3500 外的生僻字，确认拼音可能为空时页面不崩、朗读回退 TTS。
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
6. 3500 字覆盖：`unzip -l app-debug.apk | grep audio/chars`，文件数应为 3500（+ 多音字变体）；随机抽 200 字试听（至少 150 个不在原 950 内）。
7. 自定义字专项：添加一个 3500 内的自定义字（如「楠」）与一个 3500 外的生僻字，前者应走音频、后者回退 TTS。

### 7.5 自定义文本专项（v1.15）

1. 在设置页添加三组资料：姓名（含一个 3500 外生僻字）、住址（长句）、单位（词组），加入字库。
2. 打开对应的自定义字卡：确认拼读、组词、场景、巧记都能读；v1.15 后不再出现「整句 + 的 + 字」的读法。
3. 在「我的资料」点试听/整段朗读：单字命中预置音频；词组整词读；整句按标点切块，能停止/重播。
4. 3500 外的生僻字：自动回退系统 TTS，不静默失败、不崩溃；无中文语音包时出现引导。
5. 连续朗读 20 条不同资料：无重叠、无 ANR、无内存持续增长；锁屏/来电打断后能恢复。
6. 从 3500 字表随机抽 200 字（其中至少 150 个不在原 950 内）：音频全部存在、读音正确；抽检 10 个姓名/地址样本，统计命中率并记录。

### 7.6 验收指标

- 拼音：950 字抽检 100 字，读音/声调/`ü` 正确率 100%；50 处历史错误全部修正。
- 拼读：所有 TTS 文本中不再出现拉丁字母。
- 音频：3500/3500 单字覆盖（+47 音素）；单字首响 < 200 ms（中端机）。
- 自定义文本：单字/词组/整句三种形态都能发音；整句不截断、不超时；生僻字回退 TTS 成功。
- 包体：v1.12 ≤ 19.5 MB；v1.13 ≤ 32 MB；v1.14 ≤ 50 MB。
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

> 统计口径：按 `PinyinHelper.stripTone()` 的去调规则比较，47 条音节不同 + 3 条仅 `ü` 不同 = 50 条。实际重生成时又发现 5 条声调错误（呢/罗/只/地/佛），已一并写入 `tools/pinyin_overrides.tsv`，合计 55 条。

## 附录 B：音频体积测算

| 内容 | 数量 | 单条时长假设 | 32 kbps 体积 | 备注 |
| --- | --- | --- | --- | --- |
| 单字（现有字库） | 950 | 0.8 s（含静音） | ≈ 3.0 MB | v1.13 基础 |
| 单字（扩到 3500 常用字） | 3500 | 0.8 s | ≈ 11.2 MB | 覆盖自定义单字 |
| 声母 + 韵母音 | 47 | 0.8 s | ≈ 0.15 MB | 可与单字同批录制 |
| 组词 | 2840 | 0.7 s | ≈ 8 MB | 按需；也可只做前 3 批 |
| 短文 | 22（994 字） | 4 字/秒 | ≈ 1 MB | 按需 |
| 小计：3500 字 + 音素 | — | — | ≈ 11.4 MB | APK 19.2 → ≈ 30.6 MB |
| 小计：全部内置内容 | — | — | ≈ 20.3 MB | APK 19.2 → ≈ 39.5 MB |
| 参考：仅 950 字 + 音素 | — | — | ≈ 3.2 MB | APK 19.2 → ≈ 22.4 MB |

编码建议：AAC-LC 32 kbps / 单声道 / 22.05 或 24 kHz（兼容性最好）；Opus 24 kbps 可再省 30%，但个别老机型/容器的兼容性需要验证，不作为首选。

## 附录 C：相关文件索引

- 朗读：`app/src/main/java/com/easyword/learn/utils/TTSManager.java`、`TtsGuide.java`、`SequenceSpeaker.java`
- 卡片与分页：`adapter/WordPagerAdapter.java`（`buildSegments`、`playNext`、`onBindViewHolder`）
- 拼音工具：`utils/PinyinHelper.java`
- 字库与回填：`utils/WordLibrary.java`、`data/WordRepository.java`、`data/WordDao.java`
- 自定义文本：`utils/CustomText.java`、`ui/SettingsActivity.java`（`mergeCustomText`/`pickBatch`）、`viewmodel/WordViewModel.java`（`analyzeCustomText`/`addCustomChars`）
- 展示：`res/layout/item_word_card.xml`、`res/layout/item_favorite_word.xml`、`adapter/FavoriteWordAdapter.java`
- 数据：`app/src/main/assets/library/words.json`、`pinyin.txt`、`passages.json`、`SOURCES.txt`
- 脚本：`tools/build_library.py`、`tools/build_pinyin.py`、`tools/fetch_strokes.py`
- 规划新增：`utils/SpeechRouter.java`、`utils/SpeechEngine.java`、`utils/SystemTtsEngine.java`、`utils/CharAudio.java`、`ui/CustomTextActivity.java`、`assets/library/polyphones.tsv`、`tools/data/cn3500.txt`
- 构建：`app/build.gradle`（`versionName 1.11`、`minSdk 24`、`compileSdk 34`）、`gradle/wrapper/gradle-wrapper.properties`

> 第一批（不依赖音源）的拼音数据、拼读、TTS 设置与多音字表已落地，改动清单与验证步骤见 `docs/tts-pinyin-batch1-changes.md`。
