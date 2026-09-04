"""Tests for evals/run.py, the generation half of the harness.

Part of the phase-1 coverage push (ultra-plan 2026-09-04).
The network call is mocked; main() runs against an injected generate()
so no eval outputs are written into the repository tree.
Ported to unittest so scripts/check.sh collects it (issue #242).
"""

import contextlib
import datetime
import importlib.util
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


run = load("evals/run.py", "evals_run")


class TestEndpointHost(unittest.TestCase):
    """The manifest must record where a run went, never the key."""

    def test_plain_base_is_kept(self):
        self.assertEqual(
            run.endpoint_host("https://api.openai.com/v1"), "https://api.openai.com/v1"
        )

    def test_port_is_kept(self):
        self.assertEqual(run.endpoint_host("http://127.0.0.1:8000/v1"), "http://127.0.0.1:8000/v1")

    def test_userinfo_and_query_are_dropped(self):
        self.assertEqual(
            run.endpoint_host("https://user:secret@api.example.com/v1?x=1"),
            "https://api.example.com/v1",
        )


class TestCellName(unittest.TestCase):
    def test_first_repeat_has_no_suffix(self):
        self.assertEqual(run.cell_name("t", "base", 1, 1), "t__base")

    def test_later_repeats_carry_their_index(self):
        self.assertEqual(run.cell_name("t", "base", 2, 2), "t__base__r2")


class TestUtcStamp(unittest.TestCase):
    def test_fixed_moment_formats_compact_iso(self):
        now = datetime.datetime(2026, 9, 4, 5, 6, 7, tzinfo=datetime.timezone.utc)
        self.assertEqual(run.utc_stamp(now), "20260904T050607Z")


class TestCall(unittest.TestCase):
    def test_call_returns_content_and_payload(self):
        payload = {"choices": [{"message": {"content": "answer"}}]}
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(payload).encode("utf-8")

        with mock.patch.object(run.urllib.request, "urlopen", return_value=response) as sent:
            text, raw = run.call("http://127.0.0.1:8000/v1", "k", "m", "sys", "user", 5)

        self.assertEqual(text, "answer")
        self.assertEqual(raw, payload)
        request = sent.call_args[0][0]
        self.assertTrue(request.full_url.endswith("/chat/completions"))
        self.assertEqual(request.get_header("Authorization"), "Bearer k")
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["model"], "m")
        self.assertEqual(
            body["messages"],
            [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "user"},
            ],
        )


class TestMain(unittest.TestCase):
    def test_missing_required_arguments_exits_two(self):
        with self.assertRaises(SystemExit) as caught:
            with contextlib.redirect_stderr(io.StringIO()):
                run.main([])
        self.assertEqual(caught.exception.code, 2)

    def test_missing_api_key_returns_two(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("ANTI_SLOP_API_KEY", None)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(run.main(["--model", "m", "--lang", "en"]), 2)

    def test_full_run_with_injected_generate_returns_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "out"
            runs = pathlib.Path(tmp) / "runs"

            def fake_generate(lang, model, out_dir, record, **kwargs):
                pathlib.Path(record).mkdir(parents=True, exist_ok=True)
                pathlib.Path(out_dir).mkdir(parents=True, exist_ok=True)
                return [], 0

            env = {
                "ANTI_SLOP_API_KEY": "test-key",
                "ANTI_SLOP_API_BASE": "http://127.0.0.1:8000/v1",
            }
            buf = io.StringIO()
            with mock.patch.dict(os.environ, env):
                with mock.patch.object(run, "generate", side_effect=fake_generate):
                    with contextlib.redirect_stdout(buf):
                        code = run.main(
                            [
                                "--model",
                                "m",
                                "--lang",
                                "en",
                                "--out",
                                str(out),
                                "--runs",
                                str(runs),
                            ]
                        )

            self.assertEqual(code, 0)
            self.assertIn("0 cells", buf.getvalue())
            self.assertTrue(any(runs.rglob("manifest.json")))
            self.assertTrue((out / "run.json").is_file())
            manifest = json.loads(next(runs.rglob("manifest.json")).read_text(encoding="utf-8"))
            # The key never reaches the manifest, only the scrubbed endpoint.
            self.assertNotIn("test-key", json.dumps(manifest))
            self.assertEqual(manifest["endpoint"], "http://127.0.0.1:8000/v1")
            self.assertEqual(manifest["model"], "m")
            self.assertEqual(manifest["lang"], "en")


if __name__ == "__main__":
    unittest.main()
