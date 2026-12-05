# xiaoshuai-scifi

把一条竖屏口播原片，剪成「挑战日志」式的日更视频：**深蓝底 + 青绿刻度 + 白卡资料页 + 右下圆窗人像 + 每两秒一变的章节角标 + 结尾点赞关注条**，一键生成可编辑的剪映草稿。

全程不碰剪映界面，也不用剪映里的现成特效——扫描读数、三张资料页翻转这些片段，都是脚本用 PIL 逐帧画出来、再用 ffmpeg 烘进原片的。

> 适用：日更口播、挑战打卡、学习/项目进度类内容。要做的是「可信的信息页 + 稳定的人像窗口」，而不是炫技滤镜。

## 长什么样

| 资料页 | 真人页 | 结尾 |
| --- | --- | --- |
| 目标刻度、研究截图、学习日志三套版式 | 原片全屏 + 左上章节角标 | 「点赞 / 关注」条，不压字幕 |

（截图见 `docs/`，或直接跑 `examples/` 生成自己的）

## 它做什么

```
口播原片.mp4 + 截图 + plan.json
        │
        ├─ 资料页：1080×1920 整帧 MP4（前后各留 0.2s 给柔擦）
        ├─ 角标：14 张透明 PNG（章节词 + DAY + EP），自动裁剪时长
        ├─ 片段：扫描读数 / 三卡旋转，烘进原片保住 30fps
        └─ 合成 shots + overlays → 剪映草稿（main / 作品展示 / 镜头柔擦 / 展示字幕 / 叠加）
```

圆窗不是叠一层视频，而是在预合成时把人像裁成圆形、连同双细圈和软阴影一起烘进资料页，
所以导出时不会出现两套画质，也不会在剪映里错位。

两种风格（`scifi.tone`）：

- `bright`（默认）：深蓝科幻、右下圆窗、资料页、章节角标、结尾关注条。
- `down`：冷灰蓝、整屏字卡压在人物上、整片暗角与冷调、极简角标，适合低落 / 坦白类内容。
  风格跟着内容走，不必每条片子都同一个味道。

## 安装

需要 Windows、已安装的剪映（脚本只写草稿文件，不驱动界面）、Python 3.10+。

```powershell
pip install -r requirements.txt
```

字体用系统自带的微软雅黑与 Consolas；字体目录不是 `C:\Windows\Fonts` 时设 `XS_FONT_DIR`。

如果你的依赖装在某个虚拟环境里、而运行的又不是那个解释器，可以指过去，不必反复换 Python：

```powershell
$env:XS_SITE_PACKAGES = "D:\venvs\video\Lib\site-packages"
```

没有 `imageio-ffmpeg` 时脚本会退回剪映自带的 ffmpeg（画质降一档）；剪映装在非默认位置时设
`XS_JIANYING_APPS` 指向它的 `Apps` 目录。

## 快速开始

1. 把原片和两张截图放进 `xiaoshuai-scifi/examples/assets/`（说明见该目录 README）。
2. 跑模板：

```powershell
python xiaoshuai-scifi\scripts\build_scifi.py xiaoshuai-scifi\examples\plan_example.json
```

3. 打开剪映的草稿列表，点新生成的 `challenge_log_demo`，拖动检查后导出。

草稿默认写到 `%LOCALAPPDATA%\JianyingPro\User Data\Projects\com.lveditor.draft`；草稿库在别处时：

```powershell
$env:XS_DRAFT_ROOT = "D:\我的草稿库"
```

想先看效果不动草稿库，用 `--draft-root D:\temp\drafts` 指到临时目录。

## 两个 skill 的关系

| 目录 | 作用 |
| --- | --- |
| `xiaoshuai-editor/` | 草稿引擎：读 plan、渲染卡片/插图、拼轨道、写剪映草稿（`build_draft.py`），以及抽字幕、审核片、抠像试片 |
| `xiaoshuai-scifi/` | 版式层：把 plan 的 `scifi` 段变成资料页、角标、自制片段和 CTA，再交给上面的引擎 |

单独用 `xiaoshuai-editor` 也能剪片（手写 `shots`、`cards` 即可）；`xiaoshuai-scifi` 是它的一个固定风格外壳。

## plan 里写什么

```jsonc
{
  "name": "challenge_log_demo",
  "video": "assets/clip.mp4",
  "caption_top": 1.0,                     // 资料页段覆盖整帧
  "caption_style": {"size": 56, "y": 1600, "box": false},
  "shot_wipe": {"frames": 6, "subtitle_y": 1490},
  "shot_captions": [[2.0, 4.5, "一句台词"]],
  "scifi": {
    "episode": {"label": "挑战日志", "day": "DAY 01", "ep": "EP.01"},
    "chapters": [[0, "起点"], [4.5, "目标"]],        // 每 2 秒一个角标
    "pages": [
      {"kind": "target", "id": "target", "start": 1.5, "dur": 3.0,
       "small": "一年之后", "big": "10 万元", "line": "台词", "reason": "为什么切"}
    ],
    "bursts": [{"kind": "scan", "id": "scan", "start": 9.6, "dur": 1.8}],
    "cta": {"start": 41.0, "dur": 4.0, "left": ["点赞"], "right": ["关注"]}
  }
}
```

完整字段与三套页面的差异见 [xiaoshuai-scifi/SKILL.md](xiaoshuai-scifi/SKILL.md)。

## 限制

- 只写草稿，不驱动剪映；草稿在剪映里实际显示仍要人工确认一次（不同版本可能改私有格式）。
- 字幕靠原片烧录，不内置语音识别；需要转写就自己接 ASR 再填 `line`。
- 截图里的研究结论、数据、他人肖像，请自行核实授权；脚本只负责排版。
- 30fps 固定；竖屏 1080×1920 固定。

## License

MIT，见 [LICENSE](LICENSE)。剪映、其字体与素材归各自权利人；仓库不包含任何第三方截图与音视频。
