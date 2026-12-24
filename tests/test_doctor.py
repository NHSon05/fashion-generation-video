import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from gpu import doctor
from gpu.comfy import LOADERS, check_nodes
from gpu.graph import Graph, compile_vace


class DoctorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for d in ("input", "output", "models", "gpu", "workflows"):
            (self.root / d).mkdir()
        preset = "workflows/t4.studio.json"
        data = (doctor.BASE / preset).read_text()
        (self.root / preset).write_text(data)
        base = patch.object(doctor, "BASE", self.root)
        base.start()
        self.addCleanup(base.stop)
        self.graph = compile_vace(Graph.model_validate_json(data), "test", 288, 512)
        self.meta = {
            n["class_type"]: {"input": {"required": {}}} for n in self.graph.values()
        }
        manifest = {}
        for key, field in LOADERS:
            node = self.graph[key]
            name = node["inputs"][field]
            self.meta[node["class_type"]]["input"]["required"][field] = [[name]]
            mock_bytes = name.encode()
            (self.root / "models" / name).write_bytes(mock_bytes)
            manifest[name] = dict(
                path=name, size=len(mock_bytes), sha256=hashlib.sha256(mock_bytes).hexdigest()
            )
        (self.root / "gpu/weights.json").write_text(json.dumps(manifest))
        big = "wan2.1_vace_14B_fp16.safetensors"
        manifest[big] = dict(path=big, size=34675323640, sha256="0" * 64)
        self.meta["UNETLoader"]["input"]["required"]["unet_name"][0].append(big)
        (self.root / "gpu/weights.json").write_text(json.dumps(manifest))
        self.devices = [{"name": "Tesla T4", "type": "cuda", "vram_total": 15828320256}]
        self.calls = []
        self.model = "1.3B"

    def check(self):
        def endpoint(req):
            self.assertEqual(req.method, "GET")
            self.calls.append(req.url.path)
            reply = {
                "/system_stats": {"devices": self.devices},
                "/object_info": self.meta,
            }[req.url.path]
            return httpx.Response(200, json=reply)

        with httpx.Client(base_url="http://test", transport=httpx.MockTransport(endpoint)) as api:
            doctor.check_gpu(self.root, self.model, api)

    def test_read_only_and_three_digests(self):
        with patch.object(doctor, "verify", wraps=doctor.verify) as checked:
            self.check()
            self.assertEqual(checked.call_count, 3)
        self.assertEqual(self.calls, ["/system_stats", "/object_info"])

    def test_corrupt_same_size(self):
        file = self.root / "models" / self.graph["10"]["inputs"]["vae_name"]
        file.write_bytes(b"x" * file.stat().st_size)
        with self.assertRaisesRegex(RuntimeError, "SHA-256"):
            self.check()

    def test_cpu_only(self):
        self.devices = [{"type": "cpu"}]
        with self.assertRaisesRegex(RuntimeError, "CUDA"):
            self.check()
        self.assertEqual(self.calls, ["/system_stats"])

    def test_missing_node(self):
        del self.meta["WanVaceToVideo"]
        with self.assertRaisesRegex(RuntimeError, "WanVaceToVideo"):
            self.check()

    def test_empty_or_wrong_model_choices(self):
        fields = self.meta["UNETLoader"]["input"]["required"]
        for options in ([[]], ["COMBO", {"options": ["other"]}]):
            fields["unet_name"] = options
            with self.assertRaisesRegex(RuntimeError, "1.3B"):
                self.check()

    def test_both_save_video_layouts(self):
        inputs = self.graph["18"]["inputs"]
        check_nodes(self.graph, self.meta)
        self.assertEqual(inputs["format.codec"], "h264")
        self.meta["SaveVideo"]["input"]["optional"] = {"codec": [["h264"]]}
        for _ in range(2):
            check_nodes(self.graph, self.meta)
            self.assertEqual(inputs["codec"], "h264")
            self.assertNotIn("format.codec", inputs)

    def test_14b_refused_on_t4_before_hashing(self):
        self.model = "14B"
        with patch.object(doctor, "verify") as hashed:
            with self.assertRaisesRegex(RuntimeError, r"Engine · .*14B.*VRAM"):
                self.check()
            hashed.assert_not_called()

    def test_checklist_groups(self):
        with patch("builtins.print") as said:
            self.check()
        lines = [c.args[0] for c in said.call_args_list]
        self.assertTrue(lines[0].startswith("Engine · Tesla T4"), lines)
        self.assertIn("15.8 GB", lines[0])
        self.assertTrue(lines[1].startswith("Trọng số · VACE 1.3B"), lines)

    def test_errors_name_their_group(self):
        self.devices = [{"type": "cpu"}]
        with self.assertRaisesRegex(RuntimeError, "^Engine · "):
            self.check()
        self.devices = [{"name": "Tesla T4", "type": "cuda", "vram_total": 15828320256}]
        file = self.root / "models" / self.graph["10"]["inputs"]["vae_name"]
        file.write_bytes(b"x" * file.stat().st_size)
        with self.assertRaisesRegex(RuntimeError, "^Trọng số · "):
            self.check()


def make(path, source, frames=None):
    extra = ["-frames:v", "1"] if frames is None else []
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", source,
                    *extra, str(path)], check=True)


class InputsTest(unittest.TestCase):
    """Clip, mask and garment are checked on the Mac before paying for a GPU."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        make(self.d / "video.mp4", "testsrc2=s=288x512:r=16:d=1.2", frames=True)
        make(self.d / "mask.mp4", "color=black:s=288x512:r=16:d=1.2,drawbox=x=60:y=120:w=160:h=260:color=white:t=fill", frames=True)
        make(self.d / "dress.png", "color=pink:s=112x144")

    def check(self, frames=9, mask="mask.mp4"):
        return doctor.check_inputs(self.d / "video.mp4", self.d / mask, self.d / "dress.png", frames)

    def test_good_inputs(self):
        with patch("builtins.print") as said:
            self.check()
        line = said.call_args.args[0]
        self.assertTrue(line.startswith("Đầu vào · "), line)
        self.assertIn("288 × 512", line)
        self.assertIn("9 frame", line)

    def test_empty_mask(self):
        make(self.d / "blank.mp4", "color=black:s=288x512:r=16:d=1.2", frames=True)
        with self.assertRaisesRegex(RuntimeError, "^Đầu vào · Mask trống"):
            self.check(mask="blank.mp4")

    def test_clip_too_short_for_49(self):
        with self.assertRaisesRegex(RuntimeError, "^Đầu vào · .*49 frame"):
            self.check(frames=49)
