"""第 4 步：按 plan.json 生成剪映草稿（先渲染卡片，再写草稿）。

用法: python build_draft.py <plan.json>
plan 里 start 为负数表示从结尾倒数（-1.9 = 结尾前 1.9 秒）。
草稿写到 common.DRAFT_ROOT/<name>，同名自动生成新版。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

import common
import cards
import images
import shots
import pyJianYingDraft as d
from pyJianYingDraft import (AudioMaterial, AudioSegment, KeyframeProperty, Timerange,
                             TrackSpec, TrackType, VideoCharacterEffectType, VideoMaterial,
                             VideoSceneEffectType, VideoSegment)

SEC = d.SEC
SNAP = 0.3          # 运镜段与段之间的快速过渡秒数
FX_TYPES = {"char": VideoCharacterEffectType, "scene": VideoSceneEffectType}


def at(t, total):
    return total + t if t < 0 else t


def fade_in_out(seg, dur, scale_from):
    """淡入淡出 + 小弹出。不用位置/旋转关键帧（v4 验证过会在剪映里抖）。"""
    fade, end = int(0.25 * SEC), int(dur * SEC)
    for t, a in ((0, 0.0), (fade, 1.0), (end - fade, 1.0), (end, 0.0)):
        seg.add_keyframe(KeyframeProperty.alpha, t, a)
    seg.add_keyframe(KeyframeProperty.uniform_scale, 0, scale_from)
    seg.add_keyframe(KeyframeProperty.uniform_scale, int(0.2 * SEC), 1.0)


def add_overlay(script, track, png, start, dur, total_sec, scale_from=0.95, static=False):
    start = at(start, total_sec)
    if start + dur > total_sec:
        dur = total_sec - start
    seg = VideoSegment(VideoMaterial(png), Timerange(int(start * SEC), int(dur * SEC)))
    if not static:
        fade_in_out(seg, dur, scale_from)
    script.add_segment(seg, track)


def add_image(script, spec, png, total_sec):
    """插图：弹出入场(0.94->1.03->1.0) + 淡入 + 停留期缓慢推近(到1.05) + 淡出。
    只用透明度和缩放关键帧（位置/旋转关键帧会在剪映里抖）。"""
    start = at(spec["start"], total_sec)
    dur = min(spec["dur"], total_sec - start)
    end = int(dur * SEC)
    seg = VideoSegment(VideoMaterial(png), Timerange(int(start * SEC), end))
    fade = int(0.25 * SEC)
    for t, a in ((0, 0.0), (fade, 1.0), (end - fade, 1.0), (end, 0.0)):
        seg.add_keyframe(KeyframeProperty.alpha, t, a)
    for t, sc in ((0, 0.94), (int(0.18 * SEC), 1.03), (int(0.35 * SEC), 1.0), (end, 1.05)):
        seg.add_keyframe(KeyframeProperty.uniform_scale, t, sc)
    script.add_segment(seg, "images")


def camera(main, beats, total_sec, offset=0.0):
    """beats: [[起点秒, 起始缩放, 结束缩放, 备注], ...]；每段末尾缩放到结束值，下一段 SNAP 秒内切到新起始值。
    offset 用于主轨被拆段后的分段（关键帧按段内相对时间写）。"""
    for i, (t, s0, s1, *_rest) in enumerate(beats):
        t_end = beats[i + 1][0] if i + 1 < len(beats) else total_sec
        t_in = 0.0 if i == 0 else t + SNAP
        t_in = max(t_in, offset)
        if t_end <= offset:
            continue
        main.add_keyframe(KeyframeProperty.uniform_scale, int((t_in - offset) * SEC), s0)
        main.add_keyframe(KeyframeProperty.uniform_scale, int((t_end - offset) * SEC), s1)


def add_main(script, plan, vm, total, total_sec):
    """主轨：默认一整段；有 audio.muted 窗口时按窗口拆段，被静音的段 volume=0。"""
    muted = [(at(a, total_sec), at(b, total_sec))
             for a, b in (plan.get("audio") or {}).get("muted", [])]
    cues = sorted({0.0, total_sec, *[value for window in muted for value in window]})
    for index in range(len(cues) - 1):
        start, end = cues[index], cues[index + 1]
        if end - start < 1e-3:
            continue
        silent = any(a - 1e-6 <= start < b - 1e-6 for a, b in muted)
        seg = VideoSegment(vm, Timerange(int(start * SEC), int((end - start) * SEC)),
                           source_timerange=Timerange(int(start * SEC), int((end - start) * SEC)),
                           volume=0.0 if silent else 1.0)
        camera(seg, plan.get("beats", []), total_sec, offset=start)
        script.add_segment(seg, "main")


def add_audio(script, plan, plan_dir, assets, total_sec):
    """旁路音轨：把外部音频（原片 / 上一版成片）在指定时间点叠进来。
    素材必须没有视频流，所以先用 ffmpeg 抽成 m4a 再交给剪映。"""
    spec = plan.get("audio") or {}
    clips = spec.get("clips") or []
    if not clips:
        return
    track = spec.get("track", "对照音")
    script.append_track(TrackSpec(TrackType.audio, track))
    ffmpeg, _codec = shots.encoder()
    for index, clip in enumerate(clips):
        src = Path(clip["src"])
        if not src.is_absolute():
            src = (Path(plan_dir) / src).resolve()
        start = at(clip["start"], total_sec)
        dur = min(float(clip["dur"]), total_sec - start)
        tap = Path(assets) / f"tap_{index}.m4a"
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", f"{float(clip.get('src_start', 0)):.3f}",
                        "-t", f"{dur + 0.2:.3f}", "-i", str(src), "-vn", "-c:a", "aac",
                        "-b:a", "192k", str(tap)], check=True)
        material = AudioMaterial(str(tap))
        segment = AudioSegment(material, Timerange(int(start * SEC), int(dur * SEC)),
                               volume=float(clip.get("volume", 1.0)))
        script.add_segment(segment, track)


def add_effects(script, fx_list, total_sec):
    """特效放特效轨道；重叠的自动分到不同轨道（fx_0, fx_1, ...）。"""
    lanes = []   # 每条轨道当前占用到的时间
    for fx in sorted(fx_list, key=lambda f: at(f["start"], total_sec)):
        st = at(fx["start"], total_sec)
        en = min(st + fx["dur"], total_sec)
        lane = next((i for i, busy in enumerate(lanes) if busy <= st), None)
        if lane is None:
            lanes.append(0.0)
            lane = len(lanes) - 1
            script.append_track(TrackSpec(TrackType.effect, f"fx_{lane}"))
        lanes[lane] = en
        effect = getattr(FX_TYPES[fx["type"]], fx["name"])   # 名字不存在会直接报错，不静默吞掉
        script.add_effect(effect, Timerange(int(st * SEC), int((en - st) * SEC)), f"fx_{lane}")


def main(plan_path, append_tracks=None):
    plan_path = os.path.abspath(plan_path)
    plan_dir = os.path.dirname(plan_path)
    plan = json.load(open(plan_path, encoding="utf-8"))
    root = Path(common.DRAFT_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    name = plan["name"]
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("草稿名称应为单个目录名")
    with tempfile.TemporaryDirectory(dir=root, prefix=".xs_build_") as stage:
        script = d.DraftFolder(stage).create_draft(name, 1080, 1920, fps=30)
        draft_dir = Path(stage, name)
        assets = draft_dir / "Resources" / "xiaoshuai"
        plan["cards_dir"] = str(assets)
        for spec in plan.get("images", []):
            spec["src"] = str(Path(plan_dir, spec["src"]).resolve())
        cards.render_all(plan, plan_dir)
        images.render_all(plan, str(assets))
        assemble(script, plan, plan_dir, str(assets))
        if append_tracks is not None:
            append_tracks(script, plan, Path(plan_dir), assets)
        if "shot_wipe" in plan:
            # The library's template ships with fixed IDs and an empty name.
            script.content["id"] = str(uuid4()).upper()
            meta_path = draft_dir / "draft_meta_info.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta.update(draft_id=str(uuid4()).upper(), tm_duration=script.duration)
        version = 1
        while True:
            dest = root / (name if version == 1 else f"{name}_{version:02d}")
            if not dest.exists():
                # Keep generated media with its own draft, including after a rebuild.
                for media in script.materials.videos:
                    path = Path(media.path)
                    if path.is_relative_to(assets):
                        media.path = str(dest / path.relative_to(draft_dir))
                if "shot_wipe" in plan:
                    script.content["name"] = dest.name
                    meta["draft_name"] = dest.name
                    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=4), encoding="utf-8")
                script.save()
                try:
                    draft_dir.rename(dest)
                    break
                except FileExistsError:
                    # Concurrent publication. Restore staged paths before retrying.
                    for media in script.materials.videos:
                        path = Path(media.path)
                        if path.is_relative_to(dest / "Resources" / "xiaoshuai"):
                            media.path = str(draft_dir / path.relative_to(dest))
            version += 1
    print(f"已生成草稿 {dest}")
    return dest


def assemble(script, plan, plan_dir, card_dir):
    names = ["main"]
    shot_specs = plan.get("shots", [])
    if shot_specs:
        names.append("作品展示")
        if any(s["mode"] == "pip" and s.get("pip_shape", "square") != "circle" for s in shot_specs):
            names.append("口播小窗")
        if "shot_wipe" in plan:
            names.append("镜头柔擦")
        if "shot_captions" in plan:
            names.append("展示字幕")
    for name in names + ["cards", "images", "sticker", "badge"]:
        script.append_track(TrackSpec(TrackType.video, name))
    # 叠加轨：按需要另开（如整片调色轨要压在角标下面），「叠加」永远在最上层。
    overlay_tracks = []
    for ov in plan.get("overlays") or []:
        tname = ov.get("track") or "叠加"
        if tname != "叠加" and tname not in overlay_tracks:
            overlay_tracks.append(tname)
    for tname in overlay_tracks:
        script.append_track(TrackSpec(TrackType.video, tname))
    if plan.get("overlays"):
        script.append_track(TrackSpec(TrackType.video, "叠加"))

    vm = VideoMaterial(os.path.join(plan_dir, plan["video"]) if not os.path.isabs(plan["video"]) else plan["video"])
    total = vm.duration
    total_sec = total / SEC
    print(f"视频时长 {total_sec:.2f}s")

    add_main(script, plan, vm, total, total_sec)
    shots.add_shots(script, plan, plan_dir, card_dir, vm)
    add_audio(script, plan, plan_dir, card_dir, total_sec)
    if "shot_captions" in plan:
        shots.shot_captions(script, plan, card_dir)

    for c in plan.get("cards", []):
        add_overlay(script, "cards", f"{card_dir}/{c['id']}.png", c["start"], c["dur"], total_sec)
    for s in plan.get("stickers", []):
        for start, dur in s["times"]:
            add_overlay(script, "sticker", f"{card_dir}/{s['id']}.png", start, dur, total_sec, 0.9)
    fx_list = list(plan.get("fx", []))
    for im in plan.get("images", []):
        add_image(script, im, f"{card_dir}/{im['id']}.png", total_sec)
        if im.get("flash", False):
            fx_list.append({"type": "scene", "name": "冲屏闪粉", "start": im["start"], "dur": 0.6})
    add_effects(script, fx_list, total_sec)

    if plan.get("badge"):
        seg = VideoSegment(VideoMaterial(f"{card_dir}/badge.png"),
                           Timerange(int(0.2 * SEC), total - int(0.4 * SEC)))
        script.add_segment(seg, "badge")

    # 整帧透明 PNG 叠加层（角标、小刻度），只淡入淡出，不做缩放位移。
    for ov in plan.get("overlays", []):
        png = Path(ov["src"])
        if not png.is_absolute():
            png = (Path(plan_dir) / png).resolve()
        # 叠加素材随草稿走：拷进 Resources，发布时由 main() 改写成最终路径。
        local = (Path(card_dir) / png.name).resolve()
        if local != png:
            shutil.copyfile(png, local)
        add_overlay(script, ov.get("track") or "叠加", str(local), ov["start"], ov["dur"], total_sec,
                    ov.get("scale_from", 1.0), static=bool(ov.get("static")))



if __name__ == "__main__":
    main(sys.argv[1])
