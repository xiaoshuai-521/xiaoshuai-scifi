---
name: xiaoshuai-scifi
description: >
  小帅「科幻挑战日志」剪辑引擎：深蓝底 + 青绿刻度 + 白卡资料页 + 右下圆窗人像 + 章节角标 +
  自制扫描/多卡旋转片段 + 结尾点赞关注条，每 2 秒必有一个元素变化，全程不用剪映原生特效。
  当用户要把一条口播原片剪成日更挑战日志、要求「科幻感 / 不要老年特效 / 多用画中画 /
  左上角文字大一点 / 结尾求关注」时使用；也用于复用同一套版式换文案出下一期。
metadata:
  version: "1.0.0"
  style: "navy-teal-scifi"
  canvas: "1080 × 1920 @ 30fps"
  depends: "skills/xiaoshuai-editor（build_draft / shots）"
---

# xiaoshuai-scifi · 科幻挑战日志

把一条真人口播原片，剪成「挑战日志」式的日更视频：资料页铺满、人像收进右下圆窗、
章节角标每两秒换一次、中间插两段自制图形片段（扫描读数 / 三张资料页翻转）、结尾给点赞关注条。

**科幻感只来自三件事**：贯穿全片的时间刻度、精确排版、资料页与真人来回。不靠滤镜、故障、
闪粉这类剪映原生特效——用户明确说过「不要剪映中那些老年特效」。

## 什么时候用

- 当天有一条口播原片，想剪成系列化日更（如「从 0 进入 AI 赛道 · 第 N 天」）。
- 手里有可公开引用的截图（研究报告、课程页、产品页），要把它做成可信的资料页而不是贴纸。
- 用户要求节奏快、每两秒有变化、结尾求赞求关注。

## 输入

1. `plan.json`：内容与时间点（模板见 `examples/plan_挑战日志_模板.json`）。
2. 原片：`plan.video`，相对 plan 文件解析。烧录字幕必须是**白粗体 + 黑描边**，不要
   绿底白字方块——圆窗页靠原片自带的字幕就够，重绘反而叠字。
3. 截图：放进 `plan.scifi.assets` 目录，或写绝对路径。用 Playwright 抓：
   `page.set_viewport_size({"width": 1080, "height": 1400})`，`channel="chrome"` 无头即可。

## 一条命令

```powershell
python skills\xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json
python skills\xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --replace      # 同名草稿先删
python skills\xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --skip-render  # 只改镜头时间时复用素材
python skills\xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --draft-root D:\DSH-Temp\try\drafts
```

脚本做五件事：渲染资料页 MP4（前后各留 0.2s）→ 出章节角标与 CTA 的透明 PNG → 把扫描与
三卡旋转烘进原片（cutaway 片段）→ 合成 `assets/resolved_plan.json`（shots + overlays）→
调 `xiaoshuai-editor` 的 `build_draft` 出剪映草稿。

## 自动成稿（转写 → 计划 → 编译）

```powershell
# 1. 从原片烧录字幕转写（本机无 ASR，靠 OCR）
python skills\xiaoshuai-scifi\scripts\transcript.py D:\剪影\11月29日.mp4 work_1129\transcript.v1.json --verify 8
# 2. 让千问按转写写成 plan 草稿（校验不过会自动把问题回喂重试，最多 3 次）
python skills\xiaoshuai-scifi\scripts\plan_draft.py work_1129\transcript.v1.json `
  --video D:\剪影\11月29日.mp4 --name 小帅_11月29日_第13天_挑战日志_v7 `
  --day "DAY 13" --ep "EP.04" `
  --draft plans\plan_v7.draft.json --out plans\plan_11月29日_自动成稿_v7.json
# 3. 只改转写时重编译，不重新问模型
python skills\xiaoshuai-scifi\scripts\plan_compile.py plans\plan_v7.draft.json `
  --transcript work_1129\transcript.v1.json --out plans\plan_11月29日_自动成稿_v7.json `
  --video D:\剪影\11月29日.mp4 --name 小帅_11月29日_第13天_挑战日志_v7 --day "DAY 13" --ep "EP.04"
```

- `transcript.py`：裁 y1400–1800 字幕带、5fps 采样、只在字幕变化时 OCR（rapidocr rec-only），
  输出 `cue_id / start / end / text / raw_text / confidence / evidence_frame`；`--verify N` 用
  det+rec 慢速识别抽检相似度，`--band TOP BOTTOM` 换片源时调字幕带。
- `plan_draft.py`：把转写渲染成 prompt，直接让模型写 plan；编译层 `validate()` 查字数、时间重叠、
  `cue_id` 引用、页型必填、模板页 ≤3/16、章节 9–13，不过就把问题清单回喂重试。
- `plan_compile.py`：**唯一时间来源是 cue**（原片秒数直接当页起止）；重绘字幕挑一条能塞进两行的
  整条 cue 并保留原片换行（避免把 agent 切成 a/gent）；`bursts` 留空、`cta` 自动放片尾 3.4s。
- 现状：OCR 专名会错（剪映→映、skill→ki），planner 页型偏保守（容易连用 lines），成稿仍需
  人工过一遍；这两项是 v7 下一轮要改的。

## plan 数据模型

顶层与 `xiaoshuai-editor` 一致：`name`、`video`、`caption_top`、`caption_style`、`shot_wipe`、
`shot_captions`。科幻相关全部收在 `scifi` 里：

| 键 | 含义 |
| --- | --- |
| `episode` | `{label, day, ep}`，如「挑战日志 / DAY 01 / EP.01」 |
| `chapters` | `[[秒, 标签], ...]`，角标出现点与章节词；每 2 秒左右一个 |
| `pages` | 资料页数组，`kind` 取 `target` / `research` / `log` / `screen` / `compare` / `lines` / `calendar` / `proof` / `route` / `listen` |
| `bursts` | 自制片段数组，`kind` 取 `scan` / `spin` |
| `cta` | `{start, dur, left:[标题,副标题], right:[标题,副标题]}` |
| `circle` | 覆盖圆窗几何：`diameter / x / top / rim / face_y` |
| `assets` | 派生素材目录，相对 plan 文件 |

`pages[]`：`id`、`start`、`dur`、`kicker`、`title`、`preview_at`；`target` 另有
`small / big / axis / foot / day`；`research` 有 `image`（别名 `source`）、`crop`、
`caption`（来源行）、`scope`；`log` 有 `image`（别名 `shot`）、`crop`、`caption`、
`rows[{at,label,value}]`、`rows_y`（行起始 y，默认 740；没有卡片图时调到 560 更紧凑）、
`scale{at,text,right}`。三个页面都必须写 `line` 与 `reason`
（进草稿的镜头说明，build_draft 会校验）。

另两种页面（v2 加的画中画密度用）：
`screen` = `title` + 白卡 + `caption` + `note`，卡片三选一：`image`+`crop`（截图）、
`rows[{label,value,accent}]`（列表）、`code[{t,style}]`（命令/输出，`style` 取
`cmd / out / dim / ok`），高度自适应、`card_h` 可强制；
`compare` = `before` / `after` 各 `{src, start, crop?}` 双面板剪前剪后，可选 `title`、
`labels`、`panel_y`、`title_y`、`note`；`crop` 用来先把原片底部的烧录字幕裁掉，
否则面板里的小字幕会和页面下方重绘字幕重复。两个 `start` 要避开柔擦过渡。每页还可用
`circle:{diameter,x,top,rim,face_y}` 单独覆盖圆窗。

「标题 + 白卡 + 圆窗」是最容易被观众认成模板的一组，整期占比压到 3/15 左右，其余用下面五种原型
（`scifi_styles.py`，都只画图形、不依赖原生特效）：

- `lines`：整帧大字页，`kicker` + `title` + `lines[2–3 条]`（左侧青条，按 `0.35 + 0.45*i` 逐条点亮）
  + `caption` / `note`。判断句（「日更做不到」「剪给谁」「省多少」）直接切回这种页或真人，不要压白卡。
- `calendar`：两行七格日历，`cells` / `filled` / `light_at`（第 `filled+1` 格点亮时刻）/ `cols` /
  `cell` / `gap` / `grid_y`，底部 `left` / `right` 两端对齐。用于「连续第 N 天」。
- `proof`：单张截图定点取证，`image` + `crop` 套白卡，`pos`（`[左,上]`）与 `card_y` 固定落点，
  `ring` 画青绿描边框、`label` 出小 chip。两拍用**同一个 `pos` / `card_y`** 就是同位置匹配切
  （仓库名 → Release 版号）。
- `route`：横向三站路线，`stops[{at,label,value}]`，`line_y` 默认 760、`x0/x1` 默认 150/1770，
  每个 `at` 点亮一站并在下方写结果。三步出片、三步准备这类「一个长镜头三拍」用它。
- `listen`：`before` / `after` 各 `{src, start, crop?}`，按 `switch` 秒硬切，左上 chip 依次写
  「剪前 · 原片」「剪后 · skill 出稿」。注意：主时间线若不剪短，两段声音完全一样，这一页只证明
  画面对比；要听出停顿差异得先用 `audio.muted` 剪短主轨。

### 证据页（`evidence`，v9+）

真实截图（浏览器页面 / 仓库 / 发布页 / 产品界面）单独成一类页面，字段：

- `layout`：`card`（白卡内嵌截图，默认，保留圆窗）/ `half`（截图铺满上半屏 + 下方 2 行说明 + 圆窗）/ `full`（截图整屏，自动 cutaway、不出圆窗）。
- `src` + `crop`：截图路径（相对 assets）与取景框；`effect` 可选 `box`（定位框）/`detail`（全图后切细节）/`zoom`（缓慢推近）。
- `tags`：最多 4 个青描边小胶囊，排在标题下 y336。
- `note`：说明文字，`\n` 分行、最多 3 行（宽度上限 half 660 / full 940）；`source`：出处，放最底，超宽自动截断加「…」。
- **清晰度**：直接截浏览器原生 2×（Playwright `viewport 1280×1600, dpr=2` → 2560×3200），按卡片比例裁 `full 1440×1726` / `half 1440×1073`，显示只缩到约 0.70×；不要再拿 800 宽的图放大到 936。
- **校验**：`python scifi_qa.py plan.json --materials materials.json`——真实图页 ≥ max(3,⌈P/3⌉)、≥3 个来源、同源 ≤2 页且不相邻、可见面积 ≥264000px²、放大 ≤1.2×、字高 ≥36（full/half 放宽到 22）、静读 ≥1.5s；不通过直接拒绝计划。

页面 `mode` 缺省 `pip`（铺满 + 右下圆窗），写 `cutaway` 则整页铺满、不出圆窗（大字卡、代码、终端、
草稿箱这类不需要人的页）。整期可以完全不用 `shot_wipe`（硬切 + 同位置匹配切 + 页内逐点点亮），
比每 2 秒一次横擦稳得多。

柔擦：`shot_wipe` 支持 `mode`——`wipe`（默认，横向柔边扫过）与 `fade`（整帧交叉溶解，
切点密、画面元素多时更稳，不晕）；`frames` 取 5–14，`fade` 建议 10。

音频（可选，v3 起）：`audio: {"muted": [[起,止]], "clips": [{"src","start","dur","volume"}]}`。
`muted` 把主轨对应段拆成 `volume=0`，`clips` 会用 ffmpeg 抽成 m4a 再挂到「对照音」轨——做
「先听原版、再听剪后版」时，先把两段音频各剪短，才能真的听出停顿差。

`bursts[]`：`scan` 用 `readout:[两行读数]`（只能拉丁字符，MONO 字体没有中文字形；读数与
SCAN% 都带深色底板，免得压在亮背景或光带上读不出）；`spin` 用 `header / labels / thumbs`
（缩略图取对应 page 的 `preview_<id>.png`）。

## 版式常量

- 色板：底 `#101B26`、面板 `#172936`、主文字 `#F2F5F3`、次文字 `#B5C3CA`、青绿 `#87DEC9`、
  弱刻度 `#49616C`、白卡 `#F7F8F5`。
- 字号（v6 起页面层整体放大约 20%）：目标大标 140、页标题 72–78、正文行 56、日志行 46/54、
  来源 36–44、代码 32、底部重绘字幕 56（`y=1600`，无底板，带 3px 下沉阴影）。
- 圆窗：直径 280、左上 `(736, 1140)`、`face_y 0.135`、双圈 `#87DEC9 / #E9F3EE`，
  右手抬到胸口时也不出圈；圆窗要保住双眼、嘴、下巴。
- 角标：底板 `(40,44)-(556,272)`，栏目标签 48px、章节 60px、胶囊底线 y246。
- 页面层放大后有两处固定几何要跟着改：`route` 用 `title_y 296 / line_y 880 / thumb_w 200 / thumb_h 356`，
  `listen` 用 `panel_h 700 / caption_y 1046 / note_y 1108`；改字号后先按行算宽度、再抽帧看有没有压图。
- 三卡面板：`(32,1120)-(1048,1490)`，卡片 168×286 顶部 1186——**面板不得高过 y≈1120**，
  否则挡嘴；字幕区 1500 以下不动。
- CTA：`(48,1704)-(1032,1896)`，左点赞右关注，拇指用三段实心圆角块拼。

## 风格切换（`scifi.tone`，2026-12-05 起）

剪辑风格随内容走，先判断基调再选 tone：

- `bright`（默认）：深蓝科幻、圆窗、资料页、角标、CTA，适合挑战日志 / 进展汇报。
- `down`：冷灰蓝、几乎不露脸、无圆窗、无资料页、无扫描动效、无 CTA，适合私密、低落、坦白类内容。
  色板：底 `#0C1114`、面板 `#141B20`、主文字 `#DCE1E3`、次文字 `#8E99A0`、青绿 `#7C9AA2`、弱刻度 `#39474E`。
  注意：这套「去掉所有元素、整屏压黑字卡」的 down 版已被用户否掉（2026-12-05），只保留作踩坑记录；
  低落题材改用下节「低落日志版」（保留骨架、只降气质）。
- 切换方式：计划里写 `"scifi": {"tone": "down"}`，`build_scifi.main()` 读计划后会立刻 `set_tone()`；
  不改代码默认值，`bright` 行为完全不变。

`down` 的三个构件：

1. `veil` 字卡（`bursts[]` 里 `kind:"veil"`）：压在人物上的一张整屏字卡，字段
   `kicker / text（可 \\n 两行）/ sub / mark / text_y（默认 838）/ kicker_y（默认 706）/ size`。
   竖向压暗渐变是 118 → 150 → 250：**底部 alpha 必须到 250 左右**，否则原片烧录字幕会透过字卡
   变成双层字幕（本轮返工过）。字卡居中排版、只写一句话。
2. 全片 `grade`：`"scifi": {"grade": true}` 时把 `hud.mood_layer()` 存成 `assets/grade_down.png`，
   计划里再手写一条 overlay：`{"file": "<assets>/grade_down.png", "start": 0, "dur": <片长>,
   "static": true, "track": "调色"}`。`build_draft.add_overlay(static=True)` 不加淡入淡出，
   自定义 `track` 会先于「叠加」建轨，保证调色层在角标下面。
3. 极简角标：`tone=down` 时 `hud.badge()` 自动只画细竖线 + 小字，不铺深色底板。

注意：改了 `scifi_hud` 的字卡/渐变常量后必须**全量重渲**（`build_scifi.py` 不带 `--skip-render`），
`--skip-render` 只会复用旧的 `burst_*.mp4`。验收时卡段与原片段各抽 3–4 帧，确认：字卡盖住烧录字幕、
人脸没被字卡遮死、原片段落亮度与字卡段落不跳。

**整屏页面/字卡的片必须写 `"caption_top": 1.0`**（2026-12-05 踩过）：`shots.py` 默认
`caption_top=0.76`，会把 `cutaway`/`veil` 画面裁到上 76%、底部 460px 贴主轨原片的字幕带；
不写这一项，字卡就只剩上半屏、底部透出原片烧录字幕（看起来像「特效没显示/双层字幕」）。
`caption_top: 1.0` 时 `band == HEIGHT`，整帧铺满、不再叠字幕带；`shot_captions` 为真的计划
（v9、12月3日）同样必须是 1.0。

## 低落日志版（journal，2026-12-05 夜起）

用户对「down = 去掉所有元素」不满意，明确要求：**保留 skill 骨架，只把气质压低**。低落、坦白、求建议
这类内容走这个版式（仍然是 `"scifi": {"tone": "down"}`，但页面由 `scifi_journal.py` 画）：

- 视觉：深蓝页边 `#101B26` + 灰白纸卡 `#DCE1DF` + 淡横线纸 + 左上角细刻度 + 页脚署名，右上角页码；
  右下圆窗照常出现（信息页），标题墨色 `#202D34`、强调 `#37695E`，字幕仍是深色圆角条 + 白字。
- 页面 kind：`quote`（引语，`title / note`）、`number`（`title / small / big / foot`，可选
  `progress:{label,value,goal,fraction}` 画一条「目前进度」线）、`timeline`（`nodes[{head,sub}] / foot`）、
  `diary`（`date / groups[{label,text}]`）。
- 全屏图形：`bursts[]` 里 `kind:"readout"`（`kicker/title/rows[{label,value,note}]`，逐行点亮）与
  `kind:"flip"`（`kicker/title/cards[{name,note}]`，三张卡片依次翻面）；`cta` 走 `scifi_journal.cta()`，
  `tone=down` 时自动换成透明细线 + 一句话 + 底部渐暗。
- 命令不变：`build_scifi.py plans\plan_12月5日_低落日志版.json --draft-root "D:\剪影\JianyingPro Drafts" --replace`，
  样片示例见 `plans\plan_12月5日_低落日志版.json`（13 页 + 2 图形 + 4 角标 + CTA，95.27s）。
- 三条硬规矩：
  1. 图形帧返回前必须 `_opaque(base)` 压到 NAVY——PIL 4 元组 `fill` 会直接写 alpha，半透明字幕条/
     淡入卡片会让原片烧录字幕透出来（成片像「字幕条里还有旧字幕」）。
  2. 页码放右上角，别放纸面右下：圆窗圆心 (876,1280) 会盖住 y≈1384 的页码。
  3. `caption` 用转写原句（只清 OCR 错字），不要写概括句；窗口按 cue 时间切，标题可以提炼。
- 验收：抽 13 页 + 2 图形 + 首尾人像各一帧，看纸面亮度（Y′ 210–230）、圆窗人脸、字幕条无双层、
  无半屏黑；再听一遍字幕与音频是否同句。

## 文案

屏上文字决定了「像人写的」还是「像 AI 拼的」。2026-12-01 的做法是：先让中文口语模型出初稿，再按字段改。

- **初稿**：千问 `qwen3.7-plus`（`POST https://opencode.ai/zen/go/v1/messages`，头 `x-api-key` +
  `x-opencode-session`，Python 必须带浏览器 UA，否则 Cloudflare 403）。简报里给全事实清单 + 每页字数硬限，
  并明确禁用三段并列、名词标签、空话大词、宣传腔。
- **必须自己重写**：chapters 时间点、`stats` 数字、URL、计数——模型会编时间、把数字重复塞进 rows、把长仓库名硬折行。
- **字数**：kicker ≤ 8；title ≤ 7 字/行、最多两行；lines/rows 每行 ≤ 12；caption ≤ 14；note ≤ 18；
  代码行 ≤ 26 字符（含中文时走 REG，否则 MONO 会出方块）。
- **口吻**：第一人称、说人话、允许不完美（「时间真不够」「成片我自己都看不下去」）；具体数字比形容词有力
  （「以前两小时 / 现在粗剪 20 分钟 / 脚本跑 43 秒」）。
- **同一页只留一个结论**：标题是结论，支撑行是证据，`caption` 才是补一句人话，别三处重复。

## 验收清单

1. 草稿：`duration` = 原片时长（44.98s 原片 → 44.967s / 1349 帧，30fps），轨道
   `main 1 / 作品展示 5 / 镜头柔擦 10 / 展示字幕 6 / 叠加 15`，`effects 0`、`stickers 0`。
2. 1080×1920 抽帧看：目标页大字与刻度、研究页 ILO 标题与来源、日志页课程标题与两行计划。
3. 360×640 缩看：页标题、金额、来源机构、重绘字幕仍可读。
4. 同一帧不出现「原片烧录字幕 + 重绘字幕」双层——资料页段才写 `shot_captions`。
5. 角标不压资料页、不压三卡面板、结尾前最后一个角标在 CTA 之前退净。
6. 32.8s 三卡面板不挡脸、不压字幕；41s 起 CTA 不压字幕。
7. 剪映 11.9 实际打开草稿拖动检查（只能文件级验证时，交付里写「客户端实开待验证」）。

## 已知坑

- **cutaway 必须带 pad**：预合成窗口前后各多取 3 帧，素材只有正好 dur 秒会报「素材长度不足」。
  本脚本已按 `PAD = 0.2` 提前起点、加长素材，plan 里 `src_start` 也是 0.2。
- **别给 cutaway 配 shot_captions**：原片自带白粗字黑描边，重绘就是双层字幕。
- **角标裁剪**：脚本按「不与镜头区间重叠、不超过下一章、不超过下一个镜头或 CTA」自动算时长；
  想强制某段角标，就在 plan 顶层 `overlays` 里手写一条。
- **BOM**：PowerShell 改过 plan 会带 BOM，`load_plan` 用 `utf-8-sig` 读取；自己写文件时也别省。
- **编码器**：优先 `imageio_ffmpeg` + libx264 `-preset veryfast -crf 17`；没有就退
  `xiaoshuai-editor/common.py` 的 `find_ffmpeg()` + mpeg4。两条路径画面质量差一档，别用 mp4 体积判断。
- **素材真实性**：没有当天素材时不要拿别的日期的截图冒充；宁可整段真人。
- **示例模板的落点**：`examples\plan_挑战日志_模板.json` 的 `scifi.assets` 指向
  `work_1117v2\assets`（与 v3 成片共用），首次运行会覆盖同名 `page_*.mp4` / `burst_*.mp4`；
  想隔离就改成自己的目录。图片路径按 plan 文件解析，换目录时记得一起改。
- **自动成稿的页型约束**：`lines` ≤6 页，且全片至少各 1 次 `calendar`、`route`、2 次 `screen`
  （校验会拒绝）；`stats` 是**可选**的（有真实数字才写，写了就必须正好 3 格，绝不为了版式编数字）；
  `code` 每行可写字符串或 `{"t","style"}`。片长 <60 秒时章节/页数自动放宽到 7–11 / 9–13。
- **`scifi.assets` 别写 `"../"`**：相对 plans 目录解析，会落到项目根（`page_p*.mp4`、`preview_p*.png`、
  `hud_*.png` 一行行散在 `D:\xiaoshuai\剪辑\` 下）。用 `plan_compile.py --assets ../work_1203/assets`
  给每期单独一个缓存目录。
- **千问偶发卡死**：非流式请求偶尔不返回，`scifi_llm.ask` 现在是 300s × 4 次自动重发；
  单次正常 30–200s，超时别以为计划写坏了，看重发日志即可。
- **OCR 专名会错**：转写里 `tagent`（agent）、`skil`（skill）、`映`（剪映）这类错字会直接进重绘字幕。
  先用 `work_1129\transcript.v1.md` 校对、写 `corrections.json` 再 `--apply`，或直接改 plan 里
  的 `shot_captions`；别指望 OCR 自己修。
- **千问 planner 很慢**：每次 400–500s，校验失败重试更久；改文案优先手改 draft json 再
  `plan_compile.py` 重编译，不要为了几个字重跑模型。
- **`veil` 与 `grade` 的踩坑**：字卡段底部渐变不到 250 会露出烧录字幕（双层字幕），改了渐变或字卡坐标
  必须全量重渲；`grade` 必须走自定义 `track:"调色"` + `static:true`，和角标同轨会 `SegmentOverlap`。
- **`--skip-render` 的边界**：它只跳过「页面/片段重渲」，草稿组装仍会重建；适合「页面已确认、只调计划结构」
  的返工。剪映草稿里的素材是绝对路径，返工也要直接建到真实草稿根，别再从临时根拷贝。

## 与 xiaoshuai-editor 的关系

本 skill 不重复实现草稿组装：资料页与片段都变成 `shots`，角标与 CTA 变成 `overlays`，
最终交给 `skills/xiaoshuai-editor/scripts/build_draft.py`。因此 `shots.py` 必须支持
`circle_x`、`circle_rim` 与 `plan["caption_style"]`，`build_draft.py` 必须支持
`plan["overlays"]`（「叠加」轨）——这三处扩展随 v3 已合入 xiaoshuai-editor。
- `evidence` 整页/半页的 `note`/`source` 必须停在 y≈1560 以上：重绘字幕在 y=1600，压到就被盖住。
- 截图直接用原生 2× 图按卡片比例裁、显示只缩不放；`scifi_qa.py --materials` 里的 `file` 要写成相对 materials.json 的路径，换裁切后同步 sha256。
