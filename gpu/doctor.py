"""Check the Studio contract and optionally a local ComfyUI. Never send a job."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import httpx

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
    print(f"FFmpeg, ffprobe, libx264 và {len(presets)} workflow hợp lệ.")


def check_gpu(root, model, api):
    for name in ("input", "output", "models"):
        if not (root / name).is_dir():
            raise RuntimeError(f"Thiếu thư mục {root / name}.")
    stats = api.get("/system_stats").raise_for_status().json()
    cuda = [d for d in stats.get("devices", []) if d.get("type") == "cuda"]
    if not cuda:
        raise RuntimeError("ComfyUI chưa nhận CUDA.")
    g = Graph.model_validate_json((BASE / "workflows/t4.studio.json").read_text())
    g.settings.model = model
    graph = compile_vace(g, "preflight", 288, 512)
    check_nodes(graph, api.get("/object_info").raise_for_status().json())
    manifest = json.loads((BASE / "gpu/weights.json").read_text())
    for node, field in LOADERS:
        item = manifest[graph[node]["inputs"][field]]
        file = root / "models" / item["path"]
        if not verify(file, item):
            raise RuntimeError(f"Thiếu hoặc sai SHA-256 của {file}.")
    print(f"{cuda[0].get('name', 'CUDA')} · VACE {model} · Đã kiểm tra node và ba tệp. Chưa render.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-root", type=Path)
    parser.add_argument("--model", choices=list(MODELS), default="1.3B")
    args = parser.parse_args()
    try:
        check_local()
        if args.comfy_root:
            with httpx.Client(
                base_url="http://127.0.0.1:8188", timeout=20, trust_env=False
            ) as api:
                check_gpu(args.comfy_root.resolve(), args.model, api)
    except (OSError, KeyError, ValueError, RuntimeError, httpx.HTTPError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Kiểm tra thất bại · {exc}") from exc


if __name__ == "__main__":
    main()
