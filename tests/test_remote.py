import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class RemoteTest(unittest.TestCase):
    """gpu/remote.sh with a fake ssh that runs the remote command on this machine."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.mac = self.root / "mac"  # a copy, so down never writes in the real repo
        (self.mac / "gpu").mkdir(parents=True)
        (self.mac / "studio/dist").mkdir(parents=True)
        (self.mac / "requirements.txt").touch()
        (self.mac / "gpu/remote.sh").write_text((ROOT / "gpu/remote.sh").read_text())
        ssh = self.root / "bin/ssh"
        ssh.parent.mkdir()
        ssh.write_text('#!/bin/bash\nexec bash -c "${@: -1}"\n')
        ssh.chmod(0o755)
        self.app = self.root / "fashion"
        (self.app / "gpu").mkdir(parents=True)
        (self.app / "gpu/remote.sh").write_text((ROOT / "gpu/remote.sh").read_text())
        self.job = self.root / "studio_jobs/abc"
        self.job.mkdir(parents=True)
        self.api = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "gpu.app:app"])
        self.addCleanup(self.api.wait)
        self.addCleanup(self.api.kill)
        (self.app / "api.pid").write_text(str(self.api.pid))

    def run_mac(self, command, status):
        (self.job / "record.json").write_text(json.dumps({"status": status}))
        env = dict(os.environ, GPU="root@box", GPU_ROOT=str(self.root), MODE="swap",
                   PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")
        # poll() reaps the fake API as init would, so ps stops listing it once it is killed.
        p = subprocess.Popen(["bash", str(self.mac / "gpu/remote.sh"), command], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        while p.poll() is None:
            self.api.poll()
            time.sleep(0.05)
        out = p.stdout.read()
        p.stdout.close()
        return p.returncode, out

    def test_running_job_blocks_new_code_and_shutdown(self):
        marker = self.app / "gpu/old"
        marker.touch()
        for command in ("up", "down"):
            code, out = self.run_mac(command, "rendering")
            self.assertNotEqual(code, 0)
            self.assertIn("Còn tác vụ đang chạy", out)
        self.assertTrue(marker.exists())
        self.assertIsNone(self.api.poll())

    def test_down_brings_results_home_and_warns_about_billing(self):
        (self.job / "result.mp4").write_bytes(b"video")
        (self.job / "source.mp4").write_bytes(b"input")
        code, out = self.run_mac("down", "done")
        self.assertEqual(code, 0, out)
        self.assertIn("VẪN TÍNH TIỀN", out)
        self.assertIsNotNone(self.api.poll())
        home = self.mac / ".local/gpu-results/abc"
        self.assertEqual((home / "result.mp4").read_bytes(), b"video")
        self.assertFalse((home / "source.mp4").exists())


if __name__ == "__main__":
    unittest.main()
