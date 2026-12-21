"""Browser tests. Build studio first. No API, private media or GPU required."""
import base64
import csv
import io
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
        import json
        assets = ROOT / "studio/dist/assets"
        js = next(assets.glob("*.js")).read_text().replace("</script", "<\\/script")
        css = next(assets.glob("*.css")).read_text()
        data = json.dumps({"video": clip(False), "matte": clip(True)})
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name) / "demo.html"
        cls.path.write_text(f"""<!doctype html><meta charset=utf-8><style>{css}</style>
        <div id="root"></div><script>window.__fashionDemo={data}</script>
        <script type="module">{js}</script>""")
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.p = self.browser.new_page()
        self.addCleanup(self.p.context.close)
        self.p.set_default_timeout(3500)
        self.p.goto(self.path.as_uri())

    def test_mask_frame(self):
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
        self.p.locator(".t-slider select").select_option("9")
        self.p.get_by_role("navigation").get_by_text("Workflow", exact=True).click()
        expect(self.p.locator(".block")).to_have_count(7)
        self.p.get_by_role("navigation").get_by_text("Thay đồ", exact=True).click()
        expect(self.p.locator(".t-slider select")).to_have_value("9")

    def test_plan(self):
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
