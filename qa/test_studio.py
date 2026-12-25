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

    def open_tryon(self):
        self.p.goto(self.url)
        self.p.get_by_role("navigation").get_by_text("VACE", exact=True).click()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_next_export_with_fastapi(self):
        self.open_tryon()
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
        expect(self.p.locator(".block")).to_have_count(5)
        self.p.get_by_role("navigation").get_by_text("VACE", exact=True).click()
        expect(self.p.locator(".t-slider select")).to_have_value("9")

    def png(self, color="pink"):
        return subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
            f"color={color}:s=96x160", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-",
        ])

    def pick(self, label, *names):
        self.p.locator(f'input[aria-label="{label}"]').set_input_files([
            {"name": n, "mimeType": "image/png", "buffer": self.png()} for n in names
        ])

    def test_layout_fits_and_inputs_are_checked(self):
        page = self.p
        # post_data_buffer is None for multipart blobs, so record FormData in the page.
        page.add_init_script("""{const f = window.fetch; window.fetch = (u, o) => {
          if (o?.body instanceof FormData) window.__sent = o.body.getAll('product').map(x => x.name);
          return f(u, o); }}""")
        for width, height in ((390, 844), (1440, 900)):
            page.set_viewport_size({"width": width, "height": height})
            self.open_tryon()
            run = page.get_by_role("button", name="Kiểm tra trên CPU")
            expect(run).to_be_in_viewport()
            self.assertLessEqual(
                page.evaluate("document.documentElement.scrollWidth"), width,
                f"tràn ngang ở {width} px",
            )
        status = page.get_by_role("status")
        page.locator('input[aria-label="Tải product"]').set_input_files(
            {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"x"}
        )
        expect(status).to_contain_text("Chọn ảnh JPG, PNG, WebP")
        self.pick("Thêm trang phục", *[f"{i}.png" for i in range(8)])
        expect(page.locator(".t-label small")).to_have_text("8/8")
        expect(page.get_by_role("button", name="Add Item")).to_be_disabled()
        self.pick("Thêm trang phục", "9.png")
        expect(status).to_contain_text("Tối đa 8 ảnh")
        expect(page.locator(".t-label small")).to_have_text("8/8")
        self.pick("Tải video", "person.png")
        page.get_by_title("Chọn 3.png").click()
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as sent:
            page.get_by_role("button", name="Kiểm tra trên CPU").click()
        self.assertEqual(sent.value.status, 202)
        self.assertEqual(page.evaluate("window.__sent"), ["3.png"])

    def test_tab_switch_keeps_form(self):
        page = self.p
        self.open_tryon()
        self.pick("Thêm trang phục", "a.png", "b.png")
        page.get_by_title("Chọn b.png").click()
        page.locator(".t-slider select").select_option("9")
        page.get_by_label("Prompt", exact=True).fill("Váy lụa hồng, giữ nếp gấp")
        page.get_by_role("button", name="Thông số & vùng sửa").click()
        page.get_by_label("Seed", exact=True).fill("1234")
        nav = page.get_by_role("navigation")
        nav.get_by_text("Workflow", exact=True).click()
        expect(page.locator(".block")).not_to_have_count(0)
        nav.get_by_text("VACE", exact=True).click()
        expect(page.locator(".t-slider select")).to_have_value("9")
        expect(page.get_by_label("Prompt", exact=True)).to_have_value("Váy lụa hồng, giữ nếp gấp")
        if not page.get_by_label("Seed", exact=True).is_visible():
            page.get_by_role("button", name="Thông số & vùng sửa").click()
        expect(page.get_by_label("Seed", exact=True)).to_have_value("1234")
        expect(page.locator(".t-gallery .picked")).to_have_attribute("title", "Chọn b.png")

    def test_workflow_background_node(self):
        page = self.p
        page.add_init_script("""
          const send = window.fetch;
          window.fetch = (u, o) => {
            if (o?.body instanceof FormData) window.__sent = [...o.body.keys()];
            return send(u, o);
          };""")
        page.goto(self.url)
        page.get_by_role("navigation").get_by_text("Workflow", exact=True).click()
        page.get_by_label("Model", exact=True).select_option("1.3B")
        bg = page.locator(".n-background")
        expect(bg).to_be_visible()
        for label, name in [("Video gốc", "person.png"), ("Ảnh sản phẩm", "dress.png"), ("Ảnh nền", "beach.png")]:
            self.pick(label, name)
        run = page.get_by_title("Ctrl / Cmd + Enter")
        page.locator('.react-flow__edge[data-id="background-tryon-background"]').focus()
        page.keyboard.press("Enter")
        page.keyboard.press("Delete")
        expect(page.locator(".react-flow__edge")).to_have_count(3)
        run.click()
        expect(page.get_by_role("status")).to_contain_text("node rời")
        bg.locator(".react-flow__handle.source").drag_to(
            page.locator('.n-tryon .react-flow__handle[data-handleid="background"]'))
        expect(page.locator(".react-flow__edge")).to_have_count(4)
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as sent:
            run.click()
        self.assertEqual(sent.value.status, 202, sent.value.text())
        self.assertIn("background", page.evaluate("window.__sent"))

    def test_workflow_composer_sends_full_graph(self):
        page = self.p
        page.add_init_script("""
          // A graph saved before the cards, without a clip node.
          if (!localStorage['fashion.v1']) localStorage['fashion.v1'] = JSON.stringify({version: 1,
            nodes: ['video','product','zone','tryon','export'],
            edges: [['video','tryon','video'],['product','tryon','product'],['zone','tryon','mask'],['tryon','export','video']],
            settings: {model:'1.3B',seed:42,frames:17,size:'compact',steps:20,start:5,roi:[24,18,76,83],prompt:''},
            layout: {video: {x: 9000, y: 9000}}});
          const send = window.fetch;
          window.fetch = (u, o) => {
            if (o?.body instanceof FormData) window.__graph = JSON.parse(o.body.get('graph'));
            return send(u, o);
          };""")
        page.goto(self.url)
        page.get_by_role("navigation").get_by_text("Workflow", exact=True).click()
        page.get_by_label("Model", exact=True).select_option("1.3B")
        expect(page.locator(".block")).to_have_count(5)
        expect(page.locator(".react-flow__edge")).to_have_count(4)
        self.pick("Video gốc", "person.png")
        self.pick("Ảnh sản phẩm", "dress.png")
        card = page.locator(".composer")
        expect(card.locator(".refs img")).to_have_count(2)
        card.get_by_label("Prompt").fill("Váy lụa hồng")
        card.get_by_label("Số khung hình").select_option("9")
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as sent:
            card.get_by_role("button", name="Kiểm tra").click()
        self.assertEqual(sent.value.status, 202, sent.value.text())
        graph = page.evaluate("window.__graph")
        self.assertEqual(sorted(graph["nodes"]),
                         ["clip", "export", "product", "text", "tryon", "video", "zone"])
        self.assertEqual(graph["settings"]["prompt"], "Váy lụa hồng")
        self.assertEqual((graph["settings"]["frames"], graph["settings"]["start"]), (9, 0))
        expect(page.locator(".n-tryon .output video")).to_be_visible(timeout=25000)
        # Deleting the card takes its inner steps along; undo brings all of it back.
        page.locator(".n-tryon .nodeLabel").click()
        page.keyboard.press("Delete")
        expect(page.locator(".block")).to_have_count(4)
        page.get_by_title("Hoàn tác thao tác với node").click()
        expect(page.locator(".block")).to_have_count(5)
        expect(page.locator(".react-flow__edge")).to_have_count(4)

    def open_photos(self):
        """The photos → video flow, recording every form the page sends."""
        page = self.p
        page.add_init_script("""
          const send = window.fetch; window.__sent = [];
          window.fetch = (u, o) => {
            if (o?.body instanceof FormData)
              window.__sent.push([u, [...o.body.entries()].map(([k, v]) => [k, v.name || v])]);
            return send(u, o);
          };""")
        page.goto(self.url)
        return page.get_by_title("Ctrl / Cmd + Enter")

    def photo(self, label, name):
        big = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=300x450",
            "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-"])
        self.p.locator(f'input[aria-label="{label}"]').set_input_files(
            {"name": name, "mimeType": "image/png", "buffer": big})

    def test_workflow_any_images_to_video(self):
        page = self.p
        run = self.open_photos()
        toast, prompt = page.locator(".toast"), page.get_by_label("Prompt", exact=True)
        run.click()
        expect(toast).to_contain_text("ít nhất 1 ảnh")
        self.photo("Ảnh 1", "an.png")
        # Numbers follow the order of picking, whichever card is used.
        self.photo("Ảnh 4", "x.png")
        expect(page.locator(".n-background .nodeLabel")).to_contain_text("Ảnh 2")
        self.photo("Ảnh 2", "binh.png")
        self.photo("Ảnh 3", "beach.png")
        page.get_by_role("button", name="Thêm ảnh", exact=True).click()
        expect(page.locator(".block")).to_have_count(6)
        expect(page.locator(".refs img")).to_have_count(3)
        run.click()
        expect(toast).to_contain_text("Nhập prompt")
        prompt.fill("Người ở ảnh 1 và ảnh 4 đi dạo")
        run.click()
        expect(toast).to_contain_text("mới có 3 ảnh")
        self.assertEqual(page.evaluate("window.__sent"), [])

        text = "Người ở ảnh 1 và ảnh 2 đi dạo trên bãi biển ảnh 3"
        prompt.fill(text)
        page.locator(".editor").get_by_label("Thời lượng").select_option("2")
        page.get_by_label("FPS").select_option("24")
        run.click()  # one click goes all the way to the video
        video = page.locator(".n-tryon .output video")
        expect(video).to_be_visible(timeout=30000)
        (look_url, look), (_, clip) = page.evaluate("window.__sent")
        self.assertEqual(look_url, "/api/looks")
        self.assertEqual(json.loads(look[0][1])["prompt"], text)
        self.assertEqual(look[1:], [["images", "an.png"], ["images", "binh.png"], ["images", "beach.png"]])
        cfg = json.loads(clip[0][1])
        self.assertEqual((cfg["motion"], cfg["seconds"], cfg["fps"], cfg["profile"]), (text, 2, 24, "test"))
        first = video.get_attribute("src")

        # Only the motion changes: a new clip from the same picture.
        page.locator(".editor").get_by_label("Chuyển động").fill("Vẫy tay")
        expect(page.locator(".n-tryon")).to_contain_text("của cấu hình trước")
        run.click()
        expect(video).not_to_have_attribute("src", first, timeout=30000)
        sent = page.evaluate("window.__sent")
        self.assertEqual(len(sent), 3)
        self.assertIn("/clips", sent[2][0])
        page.locator(".editor").get_by_label("Chuyển động").fill("")

        # A correction stops for approval, and the earlier version stays reachable.
        kept = video.get_attribute("src")
        page.get_by_label("Muốn sửa gì?").fill("Đổi nền sang buổi tối")
        page.get_by_role("button", name="Sửa ảnh").click()
        approve = page.get_by_role("button", name="Duyệt & tạo video")
        expect(approve).to_be_visible(timeout=20000)
        expect(video).to_have_count(0)
        page.wait_for_timeout(1000)
        self.assertEqual(len(page.evaluate("window.__sent")), 4)
        page.get_by_role("button", name="Quay lại bản trước").click()
        expect(video).to_have_attribute("src", kept)
        page.get_by_label("Muốn sửa gì?").fill("Đổi nền sang buổi tối")
        page.get_by_role("button", name="Sửa ảnh").click()
        approve.click(timeout=20000)
        expect(video).to_be_visible(timeout=30000)
        sent = page.evaluate("window.__sent")
        self.assertEqual(len(sent), 6)
        self.assertIn("/edits", sent[4][0])
        self.assertEqual(json.loads(sent[5][1][0][1])["motion"], text + ". Đổi nền sang buổi tối")

        # Another take keeps every earlier version within reach.
        old = video.get_attribute("src")
        run.click()
        expect(run).to_have_text("Tạo bản khác", timeout=30000)
        new = video.get_attribute("src")
        self.assertNotEqual(old, new)
        page.get_by_role("button", name="Quay lại bản trước").click()
        expect(video).to_have_attribute("src", old)
        expect(run).to_have_text("Tạo bản khác")
        for _ in range(3):  # two older versions, then round to the newest
            page.get_by_role("button", name="Quay lại bản trước").click()
        expect(video).to_have_attribute("src", new)

        # The result survives a reload and does not leak into the other tab.
        shown = video.get_attribute("src")
        page.reload()
        expect(video).to_have_attribute("src", shown)
        expect(page.get_by_label("FPS")).to_have_value("24")
        page.get_by_role("navigation").get_by_text("VACE", exact=True).click()
        expect(page.locator(".t-right footer")).not_to_contain_text("Clip kiểm tra")

    def fake_photos(self, look, lose=lambda route: None):
        """Fake API: look() gives the look record, clip requests are recorded, lose() handles unanswered ones."""
        clips, page = [], self.p
        self.lost = getattr(self, "lost", 1)

        def clip(route):
            clips.append(route.request.headers["x-request-id"])
            if len(clips) <= self.lost:
                return lose(route)
            route.fulfill(status=202, json={"id": "c"})

        page.route("**/api/looks", lambda r: r.fulfill(status=202, json={"id": "l"}))
        page.route("**/api/looks/l/clips", clip)
        page.route("**/api/jobs/l", lambda r: look(r))
        page.route("**/api/jobs/l/image", lambda r: r.fulfill(status=200, content_type="image/png", body=self.png()))
        page.route("**/api/jobs/c", lambda r: r.fulfill(json={"id": "c", "status": "done", "ai": True}))
        page.route("**/api/jobs/c/video", lambda r: r.fulfill(status=200, content_type="video/mp4", body=b""))
        run = self.open_photos()
        self.photo("Ảnh 1", "an.png")
        page.get_by_label("Prompt", exact=True).fill("Tạo ảnh 2 người đi dạo")  # two people, not image 2
        run.click()
        return clips

    def test_workflow_reload_never_starts_a_second_clip(self):
        page, state = self.p, {"look": "rendering"}

        def look(route):
            if state["look"] == "down":
                return route.fulfill(status=500, body="")
            route.fulfill(json={"id": "l", "status": state["look"], "ai": True})

        clips = self.fake_photos(look)
        run = page.get_by_title("Ctrl / Cmd + Enter")
        expect(run).to_have_text("1/2 Ghép ảnh")
        state["look"] = "down"
        expect(page.locator(".toast")).to_contain_text("Mất kết nối", timeout=5000)
        page.reload()  # the tab is reopened while Qwen still runs
        state["look"] = "done"
        expect(run).to_have_text("2/2 Tạo video", timeout=8000)
        page.wait_for_timeout(300)
        page.reload()  # and again before the clip request got its answer
        expect(page.locator(".n-tryon .output video")).to_be_visible(timeout=8000)
        self.assertEqual(len(clips), 2)
        self.assertEqual(clips[0], clips[1])  # same request id, so the API runs it once

    def test_workflow_retry_after_lost_answers_keeps_request_id(self):
        self.lost = 3  # every automatic resend fails
        clips = self.fake_photos(lambda r: r.fulfill(json={"id": "l", "status": "done", "ai": True}),
                                 lose=lambda route: route.abort())
        approve = self.p.get_by_role("button", name="Duyệt & tạo video")
        approve.click(timeout=15000)
        expect(self.p.locator(".n-tryon .output video")).to_be_visible(timeout=8000)
        self.assertEqual((len(clips), len(set(clips))), (4, 1))
        self.p.locator(".editor").get_by_label("Chuyển động").fill("Vẫy tay")
        self.p.get_by_title("Ctrl / Cmd + Enter").click()
        expect(self.p.locator(".n-tryon .output video")).to_be_visible(timeout=8000)
        self.assertEqual((len(clips), len(set(clips))), (5, 2))  # new settings are a new clip

    def test_workflow_failed_picture_makes_no_video(self):
        clips = self.fake_photos(lambda r: r.fulfill(json={"id": "l", "status": "failed", "error": "GPU thiếu VRAM."}))
        expect(self.p.locator(".n-tryon")).to_contain_text("GPU thiếu VRAM.")
        expect(self.p.get_by_title("Ctrl / Cmd + Enter")).to_have_text("Tạo video")
        self.assertEqual(clips, [])

    def test_look_to_video_flow(self):
        page = self.p
        page.goto(self.url)
        page.get_by_role("navigation").get_by_text("Ảnh → Video", exact=True).click()
        photo = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=300x450",
            "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-",
        ])
        for label in ("Ảnh người mẫu", "Ảnh trang phục"):
            page.get_by_label(label, exact=True).set_input_files(
                {"name": label + ".png", "mimeType": "image/png", "buffer": photo})
        video_button = page.get_by_role("button", name="Tạo video")
        expect(video_button).to_be_disabled()
        page.get_by_role("button", name="Tạo ảnh thử đồ").click()
        look = page.get_by_role("img", name="Ảnh thử đồ")
        expect(look).to_be_visible(timeout=20000)
        expect(page.locator(".lv:visible")).to_contain_text("Mô phỏng CPU")
        page.get_by_role("button", name="Duyệt ảnh").click()
        expect(video_button).to_be_enabled()
        # A new prompt makes the approved look stale.
        page.get_by_label("Prompt thay đồ").fill("Mặc váy lụa hồng")
        expect(look).to_have_count(0)
        expect(video_button).to_be_disabled()
        page.get_by_role("button", name="Tạo ảnh thử đồ").click()
        expect(look).to_be_visible(timeout=20000)
        page.get_by_role("button", name="Duyệt ảnh").click()
        page.get_by_label("Prompt chuyển động").fill("Xoay vai nhẹ")
        expect(video_button).to_be_enabled()
        video_button.click()
        expect(page.locator(".lv:visible video")).to_be_visible(timeout=30000)
        link = page.get_by_role("link", name="Tải MP4")
        self.assertRegex(link.get_attribute("href"), r"^/api/jobs/[0-9a-f]{32}/video$")

    def test_swap_clothes_on_a_video(self):
        page = self.p
        page.goto(self.url)
        nav = page.get_by_role("navigation")
        nav.get_by_text("Thay đồ", exact=True).click()
        go = page.locator(".lv:visible").get_by_role("button", name="Thay đồ", exact=True)
        go.click()
        expect(page.get_by_role("alert").filter(has_text="Chọn video")).to_be_visible()
        with tempfile.TemporaryDirectory() as tmp:
            walk, shirt = Path(tmp) / "walk.mp4", Path(tmp) / "shirt.png"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:r=30:d=2",
                            "-pix_fmt", "yuv420p", str(walk)], check=True)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=pink:s=300x450",
                            "-frames:v", "1", str(shirt)], check=True)
            page.get_by_label("Video người mẫu", exact=True).set_input_files(walk)
            page.get_by_label("Áo", exact=True).set_input_files(shirt)
            page.get_by_label("Quần hoặc chân váy", exact=True).set_input_files(shirt)
            page.get_by_role("button", name="Bỏ ảnh Quần hoặc chân váy").click()
            expect(page.get_by_alt_text("Quần hoặc chân váy đã chọn", exact=True)).to_have_count(0)
            expect(page.get_by_alt_text("Áo đã chọn", exact=True)).to_be_visible()
            page.get_by_label("Cả bộ hoặc váy liền", exact=True).set_input_files(shirt)
            expect(page.get_by_alt_text("Áo đã chọn", exact=True)).to_have_count(0)  # an outfit replaces the top
            go.click()
            link = page.get_by_role("link", name="Tải MP4")
            expect(link).to_be_visible(timeout=30000)
        href = link.get_attribute("href")
        page.reload()  # a finished run is still there after a reload
        nav.get_by_text("Thay đồ", exact=True).click()
        expect(link).to_have_attribute("href", href)

    def test_jobs_go_on_in_the_background(self):
        page, key = self.p, "a" * 32
        record = {"id": key, "status": "rendering", "log": "Qwen", "progress": 42}
        page.route("**/api/looks", lambda r: r.fulfill(status=202, json={"id": key}))
        page.route(f"**/api/jobs/{key}", lambda r: r.fulfill(json=record))
        page.route(f"**/api/jobs/{key}/image", lambda r: r.fulfill(status=404))
        page.goto(self.url)
        nav = page.get_by_role("navigation")
        tab = lambda name: nav.get_by_role("button", name=name)
        tab("Ảnh → Video").click()
        photo = subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=300x450",
            "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-"])
        for label in ("Ảnh người mẫu", "Ảnh trang phục"):
            page.get_by_label(label, exact=True).set_input_files(
                {"name": label + ".png", "mimeType": "image/png", "buffer": photo})
        page.get_by_role("button", name="Tạo ảnh thử đồ").click()
        bar = page.get_by_role("progressbar", name="Tiến trình")
        expect(bar).to_have_attribute("value", "42")
        expect(page.locator(".progress:visible")).to_contain_text("42%")
        tab("Kế hoạch").click()
        expect(nav.get_by_role("img", name="Đang chạy")).to_be_visible()
        tab("Ảnh → Video").click()  # progress and picked files are still there
        expect(bar).to_be_visible()
        expect(page.get_by_alt_text("Ảnh người mẫu đã chọn")).to_be_visible()
        page.reload()  # and progress survives a reload
        expect(nav.get_by_role("img", name="Đang chạy")).to_be_visible()
        record.update(status="done", ai=True)
        expect(nav.get_by_role("img", name="Có kết quả mới")).to_be_visible()
        tab("Ảnh → Video").click()
        expect(nav.get_by_role("img")).to_have_count(0)
        expect(page.get_by_role("button", name="Duyệt ảnh")).to_be_visible()

    def test_home_opens_workflow(self):
        page = self.p
        page.route("**/api/info", lambda r: r.fulfill(json={"engine": "fashion", "ffmpeg": True}))
        page.goto(self.url)
        expect(page.get_by_role("navigation").get_by_text("Workflow", exact=True)).to_have_class("active")
        expect(page.locator(".appbar .badge")).to_contain_text("Qwen → Wan")
        expect(page.locator(".n-tryon")).to_be_visible()

    def ready(self):
        self.open_tryon()
        self.pick("Tải video", "person.png")
        self.pick("Tải product", "dress.png")
        return self.p.get_by_role("button", name="Kiểm tra trên CPU")

    def fake_job(self, record):
        self.p.route("**/api/jobs", lambda r: r.fulfill(status=202, json={"id": "fake"}))
        self.p.route("**/api/jobs/fake", lambda r: r.fulfill(json={"id": "fake", **record}))
        self.p.route("**/api/jobs/fake/video", lambda r: r.fulfill(
            status=200, content_type="video/mp4", body=b""))

    def test_resend_after_network_drop_reuses_request_id(self):
        page = self.p
        run = self.ready()
        seen = []

        def drop_first(route):
            seen.append(route.request.headers.get("x-request-id"))
            route.abort() if len(seen) == 1 else route.continue_()

        page.route("**/api/jobs", drop_first)
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as sent:
            run.click()
        self.assertEqual(sent.value.status, 202)
        self.assertEqual(len(seen), 2)
        self.assertTrue(seen[0])
        self.assertEqual(seen[0], seen[1])
        expect(page.locator(".t-right footer")).to_contain_text("Clip kiểm tra", timeout=25000)

    def test_states_missing_input(self):
        page = self.p
        self.open_tryon()
        posts = []
        page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
        page.get_by_role("button", name="Kiểm tra trên CPU").click()
        expect(page.get_by_role("status")).to_contain_text("Hãy chọn")
        self.assertEqual(posts, [])

    def test_states_sending_locks_button(self):
        page = self.p
        run = self.ready()
        page.route("**/api/jobs", lambda r: None)  # hold the upload open
        posts = []
        page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
        run.click()
        locked = page.locator(".t-run > button:not(.t-icon)")
        expect(locked).to_be_disabled()
        expect(locked).to_have_text("Đang tải tệp")
        expect(page.locator(".t-status")).to_have_class("t-status running")
        locked.click(force=True)
        self.assertEqual(len(posts), 1)

    def test_states_busy_409_by_keyboard(self):
        page = self.p
        run = self.ready()
        page.route("**/api/jobs", lambda r: r.fulfill(
            status=409, json={"detail": "Máy đang chạy một tác vụ khác."}))
        run.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("status")).to_contain_text("Máy đang chạy một tác vụ khác.")
        expect(run).to_be_enabled()
        expect(page.locator(".t-right footer")).not_to_contain_text("Kết quả AI")

    def test_states_gpu_failure(self):
        page = self.p
        run = self.ready()
        self.fake_job({"status": "failed", "ai": True, "error": "CUDA out of memory"})
        run.click()
        expect(page.locator(".t-status")).to_have_text("Error")
        expect(page.get_by_role("status")).to_contain_text("CUDA out of memory")
        expect(page.locator(".t-right footer")).not_to_contain_text("Kết quả AI")
        expect(run).to_be_enabled()

    def test_states_cpu_result_is_not_ai(self):
        page = self.p
        run = self.ready()
        self.fake_job({"status": "done", "ai": False})
        run.click()
        footer = page.locator(".t-right footer")
        expect(footer).to_contain_text("Clip kiểm tra · chưa thay đồ")
        expect(footer).not_to_contain_text("Kết quả AI")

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
