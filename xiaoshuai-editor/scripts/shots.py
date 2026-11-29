"""Render vertical cutaways. Keep the original voice on the continuous main track."""
import math
import subprocess
import tempfile
from pathlib import Path

import common
import pyJianYingDraft as d
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT, FPS = 1080, 1920, 30
PIP_SIZE, PIP_MARGIN = 260, 48
ROUND_SIZE, ROUND_TOP = 200, 166


def round_window(path, frames, inputs, graph, face_crop, diameter, y, x=None, rings=None):
    """Bake the speaker, two thin rings and shadow into an opaque work clip."""
    margin = 32
    x = WIDTH - PIP_MARGIN - diameter if x is None else x
    rings = rings or ["#728E79", "#FAFAEF"]
    size = diameter + 2 * margin
    extent = margin + diameter - 1
    rim = Image.new("RGBA", (size, size))
    ImageDraw.Draw(rim).ellipse((margin-4, margin+3, extent+5, extent+12),
                                fill=(12, 34, 28, 95))
    rim = rim.filter(ImageFilter.GaussianBlur(8))
    pen = ImageDraw.Draw(rim)
    for pad, color in [(6, rings[0]), (4, rings[1])]:
        pen.ellipse((margin-pad, margin-pad, extent+pad, extent+pad), fill=color)

    mask = Image.new("L", (diameter * 4, diameter * 4))
    ImageDraw.Draw(mask).ellipse((0, 0, mask.width-1, mask.height-1), fill=255)
    mask = mask.resize((diameter, diameter), Image.Resampling.LANCZOS)
    with tempfile.TemporaryDirectory(dir=path.parent) as work_dir:
        rim_path = Path(work_dir, "rim.png")
        mask_path = Path(work_dir, "mask.png")
        rim.save(rim_path)
        mask.save(mask_path)
        clip(path, frames, inputs + ["-i", str(rim_path), "-i", str(mask_path)],
             graph + f";[1:v]{face_crop},setsar=1[face];"
             "[3:v]format=gray[mask];[face][mask]alphamerge[speaker];"
             f"[base][2:v]overlay={x-margin}:{y-margin}[rimmed];"
             f"[rimmed][speaker]overlay={x}:{y}[out]")


def shot_captions(script, plan, assets):
    """Draw independent subtitle cues only over intervals covered by work footage."""
    spans = [(frame_number(s["start"]), frame_number(s["start"]+s["dur"])) for s in plan.get("shots", [])]
    end_previous = 0
    cues = plan["shot_captions"]
    if not cues:
        return
    style = plan.get("caption_style") or {}
    size = style.get("size", 48)
    center_y = style.get("y", 1630)
    draw_box = style.get("box", True)
    fill = style.get("fill", "#FFFFFF")
    spacing = style.get("spacing", 7)
    font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", size)
    for i, (a, b, text) in enumerate(cues):
        start, end = frame_number(a), frame_number(b)
        covered = sum(max(0, min(end, hi)-max(start, lo)) for lo, hi in spans)
        if start < end_previous or end <= start or covered != end-start or not text.strip():
            raise ValueError(f"展示字幕 {i+1} 时间或内容有误")
        end_previous = end
        overlay = Image.new("RGBA", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(overlay)
        xy = (WIDTH//2, center_y)
        box = draw.multiline_textbbox(xy, text, font=font, anchor="mm", align="center", spacing=spacing)
        if box[0] < 48 or box[2] > WIDTH-48:
            raise ValueError(f"展示字幕第 {i+1} 句太宽，请按语义换行")
        if draw_box:
            draw.rounded_rectangle((box[0]-24, box[1]-13, box[2]+24, box[3]+13),
                                   radius=19, fill=(12, 27, 20, 213))
        else:
            draw.multiline_text((xy[0], xy[1]+3), text, font=font, anchor="mm", align="center",
                                spacing=spacing, fill=(0, 0, 0, 130))
        draw.multiline_text(xy, text, font=font, anchor="mm", align="center",
                            spacing=spacing, fill=fill)
        path = Path(assets, f"shot_caption_{i+1:02}.png")
        overlay.save(path)
        t = d.Timerange(round(start*1e6/FPS), round(end*1e6/FPS)-round(start*1e6/FPS))
        script.add_segment(d.VideoSegment(str(path), t, volume=0), "展示字幕")


def encoder():
    try:
        import imageio_ffmpeg
    except ImportError:
        return common.find_ffmpeg(), ["-c:v", "mpeg4", "-q:v", "3"]
    return imageio_ffmpeg.get_ffmpeg_exe(), ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17"]


def clip(path, frames, inputs, graph):
    ffmpeg, codec = encoder()
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    *inputs, "-filter_complex_threads", "2", "-filter_complex", graph, "-map", "[out]", "-an",
                    "-frames:v", str(frames), "-r", str(FPS), *codec,
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], check=True)


def frame_number(seconds):
    if not math.isfinite(seconds):
        raise ValueError("镜头时间必须是有限数值")
    return round(seconds * FPS)


def transition_windows(plan, spans, total_frames):
    spec = plan.get("shot_wipe")
    if spec is None:
        return {}
    frames, subtitle_y = spec["frames"], spec["subtitle_y"]
    if type(frames) is not int or not 5 <= frames <= 14:
        raise ValueError("shot_wipe.frames 应为 5 到 14 的整数")
    if type(subtitle_y) is not int or not 96 <= subtitle_y <= HEIGHT or subtitle_y % 2:
        raise ValueError("shot_wipe.subtitle_y 应为 96 到 1920 的偶数")
    if spec.get("mode", "wipe") not in {"wipe", "fade"}:
        raise ValueError("shot_wipe.mode 只能是 wipe 或 fade")
    if "shot_captions" not in plan or plan.get("beats") or any(
        s["mode"] == "pip" and s.get("pip_shape", "square") != "circle"
        for s in plan["shots"]
    ):
        raise ValueError("柔擦需使用 shot_captions、无主轨运镜以及预合成的展示镜头")
    edges = sorted({edge for span in spans for edge in span})
    windows = {}
    for index, cut in enumerate(edges):
        if cut <= 0 or cut >= total_frames:
            # 片头/片尾没有可交接的另一路画面，柔擦只发生在内部切点
            continue
        # 相邻切点很近（页面之间只留 0.2s 空隙）时按可用空间收窄窗口，
        # 免得两个柔擦片段在同一条轨道上重叠。
        previous = edges[index - 1] if index else 0
        following = edges[index + 1] if index + 1 < len(edges) else total_frames
        half = min(frames // 2, (cut - previous) // 2, (following - cut) // 2)
        if half < 2:
            continue
        windows[cut] = (cut - half, cut + half)
    return windows


def add_wipes(script, assets, main, rendered, windows, subtitle_y, mode="wipe"):
    for cut, (start, end) in windows.items():
        outgoing = next(((path, origin) for lo, hi, path, origin in rendered if lo < cut <= hi),
                        (main.path, 0))
        incoming = next(((path, origin) for lo, hi, path, origin in rendered if lo <= cut < hi),
                        (main.path, 0))
        inputs = []
        for path, origin in (outgoing, incoming):
            inputs += ["-ss", str((start - origin) / FPS), "-i", str(path)]
        # Move the feather across the frame. Fade it out vertically above the
        # subtitle area, where exactly one of the two sources owns each frame.
        feather = f"clip(({subtitle_y}*SH-Y)/(96*SH),0,1)"
        switch = f"gte(round(T*{FPS}),{cut-start})"
        if mode == "fade":
            # 整帧时域交叉溶解：整幅画面一起淡进淡出，边缘不扫过画面，观感最稳。
            weight = f"(clip(round(T*{FPS})/{max(1, end-start-1)},0,1)*{feather}+{switch}*(1-{feather}))"
        else:
            position = f"(round(T*{FPS})*({WIDTH}+72*SW)/{end-start-1}-36*SW)"
            wipe = f"clip(({position}-X+36*SW)/(72*SW),0,1)"
            weight = f"({wipe}*{feather}+{switch}*(1-{feather}))"
        # gbrp keeps every plane the same width, so the X in the expression
        # lands on the same column for luma and chroma alike; yuv420p blends
        # chroma at half width, which smears colour across the wipe edge.
        normalize = f"fps={FPS},scale={WIDTH}:{HEIGHT},setsar=1,format=gbrp,setpts=PTS-STARTPTS"
        path = Path(assets, f"wipe_{cut:04d}.mp4")
        clip(path, end-start, inputs,
             f"[0:v]{normalize}[a];[1:v]{normalize}[b];"
             f"[a][b]blend=all_expr='A+(B-A)*{weight}'[blend];[blend]format=yuv420p[out]")
        script.add_segment(silent_segment(path, start, end, main.duration), "镜头柔擦")


def silent_segment(path, start, end, total, offset=0, settings=None):
    media = d.VideoMaterial(str(path))
    start_us = round(start * 1e6 / FPS)
    target = d.Timerange(start_us, min(round(end * 1e6 / FPS), total) - start_us)
    offset_us = round(offset * 1e6 / FPS)
    # MediaInfo rounds container durations to milliseconds.
    source = d.Timerange(offset_us, min(media.duration - offset_us, target.duration))
    return d.VideoSegment(media, target, source_timerange=source, volume=0, clip_settings=settings)


def add_shots(script, plan, plan_dir, assets, main):
    shot_specs = plan.get("shots", [])
    spans = [(frame_number(s["start"]), frame_number(s["start"] + s["dur"])) for s in shot_specs]
    total_frames = round(main.duration * FPS / 1e6)
    previous_end = 0
    for index, (start, end) in enumerate(spans, 1):
        if start < previous_end or end <= start or end > total_frames:
            raise ValueError(f"第 {index} 个镜头越界、重叠或顺序有误")
        previous_end = end
    windows = transition_windows(plan, spans, total_frames)
    rendered = []
    for index, (shot, (start, end)) in enumerate(zip(shot_specs, spans), 1):
        mode = shot["mode"]
        if mode not in {"pip", "cutaway"}:
            raise ValueError(f"未知镜头形式 {mode}")
        shape = shot.get("pip_shape", "square")
        if mode == "pip" and shape not in {"square", "circle"}:
            raise ValueError(f"未知小窗形状 {shape}")
        rounded = mode == "pip" and shape == "circle"
        if not all(shot.get(key, "").strip() for key in ("line", "reason")):
            raise ValueError("每个镜头都需要 line 和 reason")
        render_start = windows[start][0] if start in windows else start
        render_end = windows[end][1] if end in windows else end
        frames = render_end - render_start
        material = d.VideoMaterial(str(Path(plan_dir, shot["src"]).resolve()))
        source_offset = shot.get("src_start", 0)
        if material.material_type == "video":
            source_offset -= (start - render_start) / FPS
        if source_offset < 0 or (material.material_type == "video" and
                                 source_offset + frames / FPS > material.duration / 1e6 + .001):
            raise ValueError(f"第 {index} 个镜头的素材长度不足或入点无效")
        if material.material_type == "photo":
            inputs = ["-loop", "1", "-framerate", str(FPS), "-i", material.path]
        else:
            inputs = ["-ss", str(source_offset), "-i", material.path]
        x0, y0, x1, y1 = shot.get("crop", [0, 0, material.width, material.height])
        if not (0 <= x0 < x1 <= material.width and 0 <= y0 < y1 <= material.height):
            raise ValueError(f"第 {index} 个镜头的裁剪框超出素材")
        color = shot.get("background", "#141916")
        if len(color) != 7 or color[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
            raise ValueError("background 应为 #RRGGBB")
        # Reserve an adjustable bottom band for captions burned into the source.
        clean = "shot_captions" in plan
        caption_top = 1 if clean else plan.get("caption_top", 0.76)
        if not 0 < caption_top <= 1:
            raise ValueError("caption_top 应在 0 到 1 之间")
        band = 2 * round(HEIGHT * caption_top / 2)
        top = PIP_MARGIN + PIP_SIZE + 40 if mode == "pip" and not rounded else 0
        if band - top < 4:
            raise ValueError("作品展示区过小")
        panel_height = band - top
        width = shot.get("width", WIDTH)
        if not isinstance(width, int) or not 2 <= width <= WIDTH:
            raise ValueError("width 应为 2 到 1080 的整数")
        graph = (f"[0:v]crop={x1-x0}:{y1-y0}:{x0}:{y0},fps={FPS},"
                 f"scale={width}:{panel_height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                 f"pad={WIDTH}:{panel_height}:(ow-iw)/2:(oh-ih)/2:{color},"
                 f"pad={WIDTH}:{HEIGHT}:0:{top}:{color},setsar=1[work]")
        source = ["-ss", str(render_start / FPS), "-i", main.path]
        if band < HEIGHT or rounded:
            inputs += source
        if band < HEIGHT:
            # Blend the live subtitle band in just above its top row.
            seam = min(120, band)
            y = band - seam
            graph += (f";[1:v]fps={FPS},scale={WIDTH}:{HEIGHT},setsar=1,"
                      f"crop={WIDTH}:{HEIGHT-y}:0:{y},split[sub][a];"
                      f"[a]scale=2:{HEIGHT-y},format=gray,geq=lum='255*min(1,Y/{seam})',"
                      f"scale={WIDTH}:{HEIGHT-y}[alpha];[sub][alpha]alphamerge[strip];"
                      f"[work][strip]overlay=0:{y}[base]")
        else:
            graph += ";[work]null[base]"
        base = Path(assets, f"shot_{index:02}_work.mp4")
        if mode == "pip":
            pip_size = shot.get("circle_diameter", ROUND_SIZE) if rounded else PIP_SIZE
            circle_top = shot.get("circle_top", ROUND_TOP)
            circle_x = shot.get("circle_x")
            if rounded and (type(pip_size) is not int or pip_size % 2 or not 32 <= pip_size <= WIDTH-PIP_MARGIN-32
                            or type(circle_top) is not int or circle_top % 2
                            or not 32 <= circle_top <= band-pip_size-32):
                raise ValueError("圆窗直径和顶边应为偶数，并给圆窗边框留出 32px")
            if rounded and circle_x is not None and (
                    type(circle_x) is not int or circle_x % 2
                    or not 32 <= circle_x <= WIDTH-pip_size-32):
                raise ValueError("圆窗左边距应为偶数，并给圆窗边框留出 32px")
            face_y = shot.get("face_y", .17)
            side = min(main.width, main.height)
            crop_y = round(face_y * main.height)
            if not 0 <= crop_y <= main.height - side:
                raise ValueError(f"第 {index} 个镜头的人脸裁剪框越界")
            face_crop = (f"fps={FPS},crop={side}:{side}:(iw-ow)/2:{crop_y},"
                         f"scale={pip_size}:{pip_size}")

        if rounded:
            round_window(base, frames, inputs, graph, face_crop, pip_size, circle_top,
                         x=circle_x, rings=shot.get("circle_rim"))
        else:
            clip(base, frames, inputs, graph + ";[base]null[out]")
        script.add_segment(silent_segment(base, start, end, main.duration, start-render_start), "作品展示")
        rendered.append((start, end, base, render_start))

        if mode == "pip" and not rounded:
            portrait = Path(assets, f"shot_{index:02}_speaker.mp4")
            clip(portrait, frames, source,
                 f"[0:v]{face_crop},setsar=1[out]")
            scale = pip_size / WIDTH
            settings = d.ClipSettings(scale_x=scale, scale_y=scale,
                                      transform_x=1-(2*PIP_MARGIN+pip_size)/WIDTH,
                                      transform_y=1-(2*PIP_MARGIN+pip_size)/HEIGHT)
            script.add_segment(silent_segment(portrait, start, end, main.duration, settings=settings), "口播小窗")
        print(f"{start/FPS:g}–{end/FPS:g}s {shot['line']} · {shot['reason']}")
    if windows:
        add_wipes(script, assets, main, rendered, windows, plan["shot_wipe"]["subtitle_y"],
                  plan["shot_wipe"].get("mode", "wipe"))
