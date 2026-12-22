import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from gpu import app as service
from gpu.graph import Graph, compile_vace
from gpu.media import mp4


def fixture():
    return dict(
        version=1,
        nodes=["video", "product", "zone", "tryon", "export"],
        edges=[
            ["video", "tryon", "video"],
            ["product", "tryon", "product"],
            ["zone", "tryon", "mask"],
            ["tryon", "export", "video"],
        ],
        settings={},
    )


def synthetic(folder):
    for name, data in [
        ("test.mp4", "testsrc2=s=320x180:r=16:d=1.3"),
        ("empty.mp4", "color=black:s=320x180:r=16:d=1.3"),
        ("dress.png", "color=pink:s=112x144"),
    ]:
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                data,
                *(["-frames:v", "1"] if name.endswith(".png") else []),
                str(folder / name),
            ],
            check=True,
        )


class StudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        synthetic(cls.folder)
        cls.client = TestClient(service.app, headers={"X-Studio": "1"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        for target, value in [("ROOT", self.folder), ("ENGINE", "check")]:
            change = patch.object(service, target, value)
            change.start()
            self.addCleanup(change.stop)

    def send(self, g, mask=False, src="test.mp4"):
        files = {
            "video": (src, (self.folder / src).read_bytes()),
            "product": ("garment.png", (self.folder / "dress.png").read_bytes()),
        }
        if mask:
            files["matte"] = ("m.mp4", (self.folder / "empty.mp4").read_bytes())
        r = self.client.post("/api/jobs", data={"graph": json.dumps(g)}, files=files)
        self.assertEqual(r.status_code, 202, r.text)
        path = "/api/jobs/" + r.json()["id"]
        for i in range(200):
            obj = self.client.get(path).json()
            if obj["status"] in ["done", "failed"]:
                return path, obj
            time.sleep(0.07)
        self.fail("timeout")

    def test_reject_unchecked_model_before_queue(self):
        g = fixture()
        g["settings"]["model"] = "14B"
        with patch.object(service, "ENGINE", "comfy"), patch.dict(
            os.environ, STUDIO_MODEL="1.3B"
        ), patch.object(service.pool, "submit") as enqueue:
            r = self.client.post(
                "/api/jobs", data={"graph": json.dumps(g)},
                files={"video": ("test.mp4", b"video"), "product": ("test.png", b"image")},
            )
            self.assertEqual(r.status_code, 422)
            self.assertIn("1.3B", r.json()["detail"])
            enqueue.assert_not_called()

    def test_dry(self):
        p, j = self.send(fixture())
        self.assertEqual(j["status"], "done", j)
        self.assertFalse(j["ai"])
        self.assertEqual(mp4(self.folder / j["id"] / "result.mp4", 17), (720, 400))
        self.assertEqual(self.client.get(p + "/video").status_code, 200)

    def test_still_source(self):
        g = fixture()
        g["settings"] = {"size": "compact", "frames": 17}
        _, job = self.send(g, src="dress.png")
        self.assertEqual(job["status"], "done", job)
        self.assertFalse(job["ai"])
        self.assertEqual(mp4(self.folder / job["id"] / "result.mp4", 17), (288, 368))

    def test_t4_short_clip(self):
        g = fixture()
        g["settings"] = {"size": "compact", "frames": 9}
        _, job = self.send(g)
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(mp4(self.folder / job["id"] / "result.mp4", 9), (512, 288))

    def test_t4_graph(self):
        g = Graph.model_validate_json(Path("workflows/t4.studio.json").read_text())
        prompt = compile_vace(g, "example", 288, 512)
        self.assertIn("1.3B", prompt["7"]["inputs"]["unet_name"])
        self.assertEqual(prompt["13"]["inputs"]["length"], 17)
        self.assertEqual(prompt["14"]["inputs"]["steps"], 20)
        self.assertEqual(g.settings.size, "compact")

    def test_empty(self):
        g = fixture()
        g["nodes"][2] = "matte"
        g["edges"][2][0] = "matte"
        p, j = self.send(g, True)
        self.assertIn("Mask trống", j["error"])
        self.assertEqual(self.client.get(p + "/video").status_code, 409)

    def test_links(self):
        for extra in [
            ["video", "tryon", "video"],
            ["export", "video", "video"],
            ["product", "tryon", "mask"],
        ]:
            g = fixture()
            g["edges"].append(extra)
            with self.assertRaises(ValueError):
                Graph(**g).validate_links()
        g = fixture()
        g["settings"]["roi"] = [0, 0, 100, 100]
        with self.assertRaises(ValueError):
            Graph(**g).validate_links()

    def test_prompt(self):
        nodes = compile_vace(Graph(**fixture()), "test", 480, 720)
        self.assertEqual(nodes["13"]["inputs"]["reference_image"], ["3", 0])
        self.assertEqual(nodes["13"]["inputs"]["control_masks"], ["6", 0])
        self.assertEqual(nodes["15"]["inputs"]["trim_amount"], ["13", 3])
        self.assertEqual(nodes["18"]["class_type"], "SaveVideo")

    def test_short(self):
        g = fixture()
        g["settings"]["frames"] = 49
        p, j = self.send(g)
        self.assertIn("49 frame", j["error"])

    def test_oom(self):
        with (
            patch.object(service, "ENGINE", "comfy"),
            patch.object(
                service.comfy, "execute", side_effect=RuntimeError("GPU thiếu VRAM")
            ),
        ):
            _, j = self.send(fixture())
        self.assertIn("VRAM", j["error"])

    def test_simulated_comfy(self):
        def standin(d, *args):
            shutil.copyfile(d / "source.mp4", d / "generated.mp4")

        with (
            patch.object(service, "ENGINE", "comfy"),
            patch.object(service.comfy, "execute", standin),
        ):
            _, j = self.send(fixture())
        self.assertEqual(j["status"], "done", j)

    def test_bad_origin(self):
        self.assertEqual(
            self.client.post(
                "/api/jobs", headers={"Origin": "https://other.example"}, content="x"
            ).status_code,
            403,
        )

    def test_next_dev_origin_only_with_opt_in_on_cpu(self):
        def post(origin="http://127.0.0.1:3000"):
            return self.client.post(
                "/api/jobs", headers={"Origin": origin, "Host": "127.0.0.1:8000"},
                content=b"invalid",
            ).status_code

        with patch.dict(os.environ, STUDIO_NEXT_DEV="0"):
            self.assertEqual(post(), 403)
        with patch.dict(os.environ, STUDIO_NEXT_DEV="1"):
            self.assertEqual(post(), 422)  # reached multipart validation
            self.assertEqual(post("http://127.0.0.1:3001"), 403)
            self.assertEqual(post("https://other.example"), 403)
            with patch.object(service, "ENGINE", "comfy"):
                self.assertEqual(post(), 403)

    def test_same_request_id_returns_one_job(self):
        calls = []

        def standin(d, *args):
            calls.append(d)
            time.sleep(0.3)  # keep the first job busy while the retry arrives
            shutil.copyfile(d / "source.mp4", d / "generated.mp4")

        rid = "6f1c2d4e-0000-4000-8000-000000000001"
        files = {
            "video": ("test.mp4", (self.folder / "test.mp4").read_bytes()),
            "product": ("garment.png", (self.folder / "dress.png").read_bytes()),
        }

        def post(g, f=files):
            return self.client.post(
                "/api/jobs", data={"graph": json.dumps(g)}, files=f,
                headers={"X-Request-Id": rid},
            )

        with (
            patch.object(service, "ENGINE", "comfy"),
            patch.object(service.comfy, "execute", standin),
        ):
            first = post(fixture())
            retry = post(fixture())
            self.assertEqual(first.status_code, 202, first.text)
            self.assertEqual(retry.status_code, 202, retry.text)
            self.assertEqual(retry.json()["id"], first.json()["id"])
            other = fixture()
            other["settings"]["seed"] = 7
            self.assertEqual(post(other).status_code, 409)
            swapped = dict(files, product=("garment.png", (self.folder / "test.mp4").read_bytes()))
            self.assertEqual(post(fixture(), swapped).status_code, 409)
            path = "/api/jobs/" + first.json()["id"]
            for _ in range(200):
                if self.client.get(path).json()["status"] in ["done", "failed"]:
                    break
                time.sleep(0.07)
            self.assertEqual(post(fixture()).json()["id"], first.json()["id"])
        self.assertEqual(len(calls), 1)

    def test_bad_request_id(self):
        r = self.client.post(
            "/api/jobs", data={"graph": json.dumps(fixture())},
            files={
                "video": ("test.mp4", (self.folder / "test.mp4").read_bytes()),
                "product": ("garment.png", (self.folder / "dress.png").read_bytes()),
            },
            headers={"X-Request-Id": "../../etc"},
        )
        self.assertEqual(r.status_code, 422, r.text)
        self.assertFalse((self.folder.parent / "etc.json").exists())

    def test_slot(self):
        service.slot.acquire()
        try:
            r = self.client.post(
                "/api/jobs",
                data={"graph": json.dumps(fixture())},
                files={"video": ("a.mp4", b"x")},
            )
            self.assertEqual(r.status_code, 409)
        finally:
            service.slot.release()

    def test_comfy_protocol(self):
        import httpx

        with tempfile.TemporaryDirectory() as fake:
            root = Path(fake)
            (root / "input").mkdir()
            (root / "output/fashion").mkdir(parents=True)
            calls = []

            def endpoint(request):
                calls.append(request.url.path)
                if request.url.path == "/object_info":
                    graph = compile_vace(Graph(**fixture()), "sample", 720, 400)
                    meta = {
                        n["class_type"]: {"input": {"required": {}}}
                        for n in graph.values()
                    }
                    for i, f in [
                        ("7", "unet_name"),
                        ("9", "clip_name"),
                        ("10", "vae_name"),
                    ]:
                        meta[graph[i]["class_type"]]["input"]["required"][f] = [
                            [graph[i]["inputs"][f]]
                        ]
                    return httpx.Response(200, json=meta)
                if request.url.path == "/prompt":
                    data = json.loads(request.content)
                    key = data["client_id"]
                    self.assertEqual(data["prompt"]["13"]["inputs"]["length"], 17)
                    self.assertTrue((root / "input" / (key + "-mask.mp4")).exists())
                    shutil.copyfile(
                        root / "input" / (key + "-source.mp4"),
                        root / "output/fashion" / (key + "_00001_.mp4"),
                    )
                    return httpx.Response(200, json={"prompt_id": "a123"})
                if request.url.path == "/history/a123":
                    name = next((root / "output/fashion").glob("*.mp4")).name
                    return httpx.Response(
                        200,
                        json={
                            "a123": {
                                "status": {"status_str": "success"},
                                "outputs": {
                                    "18": {
                                        "images": [
                                            {
                                                "filename": name,
                                                "subfolder": "fashion",
                                                "type": "output",
                                            }
                                        ]
                                    }
                                },
                            }
                        },
                    )
                raise AssertionError(request.url)

            client = httpx.Client(
                transport=httpx.MockTransport(endpoint),
                base_url="http://127.0.0.1:8188",
            )
            with (
                patch.dict(os.environ, {"COMFY_ROOT": fake}),
                patch.object(service, "ENGINE", "comfy"),
                patch.object(service.comfy.httpx, "Client", return_value=client),
            ):
                p, j = self.send(fixture())
            self.assertEqual(j["status"], "done", j)
            self.assertEqual(j["prompt_id"], "a123")
            self.assertEqual(calls, ["/object_info", "/prompt", "/history/a123"])
            self.assertFalse(list((root / "input").iterdir()))
            self.assertFalse(list((root / "output/fashion").iterdir()))
