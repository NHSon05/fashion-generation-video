"""Job state machine and failure kinds shared by the API worker and recovery."""

import httpx

# rendering → rendering lets a resumed job record the prompt_id it found.
MOVES = {
    "queued": {"preparing", "failed"},
    "preparing": {"validated", "failed"},
    "validated": {"submitting", "done", "failed"},
    "submitting": {"rendering", "failed"},
    "rendering": {"rendering", "done", "failed"},
    "done": set(),
    "failed": set(),
}
END = {"done", "failed"}
SENT = {"submitting", "rendering"}  # the prompt may already be on the GPU


class OutOfMemory(RuntimeError):
    def __init__(self, message="GPU thiếu VRAM. Kiểm tra log theo prompt_id."):
        super().__init__(message)


class Reconcile(RuntimeError):
    """Unsure whether ComfyUI ran the prompt: a person must check before rerunning."""


def advance(job, status, **fields):
    if status not in MOVES[job["status"]]:
        raise ValueError(f"Không chuyển được {job['status']} → {status}.")
    job.update(fields, status=status)


def on_restart(status):
    """What a freshly started API does with a job left in this status."""
    if status in END:
        return None
    return "resume" if status in SENT else "rerun"


def classify(exc, resumed=False):
    """Failure kind and the message shown to the user."""
    if isinstance(exc, Reconcile):
        return "reconcile", str(exc)[:350]
    if isinstance(exc, httpx.HTTPError):
        message = "Không kết nối được ComfyUI. Kiểm tra cổng 8188 và hàng đợi trước khi thử lại."
        return ("reconcile", "Cần đối soát: " + message) if resumed else ("connection", message)
    if isinstance(exc, OutOfMemory):
        return "oom", str(exc)
    if isinstance(exc, ValueError):
        return "media", str(exc)[:350]
    if isinstance(exc, RuntimeError):
        return "engine", str(exc)[:350]
    if isinstance(exc, FileNotFoundError):
        return "system", "Không tìm thấy tệp hoặc FFmpeg. Xem log worker."
    return "system", "Lỗi máy chạy. Xem log worker theo mã tác vụ."
