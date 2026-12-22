import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from intro import reel, ff, prepare, compose, concept, probe, run, plan


class TestIntro(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.root = Path(cache.name)
        self.job = self.root / "Test med å"
        self.src = self.root / "input.mkv"
        ff("-f", "lavfi", "-i", "color=red:s=160x96:r=24:d=1",
           "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "ffv1", self.src)
        prepare(self.src, self.job)

    def test_video_and_masks(self):
        self.assertTrue((self.job / "sheet.jpg").is_file())
        for name, color in zip(("room", "person", "uniform", "cloth", "protect"),
                               ("blue", "black", "lime", "black", "black")):
            vf = dict(person="drawbox=40:0:120:96:white:t=fill",
                      cloth="drawbox=80:0:80:96:white:t=fill",
                      protect="drawbox=120:0:40:96:white:t=fill")
            ff("-f", "lavfi", "-i", f"color={color}:s=160x96:r=24:d=1",
               "-vf", vf.get(name, "null"), "-c:v", "ffv1", self.root / (name+".mkv"))
        out = self.root / "out.mp4"
        compose(self.src, self.job, self.root, out)
        self.assertTrue(probe(out)["audio"])
        pixels = run(["ffmpeg", "-v", "error", "-i", out, "-frames:v", "1",
                      "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        for x, channel in zip([20, 60, 100, 140], [2, 0, 1, 0]):
            index = (48 * 160 + x) * 3
            rgb = pixels[index:index+3]
            self.assertGreater(rgb[channel], 215, rgb)
            self.assertLess(sum(rgb) - rgb[channel], 45)
        with self.assertRaises(ValueError):
            compose(out, self.job, self.root, self.root / "wrong.mp4")

    def test_reel_layout_audio_and_duration(self):
        top = self.root / "top.mkv"
        out = self.root / "jämförelse.mp4"
        ff("-f", "lavfi", "-i", "color=blue:s=160x96:r=24:d=1",
           "-c:v", "ffv1", top)
        reel(self.src, top, out)
        m = probe(out)
        self.assertEqual((m["width"], m["height"], m["fps"]), (1080, 1920, "24"))
        self.assertTrue(m["audio"])
        frame = run(["ffmpeg", "-v", "error", "-i", out, "-frames:v", "1",
                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        for y, channel in [(682, 2), (1376, 0)]:
            idx = (y * 1080 + 540) * 3
            self.assertGreater(frame[idx + channel], 220)
        with self.assertRaises(ValueError):
            reel(self.src, top, out)
        short = self.root / "short.mkv"
        ff("-f", "lavfi", "-i", "color=blue:s=160x96:r=24:d=0.5",
           "-c:v", "ffv1", short)
        with self.assertRaises(ValueError):
            reel(self.src, short, self.root / "bad.mp4")

    def test_mock_services(self):
        def fake_codex(args, cwd, input):
            self.assertIn("gpt-6.3-astra", args)
            keys = json.loads((cwd / "schema.json").read_text())["required"]
            (cwd / "result.json").write_text(json.dumps({k: 2 if k == "hero" else "test" for k in keys}))
        with patch.dict("os.environ", {}, clear=True), patch("intro.shutil.which", return_value="codex"), patch("intro.run", fake_codex):
            plan(self.job)
        from jsonschema import Draft202012Validator
        schema = json.loads((Path(__file__).resolve().parents[1] / "project.schema.json").read_text(encoding="utf-8-sig"))
        project = json.loads((self.job / "filmverkstan.json").read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(project)
        self.assertEqual(project["shots"][0]["sourceAssetId"], "private-take")
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(ValueError):
            concept(self.job)
        def mock_http(req, timeout):
            request = json.loads(req.data)
            self.assertFalse(request["store"])
            self.assertEqual(request["max_tool_calls"], 1)
            self.assertEqual(request["tools"][0]["action"], "edit")
            data = base64.b64encode(b"\x89PNG\r\n\x1a\nmock").decode()
            return io.BytesIO(json.dumps({"output":[{"type":"image_generation_call",
                                                    "result":data}]}).encode())
        with patch.dict("os.environ", OPENAI_API_KEY="mock"), patch("urllib.request.urlopen", mock_http):
            concept(self.job)
            self.assertTrue((self.job / "concept.png").is_file())
            with self.assertRaises(ValueError):
                concept(self.job)


if __name__ == "__main__":
    unittest.main()
