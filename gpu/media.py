import json
import subprocess as sp
from fractions import Fraction
from pathlib import Path


def probe(path: Path):
    try:
        output = sp.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,nb_frames,avg_frame_rate,codec_name:stream_side_data=rotation:format=format_name,duration",
                "-of",
                "json",
                str(path),
            ],
            stderr=sp.DEVNULL,
            timeout=25,
        )
        data = json.loads(output)
        v = data["streams"][0]
        w, h = v["width"], v["height"]
        if any(int(i.get("rotation", 0)) % 180 for i in v.get("side_data_list", [])):
            w, h = h, w
        if not (min(w, h) >= 32 and max(w, h) <= 8192 and max(w, h) / min(w, h) <= 4):
            raise ValueError
        return w, h, v, data["format"]
    except (KeyError, IndexError, sp.SubprocessError, ValueError):
        raise ValueError(
            "Không đọc được media hoặc khung hình ngoài giới hạn."
        ) from None


def trans(*args, raw=False):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-protocol_whitelist",
        "file,pipe",
        *map(str, args),
    ]
    try:
        return sp.check_output(cmd, stderr=sp.DEVNULL, timeout=100)
    except sp.SubprocessError:
        raise ValueError(
            "FFmpeg không giải mã hoặc chuyển định dạng được tệp."
        ) from None


def still(path):
    """A photo the look model accepts: PNG, JPEG or WebP, each side ≥ 240 px, ≤ 24 MP."""
    w, h, v, fmt = probe(path)
    if v["codec_name"] not in ("png", "mjpeg", "webp") or "mp4" in fmt["format_name"] \
            or min(w, h) < 240 or w * h > 24_000_000:
        raise ValueError("Ảnh cần là PNG, JPG hoặc WebP, mỗi cạnh từ 240 px, tối đa 24 MP.")
    return w, h


def person_clip(src, dest, seconds, fps, size_for):
    """First seconds of an MP4/MOV, cropped to the model's frame size. Returns width, height, frame count.
    Sound is decoded here too, so a file with broken sound fails before the GPU run, not after it."""
    w, h, _, fmt = probe(src)
    if "mp4" not in fmt["format_name"]:
        raise ValueError("Video cần là MP4 hoặc MOV.")
    w, h = size_for(w, h)
    trans("-t", seconds, "-i", src, "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-vf",
          f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1",
          "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", dest)
    n = frames(dest)
    if n < fps:
        raise ValueError("Video cần dài ít nhất 1 giây.")
    return w, h, n


def frames(path):
    return int(probe(path)[2].get("nb_frames", 0))


def mp4(path, n):
    w, h, v, fmt = probe(path)
    if (
        "mp4" not in fmt["format_name"]
        or int(v.get("nb_frames", 0)) != n
        or Fraction(v["avg_frame_rate"]) != 16
    ):
        raise ValueError(
            f"Cần đúng {n} frame ở 16 fps. Kiểm tra độ dài nguồn và thời điểm bắt đầu."
        )
    return w, h


def prepare(d, g):
    s = g.settings
    w, h, video, fmt = probe(d / "src")
    still = video["codec_name"] in ("png", "mjpeg", "webp") and "mp4" not in fmt["format_name"]
    if not still and "mp4" not in fmt["format_name"]:
        raise ValueError("Chọn MP4 hoặc ảnh PNG, JPG, WebP.")
    short, long = (288, 512) if s.size == "compact" else (480, 720)
    k = min(short / min(w, h), long / max(w, h))
    W, H = [max(16, round(m * k / 16) * 16) for m in (w, h)]
    start = s.start if "clip" in g.nodes else 0
    # Scale once and letterbox to the model grid, including landscape clips.
    fit = f"scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"

    def clip(src, dest, filt):
        source_args = ["-ss", start]
        if still and src == d / "src":
            source_args = ["-loop", 1, "-framerate", 16]
        trans(
            *source_args,
            "-i",
            src,
            "-an",
            "-map_metadata",
            "-1",
            "-vf",
            f"fps=16,{filt}",
            "-frames:v",
            s.frames,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            dest,
        )
        mp4(dest, s.frames)

    clip(d / "src", d / "source.mp4", fit)
    if "tryon" not in g.nodes:
        return W, H
    _, _, gar, _ = probe(d / "ref")
    if gar["codec_name"] not in ("png", "mjpeg", "webp"):
        raise ValueError("Ảnh cần là PNG, JPG hoặc WebP.")
    if "background" in g.nodes:
        _, _, bg, _ = probe(d / "bg")
        if bg["codec_name"] not in ("png", "mjpeg", "webp"):
            raise ValueError("Ảnh nền cần là PNG, JPG hoặc WebP.")
        # VACE reads one reference image, so garment and background share it along the long side.
        a, b = (W // 2, H) if W >= H else (W, H // 2)
        trans(
            "-i", d / "ref", "-i", d / "bg", "-frames:v", 1, "-filter_complex",
            f"[0:v]scale={a}:{b}:force_original_aspect_ratio=decrease,pad={a}:{b}:(ow-iw)/2:(oh-ih)/2:white,setsar=1[g];"
            f"[1:v]scale={a}:{b}:force_original_aspect_ratio=increase,crop={a}:{b},setsar=1[n];"
            f"[g][n]{'hstack' if W >= H else 'vstack'},scale={W}:{H}",
            d / "garment.png",
        )
    else:
        trans(
            "-i",
            d / "ref",
            "-frames:v",
            1,
            "-vf",
            fit.replace("black", "white"),
            d / "garment.png",
        )
    if "zone" in g.nodes:
        x, y, r, b = s.roi
        filt = f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill,drawbox=x=iw*{x / 100}:y=ih*{y / 100}:w=iw*{(r - x) / 100}:h=ih*{(b - y) / 100}:color=white:t=fill,{fit}"
        clip(d / "src", d / "mask.mp4", filt)
    else:
        mw, mh, _, mf = probe(d / "matte")
        if "mp4" not in mf["format_name"] or (mw, mh) != (w, h):
            raise ValueError("Mask MP4 cần cùng kích thước hiển thị với video gốc.")
        clip(d / "matte", d / "mask.mp4", fit + ",format=gray,format=yuv420p")
    area = 64 * 64
    gray = trans(
        "-i",
        d / "mask.mp4",
        "-vf",
        "scale=64:64",
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    )
    if len(gray) != s.frames * area:
        raise ValueError("Số frame mask sai.")
    for i in range(s.frames):
        ratio = sum(v > 127 for v in gray[i * area : (i + 1) * area]) / area
        if not 0.001 <= ratio < 0.92:
            raise ValueError(f"Mask trống hoặc phủ gần hết khung tại frame {i}.")
    return W, H
