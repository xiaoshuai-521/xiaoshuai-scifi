---
name: xiaoshuai-scifi
description: >
  科幻「挑战日志」剪辑引擎：深蓝底 + 青绿刻度 + 白卡资料页 + 右下圆窗人像 + 章节角标 +
  自制扫描 / 多卡旋转片段 + 结尾点赞关注条，每 2 秒必有一个元素变化，全程不用剪映原生特效。
  当用户要把一条口播原片剪成日更挑战日志、要求「科幻感 / 不要老年特效 / 多用画中画 /
  左上角文字大一点 / 结尾求关注」时使用；也用于复用同一套版式换文案出下一期。
metadata:
  version: "1.0.0"
  style: "navy-teal-scifi"
  canvas: "1080 × 1920 @ 30fps"
  depends: "xiaoshuai-editor（build_draft / shots）"
---

# xiaoshuai-scifi · 科幻挑战日志

把一条真人口播原片，剪成「挑战日志」式的日更视频：资料页铺满、人像收进右下圆窗、
章节角标每两秒换一次、中间插两段自制图形片段（扫描读数 / 三张资料页翻转）、结尾给点赞关注条。

**科幻感只来自三件事**：贯穿全片的时间刻度、精确排版、资料页与真人来回。不靠滤镜、故障、
闪粉这类剪映原生特效——这类素材通常一眼就显旧。

## 什么时候用

- 当天有一条口播原片，想剪成系列化日更（如「从 0 进入某个赛道 · 第 N 天」）。
- 手里有可公开引用的截图（研究报告、课程页、产品页），要把它做成可信的资料页而不是贴纸。
- 用户要求节奏快、每两秒有变化、结尾求赞求关注。

## 输入

1. `plan.json`：内容与时间点，结构见下文；模板在 `examples/plan_example.json`。
2. 原片：`plan.video`，相对 plan 文件解析。烧录字幕必须是**白粗体 + 黑描边**，不要
   绿底白字方块——圆窗页靠原片自带的字幕就够，重绘反而叠字。
3. 截图：放进 `plan.scifi.assets` 目录，或写相对 / 绝对路径。用 Playwright 抓：
   `page.set_viewport_size({"width": 1080, "height": 1400})`，`channel="chrome"` 无头即可。

## 一条命令

```powershell
python xiaoshuai-scifi\scripts\build_scifi.py xiaoshuai-scifi\examples\plan_example.json
python xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --replace      # 同名草稿先删
python xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --skip-render  # 只改时间时复用素材
python xiaoshuai-scifi\scripts\build_scifi.py plans\plan_xxx.json --draft-root D:\temp\drafts
```

脚本做五件事：渲染资料页 MP4（前后各留 0.2s）→ 出章节角标与 CTA 的透明 PNG → 把扫描与
三卡旋转烘进原片（cutaway 片段）→ 合成 `assets/resolved_plan.json`（shots + overlays）→
调 `xiaoshuai-editor` 的 `build_draft` 出剪映草稿。

## plan 数据模型

顶层沿用 `xiaoshuai-editor`：`name`、`video`、`caption_top`、`caption_style`、`shot_wipe`、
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

`pages[]` 必有 `id`、`start`、`dur`、`kicker`、`preview_at`，以及进草稿的镜头说明 `line`、
`reason`（`build_draft` 会校验）。三种 `kind` 的差异：

- `target`：`small`、`big`、`day`、`axis:[左,右]`、`foot:[说明,补充]`。
- `research`：`title`、`image`（别名 `shot` / `source`）、`crop`、`caption`（来源行）、
  `scope:[小标题, 行1, 行2]`、可选 `box` / `inset` / `title_y`。
- `log`：`title`、`image`、`crop`、`card_caption`、`rows:[{at,label,value}]`、
  `rows_y`（行起始 y，默认 740；没有卡片图时用 560 更紧凑）、`scale:{at,text|label,right}`、
  可选 `card_at` / `box` / `inset`。
- `screen`：通用白卡页，`title` + 卡片 + `caption` + `note`；卡片内容三选一——`image`+`crop`
  放截图，`rows:[{label,value,accent}]` 放列表，`code:[{t,style}]` 放命令行/输出（`style` 取
  `cmd` / `out` / `dim` / `ok`）。卡片高度按内容自适应，`card_h` 可强制；`rows_y` 同样可用。
- `compare`：剪前剪后双面板，`before` / `after` 各给 `{src, start, crop?}`（`start` 是素材内
  时间；`crop:[x,y,w,h]` 用来先裁掉原片底部的烧录字幕，否则面板里的小字幕会和页面下方的
  重绘字幕重复），可选 `title`、`labels:[左,右]`、`panel_y`、`title_y`、`note`。两个时间点
  要避开柔擦过渡，否则面板会出现暗带。

柔擦：`shot_wipe` 的 `mode` 取 `wipe`（默认，横向柔边扫过）或 `fade`（整帧交叉溶解，
切点密、画面元素多时更稳、不晕）；`frames` 取 5–14，`fade` 建议 10。

每个页面还可以带 `circle:{diameter,x,top,rim,face_y}` 覆盖全局圆窗（同一期里换构图时用），
以及 `mode`：缺省 `pip`（铺满 + 右下圆窗），写 `cutaway` 则整页铺满、不出圆窗。

「标题 + 白卡 + 圆窗」最容易被观众认成模板，整期占比压到 3/15 左右，其余用下面五种原型
（`scifi_styles.py`，全部只画图形、不依赖剪映原生特效）：

- `lines`：整帧大字页，`title` + `lines[2–3 条]`（左侧青条，按 `0.35 + 0.45*i` 逐条点亮）+
  `caption` / `note`。判断句（「日更做不到」「剪给谁」「省多少」）直接切这种页或真人，别压白卡。
- `calendar`：两行七格日历，`cells` / `filled` / `light_at`（第 `filled+1` 格点亮时刻）/ `cols` /
  `cell` / `gap` / `grid_y`，底部 `left` / `right` 两端对齐。用于「连续第 N 天」。
- `proof`：单张截图定点取证，`image` + `crop` 套白卡，`pos:[左,上]` 与 `card_y` 固定落点，
  `ring` 画青绿描边框、`label` 出小 chip；两拍用**同一个 `pos` / `card_y`** 即同位置匹配切
  （仓库名 → Release 版号）。
- `route`：横向三站路线，`stops:[{at,label,value}]`，`line_y` 默认 760、`x0`/`x1` 默认 150/1770，
  每个 `at` 点亮一站并在下方写结果；「一个长镜头三拍」用它。
- `listen`：`before` / `after` 各 `{src, start, crop?}`，按 `switch` 秒硬切，左上 chip 依次写
  「剪前 · 原片」「剪后 · 成稿」。主时间线若不剪短，两段声音完全一样，这一页只证明画面对比；
  要听出停顿差异得先用 `audio.muted` 剪短主轨。

整期可以完全不用 `shot_wipe`（硬切 + 同位置匹配切 + 页内逐点点亮），比每 2 秒一次横擦稳得多。

音频（可选）：`audio: {"muted": [[起,止]], "clips": [{"src","start","dur","volume"}]}`。
`muted` 把主轨对应段拆成 `volume=0`，`clips` 用 ffmpeg 抽成 m4a 挂到「对照音」轨。

`bursts[]`：`scan` 用 `readout:[两行读数]`（只能拉丁字符，MONO 字体没有中文字形；读数与
SCAN% 都带深色底板，压在亮背景或光带上也读得清）；`spin` 用 `header`、`labels`、`thumbs`
（缩略图取对应 page 的 `preview_<id>.png`，所以 spin 要排在页面之后渲染——脚本已按顺序处理）。

## 版式常量

- 色板：底 `#101B26`、面板 `#172936`、主文字 `#F2F5F3`、次文字 `#B5C3CA`、青绿 `#87DEC9`、
  弱刻度 `#49616C`、白卡 `#F7F8F5`。
- 字号：目标金额 116、页标题 70、日志行 40–46、来源 34–36、底部重绘字幕 56（`y=1600`，无底板，带 3px 下沉阴影）。
- 圆窗：直径 280、左上 `(736, 1140)`、`face_y 0.135`、双圈 `#87DEC9 / #E9F3EE`，
  右手抬到胸口时也不出圈；圆窗要保住双眼、嘴、下巴。
- 角标：底板 `(40,44)-(520,250)`，栏目标签 42px、章节 54px、胶囊底线 y226。
- 三卡面板：`(32,1120)-(1048,1490)`，卡片 168×286 顶部 1186——**面板不得高过 y≈1120**，
  否则挡嘴；字幕区 1500 以下不动。
- CTA：`(48,1704)-(1032,1896)`，左点赞右关注，拇指用三段实心圆角块拼（RGBA 不能挖洞）。

## 文案

屏上文字决定了「像人写的」还是「像 AI 拼的」。建议先让中文口语模型出初稿，再按字段改。

- **初稿**：任何中文口语强于通用大模型的接口都行（本项目实测千问 `qwen3.7-plus`，走
  `POST https://opencode.ai/zen/go/v1/messages`，头 `x-api-key` + `x-opencode-session`；
  Python 必须带浏览器 UA，否则会被 Cloudflare 403）。简报里给全事实清单 + 每页字数硬限，
  并明确禁用三段并列、名词标签、空话大词、宣传腔。
- **必须自己重写**：章节时间点、`stats` 数字、URL、计数——模型会编时间、把数字重复塞进 rows、把长仓库名硬折行。
- **字数**：kicker ≤ 8；title ≤ 7 字/行、最多两行；lines/rows 每行 ≤ 12；caption ≤ 14；note ≤ 18；
  代码行 ≤ 26 字符（含中文时走 REG，否则 MONO 会出方块）。
- **口吻**：第一人称、说人话、允许不完美（「时间真不够」「成片我自己都看不下去」）；具体数字比形容词有力
  （「以前两小时 / 现在粗剪 20 分钟 / 脚本跑 43 秒」）。
- **同一页只留一个结论**：标题是结论，支撑行是证据，`caption` 才是补一句人话，别三处重复。

## 验收清单

1. 草稿：`duration` = 原片时长（30fps 下按帧取整），轨道
   `main / 作品展示 / 镜头柔擦 / 展示字幕 / 叠加`，`effects 0`、`stickers 0`。
2. 1080×1920 抽帧看：目标页大字与刻度、研究页标题与来源、日志页课程标题与两行计划。
3. 360×640 缩看：页标题、金额、来源机构、重绘字幕仍可读。
4. 同一帧不出现「原片烧录字幕 + 重绘字幕」双层——只有资料页段才写 `shot_captions`。
5. 角标不压资料页、不压三卡面板；结尾前最后一个角标在 CTA 之前退净。
6. 三卡面板不挡脸、不压字幕；CTA 不压字幕。
7. 剪映实开草稿拖动检查（只能文件级验证时，交付里写「客户端实开待验证」）。

## 已知坑

- **cutaway 必须带 pad**：预合成窗口前后各多取 3 帧，素材只有正好 `dur` 秒会报「素材长度不足」。
  脚本按 `PAD = 0.2` 提前起点、加长素材，plan 里 `src_start` 也是 0.2。
- **别给 cutaway 配 shot_captions**：原片自带白粗字黑描边，重绘就是双层字幕。
- **角标裁剪**：脚本按「不与镜头区间重叠、不超过下一章、不超过下一个镜头或 CTA」自动算时长；
  想强制某段角标，就在 plan 顶层 `overlays` 里手写一条。
- **BOM**：PowerShell 改过 plan 会带 BOM，`load_plan` 用 `utf-8-sig` 读取；自己写文件时也别省。
- **编码器**：优先 `imageio_ffmpeg` + libx264 `-preset veryfast -crf 17`；没有就退
  `xiaoshuai-editor/common.py` 的 `find_ffmpeg()` + mpeg4。两条路径画面质量差一档，别用 mp4 体积判断。
- **素材真实性**：没有当天素材时不要拿别的日期的截图冒充；宁可整段真人。
- **素材落点**：派生素材写在 `scifi.assets`，与成片共用时会覆盖同名 `page_*.mp4` / `burst_*.mp4`；
  换项目就换目录。图片路径先按 plan 目录解析，再按 assets 目录解析。

## 与 xiaoshuai-editor 的关系

本 skill 不重复实现草稿组装：资料页与片段变成 `shots`，角标与 CTA 变成 `overlays`，
最终交给 `xiaoshuai-editor/scripts/build_draft.py`。所以 `shots.py` 必须支持 `circle_x`、
`circle_rim` 与 `plan["caption_style"]`，`build_draft.py` 必须支持 `plan["overlays"]`
（「叠加」轨）——这两处扩展已包含在同仓库的 `xiaoshuai-editor` 里。

脚本按以下顺序找 `xiaoshuai-editor`：`XIAOSHUAI_EDITOR` 环境变量 → 同级目录
`../xiaoshuai-editor/scripts`。找不到会直接退出并提示。
