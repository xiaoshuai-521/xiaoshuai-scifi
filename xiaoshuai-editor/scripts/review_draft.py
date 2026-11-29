"""Render a review interval from an xiaoshuai draft's full-frame video tracks."""
import argparse
import json
import subprocess
from pathlib import Path

from shots import FPS, HEIGHT, WIDTH, encoder, frame_number


def render(draft, output, start, end):
    data = json.loads((draft / "draft_content.json").read_text(encoding="utf-8"))
    canvas = data["canvas_config"]
    if (canvas["width"], canvas["height"], data["fps"]) != (WIDTH, HEIGHT, FPS):
        raise ValueError("审核片仅支持 1080×1920、30 fps 的草稿")
    first, last = map(frame_number, (start, end))
    if not 0 <= first < last <= frame_number(data["duration"] / 1e6):
        raise ValueError("审核区间超出草稿时长")
    materials = {m["id"]: m for m in data["materials"]["videos"]}
    active = []
    for track in data["tracks"]:
        for segment in track["segments"]:
            target = segment["target_timerange"]
            lo = frame_number(target["start"] / 1e6)
            hi = frame_number((target["start"] + target["duration"]) / 1e6)
            if lo < last and first < hi:
                active.append((segment["render_index"], lo, hi, track, segment))
    active.sort(key=lambda item: item[:2])
    inputs, graph = [], []
    for i, (_, lo, hi, track, segment) in enumerate(active):
        expected_clip = {"alpha": 1, "flip": {"horizontal": False, "vertical": False},
                         "rotation": 0, "scale": {"x": 1, "y": 1}, "transform": {"x": 0, "y": 0}}
        if (track["type"] != "video" or segment["clip"] != expected_clip
                or segment["speed"] != 1 or segment["common_keyframes"]
                or not segment["visible"] or segment["volume"] != (1 if i == 0 else 0)):
            raise ValueError(f"审核片不支持轨道 {track['name']} 的参数")
        if i == 0 and (track["name"] != "main" or lo > first or hi < last):
            raise ValueError("审核区间需要连续的原声主轨")
        material = materials[segment["material_id"]]
        source = frame_number(segment["source_timerange"]["start"] / 1e6)
        begin, finish = max(first, lo), min(last, hi)
        if material["type"] == "photo":
            inputs += ["-loop", "1", "-framerate", str(FPS)]
        else:
            inputs += ["-ss", str((source + begin - lo) / FPS)]
        inputs += ["-i", material["path"]]
        transform = f"scale={WIDTH}:{HEIGHT}," if i == 0 else ""
        fmt = "rgba" if material["type"] == "photo" else "yuv420p"
        graph.append(f"[{i}:v]fps={FPS},trim=end_frame={finish-begin},{transform}"
                     f"format={fmt},setsar=1,settb=1/{FPS},setpts=PTS-STARTPTS+{begin-first}[v{i}]")
        if i:
            below = "v0" if i == 1 else f"stack{i-1}"
            graph.append(f"[{below}][v{i}]overlay=eof_action=pass:repeatlast=0[stack{i}]")
    if not active:
        raise ValueError("审核区间没有可渲染的轨道")
    final = "v0" if len(active) == 1 else f"stack{len(active)-1}"
    ffmpeg, codec = encoder()
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", *inputs,
        "-filter_complex_threads", "2", "-filter_complex", ";".join(graph),
        "-map", f"[{final}]", "-map", "0:a:0", "-t", str((last-first) / FPS),
        *codec, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output),
    ], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    args = parser.parse_args()
    render(args.draft, args.output, args.start, args.end)
