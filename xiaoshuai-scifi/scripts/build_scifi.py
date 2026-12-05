"""一条命令把「科幻挑战日志」计划变成剪映草稿。

用法：
    python build_scifi.py plans/plan_xxx.json [--replace] [--draft-root D:\\path]

流程：
    1. 按 plan 的 scifi.pages 渲染资料页（1080x1920 整帧 MP4，前后各留 0.2s）；
    2. 按 scifi.chapters 出章节角标 PNG，按 scifi.cta 出结尾条；
    3. 按 scifi.bursts 把扫描 / 三卡旋转烘进原片（cutaway 片段）；
    4. 合成 shots（圆窗资料页 + cutaway）与 overlays（角标 + CTA）写入
       assets/resolved_plan.json；
    5. 调 xiaoshuai-editor 的 build_draft 出草稿。

计划里只需要写内容与时间点，脚本负责几何和叠层顺序。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
EDITOR = SKILL.parent / "xiaoshuai-editor" / "scripts"
for extra in (SKILL / "scripts", EDITOR):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import scifi_common as common_scifi
import scifi_hud as hud
import scifi_bg
import scifi_journal
import scifi_pages as pages
from scifi_common import FPS, load_plan, render_video

PAD = 0.2
DEFAULT_CIRCLE = {
    "diameter": 280,
    "x": 736,
    "top": 1140,
    "rim": ["#87DEC9", "#E9F3EE"],
    "face_y": 0.135,
}


def _readers(spec, assets: Path):
    """compare / listen 两类页面要先开视频帧读取器。"""
    kind = spec.get("kind")
    if kind == "compare":
        import scifi_screens
        return scifi_screens.prepare_compare(spec, assets)
    if kind == "listen":
        import scifi_styles
        return scifi_styles.prepare_listen(spec, assets)
    return None


def render_pages(specs, assets: Path, source: Path):
    out = {}
    # 图鉴/路线页要把别的页面缩略图拼进去，必须等那些页面渲染完再画，否则读到上一版的旧图。
    ordered = ([s for s in specs if "preview_" not in json.dumps(s, ensure_ascii=False)]
               + [s for s in specs if "preview_" in json.dumps(s, ensure_ascii=False)])
    # 页码按时间顺序排，给低落版纸面右下角的「03 / 14」用
    number = {s["id"]: i + 1 for i, s in enumerate(sorted(specs, key=lambda s: float(s["start"])))}
    for spec in ordered:
        spec.setdefault("_no", number.get(spec["id"]))
        spec.setdefault("_total", len(specs))
        start, dur = float(spec["start"]), float(spec["dur"])
        target = assets / f"page_{spec['id']}.mp4"
        state = _readers(spec, assets)
        render_video(target, start - PAD, start + dur + PAD,
                     lambda t, s=spec, st=state: pages.draw_page(s, t, assets, st))
        preview_at = start + float(spec.get("preview_at", dur * 0.6))
        if state:
            for reader in state:
                reader.close()
            state = _readers(spec, assets)
        common_scifi.flatten(pages.draw_page(spec, preview_at, assets, state)).save(
            assets / f"preview_{spec['id']}.png")
        if state:
            for reader in state:
                reader.close()
        out[spec["id"]] = target
        print(f"page {spec['id']}: {start:.1f}–{start + dur:.1f}s -> {target.name}")
    return out


def render_overlays(episode, chapters, cta_spec, assets: Path):
    for index, (second, label) in enumerate(chapters):
        name = f"hud_{index:02}_{int(round(float(second) * 10)):03d}.png"
        hud.badge(episode, label).save(assets / name)
    cta_path = assets / "hud_cta.png"
    if cta_spec:
        if common_scifi.TONE == "down":
            scifi_journal.cta(cta_spec).save(cta_path)
        else:
            hud.cta(cta_spec).save(cta_path)
    print(f"badges {len(chapters)}" + (" + cta" if cta_spec else ""))
    return cta_path if cta_spec else None


def render_bursts(specs, assets: Path, source: Path, page_files):
    out = {}
    for spec in specs:
        kind = spec["kind"]
        name = f"burst_{spec.get('id', kind)}.mp4"
        if kind == "scan":
            painter = lambda t, s=spec: hud.scan_frame(t, s)
        elif kind == "veil":
            painter = lambda t, s=spec: hud.veil_frame(t, s)
        elif kind == "readout":
            painter = lambda t, s=spec: scifi_journal.readout_frame(t, s)
        elif kind == "flip":
            painter = lambda t, s=spec: scifi_journal.flip_frame(t, s)
        elif kind == "spin":
            thumbs = [hud.page_thumb(assets / f"preview_{pid}.png", (200, 360))
                      for pid in spec["thumbs"]]
            painter = lambda t, s=spec, th=thumbs: hud.spin_frame(t, s, th)
            common_scifi.flatten(pages.draw_page(
                next(p for p in PAGES_CACHE if p["id"] == spec["thumbs"][0]),
                spec["start"] + 1.4, assets)).save(assets / "preview_spin.png")
        else:
            raise SystemExit(f"未知 burst 类型：{kind}")
        target = hud.bake_burst(name, spec, source, assets, painter)
        out[spec.get("id", kind)] = target
        print(f"burst {kind}: {spec['start']:.1f}–{spec['start'] + spec['dur']:.1f}s -> {name}")
    return out


def resolve(plan, specs, page_files, burst_files, chapters, cta_path, cta_spec, assets: Path):
    circle = {**DEFAULT_CIRCLE, **(plan.get("scifi", {}).get("circle") or {})}
    shots = list(plan.get("shots") or [])
    for spec in specs:
        own = {**circle, **(spec.get("circle") or {})}
        shot = {
            "start": float(spec["start"]),
            "dur": float(spec["dur"]),
            "src": str(page_files[spec["id"]]),
            "src_start": PAD,
            "line": spec.get("line") or spec.get("title") or "资料页",
            "reason": spec.get("reason") or "科幻资料页（scifi）",
        }
        if spec.get("mode", "pip") == "cutaway":
            shot["mode"] = "cutaway"
        else:
            shot.update({
                "mode": "pip",
                "pip_shape": "circle",
                "circle_diameter": own["diameter"],
                "circle_x": own["x"],
                "circle_top": own["top"],
                "circle_rim": own["rim"],
                "face_y": own.get("face_y", circle["face_y"]),
            })
        shots.append(shot)
    for spec in plan.get("scifi", {}).get("bursts") or []:
        key = spec.get("id", spec["kind"])
        shots.append({
            "mode": "cutaway",
            "start": float(spec["start"]),
            "dur": float(spec["dur"]),
            "src": str(burst_files[key]),
            "src_start": PAD,
            "line": spec.get("line") or spec["kind"],
            "reason": spec.get("reason") or "自制图形片段（scifi）",
        })
    shots.sort(key=lambda s: float(s["start"]))

    spans = [(float(s["start"]), float(s["start"]) + float(s["dur"])) for s in shots]
    overlays = list(plan.get("overlays") or [])
    cta_start = float(cta_spec["start"]) if cta_spec else float("inf")
    for index, (second, _label) in enumerate(chapters):
        start = float(second)
        if any(s <= start < e for s, e in spans):
            continue
        if start >= cta_start:
            continue
        nxt = float(chapters[index + 1][0]) if index + 1 < len(chapters) else float("inf")
        blockers = [s for s, _e in spans if s > start]
        if cta_start > start:
            blockers.append(cta_start)
        end = min(start + 2.0, nxt, min(blockers) if blockers else float("inf"))
        dur = round(end - start - 0.05, 2)
        if dur < 0.2:
            continue
        overlays.append({
            "src": str(assets / f"hud_{index:02}_{int(round(start * 10)):03d}.png"),
            "start": round(start, 2),
            "dur": dur,
        })
    if cta_spec and cta_path:
        overlays.append({"src": str(cta_path),
                         "start": float(cta_spec["start"]),
                         "dur": float(cta_spec["dur"])})

    resolved = dict(plan)
    resolved["video"] = str((plan["_dir"] / plan["video"]).resolve())
    resolved["shots"] = shots
    resolved["overlays"] = overlays
    resolved.pop("_dir", None)
    return resolved


PAGES_CACHE: list[dict] = []


def _resolve_one(value, plan_dir: Path, assets: Path):
    if not value or Path(value).is_absolute():
        return value
    for base in (plan_dir, assets):
        candidate = (base / value).resolve()
        if candidate.exists():
            return str(candidate)
    return value


def resolve_page_images(specs, plan_dir: Path, assets: Path):
    """截图路径：绝对路径原样用；相对路径先按 plan 目录找，再按 assets 目录找。"""
    for spec in specs:
        for key in ("image", "shot", "source"):
            if spec.get(key):
                spec[key] = _resolve_one(spec[key], plan_dir, assets)
        for item in spec.get("items") or []:
            if item.get("src"):
                item["src"] = _resolve_one(item["src"], plan_dir, assets)
        for stop in spec.get("stops") or []:
            if stop.get("thumb"):
                stop["thumb"] = _resolve_one(stop["thumb"], plan_dir, assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--replace", action="store_true", help="同名草稿先删再建")
    parser.add_argument("--draft-root", help="覆盖 XS_DRAFT_ROOT")
    parser.add_argument("--skip-render", action="store_true", help="复用已有页面与片段")
    args = parser.parse_args()

    plan_path = args.plan.resolve()
    plan = load_plan(plan_path)
    scifi = plan.get("scifi") or {}
    # 画面风格跟着内容走：tone 在渲染任何一页之前切换，页面模块的色板常量会一起刷新。
    tone = common_scifi.set_tone(scifi.get("tone", "bright"))
    if not scifi.get("chapters"):
        raise SystemExit("计划缺少 scifi.chapters（[起始秒, 角标文字] 列表）")

    plan["_dir"] = plan_path.parent
    assets = (plan_path.parent / scifi.get("assets", "assets")).resolve()
    assets.mkdir(parents=True, exist_ok=True)
    source = (plan_path.parent / plan["video"]).resolve()
    if scifi.get("grade"):
        hud.mood_layer().save(assets / "grade_down.png")
        print(f"tone {tone} / 情绪层 -> grade_down.png")

    specs = scifi.get("pages") or []
    PAGES_CACHE.extend(specs)
    resolve_page_images(specs, plan_path.parent, assets)
    backgrounds = scifi.get("backgrounds") or []
    if backgrounds:
        for spec in specs:
            if not spec.get("bg"):
                spec["bg"] = scifi_bg.variant_for(spec, scifi["chapters"], backgrounds)
            spec.setdefault("bg_strength", 1.0)

    if args.skip_render:
        page_files = {s["id"]: assets / f"page_{s['id']}.mp4" for s in specs}
        burst_files = {b.get("id", b["kind"]): assets / f"burst_{b.get('id', b['kind'])}.mp4"
                       for b in scifi.get("bursts") or []}
        cta_path = assets / "hud_cta.png" if scifi.get("cta") else None
        for path in [*page_files.values(), *burst_files.values()]:
            if not path.exists():
                raise SystemExit(f"缺素材：{path}")
    else:
        page_files = render_pages(specs, assets, source)
        cta_path = render_overlays(scifi.get("episode") or {}, scifi["chapters"],
                                   scifi.get("cta"), assets)
        burst_files = render_bursts(scifi.get("bursts") or [], assets, source, page_files)

    resolved = resolve(plan, specs, page_files, burst_files, scifi["chapters"],
                       cta_path, scifi.get("cta"), assets)
    target = assets / "resolved_plan.json"
    target.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")

    import common as editor_common
    import build_draft
    if args.draft_root:
        editor_common.DRAFT_ROOT = args.draft_root
    name = resolved.get("name")
    draft_dir = Path(editor_common.DRAFT_ROOT) / name
    if args.replace and draft_dir.exists():
        import shutil
        try:
            shutil.rmtree(draft_dir)
            print(f"已删除旧草稿 {draft_dir.name}")
        except PermissionError:
            # 剪映正开着这份草稿时会锁住 .agent 里的数据库，换个名字另存一版
            for index in range(2, 100):
                candidate = f"{name}_v{index}"
                if not (Path(editor_common.DRAFT_ROOT) / candidate).exists():
                    name = candidate
                    break
            resolved["name"] = name
            target.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"旧草稿被剪映占用，改出 {name}（关掉剪映后可删旧版）")

    print(f"页面 {len(specs)} / 角标 {len(scifi['chapters'])} / 片段 {len(burst_files)} / "
          f"shots {len(resolved['shots'])} / overlays {len(resolved['overlays'])}")
    build_draft.main(target)


if __name__ == "__main__":
    sys.exit(main())
