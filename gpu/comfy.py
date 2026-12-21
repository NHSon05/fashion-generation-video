import os
import shutil
import time
from pathlib import Path

import httpx

from .graph import compile_vace


LOADERS = (("7", "unet_name"), ("9", "clip_name"), ("10", "vae_name"))


def check_nodes(graph, meta):
    """Validate native nodes and model names against this ComfyUI instance."""
    missing = sorted({n["class_type"] for n in graph.values()} - meta.keys())
    if missing:
        raise RuntimeError("Thiếu node ComfyUI: " + ", ".join(missing))
    for i, field in LOADERS:
        n = graph[i]
        required = meta[n["class_type"]]["input"]["required"]
        options = required.get(field) or []
        if options and isinstance(options[0], list):
            choices = options[0]
        elif len(options) > 1 and isinstance(options[1], dict):
            choices = options[1].get("options", [])
        else:
            choices = []
        if n["inputs"][field] not in choices:
            raise RuntimeError("ComfyUI thiếu " + n["inputs"][field])
    # ComfyUI exposes either a flat codec or the dynamic format.codec input.
    schema = meta["SaveVideo"]["input"]
    fields = graph["18"]["inputs"]
    if any("codec" in schema.get(k, {}) for k in ("required", "optional")):
        if "format.codec" in fields:
            fields["codec"] = fields.pop("format.codec")


def execute(d, g, key, size, report):
    root = Path(os.environ["COMFY_ROOT"]).resolve()
    where = root / "input"
    if not where.is_dir() or not (root / "output").is_dir():
        raise RuntimeError("COMFY_ROOT thiếu thư mục input hoặc output.")
    graph = compile_vace(g, key, *size)
    with httpx.Client(
        base_url="http://127.0.0.1:8188", timeout=20, trust_env=False
    ) as api:
        meta = api.get("/object_info").raise_for_status().json()
        check_nodes(graph, meta)
        staged = []
        finished = False
        sent = False
        try:
            for name in ("source.mp4", "mask.mp4", "garment.png"):
                p = where / (key + "-" + name)
                staged.append(p)
                shutil.copyfile(d / name, p)
            sent = True
            res = api.post("/prompt", json={"prompt": graph, "client_id": key})
            if res.status_code == 400:
                sent = False
                raise RuntimeError(
                    "ComfyUI từ chối workflow. Kiểm tra node "
                    + ", ".join(res.json().get("node_errors", {}))
                    + " và tên model."
                )
            pid = res.raise_for_status().json()["prompt_id"]
            report("rendering", prompt_id=pid)
            deadline = time.monotonic() + 1800
            while time.monotonic() < deadline:
                rec = api.get("/history/" + pid).raise_for_status().json().get(pid)
                if rec:
                    finished = True
                    if rec.get("status", {}).get("status_str") == "error":
                        reason = (
                            "GPU thiếu VRAM"
                            if "out of memory" in str(rec).lower()
                            else "Lỗi chạy node ComfyUI"
                        )
                        raise RuntimeError(reason + ". Kiểm tra log theo prompt_id.")
                    files = [
                        p
                        for group in rec.get("outputs", {}).get("18", {}).values()
                        if isinstance(group, list)
                        for p in group
                        if isinstance(p, dict)
                        and p.get("filename", "").endswith(".mp4")
                    ]
                    if not files:
                        raise RuntimeError("SaveVideo không trả MP4.")
                    file = files[0]
                    src = (
                        root / "output" / file.get("subfolder", "") / file["filename"]
                    ).resolve()
                    if not src.is_relative_to(
                        (root / "output" / "fashion").resolve()
                    ) or not src.name.startswith(key):
                        raise RuntimeError("Đường dẫn đầu ra không khớp tác vụ.")
                    shutil.copyfile(src, d / "generated.mp4")
                    src.unlink()
                    return
                time.sleep(2)
            raise RuntimeError(
                "Hết 30 phút đợi. Kiểm tra hàng đợi ComfyUI trước khi thử lại."
            )
        finally:
            # Do not remove files in use by an ambiguous/in-flight remote job.
            if finished or not sent:
                for p in staged:
                    p.unlink(missing_ok=True)
