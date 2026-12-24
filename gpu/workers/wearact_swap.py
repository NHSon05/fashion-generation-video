# WearAct-480p worker: dress the person of a video in new garments. CC BY-NC-ND 4.0, non-commercial use only.
# gpu.fashion.worker prepends REPO, BASE, CKPT, VIDEO, IMAGES, PROMPT, SEED, W, H, FPS, OUT.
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


raw = subprocess.run(["ffmpeg", "-v", "error", "-i", VIDEO, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                     check=True, stdout=subprocess.PIPE).stdout
video = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
pipe = WanVideoEditPipeline.from_pretrained(BASE, checkpoint=CKPT).to("cuda:0")
print("WEARACT READY ·", len(video), "khung", W, "x", H, flush=True)
start = time.monotonic()
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "pipe:0", "-an", "-c:v", "libx264", "-crf", "17",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for chunk in pipe.stream(PROMPT, video, [read(p) for p in IMAGES], seed=SEED):
    assert np.isfinite(chunk.frames).all(), "non-finite frames"
    enc.stdin.write(np.rint(chunk.frames.clip(0, 1) * 255).astype(np.uint8).tobytes())
    print("WearAct ·", chunk.frame_end, "/", len(video), "khung", flush=True)
enc.stdin.close()
if enc.wait():
    raise SystemExit("FFmpeg không ghi được video.")
print("VIDEO DONE ·", round(time.monotonic() - start, 1), "giây · VRAM đỉnh",
      round(torch.cuda.max_memory_allocated() / 2**30, 2), "GiB", flush=True)
