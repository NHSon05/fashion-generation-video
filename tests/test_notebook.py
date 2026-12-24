import json
import re
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
