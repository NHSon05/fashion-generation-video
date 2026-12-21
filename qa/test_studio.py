"""Test the actual frontend export and a temporary CPU-only FastAPI server."""
import base64
import csv
import io
import json
import socket
import sys
import time
import urllib.request
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def clip(mask):
    pattern = "color=black:s=96x160:r=16:d=1.0625"
    if mask:
        pattern += ",drawbox=x=12:y=20:w=66:h=112:color=white:t=fill"
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "fixture.webm"
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", pattern,
            "-c:v", "libvpx-vp9", str(dest),
        ], check=True)
        raw = dest.read_bytes()
    return "data:video/webm;base64," + base64.b64encode(raw).decode()


class StudioUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.demo = json.dumps({"video": clip(False), "matte": clip(True)})
        env = dict(os.environ, STUDIO_DATA=cls.tmp.name)
        env.pop("COMFY_ROOT", None)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cls.url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "gpu.app:app", "--host", "127.0.0.1",
             "--port", str(port), "--log-level", "warning"], cwd=ROOT, env=env,
        )
        cls.addClassCleanup(server.wait, 10)
        cls.addClassCleanup(server.terminate)
        for _ in range(100):
            try:
                with urllib.request.urlopen(cls.url + "/api/info", timeout=1) as res:
                    if json.load(res)["engine"] == "check":
                        break
            except OSError:
                pass
            if server.poll() is not None:
                raise RuntimeError("Test API stopped before startup")
            time.sleep(0.1)
        else:
            raise RuntimeError("CPU test API did not start")
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.p = self.browser.new_page()
        self.addCleanup(self.p.context.close)
        self.p.set_default_timeout(10000)
        self.errors = []
        self.p.on("pageerror", lambda err: self.errors.append(str(err)))

    def open_demo(self):
        self.p.add_init_script("window.__fashionDemo = " + self.demo)
        self.p.goto(self.url)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_next_export_with_fastapi(self):
        self.p.goto(self.url)
        page = self.p
        expect(page.locator('script[src*="/_next/static/"]').first).to_be_attached()
        expect(page.locator("html")).to_have_attribute("lang", "vi")
        expect(page.locator(".appbar .badge")).to_contain_text("CPU")
        fixture = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
            "color=pink:s=96x160", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-",
        ])
        for key in ("video", "product"):
            page.locator(f'input[aria-label="Tải {key}"]').set_input_files(
                {"name": key + ".png", "mimeType": "image/png", "buffer": fixture}
            )
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as submitted:
            page.get_by_role("button", name="Kiểm tra trên CPU").click()
        self.assertEqual(submitted.value.status, 202)
        job_id = submitted.value.json()["id"]
        expect(page.locator(".t-right footer")).to_contain_text("Clip kiểm tra", timeout=25000)
        record = page.request.get(f"{self.url}/api/jobs/{job_id}").json()
        self.assertIs(record["ai"], False)
        self.assertEqual(record["status"], "done")
        video = page.request.get(f"{self.url}/api/jobs/{job_id}/video")
        self.assertEqual(video.headers["content-type"], "video/mp4")
        self.assertIn(b"ftyp", video.body()[:32])

    def test_mask_frame(self):
        self.open_demo()
        page = self.p
        page.get_by_role("button", name="Soi mask", exact=True).click()
        canvas = page.locator("canvas[aria-label='Vùng thay đồ']")
        expect(canvas).to_be_visible()
        page.wait_for_function("""() => {
          const c = document.querySelector('canvas[aria-label="Vùng thay đồ"]');
          const pixel = (x,y)=>c.getContext('2d').getImageData(x,y,1,1).data[1];
          return pixel(c.width/2,c.height/2) > 75 && pixel(1,1) < 15;
        }""")
        slider = page.get_by_role("slider", name="Khung hình mask")
        slider.focus()
        slider.press("End")
        expect(canvas).to_have_attribute("data-frame", "17")
        page.get_by_role("button", name="Đóng lớp mask").click()
        expect(canvas).to_have_count(0)
        expect(page.locator(".t-stage video")).to_be_visible()

    def test_workflow_keeps_duration(self):
        self.open_demo()
        self.p.locator(".t-slider select").select_option("9")
        self.p.get_by_role("navigation").get_by_text("Workflow", exact=True).click()
        expect(self.p.locator(".block")).to_have_count(7)
        self.p.get_by_role("navigation").get_by_text("Thay đồ", exact=True).click()
        expect(self.p.locator(".t-slider select")).to_have_value("9")

    def test_plan(self):
        self.open_demo()
        self.p.get_by_role("navigation").get_by_text("Kế hoạch", exact=True).click()
        f = self.p.frame_locator(".planFrame")
        expect(f.locator("[data-sprint]")).to_have_count(5)
        box = f.locator('input[type=checkbox]').first
        box.check()
        self.p.reload()
        self.p.get_by_role("navigation").get_by_text("Kế hoạch", exact=True).click()
        expect(box).to_be_checked()
        with self.p.expect_download() as dl:
            f.get_by_role("button", name="Xuất CSV").click()
        rows = list(csv.DictReader(io.StringIO(dl.value.path().read_text(encoding="utf-8-sig"))))
        self.assertEqual(len(rows), 20)
        self.assertEqual(len(set(r["ID"] for r in rows)), 20)
        for row in rows:
            self.assertTrue(all(row[k] for k in ["Red", "Green", "Refactor", "Nghiệm thu"]))


if __name__ == "__main__":
    unittest.main()
