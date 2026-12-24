import json
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).parents[1] / ".claude/hooks/review-commit.sh"


class ReviewHookTest(unittest.TestCase):
    def test_fires_once_per_commit(self):
        with tempfile.TemporaryDirectory() as repo:
            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)

            def hook(command):
                return subprocess.run([HOOK], input=json.dumps({"tool_input": {"command": command}}),
                                      cwd=repo, check=True, capture_output=True, text=True).stdout

            self.assertEqual(hook("git commit"), "")  # not a repo
            git("init")
            git("commit", "--allow-empty", "-m", "one")
            self.assertEqual(hook("ls"), "")
            context = json.loads(hook("git -C . commit -m one"))["hookSpecificOutput"]["additionalContext"]
            self.assertIn("ponytail:ponytail-review", context)
            self.assertEqual(hook("git commit -m one"), "")  # already reviewed
            git("commit", "--allow-empty", "-m", "two")
            git("checkout", "-b", "other")
            self.assertEqual(hook("git commit"), "")  # HEAD last moved by checkout


if __name__ == "__main__":
    unittest.main()
