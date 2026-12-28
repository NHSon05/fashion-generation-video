# WearAct-480p worker: dress the person of a video in new garments. CC BY-NC-ND 4.0, non-commercial use only.
# gpu.fashion.worker prepends REPO, BASE, CKPT, DONE and sends one JSON line per video. The model stays loaded between
# videos: each pipe.stream() call starts from empty caches and its own seed. Any error ends the process and frees the GPU.
import json
import subprocess
import sys
import time

sys.path.insert(0, REPO + "/inference")
import numpy as np
import torch
from PIL import Image, ImageOps
from pipeline_wan import WanVideoEditPipeline


def read(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        return bg


def swap(video, images, prompt, seed, w, h, fps, out):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                         check=True, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    torch.cuda.reset_peak_memory_stats()
    print("WEARACT READY ·", len(frames), "khung", w, "x", h, flush=True)
    print("PROMPT ·", len(images), "ảnh ·", prompt, flush=True)
    start = time.monotonic()
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(fps), "-i", "pipe:0", "-an", "-c:v", "libx264", "-crf", "17",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for chunk in pipe.stream(prompt, frames, [read(p) for p in images], seed=seed):
        assert np.isfinite(chunk.frames).all(), "non-finite frames"
        enc.stdin.write(np.rint(chunk.frames.clip(0, 1) * 255).astype(np.uint8).tobytes())
        print("WearAct ·", chunk.frame_end, "/", len(frames), "khung", flush=True)
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("FFmpeg không ghi được video.")
    print("VIDEO DONE ·", round(time.monotonic() - start, 1), "giây · VRAM đỉnh",
          round(torch.cuda.max_memory_allocated() / 2**30, 2), "GiB", flush=True)


pipe = WanVideoEditPipeline.from_pretrained(BASE, checkpoint=CKPT).to("cuda:0")
for line in sys.stdin:
    swap(**json.loads(line))
    print(DONE, flush=True)
