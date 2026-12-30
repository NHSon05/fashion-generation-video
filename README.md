# Fashion Video AI Studio

A web studio for making **AI fashion videos** from model photos, garment photos or an existing video. Pick images, write a prompt, review the result, then download the MP4. Models run on a rented GPU (Colab A100 or a Vast.ai machine). Your Mac only needs a browser; no models are installed locally.

> **Status:** single-user MVP. Every flow is covered by CPU tests. Timing, VRAM and quality numbers on real GPUs are still being collected. See [milestones](specs/001-video-tryon/tasks.md).

[Architecture](docs/architecture.md) · [MVP spec](specs/001-video-tryon/spec.md) · [Colab A100 notebook](notebooks/fashion-colab-a100.ipynb) · **Kế hoạch** (Plan) tab inside the Studio

The Studio UI is in Vietnamese. Button and tab names below are quoted as they appear, with an English gloss.

---

## Screenshots

The screenshots below were taken in CPU simulation mode. Illustrated placeholders stand in for the model photos, so no real person appears; the "result" is the unchanged input because no AI model runs on a CPU.

**Workflow · Create video:** images 1–3 are wired into the result card. The prompt refers to them by number. Below the result you can type a correction ("Sửa ảnh") before approving the video.

![Workflow tab in Create video mode: three image cards, the prompt box and the result card](docs/images/workflow-create-video.png)

**Workflow · Outfit swap (Thay đồ):** a model video plus garment images go to WearAct. The output is the same video wearing the new outfit.

![Workflow tab in Outfit swap mode: a model video card, garment cards and the WearAct result](docs/images/workflow-outfit-swap.png)

**Ảnh → Video (Image → Video):** three steps from left to right: make the try-on image, approve it, then make the video.

![Image to Video tab: try-on image, approval and video columns](docs/images/image-to-video.png)

---

## 1. What the system does

| Feature                                               | Input                                                                                                               | Output                                                                               | Models                                 |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ | -------------------------------------- |
| **Create video** (Workflow tab, default)              | 1–6 images and one prompt, e.g. "the person in image 1 wears the dress in image 2, walking on the beach in image 3" | A composed image to review and correct by prompt, then a 1–5 s video at 16/24/32 fps | Qwen-Image-Edit-2511 → Wan2.2 I2V A14B |
| **Outfit swap on video** (Workflow, **Thay đồ** mode) | A model video (MP4/MOV) and 1–6 garment images                                                                      | The same video wearing the new outfit, motion and audio kept                         | WearAct-480p (default) or Wan 2.1 VACE |
| **Image → Video** (**Ảnh → Video** tab)               | A model photo and a garment photo                                                                                   | A try-on image to approve, then a video                                              | Qwen-Image-Edit-2511 → Wan2.2 I2V A14B |

On a Mac without a GPU, all three features run as a **CPU simulation** (`ai=false`), so you can check the flow, the UI and your input files before renting a GPU.

---

## 2. System overview

```mermaid
flowchart LR
    subgraph User["Your computer"]
        B["Browser<br/>Studio (Next.js)"]
    end

    subgraph GPU["GPU machine: Colab A100 or Vast.ai"]
        API["FastAPI · gpu/app.py<br/>one job at a time"]
        FF["FFmpeg<br/>check and normalize media"]
        ST[("STUDIO_DATA/{id}/<br/>record.json · look.png<br/>result.mp4 · worker.log")]
        subgraph ENG["fashion engine · gpu/fashion.py"]
            Q["Qwen-Image-Edit-2511<br/>compose / correct image"]
            W["Wan2.2 I2V A14B<br/>image → video"]
            WA["WearAct-480p<br/>outfit swap on video"]
        end
        HF[("Downloaded models<br/>pinned revision + SHA-256")]
    end

    HFHub["Hugging Face / GitHub<br/>public model sources"]

    B -- "Colab private proxy<br/>or SSH tunnel :8001" --> API
    API --> FF
    API --> ST
    API -- "own subprocess" --> Q
    API -- "own subprocess" --> W
    API -- "kept loaded on GPU" --> WA
    Q & W & WA --> HF
    HFHub -. "parallel download,<br/>resumes on failure" .-> HF
```

**Components:**

- **Studio:** a Next.js 16, React 19 and React Flow UI, exported as a static site to `studio/dist`. It has three tabs:
  - **Workflow:** a ComfyUI-style node editor.
  - **Ảnh → Video** (Image → Video).
  - **Kế hoạch** (Plan).

  FastAPI serves these files itself, so the GPU machine needs no Node.js.

- **API:** FastAPI runs as one process with one worker. It accepts up to four unfinished jobs and runs them in submission order. It accepts files, checks them with FFmpeg, writes job state to `record.json`, and serves the image or MP4.
- **Engine:** chosen at startup from environment variables.
  - `fashion` when `FASHION_ROOT` is set: Qwen, Wan, WearAct.
  - `comfy` when `COMFY_ROOT` is set: VACE through ComfyUI.
  - `check` when neither is set: CPU simulation.
- **Workers:** each model runs in its own Python subprocess, with pinned libraries in a separate folder.
  - Logs go to `worker.log`, which is kept even when a job fails.
  - Each run has a time limit (`FASHION_LIMIT_MIN`, default 60 minutes).
  - WearAct stays loaded on the GPU between outfit swaps.

---

## 3. Create video flow: many images → composed image → video

```mermaid
flowchart TD
    A["Pick 1–6 images<br/>image 1, image 2… in picking order"] --> P["Write a prompt<br/>refer to images by number"]
    P --> L["POST /api/looks<br/>Qwen composes the image"]
    L --> R{"Happy with it?"}
    R -- "Not yet" --> E["Describe the fix<br/>POST /api/looks/{id}/edits"]
    E --> R
    R -- "Go back" --> V["Previous version<br/>(last 20 kept)"]
    V --> R
    R -- "Approve" --> C["POST /api/looks/{id}/clips<br/>Wan2.2 renders at 16 fps"]
    C --> I{"fps > 16?"}
    I -- "Yes" --> M["FFmpeg interpolates to 24/32 fps"]
    I -- "No" --> O["result.mp4"]
    M --> O
    O --> D["Watch and download the MP4"]
```

- If you only change the motion, length, fps or quality, the Studio reuses the approved image and only reruns Wan.
- Wan caches each sampling step. If the API stops mid-run, rerunning with the same image and settings continues from the saved steps.

| Quality | Size      | Frames (16 fps) | Wan steps |
| ------- | --------- | --------------- | --------- |
| `test`  | 320 × 480 | 17              | 14        |
| `3s`    | 320 × 480 | 49              | 20        |
| `3s_HQ` | 480 × 720 | 49              | 30        |

Choosing a length of 1–5 seconds overrides the quality level's frame count: frames = 16 × seconds + 1.

---

## 4. Outfit swap on video

```mermaid
flowchart LR
    V["Model video<br/>MP4 / MOV ≤ 100 MiB"] --> S["POST /api/swaps"]
    G["1–6 garment images"] --> S
    T["Optional prompt<br/>'top from image 1, trousers from image 2'"] --> S
    S --> C["Take the first 3/5/10/15/20/30 s<br/>24 fps, nearest 480p size"]
    C --> W["WearAct-480p<br/>(kept loaded on GPU)"]
    W --> O["New video, original audio kept"]
```

- No mask is needed. "image 2" (or "ảnh 2") in the prompt becomes WearAct's `[image2]`.
- **License:** [WearAct-480p](https://github.com/TaobaoTmall-AlgorithmProducts/wearact) is **CC BY-NC-ND 4.0, non-commercial only**. This repo does not contain their code: the GPU machine downloads it at a pinned commit and runs it unchanged. Commercial use needs a different model, for example Wan2.2-Animate (Apache 2.0).
- Choosing a VACE model in the settings button switches to the ComfyUI flow with a mask. See [section 10](#10-secondary-path-vace-through-comfyui).

---

## 5. Job lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> preparing: check files
    preparing --> validated
    validated --> done: CPU (ai=false)
    validated --> submitting: GPU
    submitting --> rendering: model running, progress in %
    rendering --> done: ai=true, image/MP4 ready
    queued --> failed
    preparing --> failed
    validated --> failed
    submitting --> failed
    rendering --> failed
    done --> [*]
    failed --> [*]
```

- Jobs run on the server. Switching tabs or reloading the page does not stop them. A yellow dot next to a tab name means a job is running; a green dot means a new result is ready.
- A `failed` job carries a `kind` so you know what to fix before rerunning: `media`, `oom`, `engine`, `restart`, `connection`, `reconcile` or `system`.
- The `X-Request-Id` header prevents duplicate submits. Resending the same id with the same content returns the existing job, so no GPU time is spent twice.

---

## 6. Where it runs

```mermaid
flowchart TB
    subgraph Mac["Mac (development)"]
        M1["make run<br/>127.0.0.1:8000<br/>check engine · CPU simulation"]
    end
    subgraph Colab["Colab A100 (main path)"]
        C1["Notebook cells 1 → 5"] --> C2["Link 8000-….colab.dev<br/>only your Google account can open it"]
    end
    subgraph Vast["Rented GPU over SSH (Vast.ai…)"]
        V1["make gpu-up"] --> V2["make gpu-tunnel<br/>127.0.0.1:8001 on the Mac"]
    end
```

|                         | Mac                              | Colab A100                         | Vast.ai over SSH                               |
| ----------------------- | -------------------------------- | ---------------------------------- | ---------------------------------------------- |
| Used for                | Coding, checking flows and files | Real runs, billed in compute units | Real runs, disk can persist between sessions   |
| Open the Studio at      | `http://127.0.0.1:8000`          | Proxy link printed by cell 5       | `http://127.0.0.1:8001` through the SSH tunnel |
| Shuts itself down       | Not needed                       | Yes, after `CAP_MINUTES` (cell 1)  | **No**, you must click Destroy                 |
| Tested on real hardware | Yes                              | Yes: connection, model download    | Not yet                                        |

The API always listens on `127.0.0.1` only. No ngrok, cloudflared or public ports are used.

---

## 7. Quick start

### On the Mac: check before renting a GPU

You need Make, Python 3.11/3.12, FFmpeg with libx264 and ffprobe, and Node.js 22.12+ (`brew install python@3.12 ffmpeg node`).

```sh
make setup PYTHON=python3.12   # install Python and Node deps, build the Studio
make check                     # build, CPU tests, check sample workflows
make run                       # open http://127.0.0.1:8000
```

### On Colab A100 (main path)

1. Open the [notebook in Colab](https://colab.research.google.com/github/NHSon05/fashion-generation-video/blob/main/notebooks/fashion-colab-a100.ipynb) and choose **Runtime → A100 GPU**.
2. In cell 1, set `MODE` and `CAP_MINUTES`. When that time runs out, the notebook deletes the runtime.
3. Run **cells 1 → 5 one by one**. Do not use "Run all": cell 7 shuts the machine down.
4. Open the `8000-….colab.dev` link that cell 5 prints. Ignore the warning and the `localhost` link.
5. When you are done, run cell 6 to download a ZIP of results and logs, then cell 7 to shut down.

| `MODE` | Download | Disk needed | For                         |
| ------ | -------- | ----------- | --------------------------- |
| `auto` (default) | Nothing up front: each feature downloads its own models on first use | ~35 GB for Outfit swap, ~100 GB for the rest | Pay only for what you use |
| `look` | 88.9 GB  | ~100 GB     | Create video, Image → Video |
| `swap` | 24.2 GB  | ~35 GB      | Outfit swap (WearAct)       |
| `all`  | 113.1 GB | ~125 GB     | Both                        |

Opening the GitHub link always gives the latest notebook. Cell 3 pulls the code at `REF` (default `main`). Set `REF` to a commit id to run one fixed version.

### On a rented GPU over SSH (Vast.ai)

This script has not yet been run on a real Vast machine.

1. Add your SSH key to your Vast account before renting. Choose On-demand, verified, A100 80 GB, at least 56 GB RAM, 150 GB disk, PyTorch (CUDA) template.
2. On the Mac:

```sh
make gpu-up GPU=root@IP SSH_PORT=PORT MODE=all   # install, download models, start the API; rerun to resume
make gpu-tunnel GPU=root@IP SSH_PORT=PORT        # open http://127.0.0.1:8001, keep this window open
make gpu-down GPU=root@IP SSH_PORT=PORT          # copy results to .local/gpu-results, stop the API
```

3. **Click Destroy on the Vast page when you are done.** Neither `gpu-down` nor closing SSH stops billing.

---

## 8. Models and resources

| Model                                   | Role                                 | Size    | Notes                                                                                                     |
| --------------------------------------- | ------------------------------------ | ------- | --------------------------------------------------------------------------------------------------------- |
| Qwen-Image-Edit-2511 (BF16)             | Compose and correct images by prompt | 57.7 GB | Best with 1–3 images. On a 40 GB GPU, model layers are streamed between RAM and GPU through a CUDA stream |
| Wan2.2 I2V A14B (GGUF Q4_K_M + encoder) | Image → video                        | 31.2 GB | HighNoise/LowNoise experts loaded in turn. Per-step cache                                                 |
| WearAct-480p + Wan2.2 TI2V 5B (VAE, T5) | Outfit swap on video                 | 24.2 GB | CC BY-NC-ND 4.0, non-commercial                                                                           |

- Every file is pinned by revision and SHA-256 in [gpu/fashion.json](gpu/fashion.json).
- Downloads run up to 6 files in parallel and resume after a network failure.
- A file is hashed once. It is hashed again only when its size or modification time changes.
- Hardware: a BF16 GPU (SM ≥ 8.0) with ≥ 40 GB VRAM, about 83 GB RAM (what Colab A100 gives), and disk as in the `MODE` table in section 7.

---

## 9. API

Every POST needs the `X-Studio: 1` header and must come from the Studio's own origin. `X-Request-Id` (a UUID) is optional.

| Request                      | Meaning                                                                                                        |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `GET /api/info`              | Active engine (`fashion`, `comfy`, `check`) and FFmpeg status                                                  |
| `POST /api/looks`            | 1–6 `images` + `settings` (`prompt`, `seed`, `steps` 20/30/40), or `person` + `garment`. Returns a `look` job  |
| `POST /api/looks/{id}/edits` | Correct a finished image with a `prompt`. Returns a new `look` job; the old image is kept                      |
| `POST /api/looks/{id}/clips` | Video from an approved image: `motion`, `profile`, `seconds` 1–5, `fps` 16/24/32, `seed`. Returns a `clip` job |
| `POST /api/suggest`          | 1–6 `images`. Returns `{prompt}` for a new picture, written with Gemini. Needs `GEMINI_API_KEY`; does not use the GPU |
| `POST /api/swaps`            | `video` + 1–6 `images` + `settings` (`prompt`, `seconds`, `seed`). Returns a `swap` job                        |
| `POST /api/jobs`             | A Studio v1 graph for the VACE/ComfyUI flow                                                                    |
| `GET /api/jobs/{id}`         | State, `progress` (%), error                                                                                   |
| `GET /api/jobs/{id}/image`   | PNG of a `look` job                                                                                            |
| `GET /api/jobs/{id}/video`   | MP4 of a `clip`, `swap` or VACE job                                                                            |

Limits and error codes:

- Each image ≤ 20 MiB, sides from 240 px, at most 24 MP. Videos ≤ 100 MiB.
Open **Tác vụ** to follow jobs across workflows, reopen a finished look for approval, or download a video. A failed job normally frees the worker for the next job. Waiting jobs survive API restart while `STUDIO_DATA` remains on disk. Deleting a Colab runtime removes jobs stored on its local disk.

If Studio reports a paused queue, check the ComfyUI prompt queue or the Fashion model processes on the GPU host. After confirming the previous render has ended, stop the API, remove `queue-paused.txt` from `STUDIO_DATA` (default `.local/jobs`), and restart the API with the same engine and job directory. The Vast and Colab stop helpers normally wait for unfinished jobs, so a paused queue may require stopping the API process directly. If an old ComfyUI job is still in flight, let it finish before clearing the pause.

- 409: the queue is full, a request ID conflicts, or a required result is pending. 413: file too large. 422: bad settings or files. 507: insufficient disk space for the upload.
- Some errors appear only after the API has returned 202, so check the job's final state.
- Full details are in [docs/architecture.md](docs/architecture.md).

---

## 10. Secondary path: VACE through ComfyUI

This is the older outfit-swap flow. It uses a mask and Wan 2.1 VACE 1.3B/14B through ComfyUI. To select it in Workflow, choose **Thay đồ** (Outfit swap) mode, then a VACE model.

- **Inputs:** the source video, one product image, and an edit region (a fixed zone or a black-and-white mask video of the same size). Length is 9, 17 or 49 frames at 16 fps.
- **Sample workflows** in [workflows/](workflows):
  - `t4.studio.json`: uses a mask video.
  - `zone.studio.json`: uses a fixed zone.
  - `matte.studio.json`: uses a motion-following mask video.
  - `preview.studio.json`: only trims the clip.
- **T4 notebook:** [notebooks/vace-colab-t4.ipynb](notebooks/vace-colab-t4.ipynb).

On a Linux GPU machine (ComfyUI at a pinned commit):

```sh
git clone https://github.com/Comfy-Org/ComfyUI.git /workspace/ComfyUI
cd /workspace/ComfyUI && git checkout 12bf1e33532edacf827724735dc40bfe3d306632
python3 -m venv --system-site-packages .venv && . .venv/bin/activate && pip install -r requirements.txt
cd /workspace/fashion-video-ai && make install-api
.venv/bin/python -m gpu.weights /workspace/ComfyUI --model 1.3B --fetch
(cd /workspace/ComfyUI && python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch --disable-metadata) &
make gpu COMFY_ROOT=/workspace/ComfyUI MODEL=1.3B
```

On the Mac, open a tunnel with `ssh -N -L 127.0.0.1:8001:127.0.0.1:8000 -p PORT USER@HOST`, then open `http://127.0.0.1:8001`.

Checks before renting:

- `make check-inputs VIDEO=… MASK=… PRODUCT=… FRAMES=9` checks the clip on the Mac.
- `make preflight COMFY_ROOT=… MODEL=1.3B` checks nodes, CUDA and SHA-256 on the GPU machine, without submitting a job.

---

## 11. Repository layout

```
studio/src/        UI: Studio.tsx (Workflow, tabs, job tracking), LookVideo.tsx (Image → Video tab)
studio/public/     plan.html (Plan tab)
gpu/app.py         FastAPI: endpoints, bounded FIFO queue, duplicate protection, recovery on restart
gpu/fashion.py     fashion engine: model download, pinned libraries, worker runs, time limits
gpu/workers/       qwen_look.py · wan_clip.py · wearact_swap.py (run in their own process on the GPU)
gpu/fashion.json   Model manifest: repo, revision, size, SHA-256
gpu/media.py       FFmpeg/ffprobe: image checks, video trimming and normalizing
gpu/state.py       Job state transitions and error classes
gpu/comfy.py · gpu/graph.py · gpu/weights.py · gpu/doctor.py   VACE/ComfyUI flow and environment checks
gpu/remote.sh      make gpu-up / gpu-tunnel / gpu-down for a GPU rented over SSH
notebooks/         fashion-colab-a100.ipynb (main path) · vace-colab-t4.ipynb
workflows/         Sample Studio v1 workflows for VACE
tests/ · qa/       API/engine tests (unittest) and UI tests (Playwright)
specs/ · docs/     Spec, milestones, architecture, plan
```

---

## 12. Development and testing

```sh
make dev-api          # CPU API on port 8000
make dev-ui           # Next.js on port 3000, proxies /api to 8000
make build            # build the Studio into studio/dist (rerun after UI changes)
make test             # API, engine and notebook tests (CPU, with simulated GPU and out-of-VRAM cases)
make install-ui-test  # install Playwright + Chromium once
make test-ui          # UI tests against the built Studio
```

GitHub Actions runs `make test` and `make test-ui` on every push and pull request. Some tests print tracebacks on purpose, so read unittest's final summary line.

---

## 13. Limits, security and data

- **One trusted user.** There is no login or permission management. The API restores waiting jobs from the job directory after restart. Do not expose the API directly to the Internet. The `X-Studio` header is not a substitute for authentication.
- **Data:** images, videos and prompts only go to the GPU machine you choose. No third-party AI service is called, unless you set `GEMINI_API_KEY`: in Create video, pressing Tab in an empty prompt (or its button) then sends the images to Google Gemini, which writes the prompt. Nothing is sent before that, and Outfit swap never uses Gemini. On the free tier Google may use that data to improve its products. Only use images and videos you have the right to process, especially photos of real people.
- **Storage:** results live in `STUDIO_DATA/{id}/` (default `.local/jobs`) and are not cleaned up automatically. Download results before shutting the GPU machine down.
- **Cost:** Colab shuts down after `CAP_MINUTES`. Vast does not, so you must click Destroy. Closing the tunnel or the browser tab stops neither the job nor the billing.
- **Quality:** motion in Create video is generated from the prompt; it does not follow the motion of any source video. WearAct was benchmarked with one garment image at a time.
