import os
import shutil
import time
from pathlib import Path

import httpx

from .graph import compile_vace
from .state import OutOfMemory, Reconcile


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


def connect():
    root = Path(os.environ["COMFY_ROOT"]).resolve()
    if not (root / "input").is_dir() or not (root / "output").is_dir():
        raise RuntimeError("COMFY_ROOT thiếu thư mục input hoặc output.")
    api = httpx.Client(base_url="http://127.0.0.1:8188", timeout=20, trust_env=False)
    return root, api


def staged(root, key):
    return [root / "input" / (key + "-" + n) for n in ("source.mp4", "mask.mp4", "garment.png")]


def execute(d, g, key, size, report):
    root, client = connect()
    graph = compile_vace(g, key, *size)
    with client as api:
        meta = api.get("/object_info").raise_for_status().json()
        check_nodes(graph, meta)
        sent = False
        try:
            for p in staged(root, key):
                shutil.copyfile(d / p.name.removeprefix(key + "-"), p)
            sent = True
            try:
                res = api.post("/prompt", json={"prompt": graph, "client_id": key})
                if res.status_code == 400:
                    sent = False
                    raise RuntimeError(
                        "ComfyUI từ chối workflow. Kiểm tra node "
                        + ", ".join(res.json().get("node_errors", {}))
                        + " và tên model."
                    )
                pid = res.raise_for_status().json()["prompt_id"]
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                if not sent:
                    raise
                raise Reconcile("Chưa xác nhận được phản hồi của ComfyUI. Kiểm tra hàng đợi trước khi chạy tiếp.") from exc
            report("rendering", prompt_id=pid)
            wait(api, root, d, key, pid)
        finally:
            # Do not remove files in use by an ambiguous/in-flight remote job.
            if not sent:
                for p in staged(root, key):
                    p.unlink(missing_ok=True)


def find(api, key):
    """Prompt id ComfyUI holds for this job's client_id, queued or finished."""
    queue = api.get("/queue").raise_for_status().json()
    items = queue.get("queue_running", []) + queue.get("queue_pending", [])
    items += [r.get("prompt", []) for r in api.get("/history").raise_for_status().json().values()]
    for item in items:
        if len(item) > 3 and isinstance(item[3], dict) and item[3].get("client_id") == key:
            return item[1]


def resume(d, key, pid, report):
    """Finish a job whose API process died after it may have sent the prompt."""
    root, client = connect()
    with client as api:
        pid = pid or find(api, key)
        if pid:
            report("rendering", prompt_id=pid)
            return wait(api, root, d, key, pid)
    # ComfyUI forgets history on restart; the output file still names the job.
    done = sorted((root / "output" / "fashion").glob(key + "*.mp4"))
    if not done:
        raise Reconcile(
            "Cần đối soát: ComfyUI không còn prompt hay MP4 của tác vụ này. "
            "Kiểm tra hàng đợi rồi mới chạy lại."
        )
    take(root, d, key, done[0])


def take(root, d, key, src):
    if not src.resolve().is_relative_to((root / "output" / "fashion").resolve()) or not src.name.startswith(key):
        raise RuntimeError("Đường dẫn đầu ra không khớp tác vụ.")
    shutil.copyfile(src, d / "generated.mp4")
    src.unlink()
    for p in staged(root, key):
        p.unlink(missing_ok=True)


def wait(api, root, d, key, pid):
    deadline = time.monotonic() + 1800
    while time.monotonic() < deadline:
        try:
            rec = api.get("/history/" + pid).raise_for_status().json().get(pid)
        except httpx.TransportError:
            rec = None  # a dropped connection is not a failed render; keep polling
        except (httpx.HTTPError, ValueError) as exc:
            raise Reconcile("Chưa xác nhận được trạng thái ComfyUI. Kiểm tra hàng đợi trước khi chạy tiếp.") from exc
        if rec:
            for p in staged(root, key):  # the prompt has finished with its inputs
                p.unlink(missing_ok=True)
            if rec.get("status", {}).get("status_str") == "error":
                if "out of memory" in str(rec).lower():
                    raise OutOfMemory()
                raise RuntimeError("Lỗi chạy node ComfyUI. Kiểm tra log theo prompt_id.")
            files = [
                p
                for group in rec.get("outputs", {}).get("18", {}).values()
                if isinstance(group, list)
                for p in group
                if isinstance(p, dict) and p.get("filename", "").endswith(".mp4")
            ]
            if not files:
                raise RuntimeError("SaveVideo không trả MP4.")
            file = files[0]
            return take(root, d, key, root / "output" / file.get("subfolder", "") / file["filename"])
        time.sleep(2)
    raise Reconcile(
        "Hết 30 phút đợi. Kiểm tra hàng đợi ComfyUI trước khi thử lại."
    )
