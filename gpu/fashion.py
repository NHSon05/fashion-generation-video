"""Model photo + garment → Qwen-Image-Edit-2511 look → Wan2.2 I2V A14B clip.

Ported from notebooks/Fashion-TryOn-Colab-A100.ipynb. The models run in their own
Python (Colab's CUDA torch, FASHION_PYTHON) with pinned libraries in a side folder;
the API process only fetches weights, starts workers and reads their output.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .state import OutOfMemory

HERE = Path(__file__).resolve().parent
MANIFEST = json.loads((HERE / "fashion.json").read_text())
QWEN_SRC = (HERE / "workers/qwen_look.py").read_text()
WAN_SRC = (HERE / "workers/wan_clip.py").read_text()
# width, height, frames at 16 fps, Wan steps
PROFILES = {"test": (320, 480, 17, 14), "3s": (320, 480, 49, 20), "3s_HQ": (480, 720, 49, 30)}
EDIT = (
    "Edit only the adult model in image 1. Dress her in the garment from image 2, replacing her outfit. "
    "Preserve the garment's exact color, neckline, straps, seams, fabric and length. Keep her face, hair, "
    "natural hands, posture, proportions, feet, framing, background and light unchanged. "
    "No extra garments or accessories."
)
MOTION = (
    "One continuous locked-off full-body fashion studio shot. The woman gently transfers her weight to her "
    "right leg and turns her shoulders a few degrees, with a subtle smile. Her hands remain relaxed. The hem "
    "follows naturally and settles. Keep the exact garment, seams, hair, face and lighting consistent. "
    "Plain studio background. Fixed camera, no cuts."
)
NEG = (
    "flicker, frozen, face change, extra fingers, distorted hands, missing feet, changing dress, "
    "new accessories, text, logo, camera shake, zoom, jump cut"
)
PACKAGES = [
    "gguf==0.17.1", "diffusers==0.36.0", "transformers==4.57.3", "tokenizers==0.22.1",
    "huggingface_hub==0.36.0", "ftfy==6.3.1", "sentencepiece==0.2.1", "accelerate==1.12.0",
    "peft==0.18.0", "safetensors==0.6.2", "einops==0.8.1",
]


MAX_IMAGES = 6  # Qwen's model card reports its best results with 1 to 3 images
# The user's prompt decides who and what is in the picture; these lines only protect the details.
COMPOSE = (
    "Create one single photorealistic picture, not a collage, that follows this request. In the request, "
    "\"ảnh 1\" or \"image 1\" means Picture 1, \"ảnh 2\" means Picture 2, and so on. Show only the people the "
    "request asks for. Keep each person's own face, hair and body proportions, and each garment's exact design, "
    "color, fabric and printed text, unless the request changes them. Natural hands, consistent light. Request: "
)
REFINE = (
    "Edit this picture. Change only what the request asks for. Keep every person's face, hair and pose, the "
    "garments, the framing, the background and the light unchanged otherwise. Request: "
)


class Look(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edit: str = Field(default=EDIT, min_length=1, max_length=1500)  # replaces the whole instruction
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    steps: Literal[20, 30, 40] = 30


class Clip(BaseModel):
    model_config = ConfigDict(extra="forbid")
    motion: str = Field(default=MOTION, min_length=1, max_length=1500)
    profile: Literal["test", "3s", "3s_HQ"] = "test"
    seconds: Literal[1, 2, 3, 4, 5] | None = None  # None keeps the profile's length
    fps: Literal[16, 24, 32] = 16  # Wan renders 16 fps; higher rates are interpolated
    seed: int = Field(default=42, ge=0, le=2**31 - 1)


class Compose(BaseModel):
    """Any 1-6 images, or an earlier look to correct, plus the user's own prompt."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=1500)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    steps: Literal[20, 30, 40] = 30


def shape(cfg):
    """Width, height, frames at 16 fps and Wan steps for a clip."""
    w, h, f, steps = PROFILES[cfg.profile]
    return w, h, cfg.seconds * 16 + 1 if cfg.seconds else f, steps


def tag(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def models():
    return Path(os.environ["FASHION_ROOT"]).resolve()


def interpreter():
    return os.getenv("FASHION_PYTHON", "python3")


FETCH_THREADS = 6


def fetch(folder, items, reserve, client=None):
    """Download pinned files with resume, then check size and SHA-256 before use."""
    folder.mkdir(parents=True, exist_ok=True)
    # shortcut: a file hashed once is trusted while its size and mtime stay the same; delete this
    # ledger to force a full re-hash, and drop it if models ever live on storage others can write.
    ledger = folder / ".sha256-ok.json"
    try:
        hashed = json.loads(ledger.read_text()) if ledger.exists() else {}
    except ValueError:  # half-written when the API was killed: re-hash once instead of failing every job
        hashed = {}

    def mark(file, item):
        s = file.stat()
        return [item["path"], s.st_size, s.st_mtime_ns]

    def valid(file, item):
        if not file.is_file() or file.stat().st_size != item["size"]:
            return False
        if item["sha256"]:
            if file == folder / item["path"] and hashed.get(item["sha256"]) == mark(file, item):
                return True
            with file.open("rb") as f:
                ok = hashlib.file_digest(f, "sha256").hexdigest() == item["sha256"]
            if ok and file == folder / item["path"]:
                hashed[item["sha256"]] = mark(file, item)
            return ok
        if item["path"].endswith(".json"):
            json.loads(file.read_text())
        return True

    todo = [i for i in items if not valid(folder / i["path"], i)]
    ledger.write_text(json.dumps(hashed))
    need = sum(i["size"] for i in todo)
    if need and shutil.disk_usage(folder).free < need + reserve:
        raise RuntimeError(f"Thiếu đĩa: cần {need / 1e9:.1f} GB cho model.")
    own = client is None
    client = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(150, connect=20))
    lock = threading.Lock()

    def one(i):
        target = folder / i["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".partial")
        url = f"https://huggingface.co/{i['repo']}/resolve/{i['rev']}/{i['path']}"
        for attempt in range(4):
            try:
                pos = tmp.stat().st_size if tmp.exists() else 0
                if pos >= i["size"]:
                    tmp.unlink()
                    pos = 0
                headers = {"Range": f"bytes={pos}-"} if pos else {}
                with client.stream("GET", url, headers=headers) as r:
                    r.raise_for_status()
                    resumed = r.status_code == 206
                    if resumed and not r.headers.get("content-range", "").startswith(f"bytes {pos}-"):
                        tmp.unlink(missing_ok=True)
                        raise OSError("Range không khớp")
                    with tmp.open("ab" if resumed else "wb") as f:
                        for chunk in r.iter_bytes(4 * 1024**2):
                            f.write(chunk)
                if not valid(tmp, i):
                    tmp.unlink()
                    raise OSError("Kích thước hoặc SHA-256 không khớp")
                tmp.replace(target)
                if i["sha256"]:
                    with lock:
                        hashed[i["sha256"]] = mark(target, i)
                        ledger.write_text(json.dumps(hashed))
                print("OK ·", i["path"], flush=True)
                return
            except (OSError, httpx.HTTPError) as exc:
                print("Tải lỗi", i["path"], type(exc).__name__, attempt + 1, flush=True)
                if attempt == 3:
                    raise RuntimeError("Không tải được " + i["path"] + ". Chạy lại để tiếp tục.") from None
                time.sleep(2**attempt if own else 0)

    try:
        # One connection to Hugging Face gave ~107 MB/s on Colab; several files at once fill the link.
        # Biggest first, so one large shard does not finish alone at the end. A failure still lets the
        # others finish, and every .partial resumes on the next run.
        with ThreadPoolExecutor(FETCH_THREADS) as pool:
            list(pool.map(one, sorted(todo, key=lambda i: -i["size"])))
    finally:
        if own:
            client.close()


def deps(stage):
    """Pinned diffusers stack in a side folder, so Colab's own packages stay untouched."""
    pkgs = list(PACKAGES)
    if stage == "qwen":
        pkgs[1] = "diffusers==0.37.1"
    target = models() / ("deps-" + tag(pkgs, interpreter()))
    if not (target / ".ok").exists():
        print("Chuẩn bị thư viện", stage, flush=True)
        subprocess.run([interpreter(), "-m", "pip", "install", "--quiet", "--no-deps", "--target", str(target),
                        "--upgrade", *pkgs], check=True)
        (target / ".ok").touch()
    env = dict(os.environ, PYTHONPATH=str(target), USE_TF="0", USE_FLAX="0", PYTHONWARNINGS="ignore",
               HF_HUB_OFFLINE="1", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True", CUDA_VISIBLE_DEVICES="0")
    probe = (
        "import torch\n"
        "assert torch.cuda.is_available() and torch.cuda.is_bf16_supported(), 'PyTorch không nhận BF16 trên CUDA'\n"
        "x=torch.eye(16,device='cuda',dtype=torch.bfloat16)\nassert torch.equal(x @ x,x)\n"
    )
    subprocess.run([interpreter(), "-c", probe], env=env, check=True)
    return env


LIMIT = float(os.getenv("FASHION_LIMIT_MIN", "60")) * 60  # seconds per model run


def worker(d, source, cfg, env, report, python=None, cwd=None, limit=None):
    """Run one model script with its inputs as a header; stream its log into the job record."""
    script = d / "worker.py"
    script.write_text("".join(f"{k}={v!r}\n" for k, v in cfg.items()) + source)
    log = d / "worker.log"
    report("rendering", log="Khởi động model")
    last = 0.0
    started = time.monotonic()
    with log.open("w") as out, subprocess.Popen(
        [python or interpreter(), "-u", str(script)], cwd=cwd or d, env=env or None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
    ) as p:
        # A hung model would hold the only GPU slot until the session cap; stop it instead.
        limit = limit or LIMIT
        timer = threading.Timer(limit, p.kill)
        timer.start()
        for line in p.stdout:
            out.write(line)
            out.flush()
            line = line.strip()
            if line and time.monotonic() - last >= 1:
                last = time.monotonic()
                report("rendering", log=line[:200])
        code = p.wait()
        timer.cancel()
    if code and time.monotonic() - started >= limit:
        raise RuntimeError(f"Model chạy quá {limit / 60:.0f} phút nên đã dừng. Tăng FASHION_LIMIT_MIN nếu lượt này cần lâu hơn.")
    if code:
        tail = log.read_text()[-2500:]
        if "out of memory" in tail.lower():
            raise OutOfMemory("GPU thiếu VRAM. Chọn profile test hoặc ít bước hơn rồi chạy lại.")
        raise RuntimeError("Model dừng (mã " + str(code) + "): " + (tail.strip().splitlines() or [""])[-1][:200])


def look(t, edit, cfg, images, report):
    root = models()
    env = deps("qwen")
    fetch(root / "qwen", MANIFEST["qwen"], 4_000_000_000)
    worker(t, QWEN_SRC, dict(MODEL=str(root / "qwen"), IMAGES=[str(t / name) for name in images],
                             EDIT=edit, SEED=cfg.seed, N=cfg.steps, OUT=str(t / "look.png")), env, report)


def clip(t, cfg, report):
    root = models()
    w, h, f, steps = shape(cfg)
    env = deps("wan")
    fetch(root / "wan", MANIFEST["wan"], 3_000_000_000)
    # Step cache keyed by inputs: a rerun after a crash continues from the saved steps.
    look_sha = hashlib.sha256((t / "look.png").read_bytes()).hexdigest()
    cache = root / "steps" / tag(cfg.model_dump(exclude={"fps"}), look_sha, WAN_SRC)
    cache.parent.mkdir(exist_ok=True)
    worker(t, WAN_SRC, dict(W=w, H=h, F=f, STEPS=steps, SEED=cfg.seed, PROMPT=cfg.motion, NEG=NEG,
                            START=str(t / "look.png"), OUT=str(t / "draft.mp4"), CACHE=str(cache)),
           env, report, cwd=root / "wan")


def check_gpu():
    q = subprocess.run(["nvidia-smi", "--query-gpu=name,compute_cap,memory.total,memory.free",
                        "--format=csv,noheader,nounits"], capture_output=True, text=True)
    if q.returncode:
        raise RuntimeError("Chưa có GPU. Chọn Runtime → Change runtime type → A100 GPU.")
    name, sm, total, free = [x.strip() for x in q.stdout.splitlines()[0].split(",")]
    if float(sm) < 8.0 or int(total) < 38000:
        raise RuntimeError(f"{name} không đủ: cần GPU BF16 (SM ≥ 8.0) với ít nhất 40 GB VRAM, ví dụ A100.")
    if int(free) < 35000:
        raise RuntimeError("Cần ít nhất 35.000 MiB VRAM trống. Dùng phiên GPU trống.")
    print(f"GPU · {name} · SM {sm} · {int(total) / 1024:.0f} GB VRAM, trống {int(free) / 1024:.0f} GB")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["check", "fetch"])
    a = p.parse_args()
    try:
        check_gpu()
        if a.command == "fetch":
            root = models()
            for stage in ("qwen", "wan"):
                deps(stage)
                fetch(root / stage, MANIFEST[stage], 3_000_000_000)
            print("Model · Qwen-Image-Edit-2511 BF16 và Wan2.2 I2V A14B Q4_K_M khớp SHA-256.")
    except (OSError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Kiểm tra thất bại · {exc}") from exc


if __name__ == "__main__":
    main()
