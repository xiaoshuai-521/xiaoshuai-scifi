"""Compose a short shot from a matching single-channel 8-bit person matte sequence."""
import argparse
from bisect import bisect_left
from pathlib import Path
import subprocess
import tempfile

import common
import numpy as np
from PIL import Image, ImageOps
from shots import FPS, encoder, frame_number


def compose(video, background, masks, mask_size, start, duration, output, caption_top):
    first, count = frame_number(start), frame_number(duration)
    if first < 0 or count < 1 or not 0 < caption_top <= 1:
        raise ValueError("请检查起点、时长与字幕区域")
    files = {int(p.stem): p for p in masks.iterdir() if p.is_file() and p.stem.isdecimal()}
    times = sorted(files)
    selected = []
    for frame in range(first, first + count):
        t = round(frame * 1e6 / FPS)
        i = bisect_left(times, t)
        nearby = times[max(i-1, 0):i+1]
        if not nearby or min(abs(key-t) for key in nearby) > 5_000:
            raise ValueError(f"{t/1e6:.3f} 秒缺少同步蒙版")
        mask = files[min(nearby, key=lambda key: abs(key-t))]
        if mask.stat().st_size != mask_size[0] * mask_size[1]:
            raise ValueError(f"蒙版尺寸与给定宽高不符 {mask}")
        selected.append(mask)

    w, h = 720, 1280
    bg = np.asarray(ImageOps.fit(Image.open(background).convert("RGB"), (w, h)))
    ff, codec = encoder()
    source = ["-ss", str(first / FPS), "-i", str(video)]
    read = [ff, "-v", "error", *source, "-map", "0:v:0", "-vf", f"fps={FPS},scale={w}:{h}",
            "-frames:v", str(count), "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    # Feather the original caption band into the replacement at its upper edge.
    rows = np.arange(h) / h
    keep_caption = (np.clip((rows - caption_top) / .025 + 1, 0, 1)
                    if caption_top < 1 else np.zeros(h))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        clip = Path(temp, "preview.mp4")
        write = [ff, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                 "-r", str(FPS), "-i", "pipe:0", *source, "-map", "0:v", "-map", "1:a?",
                 "-t", str(count/FPS), *codec, "-pix_fmt", "yuv420p", "-c:a", "aac",
                 "-movflags", "+faststart", str(clip)]
        with subprocess.Popen(read, stdout=subprocess.PIPE) as reader, subprocess.Popen(write, stdin=subprocess.PIPE) as writer:
            try:
                for mask in selected:
                    data = reader.stdout.read(w*h*3)
                    if len(data) != w*h*3:
                        raise ValueError("原片比镜头区间短")
                    rgb = np.frombuffer(data, np.uint8).reshape(h, w, 3)
                    matte = Image.frombytes("L", tuple(mask_size), mask.read_bytes()).resize((w, h), Image.Resampling.BILINEAR)
                    alpha = np.maximum(np.asarray(matte, dtype=np.float32)/255, keep_caption[:, None]).astype(np.float32)[:, :, None]
                    writer.stdin.write((rgb * alpha + bg * (1-alpha)).astype(np.uint8).tobytes())
            finally:
                reader.stdout.close()
                writer.stdin.close()
            if reader.wait() or writer.wait():
                raise RuntimeError("试片编解码失败")
        clip.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("video", "background", "masks", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--mask-size", type=int, nargs=2, required=True)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--duration", type=float, default=3)
    parser.add_argument("--caption-top", type=float, default=.76)
    args = parser.parse_args()
    compose(args.video, args.background, args.masks, args.mask_size, args.start, args.duration, args.output, args.caption_top)
