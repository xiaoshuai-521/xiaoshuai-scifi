"""第 1 步：把视频底部的烧录字幕区域按秒截出来，拼成几张接触表，供 Claude 看图读字幕。

用法:
  python extract_subs.py <视频> <输出目录> [--top 0.80] [--height 0.09] [--fps 1]

产物: <输出目录>/sheet_0.png, sheet_1.png ...  每张 14 行，左侧标出秒数。
说明: 本机没有语音识别库，样片字幕是烧进画面的，所以读画面。读完把结果写成 subs.json:
  [{"start": 0.0, "end": 3.0, "text": "..."}, ...]
"""
import argparse
import glob
import os
import subprocess

import common
from PIL import Image, ImageDraw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("outdir")
    ap.add_argument("--top", type=float, default=0.80, help="字幕区起点（占画面高度比例）")
    ap.add_argument("--height", type=float, default=0.09, help="字幕区高度（占画面高度比例）")
    ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--per", type=int, default=14, help="每张接触表放几行")
    a = ap.parse_args()

    strips = os.path.join(a.outdir, "strips")
    os.makedirs(strips, exist_ok=True)
    for old in glob.glob(os.path.join(strips, "s_*.jpg")):
        os.remove(old)

    vf = f"fps={a.fps},crop=iw:ih*{a.height}:0:ih*{a.top},scale=540:-1"
    subprocess.run([common.find_ffmpeg(), "-v", "error", "-y", "-i", a.video,
                    "-vf", vf, os.path.join(strips, "s_%03d.jpg")], check=True)

    files = sorted(glob.glob(os.path.join(strips, "s_*.jpg")))
    for k in range(0, len(files), a.per):
        ims = [Image.open(f) for f in files[k:k + a.per]]
        w, h = ims[0].size
        sheet = Image.new("RGB", (w + 60, h * len(ims)), "black")
        dr = ImageDraw.Draw(sheet)
        for i, im in enumerate(ims):
            sheet.paste(im, (60, i * h))
            dr.text((5, i * h + h // 2 - 5), f"{(k + i) / a.fps:g}s", fill="yellow")
        out = os.path.join(a.outdir, f"sheet_{k // a.per}.png")
        sheet.save(out)
        print(out)


if __name__ == "__main__":
    main()
