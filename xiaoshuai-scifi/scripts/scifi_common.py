"""科幻日志 skill 的公共底座：色板、字体、逐帧编码、把图形烘进原片。

页面与 HUD 都是 1080x1920 / 30fps 的整帧图，编码统一走 libx264 crf17；
imageio_ffmpeg 缺失时退回剪映自带 ffmpeg 的 mpeg4（画质略降，但仍可用）。
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30

COLORS = {
    "bg": "#101B26",
    "panel": "#172936",
    "text": "#F2F5F3",
    "sub": "#B5C3CA",
    "teal": "#87DEC9",
    "weak": "#49616C",
    "card": "#F7F8F5",
}

# 色调（tone）：画面风格跟着内容走。bright = 挑战日志默认的青绿工程感；
# down = 低落/倾诉题材用的低饱和冷灰，动作更慢、装饰更少。
TONES = {
    "bright": dict(COLORS),
    "down": {
        "bg": "#0C1114",
        "panel": "#141B20",
        "text": "#DCE1E3",
        "sub": "#8E99A0",
        "teal": "#7C9AA2",
        "weak": "#39474E",
        "card": "#E8EAE4",
    },
}
TONE = "bright"

_NAMES = {"BG": "bg", "TEXT": "text", "SUB": "sub", "TEAL": "teal",
          "WEAK": "weak", "PANEL": "panel", "CARD": "card"}


def set_tone(name: str) -> str:
    """切换色板，并同步已经 import 的各页面模块里的同名常量。

    各模块在 import 时把 COLORS 的键值抄成了模块常量（BG/TEXT/TEAL…），
    所以只改 COLORS 不够，必须把这些常量一起刷新。
    """
    global TONE
    TONE = name if name in TONES else "bright"
    COLORS.update(TONES[TONE])
    import sys
    for module_name, module in list(sys.modules.items()):
        if not module_name.startswith("scifi_") or module_name == "scifi_common":
            continue
        for attr, key in _NAMES.items():
            if hasattr(module, attr):
                setattr(module, attr, COLORS[key])
    return TONE

BOLD = "C:/Windows/Fonts/msyhbd.ttc"
REG = "C:/Windows/Fonts/msyh.ttc"
MONO = "C:/Windows/Fonts/consolab.ttf"


def rgb(value: str, alpha: int = 255):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def font(path: str, size: int):
    return ImageFont.truetype(path, size)


def fade(t: float, start: float, dur: float = 0.25) -> float:
    """smoothstep 渐入：t 在 [start, start+dur] 内从 0 到 1。"""
    p = max(0.0, min(1.0, (t - start) / dur))
    return p * p * (3 - 2 * p)


def text(draw, xy, content, face, color, anchor="lm", spacing=10):
    draw.multiline_text(xy, content, font=face, fill=color, anchor=anchor,
                        align="left", spacing=spacing)


def load_plan(path: Path) -> dict:
    """读计划：容忍 PowerShell 写出的 UTF-8 BOM。"""
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def ffmpeg_exe() -> tuple[str, list[str]]:
    """返回 (ffmpeg 路径, 编码参数)。优先 imageio_ffmpeg + libx264。"""
    try:
        import imageio_ffmpeg
    except ImportError:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "xiaoshuai-editor" / "scripts"))
        from common import find_ffmpeg
        return find_ffmpeg(), ["-c:v", "mpeg4", "-q:v", "3"]
    return imageio_ffmpeg.get_ffmpeg_exe(), [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17"]


def flatten(frame: Image.Image) -> Image.Image:
    """把透明图层压到页面底色上。页面是整帧画面，透明处应当是深蓝底，不能直接丢掉 alpha（会变黑）。"""
    if frame.mode != "RGBA":
        return frame.convert("RGB")
    base = Image.new("RGBA", frame.size, rgb(COLORS["bg"]))
    base.alpha_composite(frame)
    return base.convert("RGB")


def render_video(path: Path, first: float, last: float, draw_frame):
    """按绘帧函数渲染一段整帧视频（无音频）。"""
    ffmpeg, codec = ffmpeg_exe()
    count = round((last - first) * FPS)
    proc = subprocess.Popen(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
         "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{W}x{H}",
         "-framerate", str(FPS), "-i", "-", *codec,
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)],
        stdin=subprocess.PIPE)
    for index in range(count):
        frame = draw_frame(first + index / FPS)
        if frame.size != (W, H):
            raise SystemExit(f"绘帧尺寸 {frame.size} 与画布 {W}×{H} 不一致")
        proc.stdin.write(flatten(frame).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise SystemExit(f"编码失败 {path}")


def bake(source: Path, out: Path, start: float, dur: float, painter):
    """把图层烘进原片：解出 rgb24 帧，合成透明层后重新编码。"""
    ffmpeg, codec = ffmpeg_exe()
    count = round(dur * FPS)
    decode = [ffmpeg, "-v", "error", "-nostdin", "-ss", str(start), "-i", str(source),
              "-vf", f"fps={FPS},scale={W}:{H}", "-frames:v", str(count),
              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    encode = [ffmpeg, "-v", "error", "-nostdin", "-y", "-f", "rawvideo",
              "-pixel_format", "rgb24", "-video_size", f"{W}x{H}", "-framerate", str(FPS),
              "-i", "-", *codec, "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]
    with subprocess.Popen(decode, stdout=subprocess.PIPE) as reader, \
            subprocess.Popen(encode, stdin=subprocess.PIPE) as writer:
        for index in range(count):
            raw = reader.stdout.read(W * H * 3)
            if len(raw) != W * H * 3:
                raise RuntimeError(f"原片帧读取不足：需求 {count} 帧，实际到第 {index} 帧")
            base = Image.frombytes("RGB", (W, H), raw).convert("RGBA")
            base.alpha_composite(painter(start + index / FPS))
            writer.stdin.write(base.convert("RGB").tobytes())
        writer.stdin.close()
    if ffmpeg and not Path(out).exists():
        raise SystemExit(f"烘片失败 {out}")


def scrim(size=(W, H)):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)
