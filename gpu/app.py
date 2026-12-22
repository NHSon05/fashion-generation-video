"""Single-user Studio, one ASGI process per worker. Bind to loopback only."""

import hashlib
import json
import os
import shutil
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import comfy, media
from .graph import Graph

@asynccontextmanager
async def lifespan(_):
    recover()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
ROOT = Path(os.getenv("STUDIO_DATA", ".local/jobs")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
ENGINE = "comfy" if os.getenv("COMFY_ROOT") else "check"
pool = ThreadPoolExecutor(max_workers=1)
slot = threading.BoundedSemaphore(1)
# shortcut: in-memory lock guards request claims for one API process only; use a DB row lock for several.
claims = threading.Lock()


@app.middleware("http")
async def local_guard(req, call_next):
    # The local Next dev rewrite changes Host but preserves the browser Origin.
    origins = {None, "http://" + req.headers.get("host", "")}
    if ENGINE == "check" and os.getenv("STUDIO_NEXT_DEV") == "1":
        origins.add("http://127.0.0.1:3000")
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


def fingerprint(g, files):
    h = hashlib.sha256(g.model_dump_json().encode())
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
        job.update(
            fields, status=status, seconds=round(time.time() - job["created"], 2)
        )
        save(d, job)

    try:
        if resume:
            size = tuple(job["size"])
        else:
            t.mkdir(exist_ok=True)
            for name in ["src", "ref", "matte"]:
                if (d / name).exists():
                    (d / name).rename(t / name)
            report("preparing")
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
        if isinstance(e, httpx.HTTPError):
            message = ("Cần đối soát: " if resume else "") + "Không kết nối được ComfyUI. Kiểm tra cổng 8188 và hàng đợi trước khi thử lại."
        elif isinstance(e, (ValueError, RuntimeError)):
            message = str(e)[:350]
        elif isinstance(e, FileNotFoundError):
            message = "Không tìm thấy tệp hoặc FFmpeg. Xem log worker."
        else:
            message = "Lỗi máy chạy. Xem log worker theo mã tác vụ."
        report("failed", error=message)
    finally:
        shutil.rmtree(t, ignore_errors=True)
        slot.release()


def recover():
    """Settle jobs a killed API left unfinished. Never resend a prompt."""
    for rec in sorted(ROOT.glob("*/record.json")):
        job = json.loads(rec.read_text())
        if job["status"] in ("done", "failed"):
            continue
        sent = job["status"] in ("submitting", "rendering")
        if sent and ENGINE == "comfy" and slot.acquire(False):
            pool.submit(run, job["id"], Graph.model_validate(job["graph"]), job, True)
            continue
        job.update(
            status="failed",
            error="Cần đối soát: tác vụ có thể đã gửi tới ComfyUI. Kiểm tra hàng đợi rồi mới chạy lại."
            if sent
            else "API khởi động lại trước khi gửi tới engine. Bấm chạy lại.",
        )
        save(rec.parent, job)


@app.get("/api/info")
def info():
    return {
        "engine": ENGINE,
        "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
    }


@app.post("/api/jobs", status_code=202)
def submit(
    graph: Annotated[str, Form()],
    video: Annotated[UploadFile, File()],
    product: UploadFile | None = None,
    matte: UploadFile | None = None,
    x_request_id: Annotated[str | None, Header()] = None,
):
    try:
        g = Graph.model_validate_json(graph).validate_links()
        claim = x_request_id and ROOT / "requests" / (uuid.UUID(x_request_id).hex + ".json")
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:260]) from None
    checked = os.getenv("STUDIO_MODEL")
    if ENGINE == "comfy" and "tryon" in g.nodes and checked and g.settings.model != checked:
        raise HTTPException(422, f"Máy này đã kiểm tra VACE {checked}. Chọn {checked} hoặc khởi động lại với MODEL phù hợp.")
    with claims:
        return start(g, video, product, matte, claim)


def start(g, video, product, matte, claim):
    # A retry with the same request id returns the job it already created.
    fp = claim and fingerprint(g, [video, product, matte])
    if claim and claim.is_file():
        known = json.loads(claim.read_text())
        if known["fingerprint"] != fp:
            raise HTTPException(409, "Mã yêu cầu đã dùng cho nội dung khác. Bấm chạy lại.")
        return {"id": known["job"]}
    if not slot.acquire(False):
        raise HTTPException(409, "Máy đang xử lý một tác vụ. Hãy chờ hoàn tất.")
    key = uuid.uuid4().hex
    d = ROOT / key
    job = dict(
        id=key,
        status="queued",
        created=time.time(),
        engine=ENGINE,
        graph=g.model_dump(mode="json"),
    )
    try:
        d.mkdir()
        for kind, name, file, mb in [
            ("video", "src", video, 100),
            ("product", "ref", product, 15),
            ("matte", "matte", matte, 100),
        ]:
            if kind not in g.nodes:
                continue
            if file is None or not file.size or file.size > mb * 1024**2:
                raise HTTPException(422, f"Thiếu {kind} hoặc vượt {mb} MiB.")
            with (d / name).open("wb") as dest:
                shutil.copyfileobj(file.file, dest)
        save(d, job)
        if claim:
            claim.parent.mkdir(exist_ok=True)
            temp = claim.with_suffix(".tmp")
            temp.write_text(json.dumps({"fingerprint": fp, "job": key}))
            temp.replace(claim)
        pool.submit(run, key, g, job)
    except Exception:
        if claim:
            claim.unlink(missing_ok=True)
        shutil.rmtree(d, ignore_errors=True)
        slot.release()
        raise
    return {"id": key}


def lookup(key):
    if (
        len(key) != 32
        or any(c not in "0123456789abcdef" for c in key)
        or not (ROOT / key / "record.json").is_file()
    ):
        raise HTTPException(404, "Không tìm thấy tác vụ.")
    return json.loads((ROOT / key / "record.json").read_text())


@app.get("/api/jobs/{key}")
def status(key: str):
    return lookup(key)


@app.get("/api/jobs/{key}/video")
def video(key: str):
    job = lookup(key)
    if job["status"] != "done":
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
