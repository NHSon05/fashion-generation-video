import hashlib
import json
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
        self.devices = [{"name": "test device", "type": "cuda"}]
        self.calls = []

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
            doctor.check_gpu(self.root, "1.3B", api)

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
