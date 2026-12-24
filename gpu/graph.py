"""Studio graph v1. No user-supplied paths, Python, URLs or Comfy class names."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Inputs: destination port -> allowed upstream node types
PORTS = {
    "video": {},
    "product": {},
    "background": {},
    "zone": {},
    "matte": {},
    "text": {},
    "clip": {"video": ["video"]},
    "tryon": {
        "video": ["video", "clip"],
        "product": ["product"],
        "mask": ["zone", "matte"],
        "prompt": ["text"],
        "background": ["background"],
    },
    "export": {"video": ["tryon", "clip", "video"]},
}
OPTIONAL = {"prompt", "background"}
MODELS = {
    "1.3B": "wan2.1_vace_1.3B_fp16.safetensors",
    "14B": "wan2.1_vace_14B_fp16.safetensors",
}
DEFAULT = "The person wears the exact garment from the reference photo. Preserve the original face, hands, motion, fit, fabric and background."


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    model: Literal["1.3B", "14B"] = "1.3B"
    seed: int = Field(default=42, ge=0, le=2147483647)
    frames: Literal[9, 17, 49] = 17
    size: Literal["compact", "standard"] = "standard"
    steps: int = Field(default=20, ge=4, le=50)
    start: float = Field(default=0, ge=0, le=600)
    roi: tuple[int, int, int, int] = (25, 20, 75, 82)
    prompt: str = Field(default=DEFAULT, min_length=1, max_length=1500)


class Graph(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    nodes: list[str] = Field(min_length=2, max_length=8)
    edges: list[tuple[str, str, str]] = Field(max_length=10)
    settings: Settings

    def validate_links(self):
        kinds = set(self.nodes)
        if not kinds <= PORTS.keys() or len(kinds) != len(self.nodes):
            raise ValueError("Node không hỗ trợ hoặc trùng loại.")
        if not {"video", "export"} <= kinds:
            raise ValueError("Cần video gốc và đầu ra MP4.")
        links = {}
        for src, dest, port in self.edges:
            if (
                src not in kinds
                or dest not in kinds
                or src not in PORTS[dest].get(port, [])
            ):
                raise ValueError("Kết nối không tương thích.")
            if (dest, port) in links:
                raise ValueError("Một cổng chỉ nhận một kết nối.")
            links[dest, port] = src
        seen = set()

        def walk(kind):
            if kind in seen:
                return
            seen.add(kind)
            for p in PORTS[kind]:
                src = links.get((kind, p))
                if not src:
                    if p in OPTIONAL:
                        continue
                    raise ValueError(f"Thiếu kết nối {kind}.{p}")
                walk(src)

        # The forward-only type table excludes every cycle.
        walk("export")
        if seen != kinds:
            raise ValueError("Có node rời. Hãy nối hoặc xóa node chưa dùng.")
        if "zone" in kinds:
            x, y, r, b = self.settings.roi
            if not (
                0 <= x < r <= 100
                and 0 <= y < b <= 100
                and r - x >= 3
                and b - y >= 3
                and (r - x) * (b - y) < 9000
            ):
                raise ValueError("Vùng sửa không hợp lệ hoặc quá rộng.")
        if "text" in kinds and not self.settings.prompt.strip():
            raise ValueError("Mô tả trống.")
        return self


def compile_vace(g: Graph, key: str, width: int, height: int):
    """Compile a validated Studio graph into a native ComfyUI API prompt."""
    g.validate_links()
    if "tryon" not in g.nodes:
        raise ValueError("Đồ thị không yêu cầu inference.")
    s = g.settings

    def node(cls, **kw):
        return {"class_type": cls, "inputs": kw}

    return {
        "1": node("LoadVideo", file=key + "-source.mp4"),
        "2": node("GetVideoComponents", video=["1", 0]),
        "3": node("LoadImage", image=key + "-garment.png"),
        "4": node("LoadVideo", file=key + "-mask.mp4"),
        "5": node("GetVideoComponents", video=["4", 0]),
        "6": node("ImageToMask", image=["5", 0], channel="red"),
        "7": node("UNETLoader", unet_name=MODELS[s.model], weight_dtype="default"),
        "8": node("ModelSamplingSD3", model=["7", 0], shift=5.0),
        "9": node(
            "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan"
        ),
        "10": node("VAELoader", vae_name="wan_2.1_vae.safetensors"),
        "11": node(
            "CLIPTextEncode",
            clip=["9", 0],
            text=s.prompt if "text" in g.nodes else DEFAULT,
        ),
        "12": node(
            "CLIPTextEncode",
            clip=["9", 0],
            text="flicker, face change, extra limbs, distorted hands, changing fabric, text overlay, jitter",
        ),
        "13": node(
            "WanVaceToVideo",
            positive=["11", 0],
            negative=["12", 0],
            vae=["10", 0],
            width=width,
            height=height,
            length=s.frames,
            batch_size=1,
            strength=1.0,
            control_video=["2", 0],
            control_masks=["6", 0],
            reference_image=["3", 0],
        ),
        "14": node(
            "KSampler",
            model=["8", 0],
            seed=s.seed,
            steps=s.steps,
            cfg=5.0,
            sampler_name="uni_pc",
            scheduler="simple",
            positive=["13", 0],
            negative=["13", 1],
            latent_image=["13", 2],
            denoise=1.0,
        ),
        "15": node("TrimVideoLatent", samples=["14", 0], trim_amount=["13", 3]),
        "16": node("VAEDecode", samples=["15", 0], vae=["10", 0]),
        "17": node("CreateVideo", images=["16", 0], fps=16.0),
        "18": node(
            "SaveVideo",
            video=["17", 0],
            filename_prefix="fashion/" + key,
            format="mp4",
            **{"format.codec": "h264"},
        ),
    }
