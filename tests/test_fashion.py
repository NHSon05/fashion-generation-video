"""Model photo + garment → look image → video, through the Studio API."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from gpu import app as service, fashion, media, state


def settle():
    # The record turns final just before the worker's finally frees the slot.
    assert service.slot.acquire(timeout=5), "slot never freed"
    service.slot.release()


def image(folder, name, color, size="300x450"):
    path = folder / name
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color={color}:s={size}",
         "-frames:v", "1", str(path)],
        check=True,
    )
    return path


class FashionApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        image(cls.folder, "person.png", "white")
        image(cls.folder, "dress.png", "pink")
        image(cls.folder, "tiny.png", "pink", "100x100")
        cls.client = TestClient(service.app, headers={"X-Studio": "1"})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=self.folder))
        for target, value in [("ROOT", self.root), ("ENGINE", "check")]:
            change = patch.object(service, target, value)
            change.start()
            self.addCleanup(change.stop)

    def files(self, garment="dress.png"):
        return {
            "person": ("person.png", (self.folder / "person.png").read_bytes()),
            "garment": ("garment.png", (self.folder / garment).read_bytes()),
        }

    def wait(self, key):
        for _ in range(300):
            job = self.client.get(f"/api/jobs/{key}").json()
            if job["status"] in state.END:
                settle()
                return job
            time.sleep(0.05)
        self.fail("timeout")

    def look(self, settings=None, **kw):
        r = self.client.post("/api/looks", data={"settings": json.dumps(settings or {})},
                             files=self.files(**kw))
        return r

    def test_look_then_clip_on_cpu(self):
        r = self.look({"edit": "Mặc váy hồng", "seed": 7, "steps": 20})
        self.assertEqual(r.status_code, 202, r.text)
        job = self.wait(r.json()["id"])
        self.assertEqual((job["status"], job["kind"], job["ai"]), ("done", "look", False))
        self.assertEqual(job["look"]["seed"], 7)
        png = self.client.get(f"/api/jobs/{job['id']}/image")
        self.assertEqual(png.headers["content-type"], "image/png")
        self.assertEqual(self.client.get(f"/api/jobs/{job['id']}/video").status_code, 409)

        r = self.client.post(f"/api/looks/{job['id']}/clips",
                             data={"settings": json.dumps({"motion": "Xoay nhẹ", "profile": "test"})})
        self.assertEqual(r.status_code, 202, r.text)
        clip = self.wait(r.json()["id"])
        self.assertEqual((clip["status"], clip["kind"], clip["ai"], clip["parent"]),
                         ("done", "clip", False, job["id"]))
        out = self.root / clip["id"] / "result.mp4"
        self.assertEqual(media.mp4(out, 17), (320, 480))
        self.assertEqual(self.client.get(f"/api/jobs/{clip['id']}/video").status_code, 200)
        self.assertEqual(self.client.get(f"/api/jobs/{clip['id']}/image").status_code, 409)

    def test_any_images_edit_length_and_fps(self):
        photo = (self.folder / "dress.png").read_bytes()

        def send(n, prompt="Hai người ở ảnh 1 và ảnh 2 đứng trên bãi biển ảnh 3", **extra):
            return self.client.post("/api/looks", data={"settings": json.dumps({"prompt": prompt})},
                                    files=[("images", (f"{i}.png", photo)) for i in range(n)] + list(extra.items()))

        for r in (send(7), send(1, prompt="  "), send(0), send(1, person=("p.png", photo))):
            self.assertEqual(r.status_code, 422)
        for n in (1, 3):
            look = self.wait(send(n).json()["id"])
            self.assertEqual(look["status"], "done", look.get("error"))
            self.assertEqual(look["images"], [f"image{i}" for i in range(1, n + 1)])

        def edit(key, prompt):
            return self.client.post(f"/api/looks/{key}/edits", data={"settings": json.dumps({"prompt": prompt})})

        self.assertEqual(edit(look["id"], "").status_code, 422)
        self.assertEqual(edit("0" * 32, "x").status_code, 404)
        fixed = self.wait(edit(look["id"], "Đổi nền sang buổi tối").json()["id"])
        self.assertEqual((fixed["status"], fixed["parent"]), ("done", look["id"]), fixed.get("error"))
        self.assertTrue((self.root / look["id"] / "look.png").is_file())  # the earlier version stays
        r = self.client.post(f"/api/looks/{fixed['id']}/clips",
                             data={"settings": json.dumps({"seconds": 2, "fps": 24})})
        clip = self.wait(r.json()["id"])
        self.assertEqual(clip["status"], "done", clip.get("error"))
        self.assertEqual(edit(clip["id"], "x").status_code, 409)
        _, _, stream, fmt = media.probe(self.root / clip["id"] / "result.mp4")
        self.assertEqual(stream["avg_frame_rate"], "24/1")
        self.assertAlmostEqual(float(fmt["duration"]), 33 / 16, delta=0.15)
        for bad in ({"seconds": 9}, {"fps": 60}):
            r = self.client.post(f"/api/looks/{fixed['id']}/clips", data={"settings": json.dumps(bad)})
            self.assertEqual(r.status_code, 422)

    def test_each_kind_of_look_gets_its_instruction(self):
        seen = []

        def fake_look(t, edit, cfg, images, report):
            report("rendering")
            seen.append((edit, images, [(t / n).is_file() for n in images]))
            (t / "look.png").write_bytes((self.folder / "dress.png").read_bytes())

        photo = (self.folder / "dress.png").read_bytes()
        ask = {"settings": json.dumps({"prompt": "Váy đỏ"})}
        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "look", fake_look):
            self.wait(self.look().json()["id"])
            free = self.wait(self.client.post("/api/looks", data=ask, files=[("images", ("a.png", photo))]).json()["id"])
            self.wait(self.client.post(f"/api/looks/{free['id']}/edits", data=ask).json()["id"])
        self.assertEqual(seen, [(fashion.EDIT, ["person", "garment"], [True, True]),
                                (fashion.COMPOSE + "Váy đỏ", ["image1"], [True]),
                                (fashion.REFINE + "Váy đỏ", ["base"], [True])])

    def test_bad_settings_and_inputs(self):
        self.assertEqual(self.look({"steps": 25}).status_code, 422)
        self.assertEqual(self.look({"edit": ""}).status_code, 422)
        r = self.client.post("/api/looks", data={"settings": "{}"},
                             files={"person": self.files()["person"]})
        self.assertEqual(r.status_code, 422)
        job = self.wait(self.look(garment="tiny.png").json()["id"])
        self.assertEqual((job["status"], job["kind"]), ("failed", "media"))
        self.assertIn("240", job["error"])

    def test_clip_needs_finished_look(self):
        missing = self.client.post(f"/api/looks/{'0' * 32}/clips", data={"settings": "{}"})
        self.assertEqual(missing.status_code, 404)
        look = self.wait(self.look().json()["id"])
        bad = self.client.post(f"/api/looks/{look['id']}/clips",
                               data={"settings": json.dumps({"profile": "4k"})})
        self.assertEqual(bad.status_code, 422)
        clip = self.wait(self.client.post(f"/api/looks/{look['id']}/clips", data={"settings": "{}"}).json()["id"])
        again = self.client.post(f"/api/looks/{clip['id']}/clips", data={"settings": "{}"})
        self.assertEqual(again.status_code, 409)

    def test_same_request_id_returns_one_look(self):
        rid = str(uuid.uuid4())
        with patch.object(service.pool, "submit") as enqueue:
            first = self.client.post("/api/looks", data={"settings": "{}"}, files=self.files(),
                                     headers={"X-Request-Id": rid})
            second = self.client.post("/api/looks", data={"settings": "{}"}, files=self.files(),
                                      headers={"X-Request-Id": rid})
            other = self.client.post("/api/looks", data={"settings": json.dumps({"seed": 1})},
                                     files=self.files(), headers={"X-Request-Id": rid})
        service.slot.release()
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(other.status_code, 409)
        self.assertEqual(enqueue.call_count, 1)

    def test_engine_runs_workers_and_maps_oom(self):
        def fake_look(t, edit, cfg, images, report):
            report("rendering", log="Qwen 3/20")
            (t / "look.png").write_bytes((self.folder / "dress.png").read_bytes())

        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "look", fake_look):
            job = self.wait(self.look().json()["id"])
        self.assertEqual((job["status"], job["ai"], job["log"]), ("done", True, "Qwen 3/20"))

        def oom(t, cfg, report):
            raise state.OutOfMemory("GPU thiếu VRAM. Chọn profile test rồi chạy lại.")

        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "clip", oom):
            r = self.client.post(f"/api/looks/{job['id']}/clips", data={"settings": "{}"})
            clip = self.wait(r.json()["id"])
        self.assertEqual((clip["status"], clip["kind"]), ("failed", "oom"))
        self.assertIn("profile test", clip["error"])

    def test_engine_plumbing_with_stand_in_workers(self):
        """Real fashion.look/clip and worker(), with tiny scripts in place of Qwen and Wan."""
        models = self.root / "models"
        (models / "wan").mkdir(parents=True)
        qwen = "import shutil\nshutil.copy(IMAGES[1], OUT)\nprint('Qwen', N, SEED, MODEL)\n"
        wan = (
            "import subprocess, pathlib\n"
            "assert pathlib.Path.cwd().name == 'wan' and pathlib.Path(CACHE).parent.is_dir()\n"
            "subprocess.run(['ffmpeg','-loglevel','error','-y','-loop','1','-framerate','16','-i',START,"
            "'-vf',f'scale={W}:{H},setsar=1','-frames:v',str(F),'-c:v','libx264','-pix_fmt','yuv420p',OUT],check=True)\n"
            "print('LowNoise', STEPS, '/', STEPS)\n"
        )
        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "deps", lambda stage: {}), \
                patch.object(fashion, "fetch", lambda *a, **k: None), patch.object(fashion, "QWEN_SRC", qwen), \
                patch.object(fashion, "WAN_SRC", wan), \
                patch.dict("os.environ", FASHION_ROOT=str(models), FASHION_PYTHON=sys.executable):
            look = self.wait(self.look({"steps": 20}).json()["id"])
            self.assertEqual((look["status"], look["ai"]), ("done", True), look.get("error"))
            r = self.client.post(f"/api/looks/{look['id']}/clips",
                                 data={"settings": json.dumps({"profile": "3s"})})
            clip = self.wait(r.json()["id"])
        self.assertEqual((clip["status"], clip["ai"]), ("done", True), clip.get("error"))
        self.assertEqual(media.mp4(self.root / clip["id"] / "result.mp4", 49), (320, 480))
        # Model logs (VRAM peak, timings) outlive the deleted work folder.
        self.assertIn("Qwen 20 42", (self.root / look["id"] / "worker.log").read_text())
        self.assertIn("LowNoise 20 / 20", (self.root / clip["id"] / "worker.log").read_text())

    def swap(self, *garments, seconds=3, source="walk.mp4", settings=None):
        walk = self.folder / "walk.mp4"
        if not walk.exists():
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:r=30:d=4",
                            "-f", "lavfi", "-i", "sine=d=4", "-pix_fmt", "yuv420p", str(walk)], check=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(walk), "-t", "0.5", "-an",
                            str(self.folder / "short.mp4")], check=True)
        files = [("video", (source, (self.folder / source).read_bytes()))]
        files += [("images", (name, (self.folder / name).read_bytes())) for name in garments]
        return self.client.post("/api/swaps", files=files,
                                data={"settings": json.dumps({"seconds": seconds, **(settings or {})})})

    def codecs(self, key):
        return subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of",
                                        "csv=p=0", str(self.root / key / "result.mp4")], text=True).split()

    def test_swap_inputs_and_cpu_stand_in(self):
        for r in (self.swap(), self.swap(*["dress.png"] * 7), self.swap("dress.png", seconds=60)):
            self.assertEqual(r.status_code, 422)
        for image, source in (("dress.png", "dress.png"), ("dress.png", "short.mp4"), ("tiny.png", "walk.mp4")):
            job = self.wait(self.swap(image, source=source).json()["id"])
            self.assertEqual((job["status"], job["kind"]), ("failed", "media"), (image, source))
        job = self.wait(self.swap("dress.png", seconds=30).json()["id"])  # longer than the video: all of it
        self.assertEqual((job["status"], job["kind"], job["ai"]), ("done", "swap", False), job.get("error"))
        out = self.root / job["id"] / "result.mp4"
        self.assertEqual((media.probe(out)[:2], media.frames(out)), ((480, 832), 96))
        self.assertEqual(self.codecs(job["id"]), ["video", "audio"])  # the clip keeps its sound
        self.assertEqual(self.client.get(f"/api/jobs/{job['id']}/video").status_code, 200)

    def test_swap_prompt_sends_only_the_images_asked_for(self):
        for prompt, used in {
            "": [1, 2, 3],
            "màu đen, ảnh 2 người giữ nguyên": [1, 2, 3],  # two people, not image 2
            "chỉ mặc quần ở ảnh thứ 3": [3],
            "ảnh 1 và 3": [1, 3],
            "ảnh 1, 2 và 3": [1, 2, 3],
            "mặc áo ở ảnh 1 và 2 túi trước": [1],  # two pockets, not image 2
            "Mặc áo ở Ảnh 1, quần [image3]": [1, 3],
            "không mặc quần ở ảnh 2": [1, 3],
            "bỏ ảnh 2 và ảnh 3": [1],
            "mặc quần ảnh 3 thay vì ảnh 2": [3],
            "bỏ áo khoác và mặc quần ở ảnh 3": [3],
            unicodedata.normalize("NFD", "quần ở ảnh 2"): [2],
        }.items():
            self.assertEqual(fashion.swap_prompt(3, prompt)[0], used, prompt)
        # Images are renumbered from 1, and each line says which garment to replace.
        text = fashion.swap_prompt(3, "Mặc áo ở ảnh 1 và quần ở ảnh 3.")[1]
        self.assertIn("replace the upper-body garment worn by the person in the video with the garment in [image1]", text)
        self.assertIn("replace the bottoms worn by the person in the video with the garment in [image2]", text)
        self.assertIn("Mặc áo ở [image1] và quần ở [image2].", text)
        self.assertNotIn("[image3]", text)

    def gemini(self, *kinds):
        """Stand-in for Google's answer; the nth new image is kinds[n]. Returns the requests made."""
        kinds, calls, dumps = list(kinds), [], json.dumps

        def post(url, json, headers, timeout):
            calls.append(json)
            request = httpx.Request("POST", url)
            if not kinds and len(json["input"]) > 1:
                return httpx.Response(429, request=request)
            answer = {"notes": "Keep the shoes."} if len(json["input"]) == 1 else {"garments": [
                {"type": k, "description": f"blue [item] {k}.", "name": f"đồ 2 {k}, xanh"}
                for k in (kinds.pop(0) for _ in json["input"][1:])]}
            return httpx.Response(200, request=request, json={"steps": [
                {"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": dumps(answer)}]}]})

        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(fashion, "CAPTIONS", Path(tmp) / "captions"))
        self.enterContext(patch.object(fashion, "GEMINI_KEY", "k"))
        self.enterContext(patch.object(fashion.httpx, "post", post))
        return calls

    def test_suggested_prompt(self):
        send = lambda *names: self.client.post("/api/suggest", headers={"X-Studio": "1"}, files=[
            ("images", (n, (self.folder / n).read_bytes(), "image/png")) for n in names])
        for name, color in {"g1.png": "red", "g2.png": "blue", "g3.png": "green"}.items():
            image(self.folder, name, color)
        self.assertEqual(send("g1.png").status_code, 409)  # no key: nothing leaves the machine
        calls = self.gemini("top", "bottoms", "bottoms")
        self.assertEqual(send("g1.png").json(), {"prompt": "Mặc đồ top xanh ở ảnh 1"})
        # One garment per place, and only the new images are sent.
        self.assertEqual(send("g1.png", "g2.png", "g3.png").json(),
                         {"prompt": "Mặc đồ top xanh ở ảnh 1 và đồ bottoms xanh ở ảnh 2"})
        self.assertEqual([len(c["input"]) - 1 for c in calls], [1, 2])
        self.assertIs(calls[0]["store"], False)
        self.assertEqual(send("person.png").status_code, 502)  # out of free requests
        # A dress takes the place of top and bottoms; a name cannot throw its image out.
        self.assertEqual(fashion.suggest([["dress", "", "váy đỏ"], ["top", "", "áo"], ["shoes", "", "giày"]]),
                         "Mặc váy đỏ ở ảnh 1 và giày ở ảnh 3")
        self.assertEqual(fashion.suggest([["top", "", "áo bỏ túi"]]), "Mặc ảnh 1")

    def test_swap_with_gemini_descriptions(self):
        """Real describe() and swap(); only Google's answer and the model process are stand-ins."""
        calls, jobs, records = self.gemini("top", "bottoms", "bottoms"), [], []
        t = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, color in {"a": "red", "b": "blue", "c": "green", "d": "gray"}.items():
            image(t, name + ".png", color).rename(t / name)
        with patch.object(fashion, "wearact", lambda report: ({}, t)), patch.dict("os.environ", FASHION_ROOT=str(t)), \
                patch.object(fashion, "worker", lambda *a, job, **k: jobs.append(job)):
            run = lambda prompt, parts="abc": fashion.swap(t, fashion.Swap(prompt=prompt), list(parts), (480, 832),
                                                           lambda status, **f: records.append(f))
            run("mặc áo ở ảnh 1 và quần ở ảnh 3, giữ giày")
            text = jobs[0]["prompt"]
            self.assertEqual([Path(p).name for p in jobs[0]["images"]], ["a", "c"])
            self.assertIn("replace the upper-body garment worn by the person in the video with the blue item top in [image1]", text)
            self.assertIn("replace the bottoms worn by the person in the video with the blue item bottoms in [image2]", text)
            self.assertIn(" Keep the shoes. ", text)
            self.assertNotIn("giày", text)  # Gemini's English takes its place
            self.assertTrue(records[-1]["described"])
            run("mặc áo ở ảnh 1 và quần ở ảnh 3, giữ giày")
            self.assertEqual(len(calls), 2)  # known images and prompts are not sent again
            with self.assertRaisesRegex(ValueError, "Ảnh 2 và ảnh 3 đều là quần"):
                run("")
            run("mặc quần ảnh 2 và quần ảnh 3")  # asked for by name: the user decides
            self.assertRegex(calls[1]["input"][0]["text"], "every change to a garment")  # "make it black" must survive
            with patch.object(fashion, "wishes", side_effect=httpx.ConnectError("busy")):  # only the translation fails
                run("mặc áo ở ảnh 1, đổi sang màu đen")
            self.assertIn("blue item top in [image1]", jobs.pop()["prompt"])
            self.assertIn("đổi sang màu đen", records[-1]["instruction"])
            run("", "d")  # Gemini refuses: the basic instruction still makes the video
            self.assertEqual(len(jobs), 4)
            self.assertIn("garment in [image1]", jobs[3]["prompt"])
            self.assertFalse(records[-1]["described"])

    def test_swap_engine_with_stand_in_worker(self):
        """Real fashion.swap and worker(), with a tiny script in place of WearAct."""
        script = (
            "import json, os, pathlib, shutil, sys\n"
            "for line in sys.stdin:\n"
            "    j = json.loads(line)\n"
            "    assert all(pathlib.Path(p).is_file() for p in [j['video'], *j['images']])\n"
            "    print(j['prompt']); print(j['w'], j['h'], j['fps'], j['seed'], len(j['images']))\n"
            "    print('pid', os.getpid(), flush=True)\n"
            "    if j['seed'] == 13: raise SystemExit('CUDA out of memory')\n"
            "    shutil.copy(j['video'], j['out'])\n"
            "    print(DONE, flush=True)\n"
        )
        self.addCleanup(fashion.cool)
        pid = lambda job: re.search(r"pid (\d+)", (self.root / job["id"] / "worker.log").read_text())[1]
        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "WEARACT_SRC", script), \
                patch.object(fashion, "wearact", lambda report: ({}, self.root)), \
                patch.dict("os.environ", FASHION_ROOT=str(self.root), FASHION_PYTHON=sys.executable):
            job = self.wait(self.swap("dress.png", "person.png",
                                      settings={"prompt": "pink silk"}).json()["id"])
            # Sound FFmpeg cannot read must stop the job before the GPU run, not throw its result away.
            raw = (self.folder / "walk.mp4").read_bytes()
            (self.folder / "mute.mp4").write_bytes(raw.replace(b"mp4a", b"zzzz").replace(b"esds", b"free"))
            broken = self.wait(self.swap("dress.png", source="mute.mp4").json()["id"])
            again = self.wait(self.swap("dress.png").json()["id"])
            oom = self.wait(self.swap("dress.png", settings={"seed": 13}).json()["id"])
            self.assertIsNone(fashion.warm())  # a failed model must not stay on the GPU
            fresh = self.wait(self.swap("dress.png").json()["id"])
            kept = fashion.warm()
            with tempfile.TemporaryDirectory() as tmp:  # Qwen or Wan needs the whole GPU
                fashion.worker(Path(tmp), "print('Qwen')", {}, {}, lambda *a, **k: None)
            self.assertIsNotNone(kept.poll())
        self.assertEqual((again["status"], oom["status"], oom["kind"], fresh["status"]), ("done", "failed", "oom", "done"))
        self.assertEqual(pid(job), pid(again))  # loaded once for both
        self.assertNotEqual(pid(job), pid(fresh))
        self.assertNotIn("pink silk", (self.root / again["id"] / "worker.log").read_text())
        self.assertEqual((broken["status"], broken["kind"]), ("failed", "media"))
        self.assertFalse((self.root / broken["id"] / "worker.log").exists())
        self.assertEqual(self.codecs(job["id"]), ["video", "audio"])
        self.assertEqual((job["status"], job["ai"]), ("done", True), job.get("error"))
        log = (self.root / job["id"] / "worker.log").read_text()
        for text in ("480 832 24 42 2", "garment in [image1]", "garment in [image2]", "Garment details: pink silk."):
            self.assertIn(text, log)

    def test_worker_log_kept_when_model_fails(self):
        models = self.root / "models"
        models.mkdir()
        with patch.object(service, "ENGINE", "fashion"), patch.object(fashion, "deps", lambda stage: {}), \
                patch.object(fashion, "fetch", lambda *a, **k: None), \
                patch.object(fashion, "QWEN_SRC", "print('nạp model lỗi')\nraise SystemExit(2)"), \
                patch.dict("os.environ", FASHION_ROOT=str(models), FASHION_PYTHON=sys.executable):
            job = self.wait(self.look().json()["id"])
        self.assertEqual((job["status"], job["kind"]), ("failed", "engine"))
        self.assertIn("nạp model lỗi", (self.root / job["id"] / "worker.log").read_text())

    def test_engines_refuse_the_other_flow(self):
        with patch.object(service, "ENGINE", "comfy"):
            self.assertEqual(self.look().status_code, 422)
        with patch.object(service, "ENGINE", "fashion"):
            g = dict(version=1, nodes=["video", "product", "zone", "tryon", "export"],
                     edges=[["video", "tryon", "video"], ["product", "tryon", "product"],
                            ["zone", "tryon", "mask"], ["tryon", "export", "video"]], settings={})
            r = self.client.post("/api/jobs", data={"graph": json.dumps(g)},
                                 files={"video": ("v.png", b"x"), "product": ("p.png", b"x")})
            self.assertEqual(r.status_code, 422)

    def test_restart_marks_fashion_job_for_rerun(self):
        key = uuid.uuid4().hex
        (self.root / key).mkdir()
        record = dict(id=key, status="rendering", created=time.time(), engine="fashion", kind="clip")
        (self.root / key / "record.json").write_text(json.dumps(record))
        with patch.object(service, "ENGINE", "fashion"):
            service.recover()
        job = json.loads((self.root / key / "record.json").read_text())
        self.assertEqual((job["status"], job["kind"]), ("failed", "restart"))
        self.assertIn("bước đã lưu", job["error"])

    def test_https_origin_on_same_host(self):
        # A proxy that keeps Host but serves the page over https sends an https Origin.
        r = self.client.post("/api/looks", data={"settings": "{}"}, files=self.files(),
                             headers={"Origin": "https://testserver"})
        self.assertEqual(r.status_code, 202, r.text)
        self.wait(r.json()["id"])

    def test_proxy_origin_opt_in(self):
        origin = "https://8000-abc.prod.colab.dev"
        r = self.client.post("/api/looks", data={"settings": "{}"}, files=self.files(),
                             headers={"Origin": origin})
        self.assertEqual(r.status_code, 403)
        with patch.object(service, "ORIGIN", origin):
            r = self.client.post("/api/looks", data={"settings": "{}"}, files=self.files(),
                                 headers={"Origin": origin})
        self.assertEqual(r.status_code, 202, r.text)
        self.wait(r.json()["id"])

    def test_proxy_host_opt_in(self):
        # Colab's proxy sends the VM's internal name as Host, not the colab.dev name the browser shows.
        code = (
            "from fastapi.testclient import TestClient\n"
            "from gpu.app import app\n"
            "for h in ['gpu-a100-s-x.us-east1-b.c.codatalab-user-runtimes.internal:8007', 'evil.example']:\n"
            "    print(TestClient(app, base_url='http://' + h).get('/api/info').status_code)\n"
        )
        env = dict(os.environ, STUDIO_HOSTS="*.codatalab-user-runtimes.internal", STUDIO_DATA=str(self.root))
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split()[-2:], ["200", "400"], out.stderr)


class FashionEngineTest(unittest.TestCase):
    def test_manifest_is_pinned(self):
        for name, items in fashion.MANIFEST.items():
            for i in items:
                self.assertRegex(i["rev"], r"^[0-9a-f]{40}$")
                if i["size"] > 100_000_000:
                    self.assertRegex(i["sha256"] or "", r"^[0-9a-f]{64}$", i["path"])
        total = {k: round(sum(i["size"] for i in v) / 1e9, 1) for k, v in fashion.MANIFEST.items()}
        self.assertEqual(total, {"qwen": 57.7, "wan": 31.2, "wearact_base": 14.2, "wearact": 10.0})

    def test_fetch_resumes_and_checks_sha(self):
        data = b"weights" * 1000
        item = dict(repo="r/m", rev="a" * 40, path="w/model.bin", size=len(data),
                    sha256=hashlib.sha256(data).hexdigest())
        seen = []

        def serve(req):
            seen.append(req.headers.get("range"))
            start = int(req.headers["range"][6:-1]) if "range" in req.headers else 0
            code = 206 if start else 200
            return httpx.Response(code, content=data[start:],
                                  headers={"Content-Range": f"bytes {start}-{len(data) - 1}/{len(data)}"})

        with tempfile.TemporaryDirectory() as tmp, httpx.Client(transport=httpx.MockTransport(serve)) as c:
            d = Path(tmp)
            (d / "w").mkdir()
            (d / "w/model.bin.partial").write_bytes(data[:1500])
            told = []
            fashion.fetch(d, [item], reserve=0, client=c, report=lambda status, **k: told.append(k))
            self.assertIn("Đang tải", told[0]["log"])
            self.assertEqual(told[0]["progress"], 0)
            self.assertEqual((d / "w/model.bin").read_bytes(), data)
            self.assertEqual(seen, ["bytes=1500-"])
            fashion.fetch(d, [item], reserve=0, client=c, report=lambda *a, **k: told.append(k))  # cached
            self.assertEqual((len(seen), len(told)), (1, 1))
            with patch.object(fashion.hashlib, "file_digest", side_effect=AssertionError("re-hashed")):
                fashion.fetch(d, [item], reserve=0, client=c)  # unchanged file: no 57 GB re-hash per job
            (d / ".sha256-ok.json").write_text('{"half')
            fashion.fetch(d, [item], reserve=0, client=c)  # broken ledger: re-hash, no crash
            self.assertEqual(len(seen), 1)
            (d / "w/model.bin").write_bytes(data[::-1])  # same size, new content and mtime
            with self.assertRaises(RuntimeError):
                fashion.fetch(d, [item], reserve=0, client=httpx.Client(transport=httpx.MockTransport(
                    lambda req: httpx.Response(200, content=b"x" * len(data)))))
            bad = dict(item, path="w/other.bin", sha256="0" * 64)
            with self.assertRaises(RuntimeError):
                fashion.fetch(d, [bad], reserve=0, client=c)
            self.assertFalse((d / "w/other.bin").exists())

    def test_fetch_downloads_files_at_once(self):
        blobs = {f"w/{n}.bin": str(n).encode() * (2000 + n) for n in range(2)}
        items = [dict(repo="r/m", rev="a" * 40, path=k, size=len(v), sha256=hashlib.sha256(v).hexdigest())
                 for k, v in blobs.items()]
        both = threading.Barrier(2, timeout=5)  # breaks unless two requests are open together

        def serve(req):
            both.wait()
            return httpx.Response(200, content=blobs[req.url.path.split("/resolve/" + "a" * 40 + "/")[1]])

        with tempfile.TemporaryDirectory() as tmp, httpx.Client(transport=httpx.MockTransport(serve)) as c, \
                patch.object(fashion, "FETCH_THREADS", 2):
            d = Path(tmp)
            fashion.fetch(d, items, reserve=0, client=c)
            self.assertEqual({k: (d / k).read_bytes() for k in blobs}, blobs)
            self.assertEqual(len(json.loads((d / ".sha256-ok.json").read_text())), 2)

    def test_progress_from_model_logs(self):
        for line, want in [
            ("3%|▎         | 1/30 [00:05<02:30,  5.19s/it]", 3), ("100%|██| 30/30 [02:30<00:00]", 99),
            ("41 s | HighNoise 3 / 14 std 0.98 | peak VRAM 20.1 GiB", 21), ("9 s | Phục hồi 7 / 14", 50),
            ("WearAct · 13 / 72 khung", 18), ("Loading checkpoint shards:  50%|██ | 2/4 [00:01<00:01]", None),
            ("Loading pipeline components...:  40%|██ | 2/5 [00:01<00:01]", None), ("UMT5 ready", None),
        ]:
            step = fashion.STEP.search(line)
            self.assertEqual(step and fashion.percent(*filter(None, step.groups())), want, line)
        seen = []
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", FASHION_PYTHON=sys.executable):
            fashion.worker(Path(tmp), "print('WearAct · 5 / 20 khung')", {}, {}, lambda s, **k: seen.append(k["progress"]))
        self.assertEqual(seen, [None, 25])  # a new model starts without the download's percentage

    def test_worker_time_limit_frees_the_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            start = time.monotonic()
            with self.assertRaises(RuntimeError) as err:
                fashion.worker(Path(tmp), "import time\nprint('start', flush=True)\ntime.sleep(30)", {}, {},
                               lambda *a, **k: None, python=sys.executable, limit=0.5)
            self.assertLess(time.monotonic() - start, 10)
            self.assertIn("quá", str(err.exception))

    def test_worker_streams_log_and_detects_oom(self):
        lines = []
        report = lambda status, **f: lines.append(f["log"])
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            ok = "print('HighNoise 1 /', STEPS)\nprint('done', OUT)\n"
            fashion.worker(d, ok, dict(STEPS=14, OUT="x.mp4"), {}, report, python=sys.executable)
            self.assertIn("HighNoise 1 / 14", lines)
            self.assertTrue((d / "worker.log").read_text().startswith("HighNoise"))
            with self.assertRaises(state.OutOfMemory):
                fashion.worker(d, "raise SystemExit('CUDA out of memory')", {}, {}, report,
                               python=sys.executable)
            with self.assertRaises(RuntimeError):
                fashion.worker(d, "raise SystemExit(3)", {}, {}, report, python=sys.executable)


if __name__ == "__main__":
    unittest.main()
