"""Single-user Studio, one ASGI process per worker. Bind to loopback only."""

import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import comfy, fashion, media, state
from .graph import Graph

@asynccontextmanager
async def lifespan(_):
    stopping.clear()
    recover()
    yield
    stopping.set()  # Python waits for the pool on exit: finish the running job only, the rest stay on disk


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
# A private tunnel such as Colab's port proxy (only the notebook owner can open it), never a public one.
ORIGIN = os.getenv("STUDIO_ORIGIN")
app.add_middleware(
    TrustedHostMiddleware,
    # STUDIO_HOSTS: the Host a reverse proxy really sends, e.g. Colab's "*.codatalab-user-runtimes.internal".
    allowed_hosts=["127.0.0.1", "localhost", "testserver"] + ([urlparse(ORIGIN).hostname] if ORIGIN else [])
    + [h.strip() for h in os.getenv("STUDIO_HOSTS", "").split(",") if h.strip()],
)
ROOT = Path(os.getenv("STUDIO_DATA", ".local/jobs")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
ENGINE = "comfy" if os.getenv("COMFY_ROOT") else "fashion" if os.getenv("FASHION_ROOT") else "check"
pool = ThreadPoolExecutor(max_workers=1)
MAX_PENDING = 4
PAUSED = "queue-paused.txt"
stopping = threading.Event()
# shortcut: in-memory lock guards request claims for one API process only; use a DB row lock for several.
claims = threading.Lock()


@app.middleware("http")
async def local_guard(req, call_next):
    # The local Next dev rewrite changes Host but preserves the browser Origin.
    host = req.headers.get("host", "")
    origins = {None, "http://" + host, "https://" + host}
    if ENGINE == "check" and os.getenv("STUDIO_NEXT_DEV") == "1":
        origins.add("http://127.0.0.1:3000")
    if ORIGIN:
        origins.add(ORIGIN)
    if req.method != "GET" and (
        req.headers.get("x-studio") != "1" or req.headers.get("origin") not in origins
    ):
        return JSONResponse({"detail": "Chỉ dùng Studio qua localhost."}, 403)
    length = req.headers.get("content-length", "0")
    if req.method == "POST" and (
        not length.isdigit() or not 0 < int(length) <= 220 * 1024**2
    ):
        return JSONResponse({"detail": "Tổng tải lên tối đa 220 MiB."}, 413)
    response = await call_next(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def save(d, data):
    temp = d / "record.tmp"
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(d / "record.json")


def fingerprint(text, files):
    h = hashlib.sha256(text.encode())
    for f in files:
        h.update(b"\0")
        if f is not None:
            for chunk in iter(lambda: f.file.read(1 << 20), b""):
                h.update(chunk)
            f.file.seek(0)
    return h.hexdigest()


def run(key, g, job, resume=False):
    d = ROOT / key
    t = d / "work"  # kept on disk so a restarted API can finish the job

    def report(status, **fields):
        state.advance(job, status, **fields, seconds=round(time.time() - job["created"], 2))
        save(d, job)

    try:
        if resume:
            size = tuple(job["size"])
        else:
            report("preparing")
            t.mkdir(exist_ok=True)
            for name in ["src", "ref", "matte", "bg"]:
                if (d / name).exists():
                    (d / name).rename(t / name)
            size = media.prepare(t, g)
            report("validated", size=size)
        if resume:
            comfy.resume(t, key, job.get("prompt_id"), report)
        elif ENGINE == "comfy" and "tryon" in g.nodes:
            report("submitting")
            comfy.execute(t, g, key, size, report)
        if ENGINE == "comfy" and "tryon" in g.nodes:
            if media.mp4(t / "generated.mp4", g.settings.frames) != size:
                raise ValueError("Đầu ra sai kích thước.")
            # Lossy re-encode. Restore the source outside the selected region.
            media.trans(
                "-i",
                t / "source.mp4",
                "-i",
                t / "generated.mp4",
                "-i",
                t / "mask.mp4",
                "-filter_complex",
                "[0:v]format=gbrp[a];[1:v]format=gbrp[b];[2:v]format=gray,gblur=sigma=1.4,format=gbrp[m];[a][b][m]maskedmerge,format=yuv420p[v]",
                "-map",
                "[v]",
                "-map_metadata",
                "-1",
                "-an",
                "-c:v",
                "libx264",
                "-crf",
                "16",
                "-movflags",
                "+faststart",
                t / "result.mp4",
            )
            media.mp4(t / "result.mp4", g.settings.frames)
            (t / "result.mp4").replace(d / "result.mp4")
            report("done", ai=True)
        else:
            (t / "source.mp4").replace(d / "result.mp4")
            report("done", ai=False)
    except Exception as e:
        traceback.print_exc()
        kind, message = state.classify(e, resume)
        if ENGINE == "comfy" and kind == "reconcile":
            (ROOT / PAUSED).write_text(message)
        report("failed", error=message, kind=kind)
    finally:
        shutil.rmtree(t, ignore_errors=True)


def records():
    jobs = []
    for path in ROOT.glob("*/record.json"):
        try:
            jobs.append(json.loads(path.read_text()))
        except FileNotFoundError:
            continue
    return jobs


def pause_reason():
    file = ROOT / PAUSED
    return file.read_text() if ENGINE != "check" and file.exists() else None


def dispatch(job, resume=False):
    if stopping.is_set() or pause_reason() is not None:
        return
    if not resume and lookup(job["id"])["status"] != "queued":  # scheduled twice around a pause
        return
    if "graph" in job:
        run(job["id"], Graph.model_validate(job["graph"]), job, resume)
    else:
        produce(job["id"], job)


def recover():
    """Settle jobs a killed API left unfinished. Never resend a prompt."""
    # Staged uploads never had a published record or an accepted response.
    shutil.rmtree(ROOT / ".uploads", ignore_errors=True)
    jobs = records()
    resume, pending = [], []
    for job in jobs:
        verdict = state.on_restart(job["status"])
        if verdict is None:
            continue
        if job["status"] == "queued" and "order" in job and job["engine"] == ENGINE:
            pending.append(job)
            continue
        if verdict == "resume" and job["engine"] == ENGINE == "comfy":
            resume.append(job)
            continue
        if verdict == "resume" and job["engine"] == "fashion":
            (ROOT / PAUSED).write_text("API dừng giữa lượt GPU. Kiểm tra tiến trình model cũ trước khi tiếp tục.")
        if verdict == "resume" and job["engine"] == "comfy":
            (ROOT / PAUSED).write_text("Kiểm tra hàng đợi ComfyUI trước khi tiếp tục.")
        message = "API khởi động lại. Kiểm tra engine rồi bấm chạy lại."
        if job.get("kind") == "clip":
            message += " Wan tiếp tục từ bước đã lưu."
        state.advance(job, "failed", kind="restart", error=message)
        save(ROOT / job["id"], job)
    for job in sorted(resume, key=lambda job: job["created"]):
        pool.submit(dispatch, job, True)
    for job in sorted(pending, key=lambda job: job["order"]):
        pool.submit(dispatch, job)


@app.get("/api/info")
def info():
    return {
        "engine": ENGINE,
        "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
        "gemini": bool(fashion.GEMINI_KEY),  # images go to Google when the user asks for a prompt
    }


@app.post("/api/jobs", status_code=202)
def submit(
    graph: Annotated[str, Form()],
    video: Annotated[UploadFile, File()],
    product: UploadFile | None = None,
    matte: UploadFile | None = None,
    background: UploadFile | None = None,
    x_request_id: Annotated[str | None, Header()] = None,
):
    try:
        g = Graph.model_validate_json(graph).validate_links()
        claim = request_claim(x_request_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:260]) from None
    if ENGINE == "fashion" and "tryon" in g.nodes:
        raise HTTPException(422, "Máy này chạy Qwen → Wan (ảnh → video). Dùng tab Ảnh → Video.")
    checked = os.getenv("STUDIO_MODEL")
    if ENGINE == "comfy" and "tryon" in g.nodes and checked and g.settings.model != checked:
        raise HTTPException(422, f"Máy này đã kiểm tra VACE {checked}. Chọn {checked} hoặc khởi động lại với MODEL phù hợp.")
    with claims:
        return start(g, video, product, matte, background, claim)


def start(g, video, product, matte, background, claim):
    uploads = [
        (kind, name, file, mb)
        for kind, name, file, mb in [
            ("video", "src", video, 100),
            ("product", "ref", product, 15),
            ("matte", "matte", matte, 100),
            ("background", "bg", background, 15),
        ]
        if kind in g.nodes
    ]
    return enqueue(claim, g.model_dump_json(), uploads, dict(graph=g.model_dump(mode="json")))


def enqueue(claim, text, uploads, fields):
    """Publish a complete record before scheduling it on the single worker."""
    # A retry with the same request id returns the job it already created.
    fp = claim and fingerprint(text, [f for *_, f, _ in uploads])
    if claim and claim.is_file():
        known = json.loads(claim.read_text())
        known_dir = ROOT / known["job"]
        if (known_dir / "record.json").is_file():
            if known["fingerprint"] != fp:
                raise HTTPException(409, "Mã yêu cầu đã dùng cho nội dung khác. Bấm chạy lại.")
            return {"id": known["job"]}
        claim.unlink()
    if (reason := pause_reason()) is not None:
        raise HTTPException(409, "Hàng đợi đang tạm dừng, chưa nhận tác vụ mới. Mở Tác vụ để tiếp tục. " + reason)
    pending = [job for job in records() if job["status"] not in state.END]
    if len(pending) >= MAX_PENDING:
        raise HTTPException(409, "Hàng đợi đã đầy (tối đa 4 tác vụ). Hãy thử lại khi có chỗ.")
    for kind, _, file, mb in uploads:
        if file is None or not file.size or file.size > mb * 1024**2:
            raise HTTPException(422, f"Thiếu {kind} hoặc vượt {mb} MiB.")
    if uploads and shutil.disk_usage(ROOT).free < sum(file.size for _, _, file, _ in uploads) + 220 * 1024**2:
        raise HTTPException(507, "Ổ đĩa không đủ chỗ để lưu tác vụ.")
    order = max(time.time_ns(), max((job.get("order", 0) for job in pending), default=0) + 1)
    key = uuid.uuid4().hex
    d = ROOT / key
    staged = ROOT / ".uploads" / key
    job = dict(id=key, status="queued", created=time.time(), order=order, engine=ENGINE, **fields)
    try:
        staged.mkdir(parents=True)
        for _, name, file, _ in uploads:
            with (staged / name).open("wb") as dest:
                shutil.copyfileobj(file.file, dest)
        if claim:
            claim.parent.mkdir(exist_ok=True)
            temp = claim.with_suffix(".tmp")
            temp.write_text(json.dumps({"fingerprint": fp, "job": key}))
            temp.replace(claim)
        save(staged, job)
        staged.rename(d)
        pool.submit(dispatch, job)
    except Exception:
        if claim:
            claim.unlink(missing_ok=True)
        shutil.rmtree(staged, ignore_errors=True)
        shutil.rmtree(d, ignore_errors=True)
        raise
    return {"id": key}


def request_claim(x_request_id):
    return x_request_id and ROOT / "requests" / (uuid.UUID(x_request_id).hex + ".json")


def produce(key, job):
    """Look (Qwen), clip (Wan) or swap (WearAct) job. On the CPU engine both are stand-ins with ai=false."""
    d = ROOT / key
    t = d / "work"
    ai = ENGINE == "fashion"

    def report(status, **fields):
        state.advance(job, status, **fields, seconds=round(time.time() - job["created"], 2))
        save(d, job)

    try:
        t.mkdir(exist_ok=True)
        report("preparing")
        if job["kind"] == "swap":
            for name in job["images"]:
                media.still(d / name)
            for name in ["src", *job["images"]]:
                (d / name).rename(t / name)
            cfg = fashion.Swap(**job["swap"])
            w, h, f = media.person_clip(t / "src", t / "source.mp4", cfg.seconds, fashion.SWAP_FPS, fashion.swap_size)
        elif job["kind"] == "look":
            if job.get("parent"):  # a correction starts from the earlier look
                shutil.copy(ROOT / job["parent"] / "look.png", d / "base")
            for name in job["images"]:
                media.still(d / name)
                (d / name).rename(t / name)
        else:
            shutil.copy(ROOT / job["parent"] / "look.png", t / "look.png")
        report("validated")
        if ai:
            report("submitting")
        if job["kind"] == "swap":
            if ai:
                fashion.swap(t, cfg, job["images"], (w, h), report)
                if media.probe(t / "draft.mp4")[:2] != (w, h) or media.frames(t / "draft.mp4") != f:
                    raise ValueError("Video sai kích thước hoặc thiếu khung hình.")
                # Bring back the sound of the original clip, if it has any.
                media.trans("-i", t / "draft.mp4", "-i", t / "source.mp4", "-map", "0:v", "-map", "1:a?",
                            "-c", "copy", "-movflags", "+faststart", t / "result.mp4")
            else:
                (t / "source.mp4").rename(t / "result.mp4")
            (t / "result.mp4").replace(d / "result.mp4")
        elif job["kind"] == "look":
            if ai:
                cfg = job["look"]
                if "edit" in cfg:
                    cfg, edit = fashion.Look(**cfg), cfg["edit"]
                else:
                    cfg = fashion.Compose(**cfg)
                    edit = (fashion.REFINE if job.get("parent") else fashion.COMPOSE) + cfg.prompt
                fashion.look(t, edit, cfg, job["images"], report)
            else:
                media.trans("-i", t / job["images"][0], "-frames:v", 1, t / "look.png")
            media.still(t / "look.png")
            (t / "look.png").replace(d / "look.png")
        else:
            cfg = fashion.Clip(**job["clip"])
            w, h, f, _ = fashion.shape(cfg)
            if ai:
                fashion.clip(t, cfg, report)
            else:
                media.trans(
                    "-loop", 1, "-framerate", 16, "-i", t / "look.png", "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:white,setsar=1",
                    "-frames:v", f, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    t / "draft.mp4",
                )
            if media.mp4(t / "draft.mp4", f) != (w, h):
                raise ValueError("Video sai kích thước.")
            if cfg.fps != 16:
                media.trans("-i", t / "draft.mp4", "-vf", f"minterpolate=fps={cfg.fps}:mi_mode=mci",
                            "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            t / "smooth.mp4")
                (t / "smooth.mp4").replace(t / "draft.mp4")
            (t / "draft.mp4").replace(d / "result.mp4")
        report("done", ai=ai)
    except Exception as e:
        traceback.print_exc()
        kind, message = state.classify(e)
        report("failed", error=message, kind=kind)
    finally:
        if (t / "worker.log").exists():  # keep model logs for debugging after the work folder goes
            (t / "worker.log").replace(d / "worker.log")
        shutil.rmtree(t, ignore_errors=True)


def fashion_engine():
    if ENGINE == "comfy":
        raise HTTPException(422, "Máy này chạy ComfyUI VACE, không có Qwen và Wan2.2.")


def settings_of(model, settings, x_request_id):
    try:
        return model.model_validate_json(settings), request_claim(x_request_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:260]) from None


def finished_look(key):
    job = lookup(key)
    if job.get("kind") != "look" or job["status"] != "done":
        raise HTTPException(409, "Cần ảnh đã tạo xong.")


@app.post("/api/looks", status_code=202)
def new_look(
    settings: Annotated[str, Form()],
    person: UploadFile | None = None,
    garment: UploadFile | None = None,
    images: Annotated[list[UploadFile] | None, File()] = None,
    x_request_id: Annotated[str | None, Header()] = None,
):
    """person + garment with the built-in try-on instruction, or any images with the user's prompt."""
    fashion_engine()
    if images:
        if person or garment:
            raise HTTPException(422, "Gửi images hoặc cặp person, garment, không gửi cả hai.")
        if len(images) > fashion.MAX_IMAGES:
            raise HTTPException(422, f"Tối đa {fashion.MAX_IMAGES} ảnh.")
        uploads = [(f"ảnh {i}", f"image{i}", f, 20) for i, f in enumerate(images, 1)]
    else:
        uploads = [("person", "person", person, 20), ("garment", "garment", garment, 20)]
        if not (person and garment):
            raise HTTPException(422, "Cần ít nhất 1 ảnh.")
    cfg, claim = settings_of(fashion.Compose if images else fashion.Look, settings, x_request_id)
    names = [name for _, name, *_ in uploads]
    with claims:
        return enqueue(claim, cfg.model_dump_json() + json.dumps(names), uploads,
                       dict(kind="look", look=cfg.model_dump(), images=names))


@app.post("/api/looks/{key}/edits", status_code=202)
def edit_look(
    key: str,
    settings: Annotated[str, Form()],
    x_request_id: Annotated[str | None, Header()] = None,
):
    """Correct a finished look with a prompt. The result is a new look; the old one stays."""
    fashion_engine()
    finished_look(key)
    cfg, claim = settings_of(fashion.Compose, settings, x_request_id)
    with claims:
        return enqueue(claim, "edit" + key + cfg.model_dump_json(), [],
                       dict(kind="look", parent=key, look=cfg.model_dump(), images=["base"]))


@app.post("/api/looks/{key}/clips", status_code=202)
def new_clip(
    key: str,
    settings: Annotated[str, Form()],
    x_request_id: Annotated[str | None, Header()] = None,
):
    fashion_engine()
    finished_look(key)
    cfg, claim = settings_of(fashion.Clip, settings, x_request_id)
    with claims:
        return enqueue(claim, key + cfg.model_dump_json(), [], dict(kind="clip", parent=key, clip=cfg.model_dump()))


@app.post("/api/swaps", status_code=202)
def new_swap(
    settings: Annotated[str, Form()],
    video: Annotated[UploadFile, File()],
    images: Annotated[list[UploadFile], File()],
    x_request_id: Annotated[str | None, Header()] = None,
):
    """The person in the video, wearing the given garments instead."""
    fashion_engine()
    if len(images) > fashion.MAX_IMAGES:
        raise HTTPException(422, f"Tối đa {fashion.MAX_IMAGES} ảnh.")
    garments = [(f"ảnh {i}", f"image{i}", f, 20) for i, f in enumerate(images, 1)]
    cfg, claim = settings_of(fashion.Swap, settings, x_request_id)
    names = [name for _, name, *_ in garments]
    with claims:
        return enqueue(claim, "swap" + cfg.model_dump_json() + json.dumps(names),
                       [("video", "src", video, 100), *garments],
                       dict(kind="swap", swap=cfg.model_dump(), images=names))


@app.post("/api/suggest")
def suggest(images: Annotated[list[UploadFile], File()]):
    """A prompt for a picture made from these images. Uses Gemini, not the GPU, so it also works while a job runs."""
    if not fashion.GEMINI_KEY:
        raise HTTPException(409, "Chưa bật Gemini. Đặt GEMINI_API_KEY rồi khởi động lại API.")
    if len(images) > fashion.MAX_IMAGES or any(not f.size or f.size > 20 * 1024**2 for f in images):
        raise HTTPException(422, f"Tối đa {fashion.MAX_IMAGES} ảnh, mỗi ảnh 20 MiB.")
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / f"image{i}" for i in range(len(images))]
        try:
            for path, file in zip(paths, images):
                with path.open("wb") as dest:
                    shutil.copyfileobj(file.file, dest)
                media.still(path)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        try:
            return {"prompt": fashion.suggest(paths)}
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            code = getattr(getattr(exc, "response", None), "status_code", "")
            print("Gemini không gợi ý được prompt ·", type(exc).__name__, code, flush=True)
            raise HTTPException(502, "Gemini đã hết lượt miễn phí, thử lại sau." if code == 429
                                else "Gemini chưa đọc được ảnh.") from exc


def lookup(key):
    if (
        len(key) != 32
        or any(c not in "0123456789abcdef" for c in key)
        or not (ROOT / key / "record.json").is_file()
    ):
        raise HTTPException(404, "Không tìm thấy tác vụ.")
    return json.loads((ROOT / key / "record.json").read_text())


@app.get("/api/jobs")
def list_jobs():
    jobs = records()
    pending = sorted(
        (job for job in jobs if job["status"] not in state.END),
        key=lambda job: (job["status"] == "queued", job.get("order", 0), job["created"]),
    )
    recent = sorted(
        (job for job in jobs if job["status"] in state.END),
        key=lambda job: (job.get("order", 0), job["created"]), reverse=True,
    )[:20]
    items = []
    for job in pending + recent:
        kind = next((name for name in ("look", "clip", "swap") if name in job), "workflow")
        fields = ("id", "status", "created", "progress", "seconds", "error", "ai", "parent")
        items.append({**{name: job[name] for name in fields if name in job}, "kind": kind})
    return {"jobs": items, "paused": pause_reason()}


@app.post("/api/queue/resume")
def resume_queue():
    """The user has checked that the old render is over: run the waiting jobs again, in order."""
    with claims:
        (ROOT / PAUSED).unlink(missing_ok=True)
        waiting = [job for job in records() if job["status"] == "queued" and job["engine"] == ENGINE]
        for job in sorted(waiting, key=lambda job: job["order"]):
            pool.submit(dispatch, job)
    return list_jobs()


@app.get("/api/jobs/{key}")
def status(key: str):
    return lookup(key)


@app.get("/api/jobs/{key}/image")
def look_image(key: str):
    job = lookup(key)
    if job.get("kind") != "look" or job["status"] != "done":
        raise HTTPException(409, "Chưa có ảnh thử đồ.")
    return FileResponse(ROOT / key / "look.png", media_type="image/png",
                        filename="look-" + key[:8] + ".png", content_disposition_type="inline")


@app.get("/api/jobs/{key}/video")
def video(key: str):
    job = lookup(key)
    if job["status"] != "done" or job.get("kind") == "look":
        raise HTTPException(409, "Chưa có kết quả.")
    return FileResponse(
        ROOT / key / "result.mp4",
        media_type="video/mp4",
        filename=("tryon-" if job["ai"] else "source-") + key[:8] + ".mp4",
        content_disposition_type="inline",
    )


dist = Path(__file__).resolve().parents[1] / "studio/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="studio")
