"""Explicit, pinned model provisioning. Does not start a GPU or contact a rental provider."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from .graph import MODELS


def verify(p, item):
    if not p.exists() or p.stat().st_size != item["size"]:
        return False
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == item["sha256"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("comfy_root", type=Path)
    parser.add_argument("--model", choices=list(MODELS), default="1.3B")
    parser.add_argument(
        "--fetch", action="store_true", help="download missing files from Hugging Face"
    )
    parser.add_argument(
        "--verify", action="store_true", help="verify existing files only"
    )
    a = parser.parse_args()
    manifest = json.loads(Path(__file__).with_name("weights.json").read_text())
    needed = [
        info
        for name, info in manifest.items()
        if name not in MODELS.values() or name == MODELS[a.model]
    ]
    print(
        "Wan VACE", a.model, "·", round(sum(i["size"] for i in needed) / 1e9, 2), "GB"
    )
    for i in needed:
        print(i["path"], i["sha256"])
    if not (a.verify or a.fetch):
        return
    directory = a.comfy_root / "models"
    if not directory.is_dir():
        raise SystemExit("Không tìm thấy ComfyUI/models.")
    for item in needed:
        path = directory / item["path"]
        if verify(path, item):
            continue
        if path.exists() or not a.fetch:
            raise SystemExit("Thiếu tệp hoặc sai SHA-256. Kiểm tra " + str(path))
        path.parent.mkdir(exist_ok=True, parents=True)
        tmp = path.with_suffix(".partial")
        old = tmp.stat().st_size if tmp.exists() else 0
        if shutil.disk_usage(path.parent).free < item["size"] - old:
            raise SystemExit("Không đủ đĩa.")
        if old < item["size"]:
            subprocess.run(
                ["curl", "-fL", "--retry", "3", "-C", "-", "-o", str(tmp), item["url"]],
                check=True,
            )
        if not verify(tmp, item):
            raise SystemExit("Sai SHA-256. Kiểm tra tệp tải dở " + str(tmp))
        tmp.replace(path)
    print("Đã xác minh đủ ba tệp.")


if __name__ == "__main__":
    main()
