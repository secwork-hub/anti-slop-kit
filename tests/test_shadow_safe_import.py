"""Shadow-safe loading of the shared doc-check engine (W5.3.1).

A consumer monorepo can carry its own top-level ``tools`` package; the
station's monorepo does. Then ``import tools.aslint`` resolves to the
foreign package, dies, and the sys.modules cache makes a plain
sys.path retry useless - the linters crashed hard in exactly that
environment (reproduced: ModuleNotFoundError with both branches of the
old dual-import). These tests simulate the poisoned interpreter
in-process (state saved and restored) and the vendored layouts as
subprocesses. The engine output itself is byte-identical - that is
pinned by the analyzer tests; here we pin only that the linters LOAD
and RUN under a foreign ``tools``.
"""

import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINTERS = {
    "en": ROOT / "en" / "ste-lint.py",
    "ru": ROOT / "ru" / "ru-ste-lint.py",
}
ENGINE = ROOT / "tools" / "aslint" / "doc_checks.py"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _InterpreterState:
    """Save/restore sys.modules and sys.path around a poison attempt."""

    def __enter__(self):
        self._modules = sys.modules.copy()
        self._path = sys.path.copy()
        return self

    def __exit__(self, *exc):
        sys.modules.clear()
        sys.modules.update(self._modules)
        sys.path[:] = self._path


KIT_MODULE_KEYS = ("tools", "tools.aslint", "tools.aslint.doc_checks")


def _drop_kit_modules():
    """Simulate a consumer environment: the kit package is not cached.

    In the repo's own test process the real tools.aslint is often
    already in sys.modules; a consumer monorepo has no such entry, and
    the import must fail so the path fallback runs.
    """
    for key in KIT_MODULE_KEYS:
        sys.modules.pop(key, None)


def _poison_tools_cache(directory):
    """Cache a foreign namespace 'tools' the way a monorepo run does."""
    sys.path.insert(0, str(directory))
    fake = types.ModuleType("tools")
    fake.__path__ = [str(directory / "tools")]
    sys.modules["tools"] = fake


class InProcessShadowTests(unittest.TestCase):
    def test_linters_load_and_run_with_a_foreign_tools_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            foreign = pathlib.Path(tmp) / "tools"
            foreign.mkdir()
            (foreign / "station_util.py").write_text("X = 1\n", encoding="utf-8")
            with _InterpreterState():
                _drop_kit_modules()
                _poison_tools_cache(pathlib.Path(tmp))
                for lang, path in LINTERS.items():
                    with self.subTest(lang=lang):
                        module = _load(path, f"shadowed_{lang}")
                        violations = module.check_markdown_structure(
                            ["# a", "", "### skipped", "text"]
                        )
                        self.assertEqual(
                            sorted(v["rule"] for v in violations),
                            ["md_heading_skip", "md_section_too_short"],
                        )

    def test_preseeded_shared_module_is_honored(self):
        seed = types.ModuleType("anti_slop_doc_checks")
        seed.MarkdownStructureAnalyzer = object
        seed.CodeCommentAnalyzer = object
        with _InterpreterState():
            _drop_kit_modules()
            sys.modules["anti_slop_doc_checks"] = seed
            fake = types.ModuleType("tools")
            fake.__path__ = ["/nonexistent"]
            sys.modules["tools"] = fake
            module = _load(LINTERS["en"], "shadowed_preseed")
            self.assertIs(module._doc_checks, seed)


class SubprocessShadowTests(unittest.TestCase):
    """The vendored layouts, as real subprocesses under a foreign tools."""

    def _run(self, script, env_tools):
        proc = subprocess.run(
            [sys.executable, str(script), "--version"],
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(env_tools), "PATH": "/usr/bin:/bin"},
        )
        return proc.returncode, proc.stdout, proc.stderr

    def test_flat_vendored_copy_survives_a_foreign_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            vendor = pathlib.Path(tmp) / "vendor"
            vendor.mkdir()
            (vendor / "ste_lint.py").write_bytes(LINTERS["en"].read_bytes())
            (vendor / "doc_checks.py").write_bytes(ENGINE.read_bytes())
            foreign = pathlib.Path(tmp) / "mono"
            (foreign / "tools").mkdir(parents=True)
            rc, out, err = self._run(vendor / "ste_lint.py", foreign)
            self.assertEqual(rc, 0, err)
            self.assertIn("en-ste", out)

    def test_symlinked_upstream_tree_survives_a_foreign_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for part in ("tools/aslint", "upstream/en", "upstream/ru"):
                (root / part).mkdir(parents=True)
            (root / "ste_lint.py").write_bytes(LINTERS["en"].read_bytes())
            (root / "ru_ste_lint.py").write_bytes(LINTERS["ru"].read_bytes())
            (root / "tools" / "aslint" / "doc_checks.py").write_bytes(ENGINE.read_bytes())
            # Absolute targets on purpose. A RELATIVE target produces a link Windows cannot
            # follow: symlink_to("../../ste_lint.py") reports is_symlink()=True but
            # exists()=False, and the interpreter then dies with "Errno 22 Invalid
            # argument" before the linter starts (measured 2026-11-02, Python 3.14). The
            # test would be judging the fixture, not the product.
            (root / "upstream" / "en" / "ste-lint.py").symlink_to(root / "ste_lint.py")
            (root / "upstream" / "ru" / "ru-ste-lint.py").symlink_to(root / "ru_ste_lint.py")
            foreign = pathlib.Path(tmp) / "mono"
            (foreign / "tools").mkdir(parents=True)
            for script in (
                root / "upstream" / "en" / "ste-lint.py",
                root / "upstream" / "ru" / "ru-ste-lint.py",
            ):
                with self.subTest(script=script.name):
                    rc, out, err = self._run(script, foreign)
                    self.assertEqual(rc, 0, err)
                    self.assertIn("rulepack", out)


if __name__ == "__main__":
    unittest.main()
