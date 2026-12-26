# Qwen-Image-Edit-2511 BF16 worker, from notebooks/Fashion-TryOn-Colab-A100.ipynb cell 3.
# gpu.fashion.worker prepends the inputs: MODEL, IMAGES, EDIT, SEED, N, OUT.
import time

import torch
from diffusers import QwenImageEditPlusPipeline
from PIL import Image, ImageOps

torch.set_grad_enabled(False)


def read(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        return bg


# With enough VRAM, load straight to the GPU: the 57.7 GB of weights then need not fit in RAM first.
roomy = torch.cuda.mem_get_info()[0] >= 66 * 2**30
pipe = QwenImageEditPlusPipeline.from_pretrained(
    MODEL, torch_dtype=torch.bfloat16, use_safetensors=True, local_files_only=True, low_cpu_mem_usage=True,
    device_map="cuda" if roomy else None,
)
if not getattr(pipe.transformer.config, "zero_cond_t", False):
    raise RuntimeError("Transformer không hỗ trợ cấu hình zero_cond_t của 2511.")
if roomy:
    print("Qwen · BF16 · toàn bộ trên GPU", flush=True)
else:
    pipe.text_encoder.to("cuda")
    pipe.vae.to("cuda")
    pipe.transformer.enable_group_offload(
        onload_device=torch.device("cuda"), offload_device=torch.device("cpu"),
        # A CUDA stream copies the next group while this one computes; without it an A100 40 GB
        # waited ~190 s/step (GPU at 16 %). low_cpu_mem_usage pins groups on the fly: pre-pinning
        # would hold a second ~41 GB copy of the transformer, too much for Colab's 83 GB RAM.
        offload_type="block_level", num_blocks_per_group=4, use_stream=True, low_cpu_mem_usage=True,
    )
    print("Qwen · BF16 · chuyển theo nhóm 4 lớp giữa CPU và GPU, tải trước bằng CUDA stream", flush=True)
if hasattr(pipe.vae, "enable_tiling"):
    pipe.vae.enable_tiling()
print("QWEN READY ·", N, "bước", flush=True)
start = time.monotonic()
with torch.no_grad():
    image = pipe(
        image=[read(p) for p in IMAGES], prompt=EDIT, negative_prompt=" ",
        true_cfg_scale=4.0, guidance_scale=1.0, width=768, height=1152, num_inference_steps=N,
        generator=torch.Generator(device="cuda").manual_seed(SEED),
    ).images[0]
image.save(OUT)
print("Qwen ·", image.size, round(time.monotonic() - start, 1), "giây · VRAM đỉnh",
      round(torch.cuda.max_memory_allocated() / 2**30, 2), "GiB", flush=True)
