#!/usr/bin/env bash
# Studio on a rented GPU (Vast.ai or any Linux box with SSH and CUDA PyTorch).
# On the Mac: up, tunnel, down, through make gpu-up / gpu-tunnel / gpu-down. On the GPU box: start, stop.
set -euo pipefail
ROOT=${GPU_ROOT:-/workspace}
APP=$ROOT/fashion JOBS=$ROOT/studio_jobs PORT=18000
die() { echo "$*" >&2; exit 1; }
cd "$(dirname "$0")/.."

on() { ssh -p "${SSH_PORT:-22}" -o ServerAliveInterval=15 "$GPU" "$@"; }
alive() { ps -p "$(cat "$APP/api.pid" 2>/dev/null || echo 0)" -o args= 2>/dev/null | grep -q 'gpu\.app:app'; }

case "${1:-}" in
up)
  case "${MODE:=all}" in all|look|swap) ;; *) die "MODE phải là all, look hoặc swap." ;; esac
  # Stop first: it refuses while a job runs, so new code never replaces the code of a running job.
  on "mkdir -p $APP && if test -f $APP/gpu/remote.sh; then bash $APP/gpu/remote.sh stop; fi"
  COPYFILE_DISABLE=1 tar czf - --no-xattrs --exclude __pycache__ gpu requirements.txt studio/dist |
    on "cd $APP && rm -rf gpu studio && tar xzf -"
  on "bash $APP/gpu/remote.sh start $MODE"
  echo "Xong. Chạy tiếp: make gpu-tunnel GPU=$GPU SSH_PORT=${SSH_PORT:-22}"
  ;;
tunnel)
  trap 'exit 0' INT
  echo "Studio: http://127.0.0.1:8001 · giữ cửa sổ này mở, Ctrl-C để ngắt (tác vụ trên GPU vẫn chạy)"
  while :; do
    on -N -o ExitOnForwardFailure=yes -L "127.0.0.1:8001:127.0.0.1:$PORT" || true
    echo "Mất kết nối, nối lại sau 3 giây."
    sleep 3
  done
  ;;
down)
  on "bash $APP/gpu/remote.sh stop"
  mkdir -p .local/gpu-results
  on "cd $JOBS && find . -type f \( -name look.png -o -name result.mp4 -o -name record.json -o -name '*.log' \) -print0 | tar czf - --null -T -" |
    tar xzf - -C .local/gpu-results
  echo "Kết quả đã về .local/gpu-results. API đã tắt."
  echo "MÁY VẪN TÍNH TIỀN: xem lại kết quả, rồi bấm Destroy tại https://cloud.vast.ai/instances/"
  ;;
start)
  mode=$2
  PY=
  for p in /venv/main/bin/python python3; do  # /venv/main: Vast's PyTorch template
    if "$p" -c 'import sys, torch, torchvision; assert sys.version_info >= (3, 11) and torch.cuda.is_available()' 2>/dev/null; then
      PY=$(command -v "$p"); break
    fi
  done
  [ -n "$PY" ] || die "Không thấy Python 3.11+ có PyTorch CUDA và torchvision. Chọn template PyTorch (CUDA)."
  # shortcut: a 40 GB GPU can run Qwen only with about 90 GB RAM; allow it here when someone needs that
  vram=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
  [ "$mode" = swap ] || [ "$vram" -ge 70000 ] || die "MODE=$mode cần GPU 80 GB VRAM, máy này có $vram MiB. Đổi máy hoặc dùng MODE=swap."
  case $mode in all) need=125 parts="qwen wan wearact" ;; look) need=100 parts="qwen wan" ;; *) need=35 parts=wearact ;; esac
  # Models already here, also half-downloaded ones, need no more room.
  for d in $parts; do
    if [ -d "$ROOT/fashion_models/$d" ]; then
      need=$((need - $(du -sk "$ROOT/fashion_models/$d" | awk '{print int($1 * 1024 / 1e9)}')))
    fi
  done
  free=$(df -Pk "$ROOT" | awk 'NR==2 {print int($4 * 1024 / 1e9)}')
  [ "$free" -ge "$need" ] || die "MODE=$mode còn cần khoảng $need GB đĩa trống, máy này còn $free GB."
  hash ffmpeg ffprobe git curl 2>/dev/null || { apt-get update -qq && apt-get install -y -qq ffmpeg git curl; }
  # gpu.fashion installs its pinned libraries with --no-deps; Colab already has these small ones, other images may not.
  PIP_BREAK_SYSTEM_PACKAGES=1 "$PY" -m pip install -q -r requirements.txt \
    wcwidth packaging pyyaml regex requests tqdm importlib_metadata psutil pillow numpy
  export FASHION_ROOT=$ROOT/fashion_models FASHION_PYTHON=$PY STUDIO_DATA=$JOBS
  mkdir -p "$FASHION_ROOT" "$JOBS"
  only=
  [ "$mode" = all ] || only="--only $mode"
  "$PY" -m gpu.fashion fetch $only  # checks the GPU first; a rerun resumes
  nohup "$PY" -m uvicorn gpu.app:app --host 127.0.0.1 --port "$PORT" --workers 1 >>"$JOBS/api.log" 2>&1 </dev/null &
  echo $! >"$APP/api.pid"
  for _ in $(seq 60); do
    alive || { tail -20 "$JOBS/api.log"; die "API đã dừng."; }
    if curl -fs "http://127.0.0.1:$PORT/api/info" | grep -q '"fashion"'; then echo "API sẵn sàng."; exit 0; fi
    sleep 1
  done
  die "API chưa trả lời sau 60 giây. Xem $JOBS/api.log."
  ;;
stop)
  alive || exit 0
  python3 - "$JOBS" <<'P' || die "Còn tác vụ đang chạy. Đợi xong rồi chạy lại, nếu không tác vụ đó sẽ mất."
import json, pathlib, sys
sys.exit(any(json.loads(r.read_text())["status"] not in ("done", "failed") for r in pathlib.Path(sys.argv[1]).glob("*/record.json")))
P
  kill "$(cat "$APP/api.pid")"
  for _ in $(seq 20); do alive || exit 0; sleep 0.5; done
  die "API chưa dừng sau 10 giây."
  ;;
*) die "Dùng: make gpu-up | gpu-tunnel | gpu-down GPU=root@IP SSH_PORT=PORT" ;;
esac
