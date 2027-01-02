"""Test the actual frontend export and a temporary CPU-only FastAPI server."""
import base64
import json
import re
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
        """Workflow with the VACE model, the only mode the CPU test engine really runs."""
        self.p.goto(self.url)
        self.mode("Thay đồ")
        self.config("Model").select_option("1.3B")
        self.p.keyboard.press("Escape")
        return self.p.locator(".composer").get_by_role("button", name="Kiểm tra")

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_next_export_with_fastapi(self):
        run = self.open_tryon()
        page = self.p
        expect(page.locator('script[src*="/_next/static/"]').first).to_be_attached()
        expect(page.locator("html")).to_have_attribute("lang", "vi")
        expect(page.locator(".appbar .badge")).to_contain_text("CPU")
        self.pick("Video gốc", "person.png")
        self.pick("Ảnh sản phẩm", "dress.png")
        with page.expect_response(lambda r: r.url.endswith("/api/jobs")) as submitted:
            run.click()
        self.assertEqual(submitted.value.status, 202)
        job_id = submitted.value.json()["id"]
        expect(page.locator(".n-tryon")).to_contain_text("Tải clip kiểm tra", timeout=25000)
        record = page.request.get(f"{self.url}/api/jobs/{job_id}").json()
        self.assertIs(record["ai"], False)
        self.assertEqual(record["status"], "done")
        video = page.request.get(f"{self.url}/api/jobs/{job_id}/video")
        self.assertEqual(video.headers["content-type"], "video/mp4")
        self.assertIn(b"ftyp", video.body()[:32])

    def png(self, color="pink"):
        return subprocess.check_output([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
            f"color={color}:s=96x160", "-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-",
        ])

    def pick(self, label, *names):
        self.p.locator(f'input[aria-label="{label}"]').set_input_files([
            {"name": n, "mimeType": "image/png", "buffer": self.png()} for n in names
        ])

    def test_layout_fits(self):
        for width, height in ((390, 844), (1440, 900)):
            self.p.set_viewport_size({"width": width, "height": height})
            expect(self.open_tryon()).to_be_in_viewport()
            self.assertLessEqual(
                self.p.evaluate("document.documentElement.scrollWidth"), width,
                f"tràn ngang ở {width} px",
            )

    def test_tab_switch_keeps_form(self):
        page = self.p
        self.open_tryon()
        self.pick("Ảnh sản phẩm", "b.png")
        page.locator(".composer").get_by_label("Prompt").fill("Váy lụa hồng, giữ nếp gấp")
        self.config("Số khung hình").select_option("9")
        self.config("seed").fill("1234")
        nav = page.get_by_role("navigation")
        expect(nav.get_by_role("button")).to_have_text(["Workflow", "Ảnh → Video", "Hướng dẫn"])
        nav.get_by_text("Hướng dẫn", exact=True).click()
        nav.get_by_text("Workflow", exact=True).click()
        expect(page.locator(".composer").get_by_label("Prompt")).to_have_value("Váy lụa hồng, giữ nếp gấp")
        expect(self.config("Số khung hình")).to_have_value("9")
        expect(self.config("seed")).to_have_value("1234")
        expect(page.locator(".n-product .tag")).to_contain_text("b.png")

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
        self.mode("Thay đồ")
        self.config("Model").select_option("1.3B")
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
        self.mode("Thay đồ")
        self.config("Model").select_option("1.3B")
        expect(page.locator(".block")).to_have_count(5)
        expect(page.locator(".react-flow__edge")).to_have_count(4)
        self.pick("Video gốc", "person.png")
        self.pick("Ảnh sản phẩm", "dress.png")
        card = page.locator(".composer")
        expect(card.locator(".refs img")).to_have_count(2)
        card.get_by_label("Prompt").fill("Váy lụa hồng")
        self.config("Số khung hình").select_option("9")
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

    def mode(self, name):
        self.p.get_by_title("Chế độ", exact=True).click()
        self.p.locator(".modes").get_by_role("button", name=name).click()
        expect(self.p.locator(".modes")).to_have_count(0)

    def config(self, label):
        """A field of the settings panel, which opens first when it is closed."""
        opener = self.p.get_by_title("Cấu hình", exact=True)
        if opener.get_attribute("aria-expanded") == "false":
            opener.click()
        return self.p.locator(".more").get_by_label(label, exact=True)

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
        page.locator(".canvas").click(button="right", position={"x": 20, "y": 20})
        page.get_by_role("menuitem", name="Thêm ảnh", exact=True).click()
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
        self.config("Thời lượng").select_option("2")
        self.config("FPS").select_option("24")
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

        # The result survives a reload.
        shown = video.get_attribute("src")
        page.reload()
        expect(video).to_have_attribute("src", shown)
        expect(self.config("FPS")).to_have_value("24")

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
        result = page.locator(".n-tryon")
        expect(result).to_contain_text("1/2 Ghép ảnh")
        state["look"] = "down"
        expect(page.locator(".toast")).to_contain_text("Mất kết nối", timeout=5000)
        page.reload()  # the tab is reopened while Qwen still runs
        state["look"] = "done"
        expect(result).to_contain_text("2/2 Tạo video", timeout=8000)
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

    def test_workflow_right_click_menu(self):
        page = self.p
        page.set_viewport_size({"width": 1440, "height": 900})
        self.open_photos()
        menu, item = page.get_by_role("menu"), lambda name: page.get_by_role("menuitem", name=name, exact=True)
        cards, wires = page.locator(".block"), page.locator(".react-flow__edge")
        expect(wires).not_to_have_count(0)
        cards_n, wires_n = cards.count(), wires.count()
        # Empty canvas: the new card lands under the pointer, already wired, and the view does not jump.
        view = page.locator(".react-flow__viewport")
        before = view.get_attribute("style")
        page.mouse.click(120, 700, button="right")
        expect(item("Thêm ảnh")).to_be_focused()  # one entry, not one per free image card
        expect(page.get_by_role("menuitem")).to_have_text(["Thêm ảnh", "Ảnh 1", "Ảnh 2", "Ảnh 3", "Ảnh 4", "Kết quả"])
        item("Thêm ảnh").click()
        expect(menu).to_have_count(0)
        expect(cards).to_have_count(cards_n + 1)
        expect(wires).to_have_count(wires_n + 1)
        self.assertEqual(view.get_attribute("style"), before)
        box = page.locator(".n-ref2").bounding_box()
        self.assertLess(abs(box["x"] - 120) + abs(box["y"] - 700), 12)
        # A card: unplug by keyboard, plug back in, delete, undo.
        name = page.locator(".n-product .nodeLabel")
        name.click(button="right")
        expect(item("Chọn tệp")).to_be_focused()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        expect(wires).to_have_count(wires_n)
        name.click(button="right")
        item("Nối vào kết quả").click()
        expect(wires).to_have_count(wires_n + 1)
        name.click(button="right")
        item("Xóa node").click()
        expect(cards).to_have_count(cards_n)
        page.get_by_title("Hoàn tác thao tác với node").click()
        expect(cards).to_have_count(cards_n + 1)
        page.locator(".n-tryon .nodeLabel").click(button="right")
        expect(page.get_by_role("menuitem")).to_have_text(["Tạo video", "Xóa node"])
        page.keyboard.press("Escape")
        # A wire.
        page.locator(".react-flow__edge[data-id^=product]").dispatch_event(
            "contextmenu", {"clientX": 600, "clientY": 300, "bubbles": True})
        item("Xóa dây").click()
        expect(wires).to_have_count(wires_n)
        # Low on the canvas it stays inside the window; Esc and a click outside close it.
        page.mouse.click(700, 866, button="right")
        expect(menu).to_be_in_viewport(ratio=1)
        page.keyboard.press("Escape")
        expect(menu).to_have_count(0)
        page.mouse.click(120, 130, button="right")
        expect(menu).to_be_visible()
        page.mouse.click(700, 115)
        expect(menu).to_have_count(0)
        # The prompt keeps the browser's own menu, for paste.
        page.locator(".composer").get_by_label("Prompt").click(button="right")
        expect(menu).to_have_count(0)

    def test_workflow_gemini_reads_images_only_when_asked(self):
        page, asked = self.p, []
        page.route("**/api/info", lambda r: r.fulfill(json={"engine": "check", "ffmpeg": True, "gemini": True}))

        def suggest(route):
            asked.append(route.request.post_data_buffer.count(b'name="images"'))
            if len(asked) == 1:
                return route.fulfill(status=502, json={"detail": "Gemini chưa đọc được ảnh."})
            route.fulfill(json={"prompt": "Người ở ảnh 1 mặc áo ở ảnh 2"})

        page.route("**/api/suggest", suggest)
        page.reload()
        self.open_photos()
        prompt, offer = page.get_by_label("Prompt", exact=True), page.locator(".offer")
        prompt.fill("")
        expect(offer).to_have_count(0)  # no image yet
        self.photo("Ảnh 1", "person.png")
        self.photo("Ảnh 2", "shirt.png")
        expect(offer).to_be_visible()
        self.mode("Thay đồ")  # WearAct works alone
        expect(offer).to_have_count(0)
        self.mode("Tạo video")
        page.wait_for_timeout(700)
        self.assertEqual(asked, [])  # adding images sends nothing
        offer.click()
        expect(page.get_by_text("Gemini chưa đọc được ảnh.").first).to_be_visible()
        prompt.press("Tab")
        expect(prompt).to_have_value("Người ở ảnh 1 mặc áo ở ảnh 2")
        self.assertEqual(asked, [2, 2])
        expect(offer).to_have_count(0)
        prompt.press("Tab")  # the prompt has words: Tab moves on
        expect(prompt).not_to_be_focused()

    def test_long_prompt_keeps_the_send_button_in_view(self):
        page = self.p
        page.set_viewport_size({"width": 1440, "height": 900})
        self.open_photos()
        page.wait_for_timeout(400)
        for label in ("Prompt", "Chuyển động"):
            page.get_by_label(label, exact=True).fill("Người ở ảnh 1 mặc áo len đỏ. " * 40)
        page.wait_for_timeout(200)
        send, canvas = page.locator(".send").bounding_box(), page.locator(".canvas").bounding_box()
        self.assertLessEqual(send["y"] + send["height"], canvas["y"] + canvas["height"])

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

    def test_workflow_new_clothes_on_a_video(self):
        page = self.p
        run = self.open_photos()
        toast, card = page.locator(".toast"), page.locator(".composer")
        source = page.locator(".n-source")
        prompt = page.get_by_label("Prompt", exact=True)
        prompt.fill("Đi dạo")
        expect(source).to_have_count(0)
        self.mode("Thay đồ")
        expect(source).to_be_visible()
        expect(self.config("Model")).to_have_value("swap")  # WearAct by default
        page.keyboard.press("Escape")
        expect(page.locator(".more")).to_have_count(0)
        expect(prompt).to_have_value("")  # each mode keeps its own prompt
        run.click()
        expect(toast).to_contain_text("video người mẫu")
        with tempfile.TemporaryDirectory() as tmp:
            walk = Path(tmp) / "walk.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=360x640:r=30:d=2",
                            "-pix_fmt", "yuv420p", str(walk)], check=True)
            page.locator('input[aria-label="Video người mẫu"]').set_input_files(walk)
            run.click()
            expect(toast).to_contain_text("ảnh trang phục")
            self.photo("Ảnh 1", "shirt.png")
            self.photo("Ảnh 3", "shoes.png")
            expect(card.locator(".refs video")).to_have_count(1)
            expect(card.locator(".refs small")).to_have_text(["Video", "1", "2"])
            prompt.fill("Mặc áo ảnh 3")
            run.click()
            expect(toast).to_contain_text("mới có 2 ảnh")
            # Only the images the prompt asks for go to the model; the others are dimmed.
            prompt.fill("chỉ mặc quần ở ảnh thứ 2")
            expect(card.locator(".refs .idle small")).to_have_text(["1"])
            expect(card.get_by_role("status")).to_contain_text("chỉ mặc Ảnh 2")
            prompt.fill("mặc áo ở ảnh 1 và 3 túi trước")  # three pockets, not image 3
            expect(card.get_by_role("status")).to_contain_text("chỉ mặc Ảnh 1")
            prompt.fill("bỏ ảnh 1 và 2")
            run.click()
            expect(toast).to_contain_text("bỏ hết ảnh")
            prompt.fill("Mặc áo ảnh 1, giày ảnh 2")
            self.config("Thời lượng").select_option("30")
            run.click()
            video = page.locator(".n-tryon .output video")
            expect(video).to_be_visible(timeout=30000)
            expect(run).to_have_text("Tạo bản khác")
            url, form = page.evaluate("window.__sent")[0]
            self.assertEqual(url, "/api/swaps")
            self.assertEqual(json.loads(form[0][1]), {"prompt": "Mặc áo ảnh 1, giày ảnh 2", "seed": 42, "seconds": 30})
            self.assertEqual(form[1:], [["video", "walk.mp4"], ["images", "shirt.png"], ["images", "shoes.png"]])
            expect(page.get_by_label("Muốn sửa gì?")).to_have_count(0)  # that is for pictures

            # The other mode keeps its prompt and cards, and never takes this result for its own.
            self.mode("Tạo video")
            expect(source).to_have_count(0)
            expect(prompt).to_have_value("Đi dạo")
            expect(run).to_have_text("Tạo video")
            expect(page.locator(".n-tryon")).to_contain_text("của cấu hình trước")
            first = video.get_attribute("src")
            run.click()
            expect(video).not_to_have_attribute("src", first, timeout=30000)
            page.get_by_role("button", name="Quay lại bản trước").click()
            expect(video).to_have_attribute("src", first)
            expect(prompt).to_have_value("Đi dạo")
        self.mode("Thay đồ")
        page.reload()  # mode, settings and the finished video survive a reload
        expect(video).to_have_attribute("src", first)
        expect(source).to_be_visible()
        expect(self.config("Thời lượng")).to_have_value("30")
        expect(prompt).to_have_value("Mặc áo ảnh 1, giày ảnh 2")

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
        tab("Hướng dẫn").click()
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

    def test_forgets_a_job_the_server_no_longer_has(self):
        page = self.p
        page.route("**/api/info", lambda r: r.fulfill(json={"engine": "comfy", "ffmpeg": True}))
        page.route("**/api/jobs/gone", lambda r: r.fulfill(status=404, json={"detail": "x"}))
        page.goto(self.url)
        page.evaluate("localStorage.setItem('fashion.job', 'gone')")
        with page.expect_response("**/api/jobs/gone"):
            page.reload()
        page.wait_for_function("localStorage.getItem('fashion.job') === null")
        expect(page.locator(".n-tryon")).to_contain_text("Chưa có kết quả")

    def test_home_opens_workflow(self):
        page = self.p
        page.route("**/api/info", lambda r: r.fulfill(json={"engine": "fashion", "ffmpeg": True}))
        page.goto(self.url)
        expect(page.get_by_role("navigation").get_by_text("Workflow", exact=True)).to_have_class("active")
        expect(page.locator(".appbar .badge")).to_contain_text("Qwen → Wan")
        expect(page.locator(".n-tryon")).to_be_visible()

    def ready(self):
        run = self.open_tryon()
        self.pick("Video gốc", "person.png")
        self.pick("Ảnh sản phẩm", "dress.png")
        return run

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
        expect(page.locator(".n-tryon")).to_contain_text("Tải clip kiểm tra", timeout=25000)

    def test_too_big_file_is_refused_before_upload(self):
        page = self.p
        self.open_tryon()
        page.evaluate("""() => {
          const pick = (label, type, mb) => {
            const d = new DataTransfer();
            d.items.add(new File([new Uint8Array(mb * 1024 ** 2 + 1)], label + mb, {type}));
            const i = document.querySelector(`input[aria-label="${label}"]`);
            i.files = d.files;
            i.dispatchEvent(new Event('change', {bubbles: true}));
          };
          pick('Video gốc', 'video/mp4', 99);
          pick('Ảnh sản phẩm', 'image/png', 15);
        }""")
        expect(page.get_by_role("status")).to_contain_text("Ảnh sản phẩm15 nặng 16 MiB, tối đa 15 MiB")
        expect(page.locator(".n-video .tag")).to_contain_text("Video gốc99")
        expect(page.locator(".n-product .tag")).to_have_count(0)

    def test_states_missing_input(self):
        page = self.p
        run = self.open_tryon()
        posts = []
        page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
        run.click()
        expect(page.get_by_role("status")).to_contain_text("Hãy chọn")
        self.assertEqual(posts, [])

    def test_states_sending_locks_button(self):
        page = self.p
        run = self.ready()
        page.route("**/api/jobs", lambda r: None)  # hold the upload open
        posts = []
        page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
        run.click()
        locked = page.get_by_title("Ctrl / Cmd + Enter")
        expect(locked).to_be_disabled()
        expect(locked).to_have_text("Đang tải tệp")
        locked.click(force=True)
        self.assertEqual(len(posts), 1)

    def queue_api(self, jobs):
        """Every accepted job waits until the test changes its status in jobs."""
        def job(route):
            key = route.request.url.split("/api/jobs/")[1][:32]
            route.fulfill(json={"id": key, "status": jobs[key], "ai": True})

        self.p.route("**/api/jobs/*", job)

        def accept(route):
            sent = re.search(rb'"seed": ?(\d+)', route.request.post_data_buffer)
            key = str(len(jobs) + 1) * 32
            jobs[key] = "queued"
            seeds.append(int(sent[1]))
            route.fulfill(status=202, json={"id": key})

        seeds = []
        return accept, seeds

    def test_second_click_while_waiting_is_a_new_variation(self):
        page = self.p
        accept, seeds = self.queue_api({})
        page.route("**/api/swaps", accept)
        page.route("**/api/looks", accept)
        run = self.open_photos()
        self.photo("Ảnh 1", "shirt.png")
        self.mode("Thay đồ")
        page.locator('input[aria-label="Video người mẫu"]').set_input_files(
            {"name": "walk.mp4", "mimeType": "video/mp4", "buffer": b"x"})

        def click(button):
            with page.expect_response(lambda r: r.request.method == "POST"):
                button.click()
            expect(button).to_be_enabled()

        for _ in range(3):
            click(run)
        self.assertEqual(seeds, [42, 43, 44])
        self.mode("Tạo video")
        page.get_by_label("Prompt", exact=True).fill("Đi dạo")
        for _ in range(2):
            click(run)
        self.assertEqual(seeds[3:], [44, 45])
        page.get_by_role("navigation").get_by_text("Ảnh → Video", exact=True).click()
        for label in ("Ảnh người mẫu", "Ảnh trang phục"):
            page.locator(f'.lv input[aria-label="{label}"]').set_input_files(
                {"name": "a.png", "mimeType": "image/png", "buffer": self.png()})
        for _ in range(2):
            click(page.get_by_role("button", name="Tạo ảnh thử đồ"))
        self.assertEqual(seeds[5:], [42, 43])

    def test_older_version_says_when_its_video_was_refused(self):
        page, jobs = self.p, {}
        accept, _ = self.queue_api(jobs)
        page.route("**/api/looks", accept)
        page.route("**/clips", lambda r: r.fulfill(status=409, json={"detail": "Hàng đợi đã đầy."}))
        run = self.open_photos()
        self.photo("Ảnh 1", "an.png")
        prompt = page.get_by_label("Prompt", exact=True)
        for text in ("Đi dạo", "Ngồi ghế"):
            prompt.fill(text)
            run.click()
            expect(page.locator(".n-tryon")).to_contain_text("Đang đợi")
            expect(run).to_be_enabled()
        page.get_by_role("navigation").get_by_text("Ảnh → Video", exact=True).click()
        jobs["1" * 32] = "done"
        toast = page.locator(".toast")
        expect(toast).to_contain_text("“Đi dạo”: Hàng đợi đã đầy.", timeout=8000)  # seen from any tab
        expect(toast).to_contain_text("Quay lại bản trước")
        jobs["2" * 32] = "done"
        expect(toast).to_contain_text("“Ngồi ghế”", timeout=8000)
        expect(toast).not_to_contain_text("Quay lại bản trước")  # it is the one on screen

    def test_paused_queue_continues_from_the_panel(self):
        page, state = self.p, {"jobs": [], "paused": "API dừng giữa lượt GPU."}
        page.route("**/api/jobs", lambda r: r.fulfill(json=state))

        def resume(route):
            self.assertEqual(route.request.headers["x-studio"], "1")
            state["paused"] = None
            route.fulfill(json=state)

        page.route("**/api/queue/resume", resume)
        page.goto(self.url)
        page.get_by_role("button", name="Tác vụ", exact=True).click()
        panel, button = page.locator(".job-queue"), page.get_by_role("button", name="Tiếp tục")
        expect(panel).to_contain_text("Hàng đợi tạm dừng. API dừng giữa lượt GPU.")
        page.once("dialog", lambda d: d.dismiss())
        button.click()
        expect(button).to_be_visible()
        page.once("dialog", lambda d: d.accept())
        button.click()
        expect(panel).not_to_contain_text("tạm dừng")
        expect(button).to_have_count(0)

    def test_submit_two_jobs_and_reload_queue(self):
        page = self.p
        run = self.ready()
        records = []

        def jobs(route):
            if route.request.method == "GET":
                return route.fulfill(json={"jobs": records, "paused": None})
            key = ["a" * 32, "b" * 32][len(records)]
            records.append(dict(id=key, kind="workflow", status="rendering" if not records else "queued",
                                created=time.time()))
            route.fulfill(status=202, json={"id": key})

        page.route("**/api/jobs", jobs)
        page.route("**/api/jobs/*", lambda r: r.fulfill(json=next(
            j for j in records if r.request.url.endswith(j["id"]))))
        for _ in range(2):
            with page.expect_response(lambda r: r.url.endswith("/api/jobs") and r.request.method == "POST"):
                run.click()
        self.assertEqual(len(records), 2)
        page.set_viewport_size({"width": 1440, "height": 900})
        toggle = page.get_by_role("button", name="Tác vụ", exact=True)
        toggle.click()
        expect(page.locator(".composer")).to_be_in_viewport(ratio=1)  # the view makes room for the list
        page.reload()  # an open list stays open
        rows = page.locator(".job-queue li")
        expect(rows).to_have_count(2)
        side, canvas = page.locator(".job-queue").bounding_box(), page.locator(".canvas").bounding_box()
        self.assertLessEqual(canvas["x"] + canvas["width"], side["x"] + 1)  # beside the canvas, not over it
        expect(rows.nth(0)).to_contain_text("Đang chạy")
        expect(rows.nth(1)).to_contain_text("Đang đợi")
        for record in records:
            record.update(status="done", ai=record is records[1])
        for index, record in enumerate(records):
            expect(rows.nth(index).get_by_role("link", name="Tải video")).to_have_attribute(
                "href", f"/api/jobs/{record['id']}/video")
        expect(rows.nth(0)).to_contain_text("mô phỏng CPU")
        expect(rows.nth(1)).not_to_contain_text("mô phỏng CPU")
        expect(rows.nth(0).locator("time")).to_contain_text("/")  # the date too
        page.get_by_role("button", name="Đóng danh sách tác vụ").click()
        expect(rows).to_have_count(0)
        expect(toggle).to_have_attribute("aria-expanded", "false")

    def test_states_busy_409_by_keyboard(self):
        page = self.p
        run = self.ready()
        page.route("**/api/jobs", lambda r: r.fulfill(
            status=409, json={"detail": "Hàng đợi đã đầy (tối đa 4 tác vụ)."}))
        run.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("status")).to_contain_text("Hàng đợi đã đầy (tối đa 4 tác vụ).")
        expect(run).to_be_enabled()
        expect(page.locator(".n-tryon")).not_to_contain_text("Tải MP4 AI")

    def test_states_gpu_failure(self):
        page = self.p
        run = self.ready()
        self.fake_job({"status": "failed", "ai": True, "error": "CUDA out of memory"})
        run.click()
        expect(page.locator(".n-tryon")).to_contain_text("Tác vụ lỗi · CUDA out of memory")
        expect(page.locator(".n-tryon")).not_to_contain_text("Tải MP4 AI")
        expect(run).to_be_enabled()

    def test_states_cpu_result_is_not_ai(self):
        page = self.p
        run = self.ready()
        self.fake_job({"status": "done", "ai": False})
        run.click()
        card = page.locator(".n-tryon")
        expect(card).to_contain_text("Tải clip kiểm tra · chưa thay đồ")
        expect(card).not_to_contain_text("Tải MP4 AI")

    def test_guide(self):
        self.open_demo()
        self.p.get_by_role("navigation").get_by_text("Hướng dẫn", exact=True).click()
        guide = self.p.frame_locator(".guideFrame")
        links = guide.get_by_role("navigation", name="Mục lục").get_by_role("link")
        expect(links).to_have_count(10)
        for link in links.all():  # every entry leads to its own section
            section = guide.locator("section" + link.get_attribute("href"))
            expect(section.get_by_role("heading", level=2)).to_have_text(link.inner_text())
        images = guide.locator("figure img")
        expect(images).to_have_count(8)
        for image in images.all():
            image.scroll_into_view_if_needed()
            expect(image).not_to_have_js_property("naturalWidth", 0)


if __name__ == "__main__":
    unittest.main()
