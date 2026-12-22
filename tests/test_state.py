import unittest

import httpx

from gpu import state


class StateTest(unittest.TestCase):
    def job(self, status="queued"):
        return {"id": "k", "status": status, "created": 0}

    def test_paths_through_the_machine(self):
        for path in [
            ["preparing", "validated", "done"],
            ["preparing", "validated", "submitting", "rendering", "done"],
            ["preparing", "failed"],
        ]:
            job = self.job()
            for status in path:
                state.advance(job, status)
            self.assertEqual(job["status"], path[-1])

    def test_rejects_illegal_moves(self):
        for start, status in [
            ("queued", "rendering"),
            ("done", "failed"),
            ("failed", "done"),
            ("validated", "rendering"),
        ]:
            with self.assertRaises(ValueError, msg=start + "→" + status):
                state.advance(self.job(start), status)

    def test_resume_can_restate_rendering(self):
        job = self.job("rendering")
        state.advance(job, "rendering", prompt_id="b456")
        self.assertEqual(job["prompt_id"], "b456")

    def test_restart_verdicts(self):
        self.assertEqual(state.on_restart("validated"), "rerun")
        self.assertEqual(state.on_restart("submitting"), "resume")
        self.assertEqual(state.on_restart("rendering"), "resume")
        self.assertIsNone(state.on_restart("done"))

    def test_classify_errors(self):
        cases = [
            (httpx.ConnectError("down"), False, "connection", "Không kết nối được ComfyUI"),
            (httpx.ConnectError("down"), True, "reconcile", "Cần đối soát"),
            (state.OutOfMemory(), False, "oom", "GPU thiếu VRAM"),
            (state.Reconcile("Cần đối soát: x"), False, "reconcile", "Cần đối soát: x"),
            (ValueError("Mask trống tại frame 3."), False, "media", "frame 3"),
            (RuntimeError("Thiếu node ComfyUI: X"), False, "engine", "Thiếu node"),
            (FileNotFoundError("ffmpeg"), False, "system", "FFmpeg"),
            (KeyError("x"), False, "system", "log worker"),
        ]
        for exc, resumed, kind, text in cases:
            got_kind, message = state.classify(exc, resumed)
            self.assertEqual(got_kind, kind, repr(exc))
            self.assertIn(text, message, repr(exc))
            self.assertLessEqual(len(message), 400)


if __name__ == "__main__":
    unittest.main()
