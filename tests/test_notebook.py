import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "notebooks/vace-colab-t4.ipynb"


class NotebookTest(unittest.TestCase):
    def setUp(self):
        self.book = json.loads(BOOK.read_text())
        self.code = ["".join(c["source"]) for c in self.book["cells"] if c["cell_type"] == "code"]
        self.all = "\n".join(self.code)

    def test_cells_compile_and_target_t4(self):
        self.assertEqual(self.book["metadata"]["colab"]["gpuType"], "T4")
        for i, src in enumerate(self.code, 1):
            compile(src, f"cell-{i}", "exec")

    def test_committed_without_outputs(self):
        for c in self.book["cells"]:
            self.assertEqual(c.get("outputs", []), [])
            self.assertIsNone(c.get("execution_count"))

    def test_pins_match_readme(self):
        readme = (ROOT / "README.md").read_text()
        pinned = re.search(r"git checkout ([0-9a-f]{40})", readme).group(1)
        self.assertIn(f'COMFY_COMMIT = "{pinned}"', self.all)
        self.assertIn('MODEL = "1.3B"', self.all)

    def test_cost_cap_and_one_render(self):
        self.assertRegex(self.all, r"CAP_MINUTES = 90\b")
        self.assertIn("runtime.unassign()", self.all)
        self.assertIn("rendered", self.all)
        # The cap timer starts in the first code cell, before anything slow.
        self.assertIn("CAP_MINUTES", self.code[0])
        self.assertIn("threading.Thread", self.code[0])

    def test_uses_repo_api_not_raw_comfy(self):
        self.assertIn("t4_graph", self.all)
        self.assertIn('"X-Studio": "1"', self.all)
        self.assertIn("gpu.doctor", self.all)
        self.assertNotIn("/prompt", self.all)



class FashionNotebookTest(unittest.TestCase):
    """Studio + Qwen → Wan on Colab A100, opened through Colab's private port proxy."""

    def setUp(self):
        self.book = json.loads((ROOT / "notebooks/fashion-colab-a100.ipynb").read_text())
        self.code = ["".join(c["source"]) for c in self.book["cells"] if c["cell_type"] == "code"]
        self.all = "\n".join(self.code)

    def test_cells_compile_without_outputs(self):
        self.assertEqual(self.book["metadata"]["colab"]["gpuType"], "A100")
        for i, src in enumerate(self.code, 1):
            compile(src, f"cell-{i}", "exec")
        for c in self.book["cells"]:
            self.assertEqual(c.get("outputs", []), [])

    def test_cap_first_and_private_proxy_only(self):
        self.assertRegex(self.code[0], r"(?m)^CAP_MINUTES = [1-9]\d*\b")  # any limit the user picks, never none
        self.assertIn("threading.Thread", self.code[0])
        self.assertIn("runtime.unassign()", self.code[0])
        self.assertIn("proxyPort(8000)", self.all)
        self.assertIn("STUDIO_ORIGIN", self.all)
        self.assertIn("STUDIO_HOSTS", self.all)  # proxy Host seen on a real A100 session
        self.assertIn('"--host", "127.0.0.1"', self.all)
        for public in ("ngrok", "cloudflared", "0.0.0.0", "localtunnel"):
            self.assertNotIn(public, self.all)

    def test_cell_5_restarts_api_only_when_code_changed(self):
        src = self.code[4]
        block = src[src.index("head = "):src.index("for _ in range(120)")]
        started = []

        class Api:
            code = None

            def __init__(self, *a, **k):
                started.append(self)

            def poll(self):
                return self.code

            def terminate(self):
                self.code = 0

            wait = poll

        git = SimpleNamespace(Popen=Api, STDOUT=None, check_output=lambda *a, **k: "new\n")
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (data / "a").mkdir()
        record = data / "a/record.json"
        secrets = SimpleNamespace(get=lambda name: "k", SecretNotFoundError=KeyError, NotebookAccessError=OSError)
        env = dict(userdata=secrets, subprocess=git, APP="", PY="", DATA=data, ENGINE_ENV={}, origin="", json=json,
                   open=lambda *a: None)
        old = env["api"] = Api()  # running since before this check existed
        record.write_text('{"status": "rendering"}')
        with self.assertRaisesRegex(AssertionError, "tác vụ đang chạy"):
            exec(block, env)
        self.assertIsNone(old.code)  # the running job is not killed
        record.write_text('{"status": "done"}')
        exec(block, env)
        exec(block, env)  # same code: a running job is left alone
        self.assertEqual((len(started), old.code, env["api"].code), (2, 0, None))

    def test_uses_repo_engine(self):
        self.assertIn('"gpu.fashion", "fetch"', self.all)
        self.assertIn("FASHION_ROOT", self.all)
        self.assertIn('info["engine"] == "fashion"', self.all)
        self.assertIn("SHASUMS256", self.all)
        self.assertIn("worker.log", self.code[5])  # ZIP keeps model logs


if __name__ == "__main__":
    unittest.main()
