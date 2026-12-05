"""把模型写出的 plan.v7.draft.json 编译成 build_scifi.py 能吃的 plan。

分工：模型选内容（章节、页面、文案），程序算时间与几何、校验引用。
校验不过会抛 CompileError，列出所有问题，交给 planner 重写。

用法：
    python plan_compile.py <draft.json> --transcript work/transcript.v1.json \
        --out plans/plan_xxx.json --name xs_xxx --video D:\\剪影\\11月29日.mp4
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FPS = 30
TEMPLATE_KINDS = {"target", "research", "log", "compare"}  # 模板页，配额 ≤3/16
ALLOWED_KINDS = {"target", "lines", "calendar", "route", "screen"}

# 每种页型的必填文本字段与字数上限（超出就整页退回重写）
FIELD_LIMITS = {
    "target": {"kicker": 8, "small": 12, "big": 8, "day": 10},
    "lines": {"kicker": 8, "title": 8, "lines": 20, "caption": 14},
    "calendar": {"kicker": 8, "title": 8, "left": 6, "right": 6, "caption": 14},
    "route": {"kicker": 8, "title": 8, "caption": 14},
    "screen": {"kicker": 8, "title": 8, "caption": 14},
}
DEFAULT_CIRCLE = {"diameter": 280, "x": 736, "top": 1140, "face_y": 0.193}
DEFAULT_CTA = {"start": 0, "dur": 3.4, "left": ["小帅", "一起进步"],
               "right": ["关注", "每周更新 · 挑战日志"]}


class CompileError(Exception):
    """校验失败：issues 里逐条写清哪里不对。"""

    def __init__(self, issues: list[str]):
        super().__init__("\n".join(issues))
        self.issues = issues


def normalize(text: str) -> str:
    return "".join(ch for ch in text if not ch.isspace())


def audio_duration(video: Path) -> float:
    """用剪映自带 ffmpeg 读时长（只靠 stderr 的 Duration 行，不依赖 ffprobe）。"""
    import subprocess
    from scifi_common import ffmpeg_exe
    ffmpeg, _ = ffmpeg_exe()
    proc = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr)
    if not match:
        raise SystemExit(f"读不出 {video} 的时长")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def pick_caption(texts: list[str], limit: int = 15) -> str:
    """挑一条能塞进两行、且保留原片字幕换行的句子当重绘字幕。

    重绘字幕只有两行空间；直接按字数硬切会把「agent」切成「a / gent」，
    所以优先整条 cue（原片换行通常是自然的断句），都不合适才退化成按行截断。
    """
    for text in texts:
        lines = [normalize(line) for line in text.split("\n") if normalize(line)]
        if not lines:
            continue
        if len(lines) == 1 and len(lines[0]) <= limit * 2:
            return lines[0]
        if len(lines) >= 2 and len(lines[0]) <= limit and len(lines[1]) <= limit:
            return lines[0] + "\n" + lines[1]
    flat = normalize(texts[0]) if texts else ""
    if len(flat) <= limit:
        return flat
    return flat[:limit] + "\n" + flat[limit:limit * 2]


def wrap_caption(text: str, limit: int = 15) -> str:
    """兼容旧接口：把一句话折成两行以内。"""
    flat = normalize(text)
    if len(flat) <= limit:
        return flat
    return flat[:limit] + "\n" + flat[limit:limit * 2]


def validate(draft: dict, transcript: dict, duration: float) -> dict:
    issues: list[str] = []
    cues = {cue["cue_id"]: cue for cue in transcript["cues"]}
    chapters = draft.get("chapters") or []
    pages = draft.get("pages") or []

    short = duration < 60
    min_chapters, max_chapters = (7, 11) if short else (9, 13)
    min_pages, max_pages = (9, 13) if short else (12, 16)
    if not min_chapters <= len(chapters) <= max_chapters:
        issues.append(f"chapters 需要 {min_chapters}–{max_chapters} 个，实际 {len(chapters)}")
    if not min_pages <= len(pages) <= max_pages:
        issues.append(f"pages 需要 {min_pages}–{max_pages} 个，实际 {len(pages)}")

    last_end = -1.0
    for index, page in enumerate(pages, 1):
        kind = page.get("kind")
        where = f"第 {index} 页（{kind}）"
        if kind not in ALLOWED_KINDS:
            issues.append(f"{where}: 页型只能是 {'/'.join(sorted(ALLOWED_KINDS))}")
            continue
        start = page.get("start")
        dur = page.get("dur")
        if not isinstance(start, (int, float)) or not isinstance(dur, (int, float)):
            issues.append(f"{where}: start/dur 必须是数字")
            continue
        if not (1.2 if index == len(pages) else 2.0) <= dur <= 3.8:
            issues.append(f"{where}: dur 需要 2.0–3.8 秒（最后一页可 1.2 秒起），实际 {dur}")
        if start < last_end - 0.05:
            issues.append(f"{where}: start={start} 与上一页结束 {last_end:.1f} 重叠")
        if start < -0.01 or start + dur > duration - 3.2:
            issues.append(f"{where}: 时间 {start}–{start + dur:.1f} 超片长 {duration:.1f}")
        last_end = max(last_end, start + dur)
        cue_ids = page.get("cue_ids") or []
        if not cue_ids:
            issues.append(f"{where}: 缺少 cue_ids")
        for cue_id in cue_ids:
            if cue_id not in cues:
                issues.append(f"{where}: 引用了不存在的 {cue_id}")
        for field, limit in FIELD_LIMITS[kind].items():
            value = page.get(field)
            if kind == "target" and field.startswith("axis_"):
                continue
            if value is None:
                issues.append(f"{where}: 缺少 {field}")
            elif isinstance(value, str) and len(normalize(value)) > limit:
                issues.append(f"{where}: {field} 超 {limit} 字（{normalize(value)}）")
        if kind == "lines":
            lines = page.get("lines") or []
            if not 2 <= len(lines) <= 4:
                issues.append(f"{where}: lines 需要 2–4 行，实际 {len(lines)}")
            for line in lines:
                if len(normalize(str(line))) > 14:
                    issues.append(f"{where}: 行「{line}」超过 14 字")
        if kind == "screen":
            rows = page.get("rows") or []
            code = page.get("code") or []
            if not (3 <= len(rows) <= 4 or 3 <= len(code) <= 6):
                issues.append(f"{where}: screen 需要 rows[3–4] 或 code[3–6] 行")
            for item in code:
                text = item if isinstance(item, str) else item.get("t", "")
                if not text:
                    issues.append(f"{where}: code 行缺少文字")
                elif len(normalize(str(text))) > 26:
                    issues.append(f"{where}: code 行「{text}」超 26 字符")
            stats = page.get("stats") or []
            # stats 是可选的：口播里没有真实数字时不写，绝不为了版式编数字
            if stats and len(stats) != 3:
                issues.append(f"{where}: screen 的 stats 要么不写，要么正好 3 格，实际 {len(stats)}")
            else:
                for stat in stats:
                    if len(normalize(str(stat.get("value", "")))) > 8:
                        issues.append(f"{where}: stats 值「{stat.get('value')}」超 8 字")
                    if len(normalize(str(stat.get("label", "")))) > 10:
                        issues.append(f"{where}: stats 说明「{stat.get('label')}」超 10 字")
        if kind == "target":
            foot = page.get("foot")
            if isinstance(foot, str):
                foot = [foot]
            if not isinstance(foot, list) or not 1 <= len(foot) <= 2:
                issues.append(f"{where}: foot 需要 1–2 行")
            else:
                for line in foot:
                    if len(normalize(str(line))) > 14:
                        issues.append(f"{where}: foot 行「{line}」超过 14 字")
            axis = page.get("axis") or {}
            for side in ("left", "right"):
                if not axis.get(side):
                    issues.append(f"{where}: axis.{side} 缺失")
                elif len(normalize(str(axis[side]))) > 6:
                    issues.append(f"{where}: axis.{side} 超 6 字")
        if kind == "calendar":
            if not isinstance(page.get("filled"), int) or not 0 < page["filled"] <= 365:
                issues.append(f"{where}: filled 需要 1–365 的整数")
        if kind == "route":
            stops = page.get("stops") or []
            if len(stops) != 3:
                issues.append(f"{where}: stops 需要 3 站，实际 {len(stops)}")
            for stop in stops:
                if not stop.get("label"):
                    issues.append(f"{where}: 站点缺 label")

    kinds = [page.get("kind") for page in pages]
    if kinds and kinds[0] != "target":
        issues.append("第一页必须是 target（开场目标页）")
    if kinds.count("target") > 1:
        issues.append("target 只能有 1 页")
    if kinds.count("calendar") > 1 or kinds.count("route") > 1:
        issues.append("calendar / route 各最多 1 页")
    if kinds.count("screen") > 6:
        issues.append("screen 页最多 6 页，其余用 lines")
    if kinds.count("lines") > 6:
        issues.append("lines 页最多 6 页（全片要有 calendar/route/screen 换气）")
    if sum(1 for kind in kinds if kind in TEMPLATE_KINDS) > 3:
        issues.append("模板页（target/research/log/compare）合计不能超过 3 页")

    chapter_times = [item.get("at") for item in chapters]
    if chapter_times != sorted(chapter_times or []):
        issues.append("chapters 时间必须递增")
    for item in chapters:
        label = normalize(str(item.get("label", "")))
        if not label or len(label) > 10:
            issues.append(f"章节标签需要 1–10 字：「{item.get('label')}」")
        for cue_id in item.get("cue_ids") or []:
            if cue_id not in cues:
                issues.append(f"章节引用了不存在的 {cue_id}")

    if issues:
        raise CompileError(issues)
    return {"chapters": chapters, "pages": pages}


def compile_plan(draft: dict, transcript: dict, duration: float, name: str,
                 video: Path, episode: dict, cta: dict | None = None,
                 assets_dir: str = "../work_1129/assets") -> dict:
    checked = validate(draft, transcript, duration)
    cues = {cue["cue_id"]: cue for cue in transcript["cues"]}

    pages = []
    captions = []
    for index, page in enumerate(checked["pages"], 1):
        spec = {"id": page.get("id") or f"p{index:02d}", "kind": page["kind"],
                "start": round(float(page["start"]), 2), "dur": round(float(page["dur"]), 2)}
        for key, value in page.items():
            if key in {"start", "dur", "kind", "cue_ids", "id"}:
                continue
            spec[key] = value
        if page["kind"] == "target":
            spec.setdefault("line", "")
        pages.append(spec)

        texts = [cues[cue_id]["text"] for cue_id in page["cue_ids"]]
        caption = pick_caption(texts)
        if caption:
            captions.append([round(spec["start"], 2), round(spec["start"] + spec["dur"], 2), caption])

    caption_end = duration - 3.4
    captions = [item for item in captions if item[1] <= caption_end]
    plan = {
        "name": name,
        "video": str(video),
        "caption_top": 1.0,
        "caption_style": {"size": 56, "y": 1600, "box": False, "spacing": 10},
        "shot_captions": captions,
        "scifi": {
            "episode": episode,
            "assets": assets_dir,
            "circle": dict(DEFAULT_CIRCLE),
            "chapters": [[round(float(item["at"]), 2), normalize(str(item["label"]))]
                         for item in checked["chapters"]],
            "pages": pages,
            "bursts": [],
            "cta": {**(cta or DEFAULT_CTA), "start": round(duration - 3.4, 2)},
        },
    }
    report = {
        "pages": len(pages),
        "chapters": len(plan["scifi"]["chapters"]),
        "captions": len(captions),
        "duration_s": round(duration, 2),
        "kinds": {kind: [p["kind"] for p in pages].count(kind) for kind in sorted({p["kind"] for p in pages})},
    }
    return plan, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--transcript", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--assets", default="../work_1129/assets",
                        help="页面渲染缓存目录（相对 plans/，如 ../work_1203/assets）")
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--day", default="")
    parser.add_argument("--ep", default="")
    parser.add_argument("--duration", type=float)
    args = parser.parse_args()

    draft = json.loads(args.draft.read_text(encoding="utf-8-sig"))
    transcript = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    duration = args.duration or audio_duration(args.video)
    episode = {"label": "挑战日志", "day": args.day or draft.get("day", ""),
               "ep": args.ep or draft.get("ep", "")}
    plan, report = compile_plan(draft, transcript, duration, args.name, args.video, episode,
                                   assets_dir=args.assets)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"编译完成 → {args.out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CompileError as error:
        print("校验未通过：", file=sys.stderr)
        for issue in error.issues:
            print(f"  - {issue}", file=sys.stderr)
        sys.exit(2)
