"""Check the Studio contract and optionally a local ComfyUI. Never send a job."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from . import media
from .comfy import LOADERS, check_nodes
from .graph import Graph, MODELS, compile_vace
from .weights import verify

BASE = Path(__file__).resolve().parents[1]


def check_local():
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"Thiếu {tool}.")
    encoders = subprocess.check_output(
        ["ffmpeg", "-hide_banner", "-encoders"], text=True, timeout=15
    )
    if " libx264 " not in encoders:
        raise RuntimeError("FFmpeg thiếu libx264.")
    presets = sorted((BASE / "workflows").glob("*.studio.json"))
    if not presets:
        raise RuntimeError("Thiếu workflow mẫu.")
    for path in presets:
        Graph.model_validate_json(path.read_text()).validate_links()
    print(f"Máy · FFmpeg, ffprobe, libx264 và {len(presets)} workflow hợp lệ.")


def t4_graph(model="1.3B", frames=None):
    g = Graph.model_validate_json((BASE / "workflows/t4.studio.json").read_text())
    g.settings.model = model
    if frames:
        g.settings.frames = frames
    return g


def check_inputs(video, mask, product, frames):
    """Run the API's own media checks on the Mac, before renting a GPU."""
    g = t4_graph(frames=frames)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for src, name in ((video, "src"), (mask, "matte"), (product, "ref")):
            if not Path(src).is_file():
                raise RuntimeError(f"Đầu vào · Thiếu {src}.")
            shutil.copyfile(src, t / name)
        try:
            w, h = media.prepare(t, g)
        except (ValueError, FileNotFoundError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f"Đầu vào · {exc}") from exc
    print(f"Đầu vào · {w} × {h} · {frames} frame ở 16 fps · mask có vùng sửa ở mọi khung.")


def check_gpu(root, model, api):
    for name in ("input", "output", "models"):
        if not (root / name).is_dir():
            raise RuntimeError(f"Engine · Thiếu thư mục {root / name}.")
    stats = api.get("/system_stats").raise_for_status().json()
    cuda = [d for d in stats.get("devices", []) if d.get("type") == "cuda"]
    if not cuda:
        raise RuntimeError("Engine · ComfyUI chưa nhận CUDA.")
    graph = compile_vace(t4_graph(model), "preflight", 288, 512)
    manifest = json.loads((BASE / "gpu/weights.json").read_text())
    unet = manifest[graph["7"]["inputs"]["unet_name"]]
    vram = cuda[0].get("vram_total", 0)
    # Checked before hashing: the wrong model wastes the download and the session.
    if vram and unet["size"] > vram:
        raise RuntimeError(
            f"Engine · VACE {model} nặng {unet['size'] / 1e9:.1f} GB, lớn hơn {vram / 1e9:.1f} GB VRAM. Chọn 1.3B."
        )
    try:
        check_nodes(graph, api.get("/object_info").raise_for_status().json())
    except RuntimeError as exc:
        raise RuntimeError(f"Engine · {exc}") from exc
    name = cuda[0].get("name", "CUDA")
    print(f"Engine · {name} · {vram / 1e9:.1f} GB VRAM · đủ node ComfyUI.")
    for node, field in LOADERS:
        item = manifest[graph[node]["inputs"][field]]
        file = root / "models" / item["path"]
        if not verify(file, item):
            raise RuntimeError(f"Trọng số · Thiếu hoặc sai SHA-256 của {file}.")
    print(f"Trọng số · VACE {model} · ba tệp khớp SHA-256. Chưa render.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-root", type=Path)
    parser.add_argument("--model", choices=list(MODELS), default="1.3B")
    parser.add_argument("--video", type=Path, help="clip nguồn để kiểm tra trước khi thuê")
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--product", type=Path)
    parser.add_argument("--frames", type=int, choices=[9, 17, 49], default=9)
    args = parser.parse_args()
    try:
        check_local()
        if args.video or args.mask or args.product:
            if not (args.video and args.mask and args.product):
                raise RuntimeError("Đầu vào · Cần đủ --video, --mask và --product.")
            check_inputs(args.video, args.mask, args.product, args.frames)
        if args.comfy_root:
            with httpx.Client(
                base_url="http://127.0.0.1:8188", timeout=20, trust_env=False
            ) as api:
                check_gpu(args.comfy_root.resolve(), args.model, api)
    except (OSError, KeyError, ValueError, RuntimeError, httpx.HTTPError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Kiểm tra thất bại · {exc}") from exc


if __name__ == "__main__":
    main()
