import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from gpu import app as service, media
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


def settle():
    service.pool.submit(lambda: None).result(timeout=5)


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
        self.addCleanup((self.folder / service.PAUSED).unlink, missing_ok=True)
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
                settle()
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
            ["product", "tryon", "background"],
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

    def test_background_joins_reference(self):
        g = fixture()
        g["nodes"].insert(2, "background")
        g["edges"].append(["background", "tryon", "background"])
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            shutil.copy(self.folder / "test.mp4", d / "src")
            shutil.copy(self.folder / "dress.png", d / "ref")
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=blue:s=200x120",
                 "-frames:v", "1", str(d / "bg.png")],
                check=True,
            )
            (d / "bg.png").rename(d / "bg")
            w, h = media.prepare(d, Graph(**g).validate_links())

            def pixel(x, y):
                return subprocess.run(
                    ["ffmpeg", "-loglevel", "error", "-i", str(d / "garment.png"), "-vf",
                     f"crop=1:1:{x}:{y}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                    check=True, capture_output=True,
                ).stdout

            self.assertEqual(media.probe(d / "garment.png")[:2], (w, h))
            # Landscape output: garment on the left half, background on the right.
            r, g_, b = pixel(w // 4, h // 2)
            self.assertGreater(r, b)
            r, g_, b = pixel(3 * w // 4, h // 2)
            self.assertGreater(b, 200)
            self.assertLess(r, 60)

    def test_background_file_required(self):
        g = fixture()
        g["nodes"].insert(2, "background")
        g["edges"].append(["background", "tryon", "background"])
        files = {
            "video": ("test.mp4", (self.folder / "test.mp4").read_bytes()),
            "product": ("garment.png", (self.folder / "dress.png").read_bytes()),
        }
        r = self.client.post("/api/jobs", data={"graph": json.dumps(g)}, files=files)
        self.assertEqual(r.status_code, 422)
        self.assertIn("background", r.json()["detail"])

    def test_short(self):
        g = fixture()
        g["settings"]["frames"] = 49
        p, j = self.send(g)
        self.assertIn("49 frame", j["error"])

    def test_oom(self):
        with (
            patch.object(service, "ENGINE", "comfy"),
            patch.object(
                service.comfy, "execute", side_effect=service.state.OutOfMemory()
            ),
        ):
            _, j = self.send(fixture())
        self.assertIn("VRAM", j["error"])
        self.assertEqual(j["kind"], "oom")

    def test_simulated_comfy(self):
        def standin(d, g, key, size, report):
            report("rendering", prompt_id="sim")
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

        def standin(d, g, key, size, report):
            calls.append(d)
            report("rendering", prompt_id="sim")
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

    def crashed(self, status, **fields):
        """Lay out a job as the API leaves it when killed mid-render."""
        key = uuid.uuid4().hex
        g = Graph(**fixture())
        work = self.folder / key / "work"
        work.mkdir(parents=True)
        shutil.copyfile(self.folder / "test.mp4", work / "src")
        shutil.copyfile(self.folder / "dress.png", work / "ref")
        size = media.prepare(work, g)
        job = dict(id=key, status=status, created=time.time(), engine="comfy",
                   graph=g.model_dump(mode="json"), size=size, **fields)
        service.save(self.folder / key, job)
        return key

    def recover(self, endpoint):
        """Run startup recovery against a fake ComfyUI; return the final record and calls."""
        fake = tempfile.TemporaryDirectory()
        self.addCleanup(fake.cleanup)
        self.comfy = Path(fake.name)
        (self.comfy / "input").mkdir()
        (self.comfy / "output/fashion").mkdir(parents=True)
        calls = []
        pause = time.sleep  # comfy's sleep is patched below; time.sleep is the same object

        def logged(request):
            calls.append(request.url.path)
            return endpoint(request)

        client = httpx.Client(transport=httpx.MockTransport(logged), base_url="http://127.0.0.1:8188")
        with (
            patch.dict(os.environ, {"COMFY_ROOT": fake.name}),
            patch.object(service, "ENGINE", "comfy"),
            patch.object(service.comfy.httpx, "Client", return_value=client),
            patch.object(service.comfy.time, "sleep"),
        ):
            service.recover()
            for _ in range(200):
                jobs = [json.loads(p.read_text()) for p in self.folder.glob("*/record.json")]
                if all(j["status"] in ["done", "failed"] for j in jobs):
                    break
                pause(0.05)
        return calls

    def output(self, key):
        name = key + "_00001_.mp4"
        shutil.copyfile(self.folder / key / "work/source.mp4", self.comfy / "output/fashion" / name)
        return {"status": {"status_str": "success"},
                "outputs": {"18": {"images": [{"filename": name, "subfolder": "fashion"}]}}}

    def test_recover_finished_prompt_after_restart_and_dropped_poll(self):
        key = self.crashed("rendering", prompt_id="a123")
        drops = []

        def endpoint(request):
            if request.url.path == "/history/a123":
                if not drops:
                    drops.append(1)
                    raise httpx.ConnectError("ComfyUI restarting")
                return httpx.Response(200, json={"a123": self.output(key)})
            raise AssertionError(request.url)

        calls = self.recover(endpoint)
        job = self.client.get("/api/jobs/" + key).json()
        self.assertEqual(job["status"], "done", job)
        self.assertIs(job["ai"], True)
        self.assertNotIn("/prompt", calls)
        self.assertEqual(self.client.get(f"/api/jobs/{key}/video").status_code, 200)
        self.assertFalse((self.folder / key / "work").exists())

    def test_recover_unsaved_prompt_id_by_client_id(self):
        key = self.crashed("submitting")

        def endpoint(request):
            if request.url.path == "/queue":
                return httpx.Response(200, json={"queue_running": [], "queue_pending": []})
            if request.url.path == "/history":
                rec = self.output(key)
                rec["prompt"] = [0, "b456", {}, {"client_id": key}, ["18"]]
                return httpx.Response(200, json={"b456": rec, "zzz": {"prompt": [1, "zzz", {}, {"client_id": "other"}, []]}})
            if request.url.path == "/history/b456":
                return httpx.Response(200, json={"b456": self.output(key)})
            raise AssertionError(request.url)

        calls = self.recover(endpoint)
        job = self.client.get("/api/jobs/" + key).json()
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(job["prompt_id"], "b456")
        self.assertNotIn("/prompt", calls)

    def test_recover_unknown_prompt_needs_reconcile(self):
        key = self.crashed("submitting")

        def endpoint(request):
            if request.url.path == "/queue":
                return httpx.Response(200, json={"queue_running": [], "queue_pending": []})
            if request.url.path == "/history":
                return httpx.Response(200, json={})
            raise AssertionError(request.url)

        calls = self.recover(endpoint)
        job = self.client.get("/api/jobs/" + key).json()
        self.assertEqual(job["status"], "failed", job)
        self.assertIn("Cần đối soát", job["error"])
        self.assertNotIn("/prompt", calls)

    def test_recover_job_never_sent_to_engine(self):
        key = self.crashed("validated")
        calls = self.recover(lambda r: (_ for _ in ()).throw(AssertionError(r.url)))
        job = self.client.get("/api/jobs/" + key).json()
        self.assertEqual(job["status"], "failed", job)
        self.assertIn("chạy lại", job["error"])
        self.assertEqual(calls, [])

    def test_queue_capacity_and_fifo(self):
        started = threading.Event()
        release = threading.Event()
        executed = []

        def run(key, graph, job, resume=False):
            executed.append(key)
            started.set()
            self.assertTrue(release.wait(10))
            job["status"] = "failed" if len(executed) == 1 else "done"
            service.save(self.folder / key, job)

        def submit(request_id):
            return self.client.post(
                "/api/jobs", data={"graph": json.dumps(fixture())},
                files={"video": ("a.mp4", b"x"), "product": ("a.png", b"x")},
                headers={"X-Request-Id": request_id},
            )

        request_ids = [str(uuid.uuid4()) for _ in range(service.MAX_PENDING)]
        with patch.object(service, "run", run):
            try:
                requests = [submit(request_id) for request_id in request_ids]
                self.assertEqual([r.status_code for r in requests], [202] * service.MAX_PENDING)
                ids = [r.json()["id"] for r in requests]
                self.assertTrue(started.wait(5))
                self.assertEqual(executed, ids[:1])
                listing = self.client.get("/api/jobs").json()["jobs"]
                self.assertEqual([r["id"] for r in listing[:len(ids)]], ids)
                self.assertEqual(submit(str(uuid.uuid4())).status_code, 409)
                self.assertEqual(submit(request_ids[0]).json(), {"id": ids[0]})
            finally:
                release.set()
                settle()
        self.assertEqual(executed, ids)
        self.assertEqual(self.client.get(f"/api/jobs/{ids[-1]}").json()["status"], "done")

    def test_queue_keeps_waiting_job_when_gpu_restart_requires_reconciliation(self):
        with tempfile.TemporaryDirectory() as root, patch.object(service, "ROOT", Path(root)):
            keys = [uuid.uuid4().hex for _ in range(2)]
            for i, (key, status) in enumerate(zip(keys, ["rendering", "queued"])):
                folder = service.ROOT / key
                folder.mkdir()
                service.save(folder, dict(id=key, status=status, created=time.time(), order=i,
                                          engine="fashion", kind="swap", swap={}))
            with patch.object(service, "ENGINE", "fashion"), patch.object(service, "produce") as worker:
                service.recover()
                settle()
                worker.assert_not_called()
                self.assertEqual(service.lookup(keys[1])["status"], "queued")
                self.assertTrue(self.client.get("/api/jobs").json()["paused"])
                with self.assertRaises(service.HTTPException) as paused:  # nothing new is taken while it cannot run
                    service.enqueue(None, "", [], {})
                self.assertIn("tạm dừng", paused.exception.detail)
                def finish(key, job):
                    service.save(service.ROOT / key, {**job, "status": "done"})

                worker.side_effect = finish
                gate = threading.Event()
                service.pool.submit(gate.wait, 5)
                for _ in range(2):  # a second click must not run the job twice
                    resumed = self.client.post("/api/queue/resume", content="{}")
                    self.assertEqual((resumed.status_code, resumed.json()["paused"]), (200, None))
                gate.set()
                settle()
                worker.assert_called_once()
                self.assertEqual(worker.call_args.args[0], keys[1])

    def test_stopping_api_leaves_waiting_jobs_for_the_next_start(self):
        started, release, ran = threading.Event(), threading.Event(), []

        def produce(key, job):
            ran.append(key)
            started.set()
            release.wait(10)
            job["status"] = "done"
            service.save(service.ROOT / key, job)

        with tempfile.TemporaryDirectory() as root, patch.object(service, "ROOT", Path(root)), \
                patch.object(service, "produce", produce):
            self.addCleanup(service.stopping.clear)
            try:
                with TestClient(service.app):
                    ids = [service.enqueue(None, "", [], dict(kind="swap", swap={}))["id"] for _ in range(2)]
                    self.assertTrue(started.wait(5))
            finally:
                release.set()
            settle()
            self.assertEqual(ran, ids[:1])
            self.assertEqual(service.lookup(ids[1])["status"], "queued")
            with TestClient(service.app):
                settle()
            self.assertEqual(ran, ids)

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
